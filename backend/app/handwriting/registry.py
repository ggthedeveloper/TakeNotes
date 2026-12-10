"""License-verified Ready-Made Handwriting Font Registry and Shaping/Fallback Helpers."""

from __future__ import annotations

import io
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal

import matplotlib
import numpy as np
import uharfbuzz as hb
from fontTools.ttLib import TTFont
from matplotlib.ft2font import FT2Font, LoadFlags
from PIL import Image

FONTS_DIR = Path(__file__).resolve().parent / "assets" / "fonts"
LICENSES_DIR = FONTS_DIR / "licenses"


def get_math_fallback_font_path() -> Path:
    """Return bundled DejaVuSans.ttf for mathematical Unicode fallback."""
    mpl_dir = Path(matplotlib.__file__).resolve().parent / "mpl-data" / "fonts" / "ttf"
    candidate = mpl_dir / "DejaVuSans.ttf"
    if not candidate.exists():
        raise FileNotFoundError(f"Missing fallback math font: {candidate}")
    return candidate


def get_devanagari_fallback_font_path() -> Path:
    """Return Kalam-Regular.ttf (SIL OFL 1.1) for Devanagari fallback with GSUB/GPOS shaping."""
    candidate = FONTS_DIR / "Kalam-Regular.ttf"
    if not candidate.exists():
        raise FileNotFoundError(f"Missing Devanagari fallback font: {candidate}")
    return candidate


@dataclass(frozen=True)
class ReadyMadeFontInfo:
    """Descriptor for an active, license-verified ready-made handwriting font."""

    font_id: str
    font_name: str
    font_category: Literal["neat", "classroom", "cursive", "compact", "academic", "mathematical"]
    font_file: Path
    license_name: str
    license_file: Path
    attribution: str
    supported_languages: list[str]
    supported_glyphs: int
    supports_devanagari: bool
    supports_math_symbols: bool
    preview_image: str
    is_active: bool = True


_FONT_DEFINITIONS: list[dict[str, object]] = [
    {
        "font_id": "neat_student",
        "font_name": "Neat Student (Patrick Hand)",
        "font_category": "neat",
        "filename": "PatrickHand-Regular.ttf",
        "license_name": "SIL Open Font License 1.1",
        "license_filename": "PatrickHand-OFL.txt",
        "attribution": "Patrick Wagesreiter (SIL OFL 1.1)",
        "supported_languages": ["en"],
    },
    {
        "font_id": "natural_classroom",
        "font_name": "Natural Classroom (Handlee)",
        "font_category": "classroom",
        "filename": "Handlee-Regular.ttf",
        "license_name": "SIL Open Font License 1.1",
        "license_filename": "Handlee-OFL.txt",
        "attribution": "Joe Prince (SIL OFL 1.1)",
        "supported_languages": ["en"],
    },
    {
        "font_id": "clean_cursive",
        "font_name": "Clean Cursive (Satisfy)",
        "font_category": "cursive",
        "filename": "Satisfy-Regular.ttf",
        "license_name": "Apache License 2.0",
        "license_filename": "Satisfy-APACHE2.txt",
        "attribution": "Sideshow / Google Fonts (Apache 2.0)",
        "supported_languages": ["en"],
    },
    {
        "font_id": "compact_handwriting",
        "font_name": "Compact Handwriting (Indie Flower)",
        "font_category": "compact",
        "filename": "IndieFlower-Regular.ttf",
        "license_name": "SIL Open Font License 1.1",
        "license_filename": "IndieFlower-OFL.txt",
        "attribution": "Kimberly Geswein (SIL OFL 1.1)",
        "supported_languages": ["en"],
    },
    {
        "font_id": "organized_academic",
        "font_name": "Organized Academic (Kalam)",
        "font_category": "academic",
        "filename": "Kalam-Regular.ttf",
        "license_name": "SIL Open Font License 1.1",
        "license_filename": "Kalam-OFL.txt",
        "attribution": "Indian Type Foundry (SIL OFL 1.1)",
        "supported_languages": ["en", "hi", "hinglish"],
    },
    {
        "font_id": "mathematical_notes",
        "font_name": "Mathematical Notes (Coming Soon)",
        "font_category": "mathematical",
        "filename": "ComingSoon-Regular.ttf",
        "license_name": "Apache License 2.0",
        "license_filename": "ComingSoon-APACHE2.txt",
        "attribution": "Open Window / Google Fonts (Apache 2.0)",
        "supported_languages": ["en"],
    },
]


