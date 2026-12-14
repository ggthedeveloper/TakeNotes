"""Phase 6 Professional Themed PDF Renderer, Handwritten PDF/PNG Bridge, and PDF Validator."""

from __future__ import annotations

import io
import json
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

import numpy as np
import pypdfium2 as pdfium
from PIL import Image
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont as RLTTFont
from reportlab.pdfgen import canvas as pdf_canvas
from reportlab.platypus import (
    BaseDocTemplate,
    Flowable,
    Frame,
    KeepTogether,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)
from reportlab.platypus import Image as RLImage

from app.exports.schemas import ExportConfiguration, filter_notes_document_sections
from app.handwriting.diagram_renderer import render_diagram_to_rgba
from app.handwriting.math_renderer import render_math_expression_rgba
from app.handwriting.registry import (
    _shape_and_rasterize_line,
    get_devanagari_fallback_font_path,
    get_math_fallback_font_path,
)
from app.handwriting.renderer import HandwritingRenderConfig, HandwrittenDocumentRenderer
from app.notes.schemas import ContentBlock, LectureNotesDocument


@dataclass(frozen=True)
class ThemePalette:
    primary_hex: str
    accent_hex: str
    bg_soft_hex: str
    callout_hex: str
    text_hex: str
    muted_hex: str
    table_header_hex: str


THEME_PALETTES: dict[str, ThemePalette] = {
    "academic": ThemePalette(
        "#1e3a8a", "#4f46e5", "#eef2ff", "#fffbeb", "#0f172a", "#475569", "#dbeafe"
    ),
    "minimal": ThemePalette(
        "#0f172a", "#334155", "#f8fafc", "#f1f5f9", "#0f172a", "#64748b", "#e2e8f0"
    ),
    "modern": ThemePalette(
        "#312e81", "#0d9488", "#f0fdfa", "#eef2ff", "#0f172a", "#475569", "#ccfbf1"
    ),
    "exam_notes": ThemePalette(
        "#9f1239", "#d97706", "#fff1f2", "#fef3c7", "#111827", "#4b5563", "#ffe4e6"
    ),
    "textbook": ThemePalette(
        "#14532d", "#1d4ed8", "#f0fdf4", "#eff6ff", "#0f172a", "#475569", "#dcfce7"
    ),
    "research_notes": ThemePalette(
        "#1e293b", "#6d28d9", "#f5f3ff", "#f8fafc", "#0f172a", "#64748b", "#ede9fe"
    ),
}


def resolve_pdf_pagesize_pt(config: ExportConfiguration) -> tuple[float, float]:
    sizes_mm = {
        "A4": (210.0, 297.0),
        "A5": (148.0, 210.0),
        "Letter": (215.9, 279.4),
        "Legal": (215.9, 355.6),
    }
    w_mm, h_mm = sizes_mm.get(config.page_size, (config.custom_width_mm, config.custom_height_mm))
    if config.orientation == "landscape":
        w_mm, h_mm = h_mm, w_mm
    return (w_mm * mm, h_mm * mm)


def _ensure_unicode_fonts() -> tuple[str, str]:
    """Register bundled DejaVuSans & Kalam TTFs for full Unicode math and Devanagari support."""
    body_font = "LN_DejaVuSans"
    deva_font = "LN_Kalam"
    registered = set(pdfmetrics.getRegisteredFontNames())
    if body_font not in registered:
        pdfmetrics.registerFont(RLTTFont(body_font, str(get_math_fallback_font_path())))
    if deva_font not in registered:
        pdfmetrics.registerFont(RLTTFont(deva_font, str(get_devanagari_fallback_font_path())))
    return body_font, deva_font


def _pick_font_for_text(text: str, body_font: str, deva_font: str) -> str:
    if any(0x0900 <= ord(ch) <= 0x097F for ch in text):
        return deva_font
    return body_font


def _has_devanagari(text: str) -> bool:
    return any(0x0900 <= ord(ch) <= 0x097F for ch in text)


