# Document Studio Architecture (Phase 6)

Document Studio is the Phase 6 export and multi-format rendering workspace of **TakeNotes**. It converts completed Phase 4 `LectureNotesDocument` structures directly into downloadable documents—without invoking LLMs or regenerating lecture knowledge during export.

## Core Design Principles

- **Separation of Content & Presentation**: Phase 4 structured notes JSON (`LectureNotesDocument`) remains immutable source content; `ExportConfiguration` controls theme, page geometry, furniture, handwriting font selection, and output format.
- **Persistent Job Pipeline**: Every export request creates a `DocumentExport` row tracked across `pending` → `rendering_export` → `packaging_export` → `completed` (or `failed` / `expired`), with duplicate active-job prevention and startup stale-job recovery.
- **UI Route**: Accessible directly from `/studio` or via **Export in Studio** on `/notes/:documentId`.

## Supported Export Formats

| Format | MIME Type | Engine |
|---|---|---|
| `pdf` | `application/pdf` | ReportLab two-pass PDF renderer + Mathtext + Diagram Renderer |
| `handwritten_pdf` | `application/pdf` | Phase 5 `HandwrittenDocumentRenderer` (custom `.ttf` or ready-made font) |
| `html` | `text/html; charset=utf-8` | Standalone XSS-sanitized responsive HTML5/CSS/JS exporter |
| `markdown` | `text/markdown; charset=utf-8` | Deterministic Markdown converter (headings, math `$$`, tables, badges) |
| `txt` | `text/plain; charset=utf-8` | Clean structured plain-text converter |
| `png` | `image/png` or `application/zip` | Page image renderer with configurable DPI (`96`–`300`) |
| `svg` | `image/svg+xml` or `application/zip` | Scalable XML-validated vector SVG diagram exporter |

## API Endpoints (`/api/v1`)

- `GET /notes` — Lists user's generated notes documents for Studio selection
- `POST /exports/preview` — Returns live first-page base64 PNG preview or text/HTML/SVG preview
- `POST /exports` — Enqueues a persistent background export job (`202 Accepted`)
- `GET /exports` — Lists user exports (optionally filtered by `document_id`)
- `GET /exports/{export_id}` — Polls export progress, checksum, page count, and validation report
- `GET /exports/{export_id}/download` — Streams verified artifact bytes with `Content-Disposition`
- `DELETE /exports/{export_id}` — Deletes export record and removes private file from disk
- `POST /exports/cleanup` — Purges expired export files and marks records `expired`
- `POST /sources/{source_id}/exports` — Exports playlist notes (combined PDF or separate-lecture ZIP)
