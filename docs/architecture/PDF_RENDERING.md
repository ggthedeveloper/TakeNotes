# Professional & Handwritten PDF Rendering (Phase 6)

Implemented in `backend/app/exports/pdf_renderer.py`.

## Professional PDF Engine

- **Library**: ReportLab Platypus + custom two-pass `_NumberedCanvas`.
- **Two-Pass Furniture**:
  - Pass 1 measures total page count accurately.
  - Pass 2 renders running headers (`doc.title`), footers (`TakeNotes Document Studio`), exact `Page X of Y` counters, background templates (`clean`, `cream`, `ruled`, `grid`), and optional diagonal `watermark_text`.
- **Six Built-In Themes (`THEME_PALETTES`)**:
  - `academic` (Deep navy + indigo accents)
  - `minimal` (Slate ink + monochrome callouts)
  - `modern` (Indigo + teal accents)
  - `exam_notes` (Rose + amber high-contrast callouts)
  - `textbook` (Forest green + cobalt blue)
  - `research_notes` (Graphite + violet)
- **Page Geometry**:
  - Presets: `A4`, `A5`, `Letter`, `Legal`, or `custom` (`custom_width_mm` × `custom_height_mm`)
  - Orientations: `portrait` and `landscape`
  - Configurable margins in millimeters (`top`, `right`, `bottom`, `left`)
- **Rich Elements**:
  - Math expressions rendered crisply via `app.handwriting.math_diagram.render_math_image` (matplotlib mathtext)
  - Structured diagrams rendered via `app.handwriting.math_diagram.render_diagram_image`
  - Unicode/Devanagari automatic font selection (`LN_DejaVuSans`, `LN_Kalam` bundled fonts)
- **Playlist Bundles**:
  - `playlist_separate_lectures=True` generates `00_combined_playlist.pdf` plus numbered per-lecture PDFs (`01_...pdf`, `02_...pdf`) inside a single ZIP archive.

## PDF Integrity Validation (`validate_pdf_bytes`)

Every rendered PDF is validated before completion using `pypdfium2`:
1. Verifies non-zero page count and parsable PDF structure.
2. Checks rendered page dimensions against configured page geometry in points.
3. Renders pages to RGB and confirms no unintended blank pages exist.