def _rasterize_shaped_rgba(
    text: str,
    *,
    max_width_pt: float,
    font_size_pt: float,
    leading_pt: float,
    rgb: tuple[int, int, int],
) -> tuple[io.BytesIO, float, float]:
    """Render mixed Latin+Devanagari text with HarfBuzz OpenType shaping into an RGBA PNG."""
    px_per_pt = 150.0 / 72.0
    max_w_px = max(120, int(round(max_width_pt * px_per_pt)))
    font_px = max(12, int(round(font_size_pt * px_per_pt)))
    step_px = max(font_px + 6, int(round(leading_pt * px_per_pt)))
    sans_path = get_math_fallback_font_path()
    deva_path = get_devanagari_fallback_font_path()

    # Estimate wrapped lines via HarfBuzz advance widths on script-routed runs
    import uharfbuzz as hb

    sans_face = hb.Face(hb.Blob.from_file_path(str(sans_path)))
    sans_hb = hb.Font(sans_face)
    deva_face = hb.Face(hb.Blob.from_file_path(str(deva_path)))
    deva_hb = hb.Font(deva_face)

    def _measure_px(seg: str) -> float:
        w_acc = 0.0
        for tok in seg.split(" "):
            use_d = _has_devanagari(tok)
            buf = hb.Buffer()
            buf.add_str(tok)
            buf.guess_segment_properties()
            hb.shape(deva_hb if use_d else sans_hb, buf)
            face_ref = deva_face if use_d else sans_face
            sc = float(font_px) / max(1, face_ref.upem)
            w_acc += sum(p.x_advance * sc for p in buf.glyph_positions)
        return w_acc + seg.count(" ") * (font_px * 0.32)

    lines: list[str] = []
    curr = ""
    for word in text.split():
        cand = f"{curr} {word}".strip() if curr else word
        if curr and _measure_px(cand) > max_w_px * 0.96:
            lines.append(curr)
            curr = word
        else:
            curr = cand
    if curr:
        lines.append(curr)
    if not lines:
        lines = [""]

    h_px = max(step_px + 8, len(lines) * step_px + 6)
    canvas = np.full((h_px, max_w_px, 3), 255, dtype=np.uint8)
    max_drawn_x = 0.0
    for idx, line in enumerate(lines):
        baseline_y = float(font_px + 2 + idx * step_px)
        end_x = _shape_and_rasterize_line(
            text=line,
            primary_font_path=sans_path,
            font_size=font_px,
            canvas=canvas,
            start_x=0.0,
            baseline_y=baseline_y,
            ink_rgb=rgb,
        )
        max_drawn_x = max(max_drawn_x, end_x)

    crop_w = max(16, min(max_w_px, int(round(max_drawn_x + 4))))
    cropped = canvas[:, :crop_w, :]
    rgba = np.zeros((cropped.shape[0], cropped.shape[1], 4), dtype=np.uint8)
    rgba[:, :, :3] = cropped
    # Make pure white pixels transparent so images blend cleanly over colored callouts/headers
    ink_strength = np.max(255 - cropped, axis=2)
    rgba[:, :, 3] = np.clip(ink_strength * 2, 0, 255).astype(np.uint8)

    buf = io.BytesIO()
    Image.fromarray(rgba, mode="RGBA").save(buf, format="PNG")
    buf.seek(0)
    return buf, crop_w / px_per_pt, h_px / px_per_pt


def _safe_xml(text: str) -> str:
    return xml_escape(text or "")


