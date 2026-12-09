# Handwritten Notes Document Renderer (`app/handwriting/renderer.py`)

## Core Separation of Content & Presentation

`HandwrittenDocumentRenderer` consumes the approved Phase 4 `LectureNotesDocument` JSON directly **without invoking any LLM**. Switching fonts, paper templates, pen colors, margins, or variation settings re-renders exact educational content deterministically using `deterministic_seed`.

## Supported Page Styles, Sizes & Ink Customization

- **Notebook Templates:** `ruled` (blue horizontal lines + pink margin line), `plain`, `grid`, `dotted`, and `custom` (configurable line step).
- **Page Geometry:** `A4`, `Letter`, and `custom` width/height in mm, in `portrait` or `landscape` orientation, with headers, page numbers (`Page X of Y`), and automatic page breaks.
- **Pen & Hierarchy Colors:** `blue_ballpoint`, `black_ink`, `red_pen`, `green_pen`, and `custom` hex color, plus `heading_color_hex`, `highlight_color_hex`, definition highlights, heading underlines, and margin bars for observations/examples.
- **Restrained Natural Variation:** Toggleable `natural_variation_enabled` controls subtle baseline jitter (`baseline_variation`), slight line tilt (`rotation_jitter_deg`), `ink_density`, letter/word spacing, and custom `.altN` glyph alternation—never distorting equations or overlapping text.

## Mathematics & Diagrams

- **Math (`app/handwriting/math_renderer.py`):** Renders LaTeX equations and mathematical derivations via `matplotlib.mathtext` (Computer Modern math layout for `\frac`, powers, subscripts, Greek letters, `\int`, `\sum`, `\sqrt`) to high-DPI transparent RGBA layers, falling back transparently to HarfBuzz-shaped `DejaVuSans.ttf` if an expression fails TeX parsing.
- **Diagrams (`app/handwriting/diagram_renderer.py`):** Renders Phase 4 Mermaid `DiagramSpec` nodes and edges as clean illustrations (with optional `hand_drawn_diagrams` double-stroke pen outline) and structured comparison tables.

## Output Formats

Every render produces multi-page **PNG** pages (`150 DPI`), **SVG** wrappers per page, and a combined multi-page **PDF** (`reportlab`), stored privately per user.
