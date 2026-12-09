# Phase 5: Personalized Handwriting Engine Architecture

TakeNotes Phase 5 converts approved Phase 4 `LectureNotesDocument` outputs into multi-page handwritten educational documents using two modes:

1. **Mode A — Ready-Made Handwriting Library (`app/handwriting/registry.py`)**
2. **Mode B — My Handwriting Personalized Font Pipeline (`app/handwriting/templates.py`, `extractor.py`, `font_builder.py`)**

## License-Verified Ready-Made Fonts

All ready-made styles reside in `backend/app/handwriting/assets/fonts/` with verbatim license texts in `backend/app/handwriting/assets/fonts/licenses/`:

| `font_id` | Display Name | Category | File | License | Languages |
| --- | --- | --- | --- | --- | --- |
| `neat_student` | Neat Student (Patrick Hand) | `neat` | `PatrickHand-Regular.ttf` | SIL Open Font License 1.1 | `en` |
| `natural_classroom` | Natural Classroom (Handlee) | `classroom` | `Handlee-Regular.ttf` | SIL Open Font License 1.1 | `en` |
| `clean_cursive` | Clean Cursive (Satisfy) | `cursive` | `Satisfy-Regular.ttf` | Apache License 2.0 | `en` |
| `compact_handwriting` | Compact Handwriting (Indie Flower) | `compact` | `IndieFlower-Regular.ttf` | SIL Open Font License 1.1 | `en` |
| `organized_academic` | Organized Academic (Kalam) | `academic` | `Kalam-Regular.ttf` | SIL Open Font License 1.1 | `en`, `hi`, `hinglish` |
| `mathematical_notes` | Mathematical Notes (Coming Soon) | `mathematical` | `ComingSoon-Regular.ttf` | Apache License 2.0 | `en` |

## Security & Privacy

- All upload, preview, glyph, render, and PDF endpoints require JWT authentication and strict ownership verification (`403 Forbidden` on cross-user access).
- Uploaded sample scans, cropped glyph bitmaps, compiled `.ttf` binaries, and rendered pages/PDFs are stored outside public web directories under `HANDWRITING_STORAGE_DIR/<user_id>/...` with UUID filenames and canonical path-traversal guards.
- No user handwriting samples are sent to third-party APIs or external training pipelines.
- `DELETE /api/v1/handwriting/profiles/{profile_id}` deletes database records and permanently removes the profile's isolated storage directory.