class _NumberedCanvas(pdf_canvas.Canvas):
    """Two-pass canvas stamping accurate 'Page X of Y', headers, watermarks, and backgrounds."""

    def __init__(self, *args, export_config: ExportConfiguration, doc_title: str, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states: list[dict] = []
        self._export_config = export_config
        self._doc_title = doc_title

    def showPage(self) -> None:
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self) -> None:
        total = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self._draw_furniture(total)
            super().showPage()
        super().save()

    def _draw_furniture(self, total_pages: int) -> None:
        page_num = self.getPageNumber()
        w_pt, h_pt = self._pagesize
        cfg = self._export_config
        body_font, _ = _ensure_unicode_fonts()

        self.saveState()
        # Optional subtle background ruling / grid underneath page content edge markers
        if cfg.background_template == "cream":
            self.setStrokeColor(colors.HexColor("#f1e8d6"))
            self.rect(8, 8, w_pt - 16, h_pt - 16, fill=0, stroke=1)
        elif cfg.background_template == "ruled":
            self.setStrokeColor(colors.HexColor("#e2e8f0"))
            self.setLineWidth(0.35)
            y = h_pt - cfg.margins.top * mm - 18
            while y > cfg.margins.bottom * mm:
                self.line(cfg.margins.left * mm, y, w_pt - cfg.margins.right * mm, y)
                y -= 18
        elif cfg.background_template == "grid":
            self.setStrokeColor(colors.HexColor("#eef2f7"))
            self.setLineWidth(0.3)
            step = 18
            x = cfg.margins.left * mm
            while x <= w_pt - cfg.margins.right * mm:
                self.line(x, cfg.margins.bottom * mm, x, h_pt - cfg.margins.top * mm)
                x += step
            y = cfg.margins.bottom * mm
            while y <= h_pt - cfg.margins.top * mm:
                self.line(cfg.margins.left * mm, y, w_pt - cfg.margins.right * mm, y)
                y += step

        if cfg.watermark_text:
            self.saveState()
            self.setFont(body_font, 36)
            self.setFillColor(colors.Color(0.6, 0.65, 0.72, alpha=0.14))
            self.translate(w_pt / 2.0, h_pt / 2.0)
            self.rotate(32)
            self.drawCentredString(0, 0, cfg.watermark_text[:45])
            self.restoreState()

        if cfg.include_headers and not (cfg.include_cover and page_num == 1):
            hdr_text = self._doc_title[:75]
            if _has_devanagari(hdr_text):
                hdr_w_max = max(120.0, w_pt - (cfg.margins.left + cfg.margins.right) * mm)
                hdr_buf, hw, hh = _rasterize_shaped_rgba(
                    hdr_text,
                    max_width_pt=hdr_w_max,
                    font_size_pt=8.5,
                    leading_pt=11.0,
                    rgb=(100, 116, 139),
                )
                self.drawImage(
                    ImageReader(hdr_buf),
                    cfg.margins.left * mm,
                    h_pt - 12.2 * mm,
                    width=hw,
                    height=hh,
                    mask="auto",
                )
            else:
                self.setFont(body_font, 8.5)
                self.setFillColor(colors.HexColor("#64748b"))
                self.drawString(cfg.margins.left * mm, h_pt - 11 * mm, hdr_text)
            self.setStrokeColor(colors.HexColor("#cbd5e1"))
            self.setLineWidth(0.5)
            self.line(
                cfg.margins.left * mm,
                h_pt - 13 * mm,
                w_pt - cfg.margins.right * mm,
                h_pt - 13 * mm,
            )

        if cfg.include_footers or cfg.include_page_numbers:
            self.setFont(body_font, 8.5)
            self.setFillColor(colors.HexColor("#64748b"))
            if cfg.include_footers:
                self.drawString(cfg.margins.left * mm, 10 * mm, "TakeNotes Document Studio")
            if cfg.include_page_numbers:
                self.drawRightString(
                    w_pt - cfg.margins.right * mm,
                    10 * mm,
                    f"Page {page_num} of {total_pages}",
                )

        self.restoreState()


def validate_pdf_bytes(
    pdf_bytes: bytes,
    *,
    expected_size_pt: tuple[float, float] | None = None,
) -> dict[str, object]:
    """Validate generated PDF structure, page count, dimensions, and non-blank ink."""
    if not pdf_bytes or pdf_bytes[:5] != b"%PDF-":
        raise ValueError("Generated file is not a valid PDF document.")

    doc = pdfium.PdfDocument(pdf_bytes)
    page_count = len(doc)
    if page_count < 1:
        raise ValueError("Generated PDF contains zero pages.")

    dims: list[tuple[float, float]] = []
    blank_pages: list[int] = []
    for idx in range(page_count):
        page = doc[idx]
        w_pt, h_pt = page.get_size()
        dims.append((round(w_pt, 2), round(h_pt, 2)))
        if expected_size_pt is not None:
            ew, eh = expected_size_pt
            if abs(w_pt - ew) > 3.0 or abs(h_pt - eh) > 3.0:
                raise ValueError(
                    f"PDF page {idx + 1} size ({w_pt:.1f}x{h_pt:.1f}pt) does not match "
                    f"expected ({ew:.1f}x{eh:.1f}pt)."
                )
        # Render low-res check to verify non-blank page content
        bmp = page.render(scale=0.35).to_pil().convert("L")
        arr = np.array(bmp)
        if int((arr < 248).sum()) < 20:
            blank_pages.append(idx + 1)

    if blank_pages:
        raise ValueError(f"Generated PDF contains blank page(s): {blank_pages}")

    return {
        "valid": True,
        "page_count": page_count,
        "page_sizes_pt": dims[:5],
        "blank_pages": [],
    }


