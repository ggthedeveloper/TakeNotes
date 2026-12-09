# Personalized TrueType Font Generation (`app/handwriting/font_builder.py`)

## Selected Architecture: `fontTools` + OpenCV Contour Vectorization

We selected **FontTools (`fontTools.fontBuilder.FontBuilder` + `TTGlyphPen`) + OpenCV (`cv2.findContours` with `RETR_CCOMP`)** for zero-system-binary, pure-Python, deterministic `.ttf` generation:

1. **Contour Tracing & Winding Order:** Each verified `128x128` glyph image is thresholded and traced using `cv2.findContours(..., cv2.RETR_CCOMP, cv2.CHAIN_APPROX_TC89_KCOS)` so outer contours and interior holes (`A`, `O`, `B`, `8`, `0`, `e`) are captured accurately. Contours are wound clockwise for outer outlines and counter-clockwise for holes per TrueType `glyf` specifications.
2. **Baseline, Descenders & Metrics:** Outlines are scaled to `UPEM = 1000` (`ascender = 800`, `descender = -200`) with baseline placement accounting for descender letters (`g, j, p, q, y, ...`), left/right sidebearings, and proportional `hmtx` advance widths.
3. **Alternate Glyph Variants:** Uploading multiple samples of the same character stores additional `variant_index` records and compiles `.alt2`, `.alt3` glyphs alongside a `variant_glyph_map` used deterministically by `HandwrittenDocumentRenderer` for natural variation on repeated letters.
4. **Strict Validation (`validate_compiled_ttf`):** Every generated `.ttf` is reloaded with `TTFont` to confirm required SFNT tables (`head`, `hhea`, `maxp`, `OS/2`, `hmtx`, `cmap`, `loca`, `glyf`, `name`, `post`) and rasterized end-to-end through **HarfBuzz (`uharfbuzz`) + FreeType (`matplotlib.ft2font.FT2Font`)** to verify non-empty ink output.

## Limitations

- Single-codepoint Unicode scalar mappings populate the `cmap` table cleanly; multi-codepoint Devanagari ligature combinations beyond single sample cells rely on `Kalam-Regular.ttf` fallback during text rendering.
- Uploading one sample per character cannot recreate every handwriting nuance; uploading multiple sheets builds multi-variant `.altN` alternates without distorting letter shapes.
