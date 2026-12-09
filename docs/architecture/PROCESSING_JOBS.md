# Background Processing Jobs

## Architecture (`app/jobs/runner.py`)

`ProcessingJob` records persist in PostgreSQL (or SQLite in local dev) across page refreshes with:
- `job_type`: `transcript_acquire`, `subtitle_parse`, `audio_transcribe`
- `status`: `pending`, `fetching_metadata`, `acquiring_transcript`, `transcribing`, `completed`, `failed`
- `progress` (`0..100`), `attempts`, `max_attempts`, `dedup_key`, `execution_mode`, `error_code`, `error_message`, `completed_at`

## Safeguards

- **Duplicate Job Prevention**: Active jobs matching `dedup_key` reject concurrent duplicate requests with `409 Conflict`.
- **Retry Policy**: Only `ProviderTransientError` is retried up to `max_attempts`; permanent configuration, validation, or permission errors fail immediately without retry loops.
- **Interrupted Job Recovery**: On FastAPI startup (`lifespan`), `mark_interrupted_jobs_failed()` marks any jobs left active from a prior shutdown as `failed` (`interrupted_by_restart`) so users can retry via `POST /api/v1/jobs/{job_id}/retry`.

## Redis vs. Local Development Fallback

- When `REDIS_ENABLED=true` and Redis is reachable, jobs record `execution_mode="redis_assisted"`.
- When Redis is disabled or unavailable, jobs run asynchronously in-process via FastAPI `BackgroundTasks` with `execution_mode="in_process_fallback"`. In-process fallback does not survive process restarts; enable Redis and dedicated workers for durable production execution.

## API Endpoints

- `GET /api/v1/jobs?source_id=...&status=...`
- `GET /api/v1/jobs/{job_id}`
- `POST /api/v1/jobs/{job_id}/retry`
