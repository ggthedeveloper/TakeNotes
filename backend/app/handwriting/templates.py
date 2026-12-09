"""Downloadable A4 Printable Handwriting Sample Templates (English, Hindi, Hinglish)."""

from __future__ import annotations

import io
from dataclasses import dataclass

import numpy as np
import uharfbuzz as hb
from matplotlib.ft2font import FT2Font, LoadFlags
from PIL import Image
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont as RLTTFont
from reportlab.pdfgen import canvas as pdf_canvas

from app.handwriting.registry import get_devanagari_fallback_font_path

ENGLISH_TEMPLATE_CHARS: list[str] = [
    *"ABCDEFGHIJKLMNOPQRSTUVWXYZ",
    *"abcdefghijklmnopqrstuvwxyz",
    *"0123456789",
    ".", ",", "!", "?", ":", ";", "'", '"', "-", "(", ")", "/",
    "+", "=", "*", "<", ">", "%", "^", "π", "∑", "√",
]

DEVANAGARI_TEMPLATE_CHARS: list[str] = [
    "अ", "आ", "इ", "ई", "उ", "ऊ", "ऋ", "ए", "ऐ", "ओ", "औ", "अं", "अः",
    "क", "ख", "ग", "घ", "ङ",
    "च", "छ", "ज", "झ", "ञ",
    "ट", "ठ", "ड", "ढ", "ण",
    "त", "थ", "द", "ध", "न",
    "प", "फ", "ब", "भ", "म",
    "य", "र", "ल", "व", "श", "ष", "स", "ह",
    "०", "१", "२", "३", "४", "५", "६", "७", "८", "९",
    "।", "+", "=", "-", "(", ")", ".", ",", "?", "!",
]


@dataclass(frozen=True)
class TemplateCellSpec:
    index: int
    page_index: int
    row: int
    col: int
    character: str
    # Normalized writing-box region relative to cropped fiducial area (0.0..1.0)
    norm_x: float
    norm_y: float
    norm_w: float
    norm_h: float


@dataclass(frozen=True)
class SampleTemplateLayout:
    language: str
    page_count: int
    cols: int
    rows: int
    cells: list[TemplateCellSpec]


def get_template_characters(language: str) -> list[str]:
    """Return expected character list for the requested profile language."""
    if language == "hi":
        return list(DEVANAGARI_TEMPLATE_CHARS)
    if language == "hinglish":
        return [*ENGLISH_TEMPLATE_CHARS, *DEVANAGARI_TEMPLATE_CHARS]
    return list(ENGLISH_TEMPLATE_CHARS)


