# TakeNotes — Local Troubleshooting Guide

Use this reference to diagnose and fix errors reported by `./start.sh`.

## 1. Missing Python or Node.js

- **Error:** `Missing Python 3 ('python3' not found)` or `Missing Node.js or npm`
- **Fix:**
  - Install Python 3.12+ (via python.org or Homebrew) and ensure `python3` is in `PATH`.
  - Install Node.js 20+ (with `npm`) via nvm or nodejs.org and ensure `node` and `npm` are in `PATH`.

## 2. Missing Backend Virtual Environment (`backend/.venv`)

- **Error:** `Missing backend virtual environment` or `Backend dependencies are missing inside backend/.venv`
- **Fix:**

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## 3. Missing Frontend Dependencies (`frontend/node_modules`)

- **Error:** `Missing frontend dependencies`
- **Fix:**

```bash
cd frontend
npm install
```

## 4. Duplicate Launcher Already Running

- **Error:** `TakeNotes is already running (launcher PID ...)`
- **Fix:** Switch to the terminal already running `./start.sh` and press `Ctrl+C` to stop it cleanly before starting a new session.
- **If the earlier session crashed abruptly (`SIGKILL`):** Check whether any orphaned backend/frontend PID recorded in `.lecturenote_runtime/backend.pid` or `.lecturenote_runtime/frontend.pid` is still active (`ps -p <PID>`). `./start.sh` refuses to blindly kill unknown processes; stop only confirmed stale LectureNote PIDs manually (`kill <PID>`) and re-run `./start.sh`.

## 5. Port Already Occupied (`8000` or `5173`)

- **Error:** `Backend port 8000 is already occupied` or `Frontend port 5173 is already occupied`
- **Inspect what owns the port:**

```bash
lsof -nP -iTCP:8000 -sTCP:LISTEN
lsof -nP -iTCP:5173 -sTCP:LISTEN
```

- **Fix:** Stop the process currently listening on that port cleanly, or run `./start.sh` with alternate ports for testing:

```bash
LECTURENOTE_BACKEND_PORT=8001 LECTURENOTE_FRONTEND_PORT=5174 ./start.sh
```

## 6. Invalid Environment Configuration (`.env`)

- **Error:** `Invalid environment configuration (.env): ...`
- **Common Causes:**
  - Setting `APP_ENV=production` locally without HTTPS URLs or strong `JWT_SECRET_KEY`.
  - Copying `.env.example` directly when PostgreSQL/Redis are not running locally (`DATABASE_URL=postgresql+psycopg://...` or `REDIS_ENABLED=true`).
- **Fix (Zero-Cost Local Mode):** Remove `.env` (defaults use SQLite `lecturenote_dev.db`, `REDIS_ENABLED=false`, `AI_DEFAULT_PROVIDER=mock`), or set in `.env`:

```env
APP_ENV=development
DATABASE_URL=sqlite:///./lecturenote_dev.db
REDIS_ENABLED=false
AI_DEFAULT_PROVIDER=mock
TRANSCRIPTION_PROVIDER=mock
```

## 7. Database Connection Failure or Corrupted SQLite File

- **Error:** `Database connection check failed`
- **Checks:**
  1. Confirm `DATABASE_URL` points to SQLite locally (`sqlite:///./lecturenote_dev.db`), not an unreachable PostgreSQL server.
  2. Run a read-only SQLite integrity check:

```bash
cd backend
.venv/bin/python -m app.db.sqlite_backup verify lecturenote_dev.db
```

  3. If damaged, recover from your backup using [LOCAL_BACKUP_AND_RECOVERY_GUIDE.md](../user-guide/LOCAL_BACKUP_AND_RECOVERY_GUIDE.md).

## 8. Backend or Frontend Exited Unexpectedly / Health Timeout

- Inspect runtime logs without exposing secrets:
  - Backend log: `.lecturenote_runtime/logs/backend.log`
  - Frontend log: `.lecturenote_runtime/logs/frontend.log`
- Check health endpoints manually if FastAPI started:
  - `curl -s http://127.0.0.1:8000/api/v1/health`
  - `curl -s http://127.0.0.1:8000/api/v1/health/database`

## 9. Google Chrome Did Not Open Automatically

- **Warning:** `Google Chrome was not found` or `Could not launch Chrome automatically`
- **Fix:** Startup still succeeds. Open `http://localhost:5173` manually in your browser.
