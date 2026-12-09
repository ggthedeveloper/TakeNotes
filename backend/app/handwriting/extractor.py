"""OpenCV handwriting sample preprocessing, quality scoring, and glyph extraction."""

from __future__ import annotations

import io
import uuid
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
import pypdfium2 as pdfium
from PIL import Image, ImageOps

from app.core.exceptions import BadRequestError
from app.handwriting.templates import build_template_layout

_MIN_WIDTH = 600
_MIN_HEIGHT = 750
_MIN_SHARPNESS_LAPLACIAN = 18.0


@dataclass(frozen=True)
class ExtractedGlyphResult:
    character: str
    variant_index: int
    glyph_file_path: Path
    bbox: dict[str, int]
    confidence: float


@dataclass(frozen=True)
class SampleExtractionReport:
    extracted_glyphs: list[ExtractedGlyphResult]
    missing_characters: list[str]
    expected_count: int
    sample_quality_score: float
    sharpness_score: float
    warnings: list[str]


def _decode_upload_to_pages(raw_bytes: bytes, filename: str) -> list[np.ndarray]:
    """Validate magic bytes and decode PNG, JPEG, or multi-page PDF to BGR images."""
    if not raw_bytes:
        raise BadRequestError("Uploaded handwriting sample file is empty.")

    is_pdf = raw_bytes[:5] == b"%PDF-" or filename.lower().endswith(".pdf")
    if is_pdf:
        try:
            pdf = pdfium.PdfDocument(raw_bytes)
            if len(pdf) == 0:
                raise BadRequestError("Uploaded PDF contains no pages.")
            pages: list[np.ndarray] = []
            for idx in range(min(len(pdf), 6)):
                bitmap = pdf[idx].render(scale=2.2)
                pil_img = bitmap.to_pil().convert("RGB")
                pages.append(cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR))
            return pages
        except BadRequestError:
            raise
        except Exception as exc:
            raise BadRequestError(f"Unable to decode PDF handwriting sample: {exc}") from exc

    # Image validation (PNG / JPEG magic signatures)
    is_png = raw_bytes[:8] == b"\x89PNG\r\n\x1a\n"
    is_jpeg = raw_bytes[:3] == b"\xff\xd8\xff"
    if not (is_png or is_jpeg):
        raise BadRequestError(
            "Unsupported handwriting sample format. Please upload PNG, JPEG, or PDF."
        )

    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            img = ImageOps.exif_transpose(img).convert("RGB")
            return [cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)]
    except Exception as exc:
        raise BadRequestError(f"Corrupted or unreadable image file: {exc}") from exc


def _normalize_background_and_deskew(gray: np.ndarray) -> tuple[np.ndarray, float]:
    """Normalize uneven lighting, measure sharpness, and deskew small page tilt."""
    sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    contrast = float(np.percentile(gray, 99) - np.percentile(gray, 0.5))
    if sharpness < _MIN_SHARPNESS_LAPLACIAN or contrast < 40.0:
        raise BadRequestError(
            "Handwriting sample failed quality check (image too blurry or low contrast). "
            "Please upload a sharp, well-lit scan or photo."
        )

    # Smooth illumination estimate via large morphological closing / Gaussian blur
    blur_k = max(31, (min(gray.shape[:2]) // 20) | 1)
    bg = cv2.GaussianBlur(gray, (blur_k, blur_k), 0)
    normalized = cv2.divide(gray, np.maximum(bg, 1), scale=255)

    # Estimate slight skew from foreground ink coordinates
    dark_mask = (normalized < 175).astype(np.uint8)
    coords = np.column_stack(np.where(dark_mask > 0))
    if len(coords) > 200:
        rect = cv2.minAreaRect(coords[:, ::-1].astype(np.float32))
        angle = rect[-1]
        if angle < -45:
            angle = 90 + angle
        if 0.4 < abs(angle) <= 12.0:
            h, w = normalized.shape
            mat = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), angle, 1.0)
            normalized = cv2.warpAffine(
                normalized,
                mat,
                (w, h),
                flags=cv2.INTER_CUBIC,
                borderMode=cv2.BORDER_REPLICATE,
            )

    return normalized, sharpness