def _rgba_pil_to_rl_image(
    rgba: Image.Image, max_width_pt: float, max_height_pt: float = 280.0
) -> RLImage:
    buf = io.BytesIO()
    # Composite onto clean white background for crisp PDF compatibility
    bg = Image.new("RGB", rgba.size, (255, 255, 255))
    bg.paste(rgba, mask=rgba.split()[3])
    bg.save(buf, format="PNG")
    buf.seek(0)
    w_pt = rgba.width * (72.0 / 150.0)
    h_pt = rgba.height * (72.0 / 150.0)
    scale = min(1.0, max_width_pt / max(1.0, w_pt), max_height_pt / max(1.0, h_pt))
    return RLImage(buf, width=w_pt * scale, height=h_pt * scale)


def render_professional_pdf(
    *,
    doc: LectureNotesDocument,
    config: ExportConfiguration,
) -> tuple[bytes, dict[str, object]]:
    """Render a professional themed PDF from a Phase 4 LectureNotesDocument."""
    filtered = filter_notes_document_sections(doc, config)
    palette = THEME_PALETTES.get(config.theme, THEME_PALETTES["academic"])
    body_font, deva_font = _ensure_unicode_fonts()
    page_w_pt, page_h_pt = resolve_pdf_pagesize_pt(config)

    usable_w = max(140.0, page_w_pt - (config.margins.left + config.margins.right) * mm)
    base_size = float(config.font_size)
    leading = base_size * config.line_spacing

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "LNTitle",
        parent=styles["Title"],
        fontName=body_font,
        fontSize=base_size * 1.9,
        leading=base_size * 2.2,
        textColor=colors.HexColor(palette.primary_hex),
        spaceAfter=8,
    )
    subtitle_style = ParagraphStyle(
        "LNSub",
        fontName=body_font,
        fontSize=base_size * 1.1,
        leading=base_size * 1.4,
        textColor=colors.HexColor(palette.accent_hex),
        spaceAfter=14,
    )
    h1_style = ParagraphStyle(
        "LNH1",
        fontName=body_font,
        fontSize=base_size * 1.38,
        leading=base_size * 1.7,
        textColor=colors.HexColor(palette.primary_hex),
        spaceBefore=12,
        spaceAfter=6,
    )
    h2_style = ParagraphStyle(
        "LNH2",
        fontName=body_font,
        fontSize=base_size * 1.15,
        leading=base_size * 1.45,
        textColor=colors.HexColor(palette.accent_hex),
        spaceBefore=8,
        spaceAfter=4,
    )
    body_style = ParagraphStyle(
        "LNBody",
        fontName=body_font,
        fontSize=base_size,
        leading=leading,
        textColor=colors.HexColor(palette.text_hex),
        spaceAfter=6,
    )
    muted_style = ParagraphStyle(
        "LNMuted",
        fontName=body_font,
        fontSize=max(8.0, base_size * 0.85),
        leading=max(11.0, base_size * 1.15),
        textColor=colors.HexColor(palette.muted_hex),
        spaceAfter=6,
    )

    def _p(text: str, style: ParagraphStyle) -> Flowable:
        if _has_devanagari(text):
            tc = style.textColor
            rgb = (
                (int(tc.red * 255), int(tc.green * 255), int(tc.blue * 255))
                if tc is not None and hasattr(tc, "red")
                else (15, 23, 42)
            )
            buf, w_img, h_img = _rasterize_shaped_rgba(
                text,
                max_width_pt=usable_w - 12.0,
                font_size_pt=float(style.fontSize),
                leading_pt=float(style.leading),
                rgb=rgb,
            )
            img = RLImage(buf, width=w_img, height=h_img)
            img.hAlign = "LEFT"
            return img
        chosen = _pick_font_for_text(text, body_font, deva_font)
        if chosen != style.fontName:
            s = ParagraphStyle(f"{style.name}_{chosen}", parent=style, fontName=chosen)
            return Paragraph(_safe_xml(text), s)
        return Paragraph(_safe_xml(text), style)

    story: list = []

    # Cover Page
    if config.include_cover:
        story.append(Spacer(1, 28))
        story.append(_p(filtered.title, title_style))
        if filtered.subtitle:
            story.append(_p(filtered.subtitle, subtitle_style))
        meta_line = (
            f"Mode: {filtered.generation_mode.title()}  |  Language: {filtered.language}  "
            f"|  Theme: {config.theme.replace('_', ' ').title()}"
        )
        story.append(_p(meta_line, muted_style))
        story.append(Spacer(1, 14))
        if filtered.overview:
            story.append(_p(filtered.overview, body_style))
        if filtered.learning_objectives:
            story.append(_p("Learning Objectives", h2_style))
            for obj in filtered.learning_objectives:
                story.append(_p(f"• {obj}", body_style))
        story.append(PageBreak())
    else:
        story.append(_p(filtered.title, title_style))
        if filtered.subtitle:
            story.append(_p(filtered.subtitle, subtitle_style))
        if filtered.overview:
            story.append(_p(filtered.overview, body_style))

    # Table of Contents
    if config.include_toc and filtered.table_of_contents:
        story.append(_p("Table of Contents", h1_style))
        toc_rows = []
        for item in filtered.table_of_contents:
            mins = int(item.start_time) // 60
            secs = int(item.start_time) % 60
            label = f"{item.sequence_number}. {item.title}"
            if item.lecture_title:
                label = f"{label} ({item.lecture_title})"
            toc_rows.append([_p(label, body_style), _p(f"{mins:02d}:{secs:02d}", muted_style)])
        toc_tbl = Table(toc_rows, colWidths=[usable_w * 0.84, usable_w * 0.16])
        toc_tbl.setStyle(
            TableStyle(
                [
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LINEBELOW", (0, 0), (-1, -1), 0.35, colors.HexColor("#e2e8f0")),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(toc_tbl)
        story.append(Spacer(1, 12))

    ink_rgb = tuple(int(palette.primary_hex[i : i + 2], 16) for i in (1, 3, 5))
    accent_rgb = tuple(int(palette.accent_hex[i : i + 2], 16) for i in (1, 3, 5))
    deva_ttf_path = get_devanagari_fallback_font_path()

    def _render_math_flowable(expr: str, font_pt: int | None = None) -> RLImage:
        m_res = render_math_expression_rgba(
            latex=expr,
            ink_rgb=ink_rgb,
            font_size_pt=font_pt or max(12, int(base_size * 1.25)),
            max_width_px=int(usable_w * (150.0 / 72.0)),
        )
        return _rgba_pil_to_rl_image(m_res.image, usable_w - 16)

    def _add_block(blk: ContentBlock) -> None:
        ref_str = ""
        if config.include_source_references and blk.source_references:
            r = blk.source_references[0]
            ref_str = (
                f" [{int(r.start_time) // 60:02d}:{int(r.start_time) % 60:02d}"
                f"-{int(r.end_time) // 60:02d}:{int(r.end_time) % 60:02d}]"
            )

        if blk.block_type == "heading":
            story.append(_p(f"{blk.title or blk.text}{ref_str}", h2_style))
        elif blk.block_type == "definition":
            raw_def_title = (blk.title or "Term").strip()
            def_heading = (
                raw_def_title
                if raw_def_title.lower().startswith("definition")
                else f"Definition: {raw_def_title}"
            )
            content = [
                _p(f"{def_heading}{ref_str}", h2_style),
                _p(blk.text, body_style),
            ]
            box = Table([[content]], colWidths=[usable_w])
            box.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(palette.bg_soft_hex)),
                        ("LINEBEFORE", (0, 0), (0, -1), 3.0, colors.HexColor(palette.accent_hex)),
                        ("LEFTPADDING", (0, 0), (-1, -1), 10),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                        ("TOPPADDING", (0, 0), (-1, -1), 6),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                    ]
                )
            )
            story.append(KeepTogether([box, Spacer(1, 6)]))
        elif blk.block_type == "equation":
            items = []
            if blk.title:
                items.append(_p(f"{blk.title}{ref_str}", muted_style))
            expr = blk.latex or blk.text
            if expr:
                items.append(_render_math_flowable(expr))
            if items:
                story.append(KeepTogether([*items, Spacer(1, 6)]))
        elif blk.block_type == "derivation":
            raw_deriv_title = (blk.title or "Steps").strip()
            deriv_heading = (
                raw_deriv_title
                if raw_deriv_title.lower().startswith("derivation")
                else f"Derivation: {raw_deriv_title}"
            )
            grp = [_p(f"{deriv_heading}{ref_str}", h2_style)]
            for idx, st in enumerate(blk.steps, start=1):
                grp.append(_p(f"{idx}. {st}", body_style))
            story.append(KeepTogether([*grp, Spacer(1, 6)]))
        elif blk.block_type == "solved_problem" and blk.solved_problem is not None:
            sp = blk.solved_problem
            inner = [_p(f"Solved Problem: {blk.title or 'Example'}{ref_str}", h2_style)]
            inner.append(_p(sp.problem_statement, body_style))
            for idx, st in enumerate(sp.steps, start=1):
                inner.append(_p(f"Step {idx}: {st}", body_style))
            if sp.final_answer:
                inner.append(_p(f"Answer: {sp.final_answer}", body_style))
            story.append(KeepTogether([*inner, Spacer(1, 8)]))
        elif blk.block_type == "comparison_table" and (blk.table_headers or blk.table_rows):
            if blk.title:
                story.append(_p(f"{blk.title}{ref_str}", h2_style))
            data = []
            if blk.table_headers:
                data.append([_p(str(h), body_style) for h in blk.table_headers])
            col_n = (
                len(blk.table_headers)
                if blk.table_headers
                else (len(blk.table_rows[0]) if blk.table_rows else 1)
            )
            for row in blk.table_rows:
                padded = list(row[:col_n]) + [""] * max(0, col_n - len(row))
                data.append([_p(str(c), body_style) for c in padded])
            tbl = Table(data, colWidths=[usable_w / max(1, col_n)] * max(1, col_n))
            tbl.setStyle(
                TableStyle(
                    [
                        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(palette.table_header_hex)),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("TOPPADDING", (0, 0), (-1, -1), 5),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                    ]
                )
            )
            story.append(KeepTogether([tbl, Spacer(1, 8)]))
        elif blk.block_type == "diagram_spec" and blk.diagram is not None:
            d_img = render_diagram_to_rgba(
                diagram=blk.diagram,
                font_path=deva_ttf_path,
                ink_rgb=ink_rgb,
                accent_rgb=accent_rgb,
                max_width_px=int(usable_w * (150.0 / 72.0)),
                hand_drawn=False,
            )
            story.append(
                KeepTogether(
                    [
                        _p(f"Diagram: {blk.diagram.title}{ref_str}", h2_style),
                        _rgba_pil_to_rl_image(d_img, usable_w - 8),
                        Spacer(1, 8),
                    ]
                )
            )
        elif blk.block_type in {"professor_observation", "callout"}:
            box = Table(
                [[[_p(f"{blk.title or 'Note'}{ref_str}: {blk.text}", body_style)]]],
                colWidths=[usable_w],
            )
            box.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(palette.callout_hex)),
                        ("LINEBEFORE", (0, 0), (0, -1), 3.0, colors.HexColor("#d97706")),
                        ("LEFTPADDING", (0, 0), (-1, -1), 10),
                        ("TOPPADDING", (0, 0), (-1, -1), 6),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                    ]
                )
            )
            story.append(KeepTogether([box, Spacer(1, 6)]))
        elif blk.block_type in {"bullet_list", "numbered_list"}:
            if blk.title:
                story.append(_p(f"{blk.title}{ref_str}", h2_style))
            for idx, it in enumerate(blk.items, start=1):
                prefix = f"{idx}." if blk.block_type == "numbered_list" else "•"
                story.append(_p(f"{prefix} {it}", body_style))
        elif blk.block_type == "revision_flashcard":
            story.append(_p(f"Q: {blk.title or blk.text}{ref_str}", h2_style))
            if blk.answer:
                story.append(_p(f"A: {blk.answer}", body_style))
        else:
            if blk.title:
                story.append(_p(f"{blk.title}{ref_str}", h2_style))
            if blk.text:
                story.append(_p(blk.text, body_style))

    last_lecture: str | None = None
    for sec in filtered.sections:
        if sec.lecture_title and sec.lecture_title != last_lecture:
            if last_lecture is not None:
                story.append(PageBreak())
            story.append(_p(sec.lecture_title, subtitle_style))
            last_lecture = sec.lecture_title
        if config.section_numbering:
            hdr = (
                sec.title
                if re.match(r"^\s*\d+(?:[.)]|(?:\.\d+)+[.)]?)\s+", sec.title)
                else f"{sec.sequence_number}. {sec.title}"
            )
        else:
            hdr = sec.title
        story.append(_p(hdr, h1_style))
        if sec.summary:
            story.append(_p(sec.summary, muted_style))
        for blk in sec.blocks:
            _add_block(blk)
        for sub in sec.subsections:
            story.append(_p(f"{sec.sequence_number}.{sub.sequence_number} {sub.title}", h2_style))
            for blk in sub.blocks:
                _add_block(blk)

    if config.include_formula_sheet and filtered.formula_sheet:
        story.append(_p("Formula Sheet", h1_style))
        for f in filtered.formula_sheet:
            story.append(_p(f"• {f.name}", h2_style))
            if f.latex:
                story.append(_render_math_flowable(f.latex, font_pt=max(11, int(base_size * 1.1))))

    if config.include_glossary and filtered.glossary:
        story.append(_p("Glossary", h1_style))
        for g in filtered.glossary:
            story.append(_p(f"• {g.term}: {g.definition}", body_style))

    buf = io.BytesIO()
    pdf_doc = BaseDocTemplate(
        buf,
        pagesize=(page_w_pt, page_h_pt),
        leftMargin=config.margins.left * mm,
        rightMargin=config.margins.right * mm,
        topMargin=config.margins.top * mm,
        bottomMargin=config.margins.bottom * mm,
    )
    frame = Frame(
        config.margins.left * mm,
        config.margins.bottom * mm,
        usable_w,
        max(120.0, page_h_pt - (config.margins.top + config.margins.bottom) * mm),
        id="normal",
    )
    pdf_doc.addPageTemplates([PageTemplate(id="main", frames=[frame])])
    pdf_doc.build(
        story,
        canvasmaker=lambda *args, **kwargs: _NumberedCanvas(
            *args, export_config=config, doc_title=filtered.title, **kwargs
        ),
    )
    raw_pdf = buf.getvalue()
    validation = validate_pdf_bytes(raw_pdf, expected_size_pt=(page_w_pt, page_h_pt))
    return raw_pdf, validation


