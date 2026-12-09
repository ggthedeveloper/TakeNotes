# Upload Security, Validation & Data Retention

## Subtitle Upload Validation (`.srt` / `.vtt`)

- Enforces `MAX_SUBTITLE_UPLOAD_BYTES` (default 2 MB).
- Rejects NUL bytes and binary/executable magic headers (`MZ`, `\x7fELF`, `#!`, `%PDF-`, `PK\x03\x04`).
- Validates UTF-8 decoding and actual WebVTT (`WEBVTT` header) or SRT cue timestamp structure rather than trusting file extensions.
- Strips inline markup tags (`<...>`) during parsing.

## Authorized Audio Upload Validation

- Requires explicit `user_authorized=true` confirmation in `POST /api/v1/lectures/{lecture_id}/audio`.
- Enforces `MAX_AUDIO_UPLOAD_BYTES` (default 50 MB) and `MAX_AUDIO_DURATION_SECONDS` (default 7200s for WAV inspection).
- Inspects real magic bytes (`ID3`/MPEG sync, `RIFF....WAVE`, `ftyp`, `OggS`, `\x1a\x45\xdf\xa3`, `fLaC`) rather than trusting filename extension or MIME header.
- Sanitizes filenames (`sanitize_filename`) and stores files under `UPLOAD_STORAGE_DIR` (outside web root) using unpredictable `uuid4().hex` filenames with `0o600` permissions. Uploaded files are never executed.

## Data Retention & Deletion

- `DELETE /api/v1/sources/{source_id}` removes any stored audio files inside `UPLOAD_STORAGE_DIR` via `safe_delete_stored_file()` (with path-traversal boundary checks) and cascades deletion of `sources`, `lectures`, `transcripts`, `transcript_segments`, and `processing_jobs`.
- Uploaded transcript text and `YOUTUBE_API_KEY` are never intentionally logged; `SecretRedactingFilter` scrubs `key=`, `Bearer `, `sk-`, and `AIza` patterns from all rendered log messages including `httpx` client logs.