def _locate_grid_bounds(norm_gray: np.ndarray) -> tuple[int, int, int, int, bool]:
    """Locate corner fiducial squares printed on our A4 sample sheet or fall back to A4 ratio."""
    h, w = norm_gray.shape
    # Default A4 template grid bounds matching templates.py
    def_x0 = int(w * (36.0 / 595.27))
    def_x1 = int(w * ((595.27 - 36.0) / 595.27))
    def_y0 = int(h * (106.0 / 841.89))
    def_y1 = int(h * ((841.89 - 36.0) / 841.89))

    binary = (norm_gray < 120).astype(np.uint8) * 255
    num_labels, _, stats, centroids = cv2.connectedComponentsWithStats(binary, connectivity=8)

    candidates: list[tuple[float, float, int, int, int, int]] = []
    min_side = max(6, int(min(w, h) * 0.008))
    max_side = int(min(w, h) * 0.045)
    for lbl in range(1, num_labels):
        x, y, bw, bh, area = [int(v) for v in stats[lbl]]
        if not (min_side <= bw <= max_side and min_side <= bh <= max_side):
            continue
        aspect = bw / max(1, bh)
        fill_ratio = area / max(1, bw * bh)
        if 0.65 <= aspect <= 1.45 and fill_ratio >= 0.72:
            cx, cy = float(centroids[lbl][0]), float(centroids[lbl][1])
            candidates.append((cx, cy, x, y, bw, bh))

    def _pick_corner(rx_max: float, rx_min: float, ry_max: float, ry_min: float):
        pts = [
            c
            for c in candidates
            if rx_min * w <= c[0] <= rx_max * w and ry_min * h <= c[1] <= ry_max * h
        ]
        return pts[0] if len(pts) == 1 else None

    tl = _pick_corner(0.18, 0.0, 0.28, 0.04)
    tr = _pick_corner(1.0, 0.82, 0.28, 0.04)
    bl = _pick_corner(0.18, 0.0, 0.99, 0.84)
    br = _pick_corner(1.0, 0.82, 0.99, 0.84)

    if tl and tr and bl and br:
        gx0 = int(max(tl[2] + tl[4], bl[2] + bl[4]))
        gx1 = int(min(tr[2], br[2]))
        gy0 = int(max(tl[3] + tl[5], tr[3] + tr[5]))
        gy1 = int(min(bl[3], br[3]))
        if gx1 - gx0 > w * 0.55 and gy1 - gy0 > h * 0.55:
            return gx0, gy0, gx1, gy1, True

    return def_x0, def_y0, def_x1, def_y1, False