def _to_handwriting_config(config: ExportConfiguration) -> HandwritingRenderConfig:
    px_per_mm = 150.0 / 25.4
    return HandwritingRenderConfig(
        font_id="custom" if config.handwriting_profile_id else config.ready_made_font_id,
        profile_id=config.handwriting_profile_id,
        page_style=config.notebook_style,
        page_size=config.page_size,
        orientation=config.orientation,
        custom_width_mm=config.custom_width_mm,
        custom_height_mm=config.custom_height_mm,
        pen_color=config.pen_color,
        custom_pen_hex=config.custom_pen_hex,
        font_size=config.handwriting_font_size,
        line_spacing=config.line_spacing,
        left_margin_px=max(36, min(240, int(round(config.margins.left * px_per_mm)))),
        right_margin_px=max(24, min(180, int(round(config.margins.right * px_per_mm)))),
        top_margin_px=max(40, min(200, int(round(config.margins.top * px_per_mm)))),
        bottom_margin_px=max(40, min(180, int(round(config.margins.bottom * px_per_mm)))),
        natural_variation_enabled=config.natural_variation_enabled,
        include_toc=config.include_toc,
        include_formula_sheet=config.include_formula_sheet,
        include_glossary=config.include_glossary,
        include_source_references=config.include_source_references,
        section_numbering=config.section_numbering,
        dpi=config.dpi,
    )


