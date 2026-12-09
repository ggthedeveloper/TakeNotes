"""Real TrueType (.ttf) Font Compiler and Validator using fontTools & OpenCV."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
import uharfbuzz as hb
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from matplotlib.ft2font import FT2Font, LoadFlags

from app.core.exceptions import BadRequestError
from app.handwriting.templates import get_template_characters

_UPEM = 1000
_ASCENDER = 800
_DESCENDER = -200


@dataclass(frozen=True)
class CompiledFontResult:
    font_path: Path
    glyph_count: int
    supported_characters: list[str]
    missing_characters: list[str]
    coverage_ratio: float
    variant_glyph_map: dict[str, list[str]]
    is_valid: bool


def _glyph_name_for_char(ch: str, variant_index: int = 1) -> str:
    hex_part = "_".join(f"{ord(c):04X}" for c in ch)
    base = f"u{hex_part}"
    return base if variant_index <= 1 else f"{base}.alt{variant_index}"


def _signed_area(pts: np.ndarray) -> float:
    """Shoelace formula in font Y-up space (>0 CCW, <0 CW)."""
    x = pts[:, 0].astype(np.float64)
    y = pts[:, 1].astype(np.float64)
    return 0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


def _vectorize_glyph_png(
    png_path: Path,
    *,
    char_hint: str,
) -> tuple[object, int]:
    """Convert a 128x128 white-background glyph bitmap into a TrueType glyph and advance width."""
    img = cv2.imread(str(png_path), cv2.IMREAD_GRAYSCALE)
    if img is None:
        raise BadRequestError(f"Missing or unreadable glyph image: {png_path.name}")

    # Dark strokes become white foreground for contour tracing
    binary = (img < 145).astype(np.uint8) * 255
    contours, hierarchy = cv2.findContours(binary, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_TC89_KCOS)

    pen = TTGlyphPen(None)
    if not contours or hierarchy is None:
        return pen.glyph(), 480

    # Collect bounding box of all ink contours to map cleanly onto baseline
    all_pts = np.vstack([c.reshape(-1, 2) for c in contours])
    min_x, min_y = all_pts.min(axis=0)
    max_x, max_y = all_pts.max(axis=0)
    raw_w = max(1.0, float(max_x - min_x))
    raw_h = max(1.0, float(max_y - min_y))

    # Descender-aware baseline placement
    descender_chars = set("gjpqy,;()[]{}/∫∑")
    y_base_offset = -140.0 if char_hint in descender_chars else 0.0
    is_tall = char_hint.isupper() or char_hint.isdigit() or char_hint in descender_chars
    target_h = 680.0 if is_tall else 520.0
    if char_hint in set(".,'\"-:"):
        target_h = 220.0
    scale = min(target_h / raw_h, 760.0 / raw_w)

    lsb = 55
    adv_width = max(320, int(round(lsb + raw_w * scale + 65)))

    hier = hierarchy[0]
    for idx, cnt in enumerate(contours):
        if len(cnt) < 3:
            continue
        epsilon = 0.85
        approx = cv2.approxPolyDP(cnt, epsilon, closed=True).reshape(-1, 2)
        if len(approx) < 3:
            continue

        # Transform image coords (Y-down) -> Font coords (Y-up)
        transformed = np.column_stack(
            [
                np.round(lsb + (approx[:, 0] - min_x) * scale).astype(int),
                np.round(y_base_offset + (max_y - approx[:, 1]) * scale).astype(int),
            ]
        )
        # TrueType convention: outer contour CW (area < 0 in Y-up), hole CCW (area > 0 in Y-up)
        is_hole = hier[idx][3] != -1
        area = _signed_area(transformed)
        if (not is_hole and area > 0) or (is_hole and area < 0):
            transformed = transformed[::-1]

        pen.moveTo((int(transformed[0][0]), int(transformed[0][1])))
        for pt in transformed[1:]:
            pen.lineTo((int(pt[0]), int(pt[1])))
        pen.closePath()

    return pen.glyph(), adv_width


def validate_compiled_ttf(font_path: Path, test_chars: list[str]) -> bool:
    """Strictly verify compiled TTF tables and rasterize sample glyph with HarfBuzz + FreeType."""
    if not font_path.exists() or font_path.stat().st_size == 0:
        return False

    tt = TTFont(str(font_path))
    required_tables = {
        "head", "hhea", "maxp", "OS/2", "hmtx", "cmap", "loca", "glyf", "name", "post"
    }
    if not required_tables.issubset(tt.keys()):
        return False

    cmap = tt.getBestCmap() or {}
    if not cmap:
        return False

    # Rasterize the first mapped BMP single-char glyph with HarfBuzz + FreeType
    sample = next((ch for ch in test_chars if len(ch) == 1 and ord(ch) in cmap), None)
    if sample is None:
        return False

    blob = hb.Blob.from_file_path(str(font_path))
    hb_font = hb.Font(hb.Face(blob))
    buf = hb.Buffer()
    buf.add_str(sample)
    buf.guess_segment_properties()
    hb.shape(hb_font, buf)
    if not buf.glyph_infos:
        return False

    ft = FT2Font(str(font_path))
    ft.set_size(48, 72)
    glyph = ft.load_glyph(buf.glyph_infos[0].codepoint, flags=LoadFlags.DEFAULT)
    canvas = np.zeros((100, 100), dtype=np.uint8)
    ft.draw_glyph_to_bitmap(canvas, 20, 20, glyph, antialiased=True)
    return int(canvas.max()) > 0


def compile_personalized_ttf(
    *,
    profile_name: str,
    language: str,
    version_number: int,
    glyph_records: list[tuple[str, int, Path]],
    output_ttf_path: Path,
) -> CompiledFontResult:
    """Compile verified user glyph PNGs into a valid TrueType (.ttf) font file."""
    if not glyph_records:
        raise BadRequestError("Cannot generate a personal font without extracted glyphs.")

    # Separate single-codepoint mapped characters and optional alternate variants
    primary_by_char: dict[str, Path] = {}
    variants_by_char: dict[str, list[tuple[int, Path]]] = {}
    for ch, var_idx, path in sorted(glyph_records, key=lambda item: (item[0], item[1])):
        if not path.exists():
            continue
        if len(ch) != 1:
            # Multi-codepoint clusters (e.g., अं) skipped from single-codepoint cmap
            continue
        if ch not in primary_by_char:
            primary_by_char[ch] = path
        variants_by_char.setdefault(ch, []).append((var_idx, path))

    if not primary_by_char:
        raise BadRequestError("No valid single-character glyphs available for TTF compilation.")

    glyph_order = [".notdef", "space"]
    glyf_map: dict[str, object] = {}
    metrics_map: dict[str, tuple[int, int]] = {}
    cmap: dict[int, str] = {0x20: "space"}
    variant_glyph_map: dict[str, list[str]] = {}

    # .notdef box
    notdef_pen = TTGlyphPen(None)
    notdef_pen.moveTo((60, 0))
    notdef_pen.lineTo((60, 680))
    notdef_pen.lineTo((440, 680))
    notdef_pen.lineTo((440, 0))
    notdef_pen.closePath()
    glyf_map[".notdef"] = notdef_pen.glyph()
    metrics_map[".notdef"] = (500, 60)

    # Space glyph
    glyf_map["space"] = TTGlyphPen(None).glyph()
    metrics_map["space"] = (320, 0)

    for ch, items in variants_by_char.items():
        for idx, (_var_num, path) in enumerate(items, start=1):
            gname = _glyph_name_for_char(ch, variant_index=idx)
            glyph_obj, adv = _vectorize_glyph_png(path, char_hint=ch)
            glyph_order.append(gname)
            glyf_map[gname] = glyph_obj
            metrics_map[gname] = (adv, 55)
            variant_glyph_map.setdefault(ch, []).append(gname)
            if idx == 1:
                cmap[ord(ch)] = gname

    fb = FontBuilder(_UPEM, isTTF=True)
    fb.setupGlyphOrder(glyph_order)
    fb.setupCharacterMap(cmap)
    fb.setupGlyf(glyf_map)
    fb.setupHorizontalMetrics(metrics_map)
    fb.setupHorizontalHeader(ascent=_ASCENDER, descent=_DESCENDER)

    safe_family = (
        "".join(c for c in profile_name if c.isalnum() or c in " -_").strip()
        or "MyHandwriting"
    )
    fb.setupNameTable(
        {
            "familyName": safe_family,
            "styleName": "Regular",
            "uniqueFontIdentifier": f"TakeNotes-{safe_family}-v{version_number}",
            "fullName": f"{safe_family} v{version_number}",
            "version": f"Version {version_number}.0",
            "psName": safe_family.replace(" ", ""),
            "copyright": "Personal user handwriting font generated locally by TakeNotes.",
        }
    )
    fb.setupOS2(
        sTypoAscender=_ASCENDER,
        sTypoDescender=_DESCENDER,
        usWinAscent=_ASCENDER,
        usWinDescent=abs(_DESCENDER),
    )
    fb.setupPost()

    output_ttf_path.parent.mkdir(parents=True, exist_ok=True)
    fb.save(str(output_ttf_path))

    is_valid = validate_compiled_ttf(output_ttf_path, list(primary_by_char.keys()))
    if not is_valid:
        raise BadRequestError("Compiled TTF failed validation checks.")

    expected_chars = [c for c in get_template_characters(language) if len(c) == 1]
    supported = [c for c in expected_chars if c in primary_by_char]
    missing = [c for c in expected_chars if c not in primary_by_char]
    ratio = round(len(supported) / max(1, len(expected_chars)), 4)

    return CompiledFontResult(
        font_path=output_ttf_path,
        glyph_count=len(glyph_order),
        supported_characters=supported,
        missing_characters=missing,
        coverage_ratio=ratio,
        variant_glyph_map=variant_glyph_map,
        is_valid=is_valid,
    )
