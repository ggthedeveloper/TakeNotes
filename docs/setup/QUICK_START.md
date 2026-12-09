# TakeNotes — Quick Start (Local macOS)

Start TakeNotes locally in one command at **₹0 cost**, without Docker, PostgreSQL, Redis, or external API accounts.

## Prerequisites

- **macOS** with Terminal
- **Python 3.12+** (tested on `3.13.3`) with `backend/.venv` already created
- **Node.js 20+** and **npm** with `frontend/node_modules` already installed
- **Google Chrome** (recommended; if missing, `./start.sh` prints the local URL instead of failing)

## One-Command Startup

From the project root (the repository root):

```bash
./start.sh
```

What `./start.sh` does automatically:

1. Prevents duplicate launcher instances via `.lecturenote_runtime/launcher.lock`.
2. Verifies Python, Node.js, `backend/.venv`, and `frontend/node_modules` (without modifying or reinstalling dependencies).
3. Validates environment configuration and checks database connectivity without printing secrets or overwriting existing data.
4. Initializes Alembic schema migrations **only if** the local SQLite file does not exist or has uninitialized tables — preserving existing `backend/lecturenote_dev.db` data untouched.
5. Verifies ports `8000` (FastAPI) and `5173` (Vite) are free.
6. Starts FastAPI and waits for `/api/v1/health` and `/api/v1/health/database` (`"database": "connected"`).
7. Starts Vite and waits for `http://127.0.0.1:5173/` readiness.
8. Opens Google Chrome at `http://localhost:5173` and prints URLs and log locations.

## Local URLs & Modes

- **Application UI (Chrome):** `http://localhost:5173`
- **Backend REST API:** `http://localhost:8000/api/v1`
- **API Documentation (Swagger):** `http://localhost:8000/docs`
- **Health Checks:** `http://localhost:8000/api/v1/health` and `http://localhost:8000/api/v1/health/database`
- **Database:** `backend/lecturenote_dev.db` (SQLite WAL mode)
- **Default AI Mode:** `mock` (local deterministic analysis and notes engine unless external keys are explicitly configured)

## Stopping Cleanly

Press **`Ctrl+C`** in the terminal where `./start.sh` is running.

The launcher stops only the Vite and FastAPI processes it started, removes temporary `.pid` and lock files inside `.lecturenote_runtime/`, checkpoints/closes cleanly, and preserves `backend/lecturenote_dev.db` and `backend/storage/`.

## Helpful Environment Overrides

- Skip auto-opening Chrome: `LECTURENOTE_NO_BROWSER=1 ./start.sh`
- Inspect logs during runtime or after errors:
  - `.lecturenote_runtime/logs/backend.log`
  - `.lecturenote_runtime/logs/frontend.log`

## Next Steps

- [UPDATE_AND_RESTART.md](./UPDATE_AND_RESTART.md) — Updating code/dependencies safely and restarting without losing notes or accounts
- [TROUBLESHOOTING.md](./TROUBLESHOOTING.md) — Resolving port conflicts, missing dependencies, config errors, and DB issues
- [LOCAL_BACKUP_AND_RECOVERY_GUIDE.md](../user-guide/LOCAL_BACKUP_AND_RECOVERY_GUIDE.md) — Atomic WAL-consistent SQLite backups and recovery