def render_handwritten_export(
    *,
    doc: LectureNotesDocument,
    config: ExportConfiguration,
    custom_font_path: Path | None = None,
    variant_glyph_map: dict[str, list[str]] | None = None,
) -> tuple[bytes, str, str, int, dict[str, object]]:
    """Render handwritten PDF or PNG/multi-page PNG ZIP with Phase 5 renderer."""
    filtered = filter_notes_document_sections(doc, config)
    hw_cfg = _to_handwriting_config(config)
    renderer = HandwrittenDocumentRenderer()
    out = renderer.render(
        document=filtered,
        config=hw_cfg,
        custom_font_path=custom_font_path,
        variant_glyph_map=variant_glyph_map,
    )

    if config.format == "png":
        if len(out.pages_png) == 1:
            with Image.open(io.BytesIO(out.pages_png[0])) as img:
                img.verify()
            return (
                out.pages_png[0],
                "notes_page_1.png",
                "image/png",
                1,
                {"page_count": 1, "dpi": config.dpi, **out.fallback_report},
            )
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            dims = []
            for idx, page_bytes in enumerate(out.pages_png, start=1):
                with Image.open(io.BytesIO(page_bytes)) as img:
                    dims.append([img.width, img.height])
                zf.writestr(f"page_{idx:02d}.png", page_bytes)
            zf.writestr(
                "manifest.json",
                json.dumps(
                    {"page_count": len(out.pages_png), "dpi": config.dpi, "dimensions": dims}
                ),
            )
        return (
            buf.getvalue(),
            "notes_pages_png.zip",
            "application/zip",
            len(out.pages_png),
            {"page_count": len(out.pages_png), "dpi": config.dpi, **out.fallback_report},
        )

    expected_pt = resolve_pdf_pagesize_pt(config)
    validation = validate_pdf_bytes(out.pdf_bytes, expected_size_pt=expected_pt)
    return (
        out.pdf_bytes,
        "handwritten_notes.pdf",
        "application/pdf",
        out.page_count,
        {**validation, **out.fallback_report},
    )


