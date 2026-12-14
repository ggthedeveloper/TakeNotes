"""Central Phase 5 HandwrittenDocumentRenderer converting LectureNotesDocument to Pages."""

from __future__ import annotations

import io
import math
import random
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import numpy as np
import uharfbuzz as hb
from matplotlib.ft2font import FT2Font, LoadFlags
from PIL import Image, ImageDraw
from pydantic import BaseModel, Field
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas as pdf_canvas

from app.handwriting.diagram_renderer import render_diagram_to_rgba
from app.handwriting.math_renderer import render_math_expression_rgba
from app.handwriting.registry import (
    FONTS_DIR,
    get_devanagari_fallback_font_path,
    get_ready_made_font,
    inspect_font_capabilities,
    segment_font_script_runs,
    shape_harfbuzz_run,
)
from app.notes.schemas import ContentBlock, LectureNotesDocument

_NUMBERED_HEADING_RE = re.compile(r"^\s*\d+(?:[.)]|(?:\.\d+)+[.)]?)\s+")


def _format_section_heading(sequence_number: int, title: str) -> str:
    cleaned = title.strip()
    if _NUMBERED_HEADING_RE.match(cleaned):
        return cleaned
    return f"{sequence_number}. {cleaned}"


def _clean_inline_math_for_handwriting(text: str) -> str:
    """Replace inline $...$ LaTeX tokens with readable plain mathematical notation."""
    if "$" not in text and "\\" not in text:
        return text
    replacements = (
        (r"\lambda", "λ"),
        (r"\alpha", "α"),
        (r"\beta", "β"),
        (r"\theta", "θ"),
        (r"\pi", "π"),
        (r"\cdot", "·"),
        (r"\times", "×"),
        (r"\det", "det"),
    )

    def _clean_expr(match: re.Match[str]) -> str:
        inner = match.group(1).strip()
        for src, dst in replacements:
            inner = inner.replace(src, dst)
        inner = re.sub(r"\\frac\{([^{}]+)\}\{([^{}]+)\}", r"(\1)/(\2)", inner)
        inner = re.sub(r"\\(?:mathbf|mathrm|mathit|text)\{([^}]*)\}", r"\1", inner)
        return inner

    out = re.sub(r"\$\$?([^$\n]+?)\$\$?", _clean_expr, text)
    if "\\" in out:
        for src, dst in replacements:
            out = out.replace(src, dst)
        out = re.sub(r"\\frac\{([^{}]+)\}\{([^{}]+)\}", r"(\1)/(\2)", out)
        out = re.sub(r"\\(?:mathbf|mathrm|mathit|text)\{([^}]*)\}", r"\1", out)
    return out


def _is_prose_not_math(expr: str) -> bool:
    prose_only = re.sub(r"\$[^$\n]+\$|\\[A-Za-z]+", "", expr)
    prose_words = re.findall(r"\b[a-z]{4,}\b", prose_only.lower())
    return len(prose_words) >= 4 and not re.search(r"\\(?:frac|sum|int|det|sqrt)", expr)

PageStyle = Literal["ruled", "plain", "grid", "dotted", "custom"]
PageSize = Literal["A4", "A5", "Letter", "Legal", "custom"]
Orientation = Literal["portrait", "landscape"]
PenColorPreset = Literal["blue_ballpoint", "black_ink", "red_pen", "green_pen", "custom"]

PEN_COLORS: dict[str, tuple[int, int, int]] = {
    "blue_ballpoint": (24, 58, 138),
    "black_ink": (22, 26, 34),
    "red_pen": (175, 29, 45),
    "green_pen": (18, 108, 62),
}


class HandwritingRenderConfig(BaseModel):
    """Complete appearance, layout, and natural variation configuration."""

    font_id: str = "neat_student"
    profile_id: str | None = None
    page_style: PageStyle = "ruled"
    page_size: PageSize = "A4"
    orientation: Orientation = "portrait"
    custom_width_mm: float = Field(default=210.0, ge=80.0, le=500.0)
    custom_height_mm: float = Field(default=297.0, ge=80.0, le=700.0)
    custom_ruled_step_px: int = Field(default=44, ge=24, le=90)
    pen_color: PenColorPreset = "blue_ballpoint"
    custom_pen_hex: str = "#183a8a"
    heading_color_hex: str = "#1e1b4b"
    highlight_color_hex: str = "#fef08a"
    font_size: int = Field(default=26, ge=16, le=46)
    line_spacing: float = Field(default=1.45, ge=1.1, le=2.4)
    letter_spacing: float = Field(default=0.0, ge=-2.0, le=6.0)
    word_spacing: float = Field(default=1.0, ge=0.7, le=1.8)
    left_margin_px: int = Field(default=110, ge=36, le=240)
    right_margin_px: int = Field(default=64, ge=24, le=180)
    top_margin_px: int = Field(default=95, ge=40, le=200)
    bottom_margin_px: int = Field(default=80, ge=40, le=180)
    natural_variation_enabled: bool = True
    baseline_variation: float = Field(default=1.2, ge=0.0, le=4.0)
    rotation_jitter_deg: float = Field(default=0.45, ge=0.0, le=1.5)
    ink_density: float = Field(default=0.92, ge=0.65, le=1.0)
    underline_headings: bool = True
    highlight_definitions: bool = True
    hand_drawn_diagrams: bool = True
    include_toc: bool = True
    include_learning_objectives: bool = True
    include_formula_sheet: bool = True
    include_glossary: bool = True
    include_source_references: bool = True
    section_numbering: bool = True
    deterministic_seed: int = 42
    dpi: int = Field(default=150, ge=96, le=300)


