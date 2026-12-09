# Unicode, Devanagari Shaping & Glyph Coverage Support

## HarfBuzz OpenType Shaping + FreeType Rasterization

Plain bitmap text drawing (e.g., `Pillow.ImageDraw` without `libraqm`) renders Devanagari codepoints as unshaped isolated glyphs, breaking conjuncts and matra placement.

TakeNotes Phase 5 instead uses **HarfBuzz (`uharfbuzz`)** paired with **FreeType (`matplotlib.ft2font.FT2Font`)** for every text run:

1. Each line is segmented into script/glyph-support runs (`Latin`, `Devanagari`, `Math/Symbols`).
2. `uharfbuzz.shape` executes OpenType `GSUB`/`GPOS` shaping tables (producing proper Devanagari half-forms, conjuncts like `विज्ञान`, vowel matras, and kerning offsets).
3. `FT2Font.load_glyph(..., LoadFlags.DEFAULT)` and `draw_glyph_to_bitmap` rasterize exact shaped glyph IDs at HarfBuzz `x_offset`/`y_offset` positions.

## Explicit Fallback & Telemetry

- **Devanagari Fallback:** When an English-only font (such as `Patrick Hand` or a user's English-only personal TTF) encounters Devanagari text (`U+0900–U+097F`) in Hinglish or Hindi notes, the renderer explicitly switches that run to **Kalam (`Kalam-Regular.ttf`, SIL OFL 1.1)** so Devanagari remains shaped accurately.
- **Math Unicode Fallback:** Missing mathematical Unicode glyphs (`∑`, `∫`, `√`, `±`, `≈`, `≠`, `≤`, `≥`) fall back explicitly to bundled **`DejaVuSans.ttf`**.
- **No Silent Replacement:** Every fallback glyph occurrence, character, and fallback font filename is recorded in `HandwrittenRender.fallback_report` and returned in personal font previews (`missing_characters`, `warnings`).