def render_playlist_separate_lectures_zip(
    *,
    doc: LectureNotesDocument,
    config: ExportConfiguration,
) -> tuple[bytes, dict[str, object]]:
    """Bundle combined playlist PDF plus individual per-lecture PDFs into a single ZIP."""
    combined_pdf, combined_val = render_professional_pdf(doc=doc, config=config)
    grouped: dict[str, list] = {}
    for sec in doc.sections:
        key = sec.lecture_title or "Lecture"
        grouped.setdefault(key, []).append(sec)

    buf = io.BytesIO()
    lecture_reports: list[dict[str, object]] = []
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("00_combined_playlist.pdf", combined_pdf)
        for idx, (lec_title, secs) in enumerate(grouped.items(), start=1):
            sub_doc = doc.model_copy(
                update={
                    "title": f"{doc.title} — {lec_title}",
                    "sections": [
                        s.model_copy(update={"sequence_number": i})
                        for i, s in enumerate(secs, start=1)
                    ],
                }
            )
            lec_pdf, lec_val = render_professional_pdf(doc=sub_doc, config=config)
            safe_slug = "".join(c if c.isalnum() else "_" for c in lec_title)[:40].strip("_")
            zf.writestr(f"{idx:02d}_{safe_slug or 'lecture'}.pdf", lec_pdf)
            lecture_reports.append({"lecture": lec_title, **lec_val})

    return buf.getvalue(), {"combined": combined_val, "lectures": lecture_reports}
