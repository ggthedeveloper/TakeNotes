# Redis 7 & Background Worker Operations

## Job Coordination Architecture

TakeNotes tracks background tasks durably in SQL databases (`processing_jobs`, `notes_generation_jobs`, `handwriting_jobs`, `document_exports`) so status, attempts, errors, and deduplication keys survive worker crashes without dropping state.

When `REDIS_ENABLED=true`:
1. `AuthRateLimiter` enforces atomic sliding-window counters in Redis (`ratelimit:...`), falling back cleanly to bounded in-memory queues if Redis disconnects transiently.
2. `MetadataCache` stores YouTube API metadata in Redis with `YOUTUBE_CACHE_TTL_SECONDS` TTL.
3. `JobRunner._execution_mode()` records `redis_assisted` when Redis responds to `PING`, or `in_process_fallback` otherwise.
4. `GET /api/v1/health/ready` checks Redis `PING` and reports `503 Service Unavailable` when `REDIS_ENABLED=true` and Redis is unreachable.

## Standalone Maintenance Worker (`app.worker`)

Run either as a daemon alongside the API server or as a scheduled one-shot job:

```bash
cd backend
# One-shot check + stale job recovery + expired export cleanup
python -m app.worker --once

# Continuous daemon (default 300s interval, clean SIGTERM/SIGINT exit)
python -m app.worker --interval-seconds 300
```

Startup lifecycle (`lifespan` in `app/main.py`) also calls `mark_interrupted_jobs_failed` so jobs left mid-flight (`pending`, `rendering_export`, `packaging_export`, etc.) after a hard container restart are transitioned cleanly to `failed` with `interrupted_by_restart` for user retry.

> **Verification Note:** Unreachable-Redis `503` readiness degradation, job deduplication, transient retries, startup recovery, and worker cleanup were verified in tests; live external Redis 7 container runtime remains `NOT VERIFIED` until executed under Docker Compose or managed Redis.