@lru_cache(maxsize=16)
def inspect_font_capabilities(font_path_str: str) -> tuple[int, bool, bool, frozenset[int]]:
    """Inspect real TTF glyph coverage using fontTools."""
    tt = TTFont(font_path_str)
    cmap = tt.getBestCmap() or {}
    codepoints = frozenset(cmap.keys())
    has_deva = any(0x0900 <= cp <= 0x097F for cp in codepoints)
    has_math = any(cp in codepoints for cp in (0x2211, 0x222B, 0x221A, 0x00B1, 0x2260))
    return len(tt.getGlyphOrder()), has_deva, has_math, codepoints


@lru_cache(maxsize=1)
def list_ready_made_fonts() -> list[ReadyMadeFontInfo]:
    """Return all active, license-verified ready-made handwriting fonts."""
    fonts: list[ReadyMadeFontInfo] = []
    for entry in _FONT_DEFINITIONS:
        font_file = FONTS_DIR / str(entry["filename"])
        license_file = LICENSES_DIR / str(entry["license_filename"])
        if not font_file.exists() or not license_file.exists():
            continue
        glyph_count, has_deva, has_math, _ = inspect_font_capabilities(str(font_file))
        font_id = str(entry["font_id"])
        fonts.append(
            ReadyMadeFontInfo(
                font_id=font_id,
                font_name=str(entry["font_name"]),
                font_category=entry["font_category"],  # type: ignore[arg-type]
                font_file=font_file,
                license_name=str(entry["license_name"]),
                license_file=license_file,
                attribution=str(entry["attribution"]),
                supported_languages=list(entry["supported_languages"]),  # type: ignore[arg-type]
                supported_glyphs=glyph_count,
                supports_devanagari=has_deva,
                supports_math_symbols=has_math,
                preview_image=f"/api/v1/handwriting/fonts/{font_id}/preview",
                is_active=True,
            )
        )
    return fonts


def get_ready_made_font(font_id: str) -> ReadyMadeFontInfo | None:
    """Look up an active ready-made font by font_id."""
    for font in list_ready_made_fonts():
        if font.font_id == font_id and font.is_active:
            return font
    return None


def _is_devanagari_cp(cp: int) -> bool:
    return (0x0900 <= cp <= 0x097F) or (0xA8E0 <= cp <= 0xA8FF)


def segment_font_script_runs(
    *,
    text: str,
    primary_font_path: Path,
) -> list[tuple[Path, str, str, bool]]:
    """Split text into uniform (font_path, chunk, script_tag, is_fallback) runs.

    Keeping Devanagari codepoints (including adjacent ZWJ/ZWNJ joiners) isolated in
    explicit ``Deva`` script runs guarantees HarfBuzz invokes the Indic shaper even when
    Devanagari words appear after Latin words or ASCII punctuation like ``(``.
    """
    _, primary_deva, _, primary_cps = inspect_font_capabilities(str(primary_font_path))
    deva_path = get_devanagari_fallback_font_path()
    math_path = get_math_fallback_font_path()
    _, _, _, deva_cps = inspect_font_capabilities(str(deva_path))

    runs: list[tuple[Path, str, str, bool]] = []
    for ch in text:
        cp = ord(ch)
        is_joiner_in_deva = cp in (0x200C, 0x200D) and bool(runs and runs[-1][2] == "Deva")
        is_deva = _is_devanagari_cp(cp) or is_joiner_in_deva
        is_fallback = False

        if is_deva:
            script_tag = "Deva"
            if primary_deva and (cp in primary_cps or is_joiner_in_deva):
                chosen = primary_font_path
            else:
                chosen = deva_path
                is_fallback = True
        else:
            script_tag = "auto"
            if cp in primary_cps:
                chosen = primary_font_path
            elif cp in deva_cps:
                chosen = deva_path
                is_fallback = True
            else:
                chosen = math_path
                is_fallback = True

        if runs and runs[-1][0] == chosen and runs[-1][2] == script_tag:
            prev_font, prev_txt, prev_script, prev_fb = runs[-1]
            runs[-1] = (prev_font, prev_txt + ch, prev_script, prev_fb or is_fallback)
        else:
            runs.append((chosen, ch, script_tag, is_fallback))
    return runs


