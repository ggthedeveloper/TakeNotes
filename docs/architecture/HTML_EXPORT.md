# Standalone Interactive HTML Export (Phase 6)

Implemented in `backend/app/exports/html_exporter.py`.

## Capabilities

- **Self-Contained Output**: Single `.html` file with zero external stylesheet, font, or CDN dependencies—works offline cleanly.
- **Responsive Design**: Clean single-column reading container (`max-width: 960px`) adapting from mobile to desktop screens.
- **Interactive Controls**:
  - Expandable `<details class="section-card" open>` blocks per lecture section
  - Live client-side keyword search (`#note-search`) hiding non-matching sections dynamically
  - Light / Dark theme toggle (`[data-theme="dark"]`)
  - Dedicated `@media print` stylesheet hiding toolbar buttons and preserving clean page breaks
- **Embedded Vector Diagrams**: Inline XML-validated `<svg>` flowcharts directly inside section cards.

## XSS & Content Security Policy

- Every dynamic text string from note titles, definitions, equations, worked problems, table cells, watermarks, and diagram labels is HTML-escaped via `html.escape(..., quote=True)`.
- Dangerous URI payloads (`javascript:...`, `data:...`, inline event attributes) are stripped/neutralized by `_clean_text`.
- Embedded `<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:; script-src 'unsafe-inline';">` restricts network loading or external script injection.
- Note body strings never execute as raw HTML or JS.
