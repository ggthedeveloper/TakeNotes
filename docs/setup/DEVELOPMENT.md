# Development Guide

## Local Setup

1. Copy `.env.example` to `.env` at the repository root and adjust values as needed.
2. Start PostgreSQL and Redis (or leave `REDIS_ENABLED=false` and use `DATABASE_URL=sqlite:///./lecturenote_dev.db` for lightweight local development).

### Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

## Docker Setup

```bash
cp .env.example .env
docker compose up --build
```

- `postgres` and `redis` bind strictly to `127.0.0.1` on the Docker host and pass health checks before `backend` starts.
- `backend` mounts persistent `/app/storage` volume and executes `alembic upgrade head` before starting `uvicorn`.
- `worker` runs `python -m app.worker --interval-seconds 300` sharing `/app/storage`.
- `frontend` builds the production Vite bundle and serves it via Nginx with security headers and SPA fallback routing.
- Container checks bind strictly to localhost (`127.0.0.1`) without exposing private credentials.

## Code Quality & Linting

### Backend
```bash
cd backend
.venv/bin/ruff check app tests
.venv/bin/pytest -v
```

### Frontend
```bash
cd frontend
npm run lint
npm run format:check
npm test
npm run build
```

## Contribution Conventions

- Keep database ORM models (`app/db/models/`) strictly separated from Pydantic API schemas (`app/schemas/`).
- Never commit `.env` files, API keys, or local `.db` artifacts.
- Keep React components free of raw `fetch` or business logic; use `src/services/` and `src/hooks/`.
- Any new AI provider must implement the abstract interfaces in `app/providers/interfaces/base.py` and register via `ProviderRegistry` without altering core business services.