def shape_harfbuzz_run(
    hb_font: hb.Font,
    run_text: str,
    script_tag: str,
) -> hb.Buffer:
    """Shape a single font/script run via HarfBuzz with explicit script selection."""
    buf = hb.Buffer()
    buf.add_str(run_text)
    if script_tag == "Deva":
        buf.direction = "ltr"
        buf.script = "Deva"
        buf.language = "hi"
    else:
        buf.guess_segment_properties()
    hb.shape(hb_font, buf)
    return buf


def _shape_and_rasterize_line(
    *,
    text: str,
    primary_font_path: Path,
    font_size: int,
    canvas: np.ndarray,
    start_x: float,
    baseline_y: float,
    ink_rgb: tuple[int, int, int],
) -> float:
    """Shape runs via HarfBuzz with explicit script fallback and draw via FreeType."""
    runs = segment_font_script_runs(text=text, primary_font_path=primary_font_path)

    pen_x = start_x
    alpha_mask = np.zeros((canvas.shape[0], canvas.shape[1]), dtype=np.uint8)

    for run_font_path, run_text, script_tag, _is_fb in runs:
        blob = hb.Blob.from_file_path(str(run_font_path))
        face = hb.Face(blob)
        hb_font = hb.Font(face)
        buf = shape_harfbuzz_run(hb_font, run_text, script_tag)

        ft = FT2Font(str(run_font_path))
        ft.set_size(font_size, 72)
        scale = float(font_size) / max(1, face.upem)

        for info, pos in zip(buf.glyph_infos, buf.glyph_positions, strict=True):
            glyph = ft.load_glyph(info.codepoint, flags=LoadFlags.DEFAULT)
            draw_x = int(round(pen_x + pos.x_offset * scale + glyph.horiBearingX / 64.0))
            draw_y = int(round(baseline_y - pos.y_offset * scale - glyph.horiBearingY / 64.0))
            if (
                0 <= draw_x < alpha_mask.shape[1] - 2
                and 0 <= draw_y < alpha_mask.shape[0] - 2
            ):
                ft.draw_glyph_to_bitmap(alpha_mask, draw_x, draw_y, glyph, antialiased=True)
            pen_x += pos.x_advance * scale

    mask_f = alpha_mask.astype(np.float32) / 255.0
    for c_idx in range(3):
        canvas[:, :, c_idx] = (
            canvas[:, :, c_idx].astype(np.float32) * (1.0 - mask_f)
            + ink_rgb[c_idx] * mask_f
        ).clip(0, 255).astype(np.uint8)
    return pen_x


def render_font_preview_png(
    *,
    font_path: Path,
    title: str,
    sample_lines: list[str] | None = None,
    width: int = 860,
    height: int = 240,
) -> bytes:
    """Render a real PNG preview image using HarfBuzz shaping and FreeType rasterization."""
    lines = sample_lines or [
        f"{title}",
        "The quick brown fox jumps over 0123456789.",
        "Equations: E = mc^2, a^2 + b^2 = c^2, f(x) -> L",
        "Hindi / Hinglish: विज्ञान (Science) और गणित के नोट्स",
    ]
    canvas = np.full((height, width, 3), 252, dtype=np.uint8)
    # Subtle horizontal notebook ruling
    for row_y in range(62, height, 46):
        canvas[row_y : row_y + 1, 24 : width - 24] = np.array([214, 228, 245], dtype=np.uint8)

    baseline = 54.0
    for idx, line in enumerate(lines):
        if baseline >= height - 16:
            break
        _shape_and_rasterize_line(
            text=line,
            primary_font_path=font_path,
            font_size=24 if idx == 0 else 21,
            canvas=canvas,
            start_x=28.0,
            baseline_y=baseline,
            ink_rgb=(25, 45, 110) if idx == 0 else (30, 41, 59),
        )
        baseline += 46.0

    out = io.BytesIO()
    Image.fromarray(canvas, mode="RGB").save(out, format="PNG")
    return out.getvalue()
