# Environment Variables Reference

Defined in `backend/app/core/config.py` and templated in `.env.example` and `.env.production.example`.

## Core & Security Settings

| Variable | Default (Dev) | Production Requirement | Description |
|---|---|---|---|
| `APP_ENV` | `development` | `production` | Controls strict security & DB checks (`development\|test\|staging\|production`) |
| `DEBUG` | `false` | `false` | Disables SQL/access debug logging |
| `FRONTEND_URL` | `http://localhost:5173` | `https://...` | Public frontend origin appended to CORS allowlist |
| `BACKEND_URL` | `http://localhost:8000` | `https://...` | Public backend origin |
| `CORS_ORIGINS` | `http://localhost:5173,...` | Explicit HTTPS origins | Comma-separated allowed origins (wildcard `*` rejected in staging/prod) |
| `REQUIRE_HTTPS_IN_PRODUCTION` | `true` | `true` | Rejects `http://` URLs in `production` unless explicitly overridden for private VPC ingress |
| `JWT_SECRET_KEY` | Dev placeholder | `>= 32` chars random | Validated at startup; placeholders fail fast in staging/production |
| `JWT_ALGORITHM` | `HS256` | `HS256\|HS384\|HS512` | Symmetric HMAC algorithm allowlist (`none` rejected) |
| `MAX_REQUEST_BODY_BYTES` | `62914560` (60 MiB) | `62914560` | Global `Content-Length` DoS guard (`413` above limit) |

## Database & Redis

| Variable | Default (Dev) | Description |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./lecturenote_dev.db` | PostgreSQL DSN required in production (`postgresql+psycopg://...`) |
| `REDIS_ENABLED` | `false` | Enables Redis rate limiting, metadata caching, and readiness checks |
| `REDIS_URL` | `redis://localhost:6379/0` | Redis connection URL |

## Storage, Rate Limits & Providers

- **Storage:** `UPLOAD_STORAGE_DIR`, `HANDWRITING_STORAGE_DIR`, `EXPORTS_STORAGE_DIR`, `EXPORT_EXPIRATION_HOURS` (`72` default), `MAX_SUBTITLE_UPLOAD_BYTES` (`2 MiB`), `MAX_AUDIO_UPLOAD_BYTES` (`50 MiB`), `MAX_HANDWRITING_SAMPLE_BYTES` (`20 MiB`).
- **Rate Limits:** `AUTH_RATE_LIMIT_*`, `INGESTION_RATE_LIMIT_*`, `EXPORT_RATE_LIMIT_*`.
- **External Keys (Server-only):** `YOUTUBE_API_KEY`, `GEMINI_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `OPENROUTER_API_KEY`, `OLLAMA_BASE_URL`, `AI_DEFAULT_PROVIDER`, `AI_DEFAULT_MODEL`, `TRANSCRIPTION_PROVIDER`.
- **Frontend Build Variable:** `VITE_API_BASE_URL`, `VITE_APP_NAME`.
