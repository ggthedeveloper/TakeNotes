# Database Setup & PostgreSQL 16 Guide

## Schema Overview

TakeNotes uses SQLAlchemy 2.x ORM models in `backend/app/db/models/` and Alembic migrations in `backend/alembic/versions/`:

1. `0001_initial_schema` — `users`, `projects`, `ai_provider_configurations`
2. `43cb2a61c1a4` — `sources`, `lectures`, `transcripts`, `processing_jobs`
3. `212f493b0356` — `lecture_analyses`, `playlist_analyses`
4. `971be6220791` — `notes_documents`, `notes_document_versions`, `notes_generation_jobs`
5. `c9142f5a22a1` — `handwriting_profiles`, `handwriting_glyphs`, `handwriting_profile_versions`, `handwritten_renders`, `handwriting_jobs`
6. `650e0e99af6b` — `document_exports`

## Production PostgreSQL Enforcement

- When `APP_ENV=production`, `Settings._validate_production_security()` rejects `sqlite:` URLs at startup so the app never silently falls back to SQLite.
- PostgreSQL connections use `pool_size=5`, `max_overflow=10`, and `pool_pre_ping=True`.
- File-based SQLite in local dev/CI automatically configures `WAL` journaling, `timeout=30.0`, and `PRAGMA foreign_keys=ON`.

## Running Migrations on PostgreSQL 16

```bash
export DATABASE_URL="postgresql+psycopg://lecturenote:PASSWORD@localhost:5432/lecturenote_ai"
cd backend
.venv/bin/alembic upgrade head
.venv/bin/alembic check
```

> **Verification Note:** Because a live PostgreSQL 16 daemon is not installed in the current local environment, schema verification was executed against SQLite (`alembic upgrade head && alembic downgrade -1 && alembic upgrade head && alembic check`). Run the commands above against your target PostgreSQL 16 instance during staging cutover.