def build_template_layout(language: str) -> SampleTemplateLayout:
    """Compute exact normalized cell geometry inside A4 fiducial bounds."""
    cols = 8
    rows = 11
    chars = get_template_characters(language)
    per_page = cols * rows
    page_count = max(1, (len(chars) + per_page - 1) // per_page)
    cells: list[TemplateCellSpec] = []

    cell_w = 1.0 / cols
    cell_h = 1.0 / rows
    label_frac = 0.27  # top 27% of each cell holds printed label; bottom 73% is writing box

    for idx, ch in enumerate(chars):
        page_idx = idx // per_page
        local_idx = idx % per_page
        r = local_idx // cols
        c = local_idx % cols
        cells.append(
            TemplateCellSpec(
                index=idx,
                page_index=page_idx,
                row=r,
                col=c,
                character=ch,
                norm_x=c * cell_w + cell_w * 0.06,
                norm_y=r * cell_h + cell_h * label_frac,
                norm_w=cell_w * 0.88,
                norm_h=cell_h * (1.0 - label_frac - 0.06),
            )
        )

    return SampleTemplateLayout(
        language=language,
        page_count=page_count,
        cols=cols,
        rows=rows,
        cells=cells,
    )


def generate_template_pdf(language: str = "en") -> bytes:
    """Generate a printable A4 PDF handwriting sample sheet with alignment fiducials."""
    layout = build_template_layout(language)
    buf = io.BytesIO()
    page_w, page_h = A4  # 595.27 x 841.89 pt
    c = pdf_canvas.Canvas(buf, pagesize=A4)

    # Register Kalam-Regular for crisp Devanagari & math Unicode labels
    label_font_name = "LectureNoteKalam"
    try:
        if label_font_name not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(
                RLTTFont(label_font_name, str(get_devanagari_fallback_font_path()))
            )
    except Exception:
        label_font_name = "Helvetica"

    # Normalized fiducial grid region on A4 page (matching image renderer)
    grid_left = 36.0
    grid_right = page_w - 36.0
    grid_bottom = 36.0
    grid_top = page_h - 106.0
    grid_w = grid_right - grid_left
    grid_h = grid_top - grid_bottom

    for page_idx in range(layout.page_count):
        c.setFillColor(colors.HexColor("#1e293b"))
        c.setFont("Helvetica-Bold", 14)
        lang_labels = {
            "en": "English & Math",
            "hi": "Hindi (Devanagari)",
            "hinglish": "Hinglish",
        }
        lang_label = lang_labels.get(language, language)
        c.drawString(
            grid_left,
            page_h - 42,
            (
                f"TakeNotes — My Handwriting Sample ({lang_label}) "
                f"· Page {page_idx + 1}/{layout.page_count}"
            ),
        )
        c.setFont("Helvetica", 9)
        c.setFillColor(colors.HexColor("#475569"))
        c.drawString(
            grid_left,
            page_h - 58,
            "Instructions: Print on A4 paper. Write ONE character in each box with dark pen.",
        )
        c.drawString(
            grid_left,
            page_h - 72,
            "Keep the 4 black corner registration squares visible when scanning or photographing.",
        )

        # Draw 4 registration squares right outside the grid corners
        fid = 10.0
        c.setFillColor(colors.black)
        c.rect(grid_left - fid - 2, grid_top + 2, fid, fid, fill=1, stroke=0)
        c.rect(grid_right + 2, grid_top + 2, fid, fid, fill=1, stroke=0)
        c.rect(grid_left - fid - 2, grid_bottom - fid - 2, fid, fid, fill=1, stroke=0)
        c.rect(grid_right + 2, grid_bottom - fid - 2, fid, fid, fill=1, stroke=0)

        page_cells = [cell for cell in layout.cells if cell.page_index == page_idx]
        cell_w_pt = grid_w / layout.cols
        cell_h_pt = grid_h / layout.rows

        for cell in page_cells:
            cell_x = grid_left + cell.col * cell_w_pt
            # PDF y is bottom-up
            cell_top_y = grid_top - cell.row * cell_h_pt

            # Label bar
            c.setFillColor(colors.HexColor("#4f46e5"))
            c.setFont(label_font_name, 11)
            c.drawCentredString(cell_x + cell_w_pt / 2.0, cell_top_y - 13, cell.character)

            # Writing box
            box_x = grid_left + cell.norm_x * grid_w
            box_w = cell.norm_w * grid_w
            box_h = cell.norm_h * grid_h
            box_top = grid_top - cell.norm_y * grid_h
            box_bot = box_top - box_h

            c.setStrokeColor(colors.HexColor("#94a3b8"))
            c.setLineWidth(0.8)
            c.rect(box_x, box_bot, box_w, box_h, fill=0, stroke=1)

            # Subtle dashed baseline at 72% down the writing box
            c.saveState()
            c.setDash(2, 2)
            c.setStrokeColor(colors.HexColor("#cbd5e1"))
            c.line(box_x + 3, box_bot + box_h * 0.28, box_x + box_w - 3, box_bot + box_h * 0.28)
            c.restoreState()

        c.showPage()

    c.save()
    return buf.getvalue()


def generate_filled_sample_png_for_font(
    *,
    language: str = "en",
    font_path: str | None = None,
    page_index: int = 0,
    width: int = 1654,
    height: int = 2339,
) -> bytes:
    """Render an A4-proportioned PNG template (optionally filled for test fixtures)."""
    layout = build_template_layout(language)
    canvas = np.full((height, width, 3), 255, dtype=np.uint8)

    grid_left = int(width * (36.0 / 595.27))
    grid_right = int(width * ((595.27 - 36.0) / 595.27))
    grid_top = int(height * (106.0 / 841.89))
    grid_bottom = int(height * ((841.89 - 36.0) / 841.89))
    grid_w = grid_right - grid_left
    grid_h = grid_bottom - grid_top

    # Corner fiducials
    fid = 24
    canvas[grid_top - fid - 4 : grid_top - 4, grid_left - fid - 4 : grid_left - 4] = 0
    canvas[grid_top - fid - 4 : grid_top - 4, grid_right + 4 : grid_right + fid + 4] = 0
    canvas[grid_bottom + 4 : grid_bottom + fid + 4, grid_left - fid - 4 : grid_left - 4] = 0
    canvas[grid_bottom + 4 : grid_bottom + fid + 4, grid_right + 4 : grid_right + fid + 4] = 0

    fill_ft = FT2Font(font_path) if font_path else None
    fill_hb_font = None
    fill_upem = 1000
    if font_path:
        fill_ft.set_size(56, 72)
        blob = hb.Blob.from_file_path(font_path)
        face = hb.Face(blob)
        fill_upem = face.upem
        fill_hb_font = hb.Font(face)

    page_cells = [cell for cell in layout.cells if cell.page_index == page_index]
    for cell in page_cells:
        bx = grid_left + int(round(cell.norm_x * grid_w))
        by = grid_top + int(round(cell.norm_y * grid_h))
        bw = int(round(cell.norm_w * grid_w))
        bh = int(round(cell.norm_h * grid_h))

        # Box outline (light slate border so thresholding ignores background lines)
        border = np.array([185, 195, 210], dtype=np.uint8)
        canvas[by : by + 2, bx : bx + bw] = border
        canvas[by + bh - 2 : by + bh, bx : bx + bw] = border
        canvas[by : by + bh, bx : bx + 2] = border
        canvas[by : by + bh, bx + bw - 2 : bx + bw] = border

        if fill_ft is not None and fill_hb_font is not None:
            buf = hb.Buffer()
            buf.add_str(cell.character)
            buf.guess_segment_properties()
            hb.shape(fill_hb_font, buf)
            mask = np.zeros((height, width), dtype=np.uint8)
            scale = 56.0 / max(1, fill_upem)
            pen_x = float(bx + bw * 0.25)
            baseline_y = float(by + bh * 0.72)
            for info, pos in zip(buf.glyph_infos, buf.glyph_positions, strict=True):
                g = fill_ft.load_glyph(info.codepoint, flags=LoadFlags.DEFAULT)
                dx = int(round(pen_x + pos.x_offset * scale + g.horiBearingX / 64.0))
                dy = int(round(baseline_y - pos.y_offset * scale - g.horiBearingY / 64.0))
                if bx + 3 <= dx < bx + bw - 3 and by + 3 <= dy < by + bh - 3:
                    fill_ft.draw_glyph_to_bitmap(mask, dx, dy, g, antialiased=True)
                pen_x += pos.x_advance * scale
            ink = mask > 30
            canvas[ink] = np.array([20, 28, 45], dtype=np.uint8)

    out = io.BytesIO()
    Image.fromarray(canvas, mode="RGB").save(out, format="PNG")
    return out.getvalue()