def _extract_cell_glyph(cell_gray: np.ndarray) -> tuple[np.ndarray | None, float]:
    """Segment dark ink strokes inside a writing box and normalize to a 128x128 white-bg PNG."""
    h, w = cell_gray.shape
    pad_y = max(3, int(h * 0.08))
    pad_x = max(3, int(w * 0.08))
    inner = cell_gray[pad_y : max(pad_y + 4, h - pad_y), pad_x : max(pad_x + 4, w - pad_x)]
    if inner.size == 0:
        return None, 0.0

    # Light grid borders sit around 185-210; real ink is substantially darker
    otsu_thresh, _ = cv2.threshold(inner, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    effective_thresh = min(int(otsu_thresh), 165)
    mask = (inner <= effective_thresh).astype(np.uint8) * 255

    # Remove thin isolated border segments or 1-px speckles
    kernel = np.ones((2, 2), np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)

    num_labels, _, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    valid_boxes: list[tuple[int, int, int, int, int]] = []
    ih, iw = inner.shape
    for lbl in range(1, num_labels):
        x, y, bw, bh, area = [int(v) for v in stats[lbl]]
        if area < 8:
            continue
        # Reject full-width horizontal dashed guide lines
        if bw > iw * 0.85 and bh <= 3:
            continue
        valid_boxes.append((x, y, x + bw, y + bh, area))

    if not valid_boxes:
        return None, 0.0

    min_x = min(b[0] for b in valid_boxes)
    min_y = min(b[1] for b in valid_boxes)
    max_x = max(b[2] for b in valid_boxes)
    max_y = max(b[3] for b in valid_boxes)
    total_area = sum(b[4] for b in valid_boxes)

    crop = mask[min_y:max_y, min_x:max_x]
    ch, cw = crop.shape
    if ch < 3 or cw < 2:
        return None, 0.0

    # Render normalized 128x128 glyph with white background & dark strokes (consistent orientation)
    target_box = 92
    scale = min(target_box / float(cw), target_box / float(ch))
    new_w = max(1, int(round(cw * scale)))
    new_h = max(1, int(round(ch * scale)))
    resized = cv2.resize(crop, (new_w, new_h), interpolation=cv2.INTER_AREA)

    canvas = np.zeros((128, 128), dtype=np.uint8)
    off_x = (128 - new_w) // 2
    off_y = (128 - new_h) // 2
    canvas[off_y : off_y + new_h, off_x : off_x + new_w] = resized

    # Confidence scores stroke presence and clean centering
    fill_density = min(1.0, total_area / max(1.0, float(ih * iw) * 0.12))
    conf = round(0.55 + 0.45 * fill_density, 3)
    return 255 - canvas, conf


def process_and_extract_samples(
    *,
    uploads: list[tuple[str, bytes]],
    language: str,
    glyph_output_dir: Path,
    existing_counts: dict[str, int] | None = None,
) -> SampleExtractionReport:
    """Decode, validate, preprocess, and extract template glyph bitmaps from uploaded samples."""
    decoded_pages: list[np.ndarray] = []
    for filename, raw in uploads:
        decoded_pages.extend(_decode_upload_to_pages(raw, filename))

    if not decoded_pages:
        raise BadRequestError("No image or PDF pages found in sample upload.")

    layout = build_template_layout(language)
    glyph_output_dir.mkdir(parents=True, exist_ok=True)
    variant_tracker = dict(existing_counts or {})

    extracted: list[ExtractedGlyphResult] = []
    missing: list[str] = []
    warnings: list[str] = []
    sharpness_scores: list[float] = []

    for page_idx, bgr in enumerate(decoded_pages):
        h, w = bgr.shape[:2]
        if w < _MIN_WIDTH or h < _MIN_HEIGHT:
            raise BadRequestError(
                f"Page {page_idx + 1} resolution ({w}x{h}) is too low. "
                f"Minimum required is {_MIN_WIDTH}x{_MIN_HEIGHT} pixels."
            )

        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        norm_gray, sharp = _normalize_background_and_deskew(gray)
        sharpness_scores.append(sharp)

        gx0, gy0, gx1, gy1, fid_found = _locate_grid_bounds(norm_gray)
        if not fid_found:
            warnings.append(
                f"Page {page_idx + 1}: Corner fiducials were not all detected; "
                "used default A4 grid proportions. Review glyph boxes carefully."
            )

        grid_w = max(1, gx1 - gx0)
        grid_h = max(1, gy1 - gy0)
        page_cells = [c for c in layout.cells if c.page_index == page_idx]

        for cell in page_cells:
            bx = gx0 + int(round(cell.norm_x * grid_w))
            by = gy0 + int(round(cell.norm_y * grid_h))
            bw = max(10, int(round(cell.norm_w * grid_w)))
            bh = max(10, int(round(cell.norm_h * grid_h)))
            cell_crop = norm_gray[by : min(h, by + bh), bx : min(w, bx + bw)]

            glyph_img, conf = _extract_cell_glyph(cell_crop)
            if glyph_img is None:
                missing.append(cell.character)
                continue

            variant_idx = variant_tracker.get(cell.character, 0) + 1
            variant_tracker[cell.character] = variant_idx
            out_name = f"glyph_{uuid.uuid4().hex}.png"
            out_path = glyph_output_dir / out_name
            cv2.imwrite(str(out_path), glyph_img)

            extracted.append(
                ExtractedGlyphResult(
                    character=cell.character,
                    variant_index=variant_idx,
                    glyph_file_path=out_path,
                    bbox={"x": bx, "y": by, "w": bw, "h": bh, "page": page_idx},
                    confidence=conf,
                )
            )

    if len(extracted) < 5:
        raise BadRequestError(
            "Only detected fewer than 5 written glyphs across the uploaded sample(s). "
            "Ensure dark pen strokes inside the printed template boxes and retry."
        )

    expected_total = len(layout.cells)
    coverage_ratio = len({g.character for g in extracted}) / max(1, expected_total)
    avg_sharp = sum(sharpness_scores) / max(1, len(sharpness_scores))
    sharp_norm = min(1.0, avg_sharp / 200.0)
    quality_score = round(0.4 * sharp_norm + 0.6 * coverage_ratio, 3)

    if missing:
        warnings.append(
            f"{len(missing)} template character box(es) appeared empty or unreadable."
        )

    return SampleExtractionReport(
        extracted_glyphs=extracted,
        missing_characters=missing,
        expected_count=expected_total,
        sample_quality_score=quality_score,
        sharpness_score=round(avg_sharp, 2),
        warnings=warnings,
    )
