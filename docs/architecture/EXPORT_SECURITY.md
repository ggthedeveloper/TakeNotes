# Export Storage, Privacy & Security Controls (Phase 6)

## Private Storage Architecture

- Generated files are written under `EXPORTS_STORAGE_DIR` (configured via `Settings.EXPORTS_STORAGE_DIR`, outside any public or frontend static directory) inside per-user subdirectories (`<root>/<user_id>/exp_<uuid>.<ext>`).
- `DocumentExportResponse` never exposes server filesystem paths (`storage_path` is strictly excluded from Pydantic API serialization).
- `_resolve_private_path` resolves symlinks and enforces `target.is_relative_to(root)` to block directory-traversal attacks.

## Authorization & Rate Limiting

- **Ownership Enforcement**: All `/api/v1/exports*` and `/api/v1/notes` endpoints require a valid Bearer JWT and verify `resource.user_id == current_user.id`, returning `403 Forbidden` on cross-user access attempts (including `handwriting_profile_id` ownership verification).
- **Rate Limiting**: `POST /api/v1/exports` and `POST /api/v1/sources/{source_id}/exports` apply `enforce_export_rate_limit` (`EXPORT_RATE_LIMIT_REQUESTS` / `EXPORT_RATE_LIMIT_WINDOW_SECONDS`).
- **SHA-256 Checksum**: Computed on export completion (`DocumentExport.checksum`) so downloads and integrity checks are verifiable end-to-end.

## Expiration & Cleanup

- Each completed export receives `expires_at = completed_at + timedelta(hours=EXPORT_EXPIRATION_HOURS)` (default `72` hours).
- `GET /api/v1/exports/{id}/download` refuses expired exports (`400 Bad Request`) and updates status to `expired`.
- `POST /api/v1/exports/cleanup` unlinks expired artifact files from disk and marks rows `expired`.
- `DELETE /api/v1/exports/{id}` deletes both the DB row and its private file on disk.
- `mark_interrupted_jobs_failed` cleans up stale `pending` / `rendering_export` / `packaging_export` exports on process startup.