def _hex_to_rgb(value: str, fallback: tuple[int, int, int]) -> tuple[int, int, int]:
    cleaned = value.strip().lstrip("#")
    if len(cleaned) == 6:
        try:
            return (int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16))
        except ValueError:
            pass
    return fallback


def _resolve_page_dimensions_px(cfg: HandwritingRenderConfig, dpi: int = 150) -> tuple[int, int]:
    if cfg.page_size == "A4":
        w_mm, h_mm = 210.0, 297.0
    elif cfg.page_size == "A5":
        w_mm, h_mm = 148.0, 210.0
    elif cfg.page_size == "Letter":
        w_mm, h_mm = 215.9, 279.4
    elif cfg.page_size == "Legal":
        w_mm, h_mm = 215.9, 355.6
    else:
        w_mm, h_mm = cfg.custom_width_mm, cfg.custom_height_mm

    if cfg.orientation == "landscape":
        w_mm, h_mm = h_mm, w_mm

    return (
        max(500, int(round((w_mm / 25.4) * dpi))),
        max(600, int(round((h_mm / 25.4) * dpi))),
    )


@dataclass
class RenderFallbackReport:
    fallback_glyph_events: int = 0
    fallback_characters: set[str] = field(default_factory=set)
    fallback_fonts_used: set[str] = field(default_factory=set)
    math_expressions_rendered: int = 0
    diagrams_rendered: int = 0

    def to_dict(self) -> dict[str, object]:
        return {
            "fallback_glyph_events": self.fallback_glyph_events,
            "fallback_characters": sorted(self.fallback_characters)[:40],
            "fallback_fonts_used": sorted(self.fallback_fonts_used),
            "math_expressions_rendered": self.math_expressions_rendered,
            "diagrams_rendered": self.diagrams_rendered,
        }


@dataclass
class RenderedDocumentOutput:
    pages_png: list[bytes]
    pdf_bytes: bytes
    svg_pages: list[str]
    page_count: int
    fallback_report: dict[str, object]


