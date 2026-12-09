# Notes Studio, Structured Editor, Concurrency & Versioning

Frontend workspace route: `/notes/:documentId` (`frontend/src/pages/NotesStudioPage.tsx`).

## Reading & Interactive Study (`NotesViewer.tsx`)

- **Navigation & Traceability:** Clickable Table of Contents anchors, section time ranges, and block-level timestamp chips.
- **Rich Block Rendering:** Specialized cards for definitions, equations (with LaTeX block, variable table, and deterministic verification badge), derivations, solved problems, comparison tables, Mermaid diagram specifications, professor observations, and interactive **Revision Flashcards** (`Reveal Answer` / `Hide Answer`).
- **Quick Study Panels:** Consolidated Formula Sheet and Glossary views.

## Structured Editing (`NotesEditor.tsx`)

- **Document & Section Controls:** Edit document title/overview, reorder sections up/down (auto-updating `sequence_number` and `table_of_contents`), add new sections, or delete sections.
- **Block Editing:** Add/edit/remove `paragraph`, `definition`, `equation`, `bullet_list`, and `professor_observation` blocks.
- **Debounced Autosave:** Automatically persists changes 1,500 ms after editing stops when enabled, or immediately via **Save Version** with an editable `change_summary`.
- **Re-Verification on Save:** Backend `PATCH /api/v1/notes/{document_id}` re-runs `verify_notes_document_math` and `evaluate_notes_coverage` before saving.

## Optimistic Concurrency & Immutable Version History

- Every `NotesDocument` carries a monotonic integer `version`, backed by immutable `NotesDocumentVersion` snapshots (`(document_id, version_number)` unique constraint).
- `PATCH /api/v1/notes/{document_id}` requires `expected_version`. A stale version raises `ConflictError` (`409 Conflict`), prompting the editor's **Version Conflict (409)** banner with a **Reload Latest Version** action.
- Users can inspect all versions (`GET /api/v1/notes/{document_id}/versions`) and restore any prior snapshot (`POST /api/v1/notes/{document_id}/restore`), creating a non-destructive new version.
