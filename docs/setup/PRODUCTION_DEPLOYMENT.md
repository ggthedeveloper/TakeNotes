# Production Deployment Guide

> **Deployment Policy:** Deployment manifests and templates are prepared in `infrastructure/deploy/` and `docker-compose.prod.yml`. Do **not** deploy publicly or expose credentials until a target environment and secrets store are configured and approved.

## Target Architecture Evaluation

| Tier | Recommended Targets | Repository Artifact |
|---|---|---|
| Frontend Static Hosting | Vercel / Cloudflare Pages / Nginx (`dist/`) | `infrastructure/deploy/vercel.json`, `infrastructure/docker/Dockerfile.frontend` |
| Backend API | Google Cloud Run / Render Web Service / Docker | `infrastructure/deploy/cloudrun-backend.yaml`, `infrastructure/deploy/render.yaml` |
| Maintenance Worker | Render Background Worker / Cloud Run Job | `backend/app/worker.py` (`python -m app.worker`) |
| Primary Database | Managed PostgreSQL 16 (RDS / Cloud SQL / Render PG) | Alembic migrations (`backend/alembic/`) |
| Coordination & Rate Limits | Managed Redis 7 / Memorystore | `REDIS_ENABLED=true`, `REDIS_URL` |
| Private Binary Storage | Encrypted persistent volume / private bucket sync | `UPLOAD_STORAGE_DIR`, `HANDWRITING_STORAGE_DIR`, `EXPORTS_STORAGE_DIR` |

## Required Pre-Deployment Checklist

1. Generate strong secrets (`python -c "import secrets; print(secrets.token_urlsafe(64))"`). Never commit `.env.production`.
2. Configure managed PostgreSQL 16 (`APP_ENV=production` rejects `sqlite:` URLs).
3. Configure HTTPS domains (`FRONTEND_URL`, `BACKEND_URL`, `CORS_ORIGINS`; `REQUIRE_HTTPS_IN_PRODUCTION=true`).
4. Apply database schema migrations before cutover:
   ```bash
   cd backend
   alembic upgrade head
   alembic check
   ```
5. Mount private non-public persistent storage for uploads, compiled personal `.ttf` fonts, and exported files (`/var/lib/lecturenote/storage/*`).
6. Schedule or run `python -m app.worker` continuously so expired exports are purged and interrupted jobs recover.

## Health, Liveness & Readiness Probes

- **Liveness:** `GET /api/v1/health` → HTTP `200` (`status: ok`) without blocking on downstream DB queries.
- **Readiness:** `GET /api/v1/health/ready` → Verifies DB (`SELECT 1`) **and** Redis (`PING` when `REDIS_ENABLED=true`), returning HTTP `503 Service Unavailable` when unhealthy.
- **Database Diagnostic:** `GET /api/v1/health/database` → Verifies SQLAlchemy pool & dialect connectivity.

## Logging, Backups & Rollback

- **Structured Logging:** Set `LOG_LEVEL=INFO` and `DEBUG=false`. `SecretRedactingFilter` automatically redacts JWT bearer tokens, API keys, and configured secret strings on app and Uvicorn handlers.
- **Backups:** Enable automated daily PostgreSQL PITR/snapshots and backup the persistent `storage/` volume synchronously so compiled handwriting fonts remain recoverable.
- **Rollback Procedure:**
  1. Re-route traffic to the previous immutable container tag / release.
  2. Only downgrade schema revisions if a reversible migration was added and verified (`alembic downgrade -1`); otherwise maintain forward-compatible migrations.