class HandwrittenDocumentRenderer:
    """Deterministically converts a Phase 4 LectureNotesDocument to handwritten pages."""

    def render(
        self,
        *,
        document: LectureNotesDocument,
        config: HandwritingRenderConfig,
        custom_font_path: Path | None = None,
        variant_glyph_map: dict[str, list[str]] | None = None,
        max_pages: int | None = None,
    ) -> RenderedDocumentOutput:
        primary_font_path = self._resolve_primary_font(config, custom_font_path)
        page_w, page_h = _resolve_page_dimensions_px(config, dpi=150)

        ink_rgb = (
            _hex_to_rgb(config.custom_pen_hex, (24, 58, 138))
            if config.pen_color == "custom"
            else PEN_COLORS.get(config.pen_color, (24, 58, 138))
        )
        heading_rgb = _hex_to_rgb(config.heading_color_hex, (30, 27, 75))
        highlight_rgb = _hex_to_rgb(config.highlight_color_hex, (254, 240, 138))

        rng = random.Random(config.deterministic_seed)
        report = RenderFallbackReport()
        pages: list[np.ndarray] = []

        def _measure_text_width(text: str, font_size: int) -> float:
            if not text.strip():
                return 0.0
            blob = hb.Blob.from_file_path(str(primary_font_path))
            face = hb.Face(blob)
            hb_font = hb.Font(face)
            sc_primary = float(font_size) / max(1, face.upem)
            total = 0.0
            for run_fp, run_txt, sc_tag, is_fb in segment_font_script_runs(
                text=text, primary_font_path=primary_font_path
            ):
                if is_fb or run_fp != primary_font_path:
                    r_blob = hb.Blob.from_file_path(str(run_fp))
                    r_face = hb.Face(r_blob)
                    r_hb = hb.Font(r_face)
                    r_sc = float(font_size) / max(1, r_face.upem)
                else:
                    r_hb = hb_font
                    r_sc = sc_primary
                buf = shape_harfbuzz_run(r_hb, run_txt, sc_tag)
                spacing = config.letter_spacing if sc_tag != "Deva" else 0.0
                total += sum(
                    p.x_advance * r_sc + (spacing if p.x_advance > 0 else 0.0)
                    for p in buf.glyph_positions
                )
            return total

        content_left = float(config.left_margin_px)
        content_right = float(page_w - config.right_margin_px)
        usable_w = max(220.0, content_right - content_left)
        effective_top_y = float(max(config.top_margin_px, 92))
        effective_max_y = float(min(page_h - config.bottom_margin_px, page_h - 56))
        max_y = max(effective_top_y + 120.0, effective_max_y)
        line_h = float(config.font_size) * config.line_spacing

        header_font_size = max(16, int(config.font_size * 0.7))
        header_title = document.title.strip()
        if _measure_text_width(header_title, header_font_size) > usable_w * 0.94:
            while (
                header_title
                and _measure_text_width(f"{header_title}...", header_font_size) > usable_w * 0.94
            ):
                header_title = header_title[:-1].rstrip()
            header_title = f"{header_title}..." if header_title else document.title[:24]

        def _new_page() -> np.ndarray:
            p = self._create_paper_background(page_w, page_h, config)
            # Header title & margin label
            self._draw_text_line(
                canvas=p,
                text=header_title,
                x=float(config.left_margin_px),
                y=52.0,
                font_path=primary_font_path,
                font_size=header_font_size,
                ink_rgb=(100, 116, 139),
                config=config,
                rng=rng,
                report=report,
                allow_variation=False,
                variant_glyph_map=variant_glyph_map,
            )
            pages.append(p)
            return p

        curr_page = _new_page()
        cursor_y = effective_top_y
        page_limit_reached = False

        def _ensure_space(needed_px: float) -> bool:
            nonlocal curr_page, cursor_y, page_limit_reached
            if cursor_y + needed_px > max_y:
                if max_pages and len(pages) >= max_pages:
                    page_limit_reached = True
                    return False
                curr_page = _new_page()
                cursor_y = effective_top_y
            return True

        def _write_wrapped_paragraph(
            text: str,
            *,
            size: int,
            color: tuple[int, int, int],
            indent_px: float = 0.0,
            allow_variation: bool = True,
            highlight_bg: bool = False,
            left_bar_color: tuple[int, int, int] | None = None,
            underline: bool = False,
        ) -> None:
            nonlocal cursor_y
            if page_limit_reached:
                return
            cleaned_text = _clean_inline_math_for_handwriting(text)
            raw_paragraphs = [seg.strip() for seg in cleaned_text.splitlines() if seg.strip()]
            if not raw_paragraphs:
                return
            avail_w = max(140.0, usable_w - indent_px)
            step = float(size) * config.line_spacing

            for para in raw_paragraphs:
                words = para.split()
                if not words:
                    continue
                lines = self._wrap_text(words, avail_w, size, primary_font_path, config)
                for line in lines:
                    if not _ensure_space(step + 6.0):
                        return
                    if highlight_bg:
                        hl_y0 = max(0, int(cursor_y - size * 0.88))
                        hl_y1 = min(curr_page.shape[0], int(cursor_y + size * 0.28))
                        hl_x0 = int(content_left + indent_px - 4)
                        hl_x1 = min(curr_page.shape[1] - 10, int(content_right))
                        curr_page[hl_y0:hl_y1, hl_x0:hl_x1] = (
                            curr_page[hl_y0:hl_y1, hl_x0:hl_x1].astype(np.float32) * 0.55
                            + np.array(highlight_rgb, dtype=np.float32) * 0.45
                        ).astype(np.uint8)

                    end_x = self._draw_text_line(
                        canvas=curr_page,
                        text=line,
                        x=content_left + indent_px,
                        y=cursor_y,
                        font_path=primary_font_path,
                        font_size=size,
                        ink_rgb=color,
                        config=config,
                        rng=rng,
                        report=report,
                        allow_variation=allow_variation,
                        variant_glyph_map=variant_glyph_map,
                    )
                    if underline:
                        uy = min(curr_page.shape[0] - 2, int(cursor_y + 6))
                        ux0 = int(content_left + indent_px)
                        ux1 = int(min(content_right, end_x))
                        curr_page[uy : uy + 2, ux0:ux1] = np.array(color, dtype=np.uint8)
                    if left_bar_color is not None:
                        by0 = max(0, int(cursor_y - size * 0.8))
                        by1 = min(curr_page.shape[0], int(cursor_y + 8))
                        bx = max(8, int(content_left + indent_px - 12))
                        curr_page[by0:by1, bx : bx + 4] = np.array(left_bar_color, dtype=np.uint8)

                    cursor_y += step

        def _paste_rgba(rgba_img: Image.Image, indent_px: float = 12.0) -> None:
            nonlocal cursor_y
            if page_limit_reached:
                return
            max_avail_w = max(80, int(usable_w - indent_px - 4))
            max_avail_h = max(80, int(max_y - effective_top_y - 24))
            img_to_paste = rgba_img
            if img_to_paste.width > max_avail_w or img_to_paste.height > max_avail_h:
                scale = min(
                    max_avail_w / max(1, img_to_paste.width),
                    max_avail_h / max(1, img_to_paste.height),
                )
                img_to_paste = img_to_paste.resize(
                    (
                        max(24, int(round(img_to_paste.width * scale))),
                        max(24, int(round(img_to_paste.height * scale))),
                    ),
                    Image.Resampling.LANCZOS,
                )
            if not _ensure_space(float(img_to_paste.height) + 16.0):
                return
            arr = np.array(img_to_paste)
            h_i, w_i = arr.shape[:2]
            px = int(content_left + indent_px)
            py = int(cursor_y - 12)
            max_paste_w = min(w_i, curr_page.shape[1] - px - 8)
            max_paste_h = min(h_i, curr_page.shape[0] - py - 8)
            if max_paste_w > 0 and max_paste_h > 0 and py >= 0:
                sub = arr[:max_paste_h, :max_paste_w]
                alpha = sub[:, :, 3:4].astype(np.float32) / 255.0
                dest = curr_page[py : py + max_paste_h, px : px + max_paste_w].astype(np.float32)
                blended = dest * (1.0 - alpha) + sub[:, :, :3].astype(np.float32) * alpha
                curr_page[py : py + max_paste_h, px : px + max_paste_w] = (
                    blended.clip(0, 255).astype(np.uint8)
                )
            cursor_y += float(h_i) + 12.0

        def _render_block(blk: ContentBlock) -> None:
            nonlocal cursor_y
            if blk.block_type == "heading":
                _ensure_space(line_h * 2.0)
                _write_wrapped_paragraph(
                    blk.title or blk.text,
                    size=int(config.font_size * 1.15),
                    color=heading_rgb,
                    underline=config.underline_headings,
                )
            elif blk.block_type == "definition":
                _ensure_space(line_h * 2.0)
                if blk.title:
                    def_hdr = (
                        blk.title.strip()
                        if blk.title.strip().lower().startswith("definition")
                        else f"Definition — {blk.title.strip()}"
                    )
                    _write_wrapped_paragraph(
                        f"{def_hdr.rstrip(':')}:",
                        size=config.font_size,
                        color=heading_rgb,
                        highlight_bg=config.highlight_definitions,
                        left_bar_color=(79, 70, 229),
                    )
                _write_wrapped_paragraph(
                    blk.text,
                    size=config.font_size,
                    color=ink_rgb,
                    indent_px=10.0,
                    left_bar_color=(79, 70, 229),
                )
            elif blk.block_type == "equation":
                if blk.title:
                    _write_wrapped_paragraph(
                        f"Formula: {blk.title}",
                        size=max(18, int(config.font_size * 0.92)),
                        color=heading_rgb,
                    )
                expr = blk.latex or blk.text
                if expr:
                    if _is_prose_not_math(expr):
                        _write_wrapped_paragraph(
                            expr,
                            size=config.font_size,
                            color=ink_rgb,
                            indent_px=20.0,
                        )
                    else:
                        math_res = render_math_expression_rgba(
                            latex=expr,
                            ink_rgb=ink_rgb,
                            max_width_px=int(usable_w - 24),
                        )
                        report.math_expressions_rendered += 1
                        _paste_rgba(math_res.image, indent_px=20.0)
                for var, desc in blk.variables.items():
                    _write_wrapped_paragraph(
                        f"{var}: {desc}",
                        size=max(16, int(config.font_size * 0.85)),
                        color=ink_rgb,
                        indent_px=24.0,
                    )
            elif blk.block_type == "derivation":
                raw_deriv = (blk.title or "Derivation").strip()
                deriv_hdr = (
                    raw_deriv
                    if raw_deriv.lower().startswith("derivation")
                    else f"Derivation: {raw_deriv}"
                )
                _write_wrapped_paragraph(
                    deriv_hdr,
                    size=config.font_size,
                    color=heading_rgb,
                )
                if blk.text:
                    _write_wrapped_paragraph(
                        blk.text,
                        size=config.font_size,
                        color=ink_rgb,
                        indent_px=16.0,
                    )
                for step_idx, step in enumerate(blk.steps, start=1):
                    is_code_line = any(
                        kw in step for kw in ("def ", "for ", "return ", "import ", "range(")
                    )
                    prose_only = re.sub(r"\$[^$\n]+\$|\\[A-Za-z]+", "", step)
                    prose_words = re.findall(r"\b[a-z]{4,}\b", prose_only.lower())
                    is_pure_math = (
                        ("=" in step or "\\" in step)
                        and not is_code_line
                        and len(prose_words) <= 1
                    )
                    if is_pure_math:
                        math_res = render_math_expression_rgba(
                            latex=f"{step_idx})\\ {step}" if "\\" in step else step,
                            ink_rgb=ink_rgb,
                            font_size_pt=14,
                            max_width_px=int(usable_w - 36),
                        )
                        report.math_expressions_rendered += 1
                        _paste_rgba(math_res.image, indent_px=28.0)
                    else:
                        _write_wrapped_paragraph(
                            f"{step_idx}. {step}",
                            size=config.font_size,
                            color=ink_rgb,
                            indent_px=24.0,
                        )
            elif blk.block_type == "solved_problem" and blk.solved_problem is not None:
                _write_wrapped_paragraph(
                    f"Solved Example: {blk.title or 'Problem'}",
                    size=config.font_size,
                    color=heading_rgb,
                    left_bar_color=(16, 185, 129),
                )
                _write_wrapped_paragraph(
                    blk.solved_problem.problem_statement,
                    size=config.font_size,
                    color=ink_rgb,
                    indent_px=14.0,
                )
                for idx, st in enumerate(blk.solved_problem.steps, start=1):
                    _write_wrapped_paragraph(
                        f"Step {idx}: {st}",
                        size=config.font_size,
                        color=ink_rgb,
                        indent_px=22.0,
                        allow_variation=False,
                    )
                if blk.solved_problem.final_answer:
                    _write_wrapped_paragraph(
                        f"Answer: {blk.solved_problem.final_answer}",
                        size=config.font_size,
                        color=(18, 108, 62),
                        indent_px=14.0,
                        highlight_bg=config.highlight_definitions,
                    )
            elif blk.block_type == "comparison_table":
                _write_wrapped_paragraph(
                    blk.title or "Comparison Table",
                    size=config.font_size,
                    color=heading_rgb,
                )
                table_img = self._render_table_rgba(
                    headers=blk.table_headers,
                    rows=blk.table_rows,
                    font_path=primary_font_path,
                    ink_rgb=ink_rgb,
                    accent_rgb=heading_rgb,
                    max_width_px=int(usable_w - 16),
                    font_size=max(17, int(config.font_size * 0.78)),
                )
                _paste_rgba(table_img, indent_px=8.0)
            elif blk.block_type == "diagram_spec" and blk.diagram is not None:
                _write_wrapped_paragraph(
                    f"Diagram: {blk.diagram.title}",
                    size=config.font_size,
                    color=heading_rgb,
                )
                diag_img = render_diagram_to_rgba(
                    diagram=blk.diagram,
                    font_path=primary_font_path,
                    ink_rgb=ink_rgb,
                    accent_rgb=heading_rgb,
                    max_width_px=int(usable_w - 16),
                    hand_drawn=config.hand_drawn_diagrams,
                )
                report.diagrams_rendered += 1
                _paste_rgba(diag_img, indent_px=8.0)
            elif blk.block_type in {"professor_observation", "callout"}:
                _write_wrapped_paragraph(
                    f"* {blk.title or 'Important Note'}: {blk.text}",
                    size=config.font_size,
                    color=ink_rgb,
                    indent_px=12.0,
                    left_bar_color=(217, 119, 6),
                )
            elif blk.block_type in {"bullet_list", "numbered_list"}:
                if blk.title:
                    _write_wrapped_paragraph(blk.title, size=config.font_size, color=heading_rgb)
                for idx, item in enumerate(blk.items, start=1):
                    prefix = f"{idx}." if blk.block_type == "numbered_list" else "•"
                    _write_wrapped_paragraph(
                        f"{prefix} {item}",
                        size=config.font_size,
                        color=ink_rgb,
                        indent_px=18.0,
                    )
            else:
                if blk.title:
                    _write_wrapped_paragraph(blk.title, size=config.font_size, color=heading_rgb)
                if blk.text:
                    _write_wrapped_paragraph(blk.text, size=config.font_size, color=ink_rgb)
                if blk.answer:
                    _write_wrapped_paragraph(
                        f"Answer: {blk.answer}",
                        size=config.font_size,
                        color=(18, 108, 62),
                        indent_px=14.0,
                    )
            cursor_y += 6.0

        # Render Document Header, Overview, Learning Objectives & TOC
        _write_wrapped_paragraph(
            document.title,
            size=int(config.font_size * 1.35),
            color=heading_rgb,
            underline=config.underline_headings,
        )
        if document.subtitle:
            _write_wrapped_paragraph(
                document.subtitle,
                size=int(config.font_size * 0.92),
                color=(79, 70, 229),
            )
        if document.overview:
            _write_wrapped_paragraph(
                "Overview",
                size=int(config.font_size * 1.08),
                color=heading_rgb,
                underline=config.underline_headings,
            )
            _write_wrapped_paragraph(document.overview, size=config.font_size, color=ink_rgb)

        if config.include_learning_objectives and document.learning_objectives:
            _ensure_space(line_h * 2.0)
            _write_wrapped_paragraph(
                "Learning Objectives",
                size=int(config.font_size * 1.08),
                color=heading_rgb,
                underline=config.underline_headings,
            )
            for obj in document.learning_objectives:
                if page_limit_reached:
                    break
                _write_wrapped_paragraph(
                    f"• {obj}",
                    size=config.font_size,
                    color=ink_rgb,
                    indent_px=16.0,
                )

        if config.include_toc and document.table_of_contents and not page_limit_reached:
            _ensure_space(line_h * 2.5)
            _write_wrapped_paragraph(
                "Table of Contents",
                size=int(config.font_size * 1.08),
                color=heading_rgb,
                underline=config.underline_headings,
            )
            for item in document.table_of_contents:
                if page_limit_reached:
                    break
                mins = int(item.start_time) // 60
                secs = int(item.start_time) % 60
                lec_note = f" ({item.lecture_title})" if item.lecture_title else ""
                _write_wrapped_paragraph(
                    f"{item.sequence_number}. {item.title}{lec_note} [{mins:02d}:{secs:02d}]",
                    size=max(16, int(config.font_size * 0.9)),
                    color=ink_rgb,
                    indent_px=14.0,
                )
        cursor_y += 10.0

        for section in document.sections:
            if page_limit_reached or (
                max_pages and len(pages) >= max_pages and cursor_y + line_h * 3.0 > max_y
            ):
                break
            if not _ensure_space(line_h * 3.0):
                break
            sec_title = (
                _format_section_heading(section.sequence_number, section.title)
                if config.section_numbering
                else section.title.strip()
            )
            if section.lecture_title:
                sec_title = f"[{section.lecture_title}] {sec_title}"
            _write_wrapped_paragraph(
                sec_title,
                size=int(config.font_size * 1.22),
                color=heading_rgb,
                underline=config.underline_headings,
            )
            if section.summary:
                _write_wrapped_paragraph(section.summary, size=config.font_size, color=ink_rgb)

            for blk in section.blocks:
                if page_limit_reached:
                    break
                _render_block(blk)

            for sub in section.subsections:
                if page_limit_reached:
                    break
                if not _ensure_space(line_h * 2.0):
                    break
                _write_wrapped_paragraph(
                    f"{section.sequence_number}.{sub.sequence_number} {sub.title}",
                    size=int(config.font_size * 1.08),
                    color=heading_rgb,
                )
                for blk in sub.blocks:
                    if page_limit_reached:
                        break
                    _render_block(blk)

        if (
            config.include_formula_sheet
            and document.formula_sheet
            and not page_limit_reached
            and _ensure_space(line_h * 3.0)
        ):
            _write_wrapped_paragraph(
                "Formula Sheet",
                size=int(config.font_size * 1.22),
                color=heading_rgb,
                underline=config.underline_headings,
            )
            for entry in document.formula_sheet:
                if page_limit_reached:
                    break
                _write_wrapped_paragraph(
                    f"• {entry.name}",
                    size=config.font_size,
                    color=heading_rgb,
                    indent_px=12.0,
                )
                if entry.latex:
                    if _is_prose_not_math(entry.latex):
                        _write_wrapped_paragraph(
                            entry.latex,
                            size=config.font_size,
                            color=ink_rgb,
                            indent_px=22.0,
                        )
                    else:
                        math_res = render_math_expression_rgba(
                            latex=entry.latex,
                            ink_rgb=ink_rgb,
                            max_width_px=int(usable_w - 28),
                        )
                        report.math_expressions_rendered += 1
                        _paste_rgba(math_res.image, indent_px=22.0)

        if (
            config.include_glossary
            and document.glossary
            and not page_limit_reached
            and _ensure_space(line_h * 3.0)
        ):
            _write_wrapped_paragraph(
                "Glossary",
                size=int(config.font_size * 1.22),
                color=heading_rgb,
                underline=config.underline_headings,
            )
            for g in document.glossary:
                if page_limit_reached:
                    break
                _write_wrapped_paragraph(
                    f"• {g.term}: {g.definition}",
                    size=config.font_size,
                    color=ink_rgb,
                    indent_px=12.0,
                )

        # Stamp page numbers onto every page
        total_pages = len(pages)
        for idx, page in enumerate(pages, start=1):
            self._draw_text_line(
                canvas=page,
                text=f"Page {idx} of {total_pages}",
                x=float(page_w - config.right_margin_px - 130),
                y=float(page_h - 32),
                font_path=primary_font_path,
                font_size=max(16, int(config.font_size * 0.68)),
                ink_rgb=(100, 116, 139),
                config=config,
                rng=rng,
                report=report,
                allow_variation=False,
                variant_glyph_map=variant_glyph_map,
            )

        # Export PNG bytes, PDF bytes, and SVG wrappers
        pages_png: list[bytes] = []
        svg_pages: list[str] = []
        pdf_buf = io.BytesIO()
        pdf_w_pt = page_w * (72.0 / 150.0)
        pdf_h_pt = page_h * (72.0 / 150.0)
        c = pdf_canvas.Canvas(pdf_buf, pagesize=(pdf_w_pt, pdf_h_pt))

        for page_idx, arr in enumerate(pages, start=1):
            png_io = io.BytesIO()
            pil_page = Image.fromarray(arr, mode="RGB")
            if config.dpi != 150:
                target_w = max(400, int(round(page_w * (config.dpi / 150.0))))
                target_h = max(400, int(round(page_h * (config.dpi / 150.0))))
                pil_export = pil_page.resize((target_w, target_h), Image.Resampling.LANCZOS)
            else:
                pil_export = pil_page
            pil_export.save(png_io, format="PNG", dpi=(config.dpi, config.dpi))
            png_bytes = png_io.getvalue()
            pages_png.append(png_bytes)

            c.drawImage(ImageReader(io.BytesIO(png_bytes)), 0, 0, width=pdf_w_pt, height=pdf_h_pt)
            c.showPage()

            import base64

            b64 = base64.b64encode(png_bytes).decode("ascii")
            svg_pages.append(
                f'<svg xmlns="http://www.w3.org/2000/svg" width="{page_w}" height="{page_h}" '
                f'viewBox="0 0 {page_w} {page_h}" data-page="{page_idx}">'
                f'<image href="data:image/png;base64,{b64}" width="{page_w}" height="{page_h}"/>'
                f"</svg>"
            )

        c.save()
        return RenderedDocumentOutput(
            pages_png=pages_png,
            pdf_bytes=pdf_buf.getvalue(),
            svg_pages=svg_pages,
            page_count=len(pages_png),
            fallback_report=report.to_dict(),
        )

    @staticmethod
    def _resolve_primary_font(
        config: HandwritingRenderConfig, custom_font_path: Path | None
    ) -> Path:
        if custom_font_path is not None and custom_font_path.exists():
            return custom_font_path
        rm = get_ready_made_font(config.font_id)
        if rm is not None:
            return rm.font_file
        return FONTS_DIR / "PatrickHand-Regular.ttf"

    @staticmethod
    def _create_paper_background(
        width: int, height: int, config: HandwritingRenderConfig
    ) -> np.ndarray:
        paper = np.full((height, width, 3), 253, dtype=np.uint8)
        paper[:, :] = np.array([252, 251, 246], dtype=np.uint8)
        step = (
            config.custom_ruled_step_px
            if config.page_style == "custom"
            else max(32, int(round(config.font_size * config.line_spacing)))
        )

        if config.page_style in {"ruled", "custom"}:
            rule_rgb = np.array([203, 219, 242], dtype=np.uint8)
            for y in range(config.top_margin_px + 6, height - config.bottom_margin_px + 12, step):
                paper[y : y + 1, 24 : width - 24] = rule_rgb
            # Classic pink-red left margin line
            mx = max(24, config.left_margin_px - 22)
            paper[:, mx : mx + 2] = np.array([239, 174, 178], dtype=np.uint8)
            paper[72:74, 24 : width - 24] = np.array([239, 174, 178], dtype=np.uint8)
        elif config.page_style == "grid":
            grid_rgb = np.array([218, 228, 242], dtype=np.uint8)
            grid_step = max(28, int(round(step * 0.85)))
            for y in range(config.top_margin_px, height - config.bottom_margin_px, grid_step):
                paper[y : y + 1, 24 : width - 24] = grid_rgb
            for x in range(24, width - 24, grid_step):
                paper[config.top_margin_px : height - config.bottom_margin_px, x : x + 1] = grid_rgb
        elif config.page_style == "dotted":
            dot_rgb = np.array([175, 188, 208], dtype=np.uint8)
            dot_step = max(26, int(round(step * 0.85)))
            for y in range(config.top_margin_px, height - config.bottom_margin_px, dot_step):
                for x in range(36, width - 36, dot_step):
                    paper[y : y + 2, x : x + 2] = dot_rgb

        return paper

    @staticmethod
    def _wrap_text(
        words: list[str],
        max_width_px: float,
        font_size: int,
        font_path: Path,
        config: HandwritingRenderConfig,
    ) -> list[str]:
        blob = hb.Blob.from_file_path(str(font_path))
        face = hb.Face(blob)
        hb_font = hb.Font(face)
        scale = float(font_size) / max(1, face.upem)

        deva_path = get_devanagari_fallback_font_path()
        deva_blob = hb.Blob.from_file_path(str(deva_path))
        deva_face = hb.Face(deva_blob)
        deva_hb = hb.Font(deva_face)
        deva_scale = float(font_size) / max(1, deva_face.upem)
        _, primary_deva, _, _ = inspect_font_capabilities(str(font_path))

        def _measure(segment: str) -> float:
            total = 0.0
            for token in segment.split(" "):
                if not token:
                    continue
                for run_font_path, run_txt, script_tag, _fb in segment_font_script_runs(
                    text=token, primary_font_path=font_path
                ):
                    use_deva = run_font_path == deva_path and not primary_deva
                    target_hb = deva_hb if use_deva else hb_font
                    sc = deva_scale if use_deva else scale
                    if run_font_path not in (font_path, deva_path):
                        r_blob = hb.Blob.from_file_path(str(run_font_path))
                        r_face = hb.Face(r_blob)
                        target_hb = hb.Font(r_face)
                        sc = float(font_size) / max(1, r_face.upem)
                    buf = shape_harfbuzz_run(target_hb, run_txt, script_tag)
                    spacing = config.letter_spacing if script_tag != "Deva" else 0.0
                    total += sum(
                        p.x_advance * sc + (spacing if p.x_advance > 0 else 0.0)
                        for p in buf.glyph_positions
                    )
            spaces = segment.count(" ")
            space_w = float(font_size) * 0.35 * max(1.0, config.word_spacing)
            return total + spaces * space_w

        safe_max = max_width_px * 0.96
        lines: list[str] = []
        current = ""
        for word in words:
            if _measure(word) > safe_max:
                if current:
                    lines.append(current)
                    current = ""
                frag = ""
                for ch in word:
                    cand = frag + ch
                    if frag and _measure(cand) > safe_max:
                        lines.append(frag)
                        frag = ch
                    else:
                        frag = cand
                current = frag
                continue
            candidate = f"{current} {word}".strip() if current else word
            if current and _measure(candidate) > safe_max:
                lines.append(current)
                current = word
            else:
                current = candidate
        if current:
            lines.append(current)
        return lines

    @staticmethod
    def _draw_text_line(
        *,
        canvas: np.ndarray,
        text: str,
        x: float,
        y: float,
        font_path: Path,
        font_size: int,
        ink_rgb: tuple[int, int, int],
        config: HandwritingRenderConfig,
        rng: random.Random,
        report: RenderFallbackReport,
        allow_variation: bool,
        variant_glyph_map: dict[str, list[str]] | None,
    ) -> float:
        runs = segment_font_script_runs(text=text, primary_font_path=font_path)
        for _fp, chunk, _sc_tag, is_fb in runs:
            if is_fb:
                for ch in chunk:
                    if ch.strip():
                        report.fallback_glyph_events += 1
                        report.fallback_characters.add(ch)
                        report.fallback_fonts_used.add(_fp.name)

        pen_x = x
        alpha_mask = np.zeros((canvas.shape[0], canvas.shape[1]), dtype=np.float32)

        apply_var = allow_variation and config.natural_variation_enabled
        # Slight whole-line organic tilt if variation is active
        line_angle_rad = (
            math.radians(rng.uniform(-config.rotation_jitter_deg, config.rotation_jitter_deg))
            if apply_var
            else 0.0
        )

        # Reuse one band-height buffer instead of allocating full-page bitmaps per glyph
        band_pad = max(32, font_size * 2)
        band_top = max(0, int(round(y)) - band_pad)
        band_bottom = min(canvas.shape[0], int(round(y)) + band_pad)
        band_h = max(1, band_bottom - band_top)
        tmp_band = np.zeros((band_h, canvas.shape[1]), dtype=np.uint8)

        for run_font_path, run_text, script_tag, is_fallback in runs:
            blob = hb.Blob.from_file_path(str(run_font_path))
            face = hb.Face(blob)
            hb_font = hb.Font(face)
            buf = shape_harfbuzz_run(hb_font, run_text, script_tag)

            ft = FT2Font(str(run_font_path))
            ft.set_size(font_size, 72)
            scale = float(font_size) / max(1, face.upem)

            # Optional alternate-glyph mapping for repeated Latin characters in custom fonts
            gid_alts: dict[int, list[int]] = {}
            if not is_fallback and variant_glyph_map and len(run_text) == len(buf.glyph_infos):
                name_to_gid = {ft.get_glyph_name(i): i for i in range(ft.num_glyphs)}
                for _ch_val, names in variant_glyph_map.items():
                    if len(names) > 1 and names[0] in name_to_gid:
                        gids = [name_to_gid[n] for n in names if n in name_to_gid]
                        if len(gids) > 1:
                            gid_alts[gids[0]] = gids

            # Lock vertical jitter per HarfBuzz cluster so combining marks stay attached to bases
            cluster_jitter: dict[int, float] = {}

            for info, pos in zip(buf.glyph_infos, buf.glyph_positions, strict=True):
                gid = info.codepoint
                if apply_var and gid in gid_alts:
                    gid = rng.choice(gid_alts[gid])

                if info.cluster not in cluster_jitter:
                    cluster_jitter[info.cluster] = (
                        rng.uniform(-config.baseline_variation, config.baseline_variation)
                        if apply_var
                        else 0.0
                    )
                y_jitter = cluster_jitter[info.cluster]

                glyph = ft.load_glyph(gid, flags=LoadFlags.DEFAULT)
                line_slope_y = (pen_x - x) * math.tan(line_angle_rad)
                draw_x = int(round(pen_x + pos.x_offset * scale))
                draw_y = int(
                    round(
                        y
                        + line_slope_y
                        + y_jitter
                        - pos.y_offset * scale
                        - glyph.horiBearingY / 64.0
                    )
                )

                local_y = draw_y - band_top
                if 0 <= draw_x < tmp_band.shape[1] - 2 and 0 <= local_y < tmp_band.shape[0] - 2:
                    tmp_band.fill(0)
                    ft.draw_glyph_to_bitmap(tmp_band, draw_x, local_y, glyph, antialiased=True)
                    pressure = (
                        config.ink_density * rng.uniform(0.90, 1.0)
                        if apply_var
                        else config.ink_density
                    )
                    alpha_mask[band_top:band_bottom, :] = np.maximum(
                        alpha_mask[band_top:band_bottom, :],
                        (tmp_band.astype(np.float32) / 255.0) * pressure,
                    )

                adv = pos.x_advance * scale
                ch_src = run_text[info.cluster] if info.cluster < len(run_text) else ""
                if ch_src == " ":
                    adv *= config.word_spacing
                elif pos.x_advance > 0 and script_tag != "Deva":
                    adv += config.letter_spacing
                pen_x += adv

        alpha_mask = np.clip(alpha_mask, 0.0, 1.0)
        for c_idx in range(3):
            canvas[:, :, c_idx] = (
                canvas[:, :, c_idx].astype(np.float32) * (1.0 - alpha_mask)
                + ink_rgb[c_idx] * alpha_mask
            ).clip(0, 255).astype(np.uint8)

        return pen_x

    @staticmethod
    def _render_table_rgba(
        *,
        headers: list[str],
        rows: list[list[str]],
        font_path: Path,
        ink_rgb: tuple[int, int, int],
        accent_rgb: tuple[int, int, int],
        max_width_px: int,
        font_size: int,
    ) -> Image.Image:
        col_count = max(1, len(headers) if headers else (len(rows[0]) if rows else 1))
        col_w = max(90, (max_width_px - 4) // col_count)
        total_w = col_w * col_count + 4
        max_chars = max(12, int((col_w - 18) / max(8.0, font_size * 0.56)))
        cell_line_h = max(24, int(font_size * 1.35))

        def _wrap_cell(raw: object) -> list[str]:
            text = _clean_inline_math_for_handwriting(str(raw).strip())
            if not text:
                return [""]
            out_lines: list[str] = []
            cur = ""
            for token in text.split():
                while len(token) > max_chars:
                    if cur:
                        out_lines.append(cur)
                        cur = ""
                    out_lines.append(token[:max_chars])
                    token = token[max_chars:]
                cand = f"{cur} {token}".strip() if cur else token
                if cur and len(cand) > max_chars:
                    out_lines.append(cur)
                    cur = token
                else:
                    cur = cand
            if cur:
                out_lines.append(cur)
            return out_lines or [""]

        all_rows: list[tuple[bool, list[list[str]], int]] = []
        if headers:
            wrapped_hdrs = [_wrap_cell(cell) for cell in headers[:col_count]]
            wrapped_hdrs.extend([[""]] * max(0, col_count - len(wrapped_hdrs)))
            hdr_lines = max((len(c) for c in wrapped_hdrs), default=1)
            all_rows.append((True, wrapped_hdrs, max(36, hdr_lines * cell_line_h + 12)))
        for row in rows:
            wrapped_cells = [_wrap_cell(cell) for cell in row[:col_count]]
            wrapped_cells.extend([[""]] * max(0, col_count - len(wrapped_cells)))
            r_lines = max((len(c) for c in wrapped_cells), default=1)
            all_rows.append((False, wrapped_cells, max(36, r_lines * cell_line_h + 12)))
        if not all_rows:
            all_rows.append((False, [[""] for _ in range(col_count)], 36))

        total_h = sum(r_h for _is_hdr, _cells, r_h in all_rows) + 4
        img = Image.new("RGB", (total_w, total_h), (255, 255, 255))
        draw = ImageDraw.Draw(img)

        y_cursor = 2
        row_tops: list[int] = []
        for is_hdr, _cells, r_h in all_rows:
            row_tops.append(y_cursor)
            if is_hdr:
                draw.rectangle([2, y_cursor, total_w - 2, y_cursor + r_h], fill=(238, 242, 255))
            draw.line([(2, y_cursor), (total_w - 2, y_cursor)], fill=accent_rgb, width=1)
            y_cursor += r_h
        draw.line([(2, y_cursor), (total_w - 2, y_cursor)], fill=accent_rgb, width=1)
        for c_idx in range(col_count + 1):
            x = 2 + c_idx * col_w
            draw.line([(x, 2), (x, total_h - 2)], fill=accent_rgb, width=1)

        arr = np.array(img)
        from app.handwriting.registry import _shape_and_rasterize_line

        for (is_hdr, cells, _r_h), r_top in zip(all_rows, row_tops, strict=True):
            cell_color = accent_rgb if is_hdr else ink_rgb
            for c_idx, lines in enumerate(cells):
                for l_idx, line_txt in enumerate(lines):
                    if not line_txt:
                        continue
                    _shape_and_rasterize_line(
                        text=line_txt,
                        primary_font_path=font_path,
                        font_size=font_size,
                        canvas=arr,
                        start_x=float(10 + c_idx * col_w),
                        baseline_y=float(r_top + 6 + int(font_size * 0.95) + l_idx * cell_line_h),
                        ink_rgb=cell_color,
                    )

        alpha = np.full((total_h, total_w), 255, dtype=np.uint8)
        return Image.fromarray(np.dstack([arr, alpha]), mode="RGBA")
