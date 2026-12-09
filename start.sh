#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"
FRONTEND_DIR="$ROOT_DIR/frontend"

RUNTIME_DIR="${LECTURENOTE_RUNTIME_DIR:-$ROOT_DIR/.lecturenote_runtime}"
LOG_DIR="$RUNTIME_DIR/logs"
LOCK_DIR="$RUNTIME_DIR/launcher.lock"
LAUNCHER_PID_FILE="$RUNTIME_DIR/launcher.pid"
BACKEND_PID_FILE="$RUNTIME_DIR/backend.pid"
FRONTEND_PID_FILE="$RUNTIME_DIR/frontend.pid"

BACKEND_HOST="${LECTURENOTE_BACKEND_HOST:-127.0.0.1}"
BACKEND_PORT="${LECTURENOTE_BACKEND_PORT:-8000}"
FRONTEND_HOST="${LECTURENOTE_FRONTEND_HOST:-127.0.0.1}"
FRONTEND_PORT="${LECTURENOTE_FRONTEND_PORT:-5173}"
STARTUP_TIMEOUT_SEC="${LECTURENOTE_STARTUP_TIMEOUT:-30}"

PYTHON_SYS_BIN="${LECTURENOTE_PYTHON_BIN:-python3}"
NODE_BIN="${LECTURENOTE_NODE_BIN:-node}"
NPM_BIN="${LECTURENOTE_NPM_BIN:-npm}"
BACKEND_VENV_PY="${LECTURENOTE_BACKEND_VENV_PY:-$BACKEND_DIR/.venv/bin/python}"
BACKEND_ALEMBIC_BIN="${LECTURENOTE_BACKEND_ALEMBIC_BIN:-$BACKEND_DIR/.venv/bin/alembic}"
FRONTEND_NODE_MODULES="${LECTURENOTE_FRONTEND_NODE_MODULES:-$FRONTEND_DIR/node_modules}"
FRONTEND_VITE_BIN="${LECTURENOTE_FRONTEND_VITE_BIN:-$FRONTEND_DIR/node_modules/.bin/vite}"
CHROME_APP_PATH="${LECTURENOTE_CHROME_APP:-/Applications/Google Chrome.app}"
NO_BROWSER="${LECTURENOTE_NO_BROWSER:-0}"

BACKEND_PID=""
FRONTEND_PID=""
LOCK_ACQUIRED=0
SHUTTING_DOWN=0

log_info() {
  printf '[INFO] %s\n' "$1"
}

log_ok() {
  printf '[OK] %s\n' "$1"
}

log_warn() {
  printf '[WARN] %s\n' "$1"
}

log_err() {
  printf '[ERROR] %s\n' "$1" >&2
}

is_pid_alive() {
  local pid="$1"
  [[ -n "$pid" && "$pid" =~ ^[0-9]+$ ]] && kill -0 "$pid" 2>/dev/null
}

is_port_occupied() {
  local port="$1"
  if command -v lsof >/dev/null 2>&1; then
    lsof -nP -iTCP:"$port" -sTCP:LISTEN >/dev/null 2>&1
    return $?
  fi
  "$PYTHON_SYS_BIN" -c '
import socket, sys
s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
try:
    s.bind(("127.0.0.1", int(sys.argv[1])))
    sys.exit(1)
except OSError:
    sys.exit(0)
finally:
    s.close()
' "$port" >/dev/null 2>&1
}

describe_port_owner() {
  local port="$1"
  if command -v lsof >/dev/null 2>&1; then
    lsof -nP -iTCP:"$port" -sTCP:LISTEN 2>/dev/null | awk 'NR==2 {print $1 " (PID " $2 ")"}'
  else
    printf 'another process'
  fi
}

stop_launched_pid() {
  local pid="$1"
  local label="$2"
  if ! is_pid_alive "$pid"; then
    return 0
  fi

  if command -v pkill >/dev/null 2>&1; then
    pkill -TERM -P "$pid" >/dev/null 2>&1 || true
  fi
  kill -TERM "$pid" >/dev/null 2>&1 || true

  local checks=0
  while is_pid_alive "$pid" && [[ "$checks" -lt 25 ]]; do
    sleep 0.2
    checks=$((checks + 1))
  done

  if is_pid_alive "$pid"; then
    if command -v pkill >/dev/null 2>&1; then
      pkill -KILL -P "$pid" >/dev/null 2>&1 || true
    fi
    kill -KILL "$pid" >/dev/null 2>&1 || true
    log_warn "$label (PID $pid) did not exit after SIGTERM and was stopped forcefully."
  else
    log_ok "Stopped $label (PID $pid)."
  fi
}

cleanup_runtime_files() {
  rm -f "$FRONTEND_PID_FILE" "$BACKEND_PID_FILE" "$LAUNCHER_PID_FILE"
  rm -f "$LOCK_DIR/pid"
  rmdir "$LOCK_DIR" >/dev/null 2>&1 || rm -rf "$LOCK_DIR"
}

shutdown_handler() {
  local exit_code="$1"
  if [[ "$SHUTTING_DOWN" -eq 1 ]]; then
    return 0
  fi
  SHUTTING_DOWN=1

  if [[ "$LOCK_ACQUIRED" -eq 1 ]]; then
    if [[ -n "$FRONTEND_PID" || -n "$BACKEND_PID" ]]; then
      printf '\n'
      log_info "Shutting down TakeNotes local services..."
      stop_launched_pid "$FRONTEND_PID" "Vite frontend"
      stop_launched_pid "$BACKEND_PID" "FastAPI backend"
      cleanup_runtime_files
      log_ok "Shutdown complete. SQLite database and user files were preserved."
    else
      cleanup_runtime_files
    fi
  fi
  exit "$exit_code"
}

on_signal() {
  shutdown_handler 0
}

on_exit() {
  local status=$?
  if [[ "$SHUTTING_DOWN" -eq 0 && "$LOCK_ACQUIRED" -eq 1 ]]; then
    shutdown_handler "$status"
  fi
}

acquire_launcher_lock() {
  mkdir -p "$LOG_DIR"
  if mkdir "$LOCK_DIR" 2>/dev/null; then
    printf '%s\n' "$$" > "$LOCK_DIR/pid"
    printf '%s\n' "$$" > "$LAUNCHER_PID_FILE"
    LOCK_ACQUIRED=1
    trap on_signal INT TERM
    trap on_exit EXIT
    return 0
  fi

  # Lock exists: wait briefly in case a concurrent launcher is still writing pid file.
  local existing_pid=""
  for _ in 1 2 3; do
    if [[ -f "$LOCK_DIR/pid" ]]; then
      existing_pid="$(tr -d '[:space:]' < "$LOCK_DIR/pid" 2>/dev/null || true)"
      break
    elif [[ -f "$LAUNCHER_PID_FILE" ]]; then
      existing_pid="$(tr -d '[:space:]' < "$LAUNCHER_PID_FILE" 2>/dev/null || true)"
      break
    fi
    sleep 0.1
  done

  if is_pid_alive "$existing_pid"; then
    log_err "TakeNotes is already running (launcher PID $existing_pid). Stop it with Ctrl+C in its terminal before starting a new instance."
    exit 1
  fi

  # Stale lock check: ensure no orphaned PIDs recorded by an interrupted launcher are still alive.
  local old_backend_pid=""
  local old_frontend_pid=""
  [[ -f "$BACKEND_PID_FILE" ]] && old_backend_pid="$(tr -d '[:space:]' < "$BACKEND_PID_FILE" 2>/dev/null || true)"
  [[ -f "$FRONTEND_PID_FILE" ]] && old_frontend_pid="$(tr -d '[:space:]' < "$FRONTEND_PID_FILE" 2>/dev/null || true)"

  if is_pid_alive "$old_backend_pid"; then
    log_err "A previous backend process from an interrupted session is still running (PID $old_backend_pid). Stop it manually and retry."
    exit 1
  fi
  if is_pid_alive "$old_frontend_pid"; then
    log_err "A previous frontend process from an interrupted session is still running (PID $old_frontend_pid). Stop it manually and retry."
    exit 1
  fi

  log_warn "Cleaning up stale launcher lock left by an interrupted session..."
  rm -rf "$LOCK_DIR"
  rm -f "$LAUNCHER_PID_FILE" "$BACKEND_PID_FILE" "$FRONTEND_PID_FILE"

  if mkdir "$LOCK_DIR" 2>/dev/null; then
    printf '%s\n' "$$" > "$LOCK_DIR/pid"
    printf '%s\n' "$$" > "$LAUNCHER_PID_FILE"
    LOCK_ACQUIRED=1
    trap on_signal INT TERM
    trap on_exit EXIT
    return 0
  fi

  log_err "Another TakeNotes launcher is currently starting. Please try again in a moment."
  exit 1
}

check_command_exists() {
  local target="$1"
  if [[ "$target" == */* ]]; then
    [[ -x "$target" ]]
  else
    command -v "$target" >/dev/null 2>&1
  fi
}

check_dependencies() {
  log_info "Checking local prerequisites..."

  if ! check_command_exists "$PYTHON_SYS_BIN"; then
    log_err "Missing Python 3 ('$PYTHON_SYS_BIN' not found). Install Python 3.12+ and re-run ./start.sh."
    exit 1
  fi

  if ! check_command_exists "$NODE_BIN" || ! check_command_exists "$NPM_BIN"; then
    log_err "Missing Node.js or npm ('$NODE_BIN' / '$NPM_BIN' not found). Install Node.js 20+ (LTS) and re-run ./start.sh."
    exit 1
  fi

  if [[ ! -x "$BACKEND_VENV_PY" ]]; then
    log_err "Missing backend virtual environment at: $BACKEND_DIR/.venv"
    log_err "Create it manually without modifying user data:"
    log_err "  cd \"$BACKEND_DIR\" && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt"
    exit 1
  fi

  if ! (cd "$BACKEND_DIR" && PYTHONPATH="$BACKEND_DIR" "$BACKEND_VENV_PY" -c "import fastapi, uvicorn, sqlalchemy, alembic" >/dev/null 2>&1); then
    log_err "Backend dependencies are missing inside $BACKEND_DIR/.venv."
    log_err "Install them manually with:"
    log_err "  cd \"$BACKEND_DIR\" && .venv/bin/pip install -r requirements.txt"
    exit 1
  fi

  if [[ ! -d "$FRONTEND_NODE_MODULES" ]] || [[ ! -x "$FRONTEND_VITE_BIN" ]]; then
    log_err "Missing frontend dependencies at: $FRONTEND_NODE_MODULES"
    log_err "Install them manually with:"
    log_err "  cd \"$FRONTEND_DIR\" && npm install"
    exit 1
  fi

  if ! command -v curl >/dev/null 2>&1; then
    log_err "Missing required system tool 'curl' for health checks."
    exit 1
  fi

  log_ok "Dependencies and virtual environment verified."
}

validate_environment_and_db() {
  log_info "Validating environment configuration and SQLite connectivity..."

  local env_report=""
  local rc=0
  set +e
  env_report="$(cd "$BACKEND_DIR" && PYTHONPATH="$BACKEND_DIR" "$BACKEND_VENV_PY" - 2>&1 <<'PY'
import json
import sys
from pathlib import Path
from urllib.parse import urlsplit
from pydantic import ValidationError
from sqlalchemy import inspect, text

from app.core.config import Settings

try:
    settings = Settings()
except ValidationError as exc:
    issues = []
    for err in exc.errors():
        loc = ".".join(str(x) for x in err.get("loc", [])) or "config"
        msg = err.get("msg", "invalid value")
        issues.append(f"{loc}: {msg}")
    print("INVALID_CONFIG:" + "; ".join(issues), file=sys.stderr)
    sys.exit(2)
except Exception as exc:
    print(f"INVALID_CONFIG: {type(exc).__name__}", file=sys.stderr)
    sys.exit(2)

from app.db.session import build_engine

db_url = settings.DATABASE_URL.strip()
if db_url.startswith("sqlite"):
    db_display = db_url
    sqlite_path_part = db_url.replace("sqlite:///", "", 1)
    needs_migration = False
    if sqlite_path_part and sqlite_path_part != ":memory:":
        db_file = Path(sqlite_path_part)
        if not db_file.is_absolute():
            db_file = (Path.cwd() / db_file).resolve()
        if not db_file.exists() or db_file.stat().st_size == 0:
            needs_migration = True
        else:
            eng = build_engine(db_url)
            try:
                insp = inspect(eng)
                tables = set(insp.get_table_names())
                if "alembic_version" not in tables or "users" not in tables:
                    needs_migration = True
                else:
                    from alembic.config import Config as AlembicConfig
                    from alembic.script import ScriptDirectory
                    alembic_cfg = AlembicConfig("alembic.ini")
                    head_rev = ScriptDirectory.from_config(alembic_cfg).get_current_head()
                    with eng.connect() as rev_conn:
                        curr_rows = rev_conn.execute(text("SELECT version_num FROM alembic_version")).fetchall()
                    curr_revs = {r[0] for r in curr_rows}
                    if head_rev and head_rev not in curr_revs:
                        needs_migration = True
            finally:
                eng.dispose()
else:
    parsed = urlsplit(db_url)
    host_part = parsed.hostname or "unknown-host"
    port_part = f":{parsed.port}" if parsed.port else ""
    db_display = f"{parsed.scheme}://{host_part}{port_part}{parsed.path}"
    needs_migration = False

eng_check = build_engine(db_url)
try:
    with eng_check.connect() as conn:
        conn.execute(text("SELECT 1"))
except Exception as exc:
    print(f"DB_CONNECT_FAILED:{type(exc).__name__} ({db_display})", file=sys.stderr)
    sys.exit(3)
finally:
    eng_check.dispose()

print(json.dumps({
    "app_env": settings.APP_ENV,
    "db_display": db_display,
    "ai_provider": settings.AI_DEFAULT_PROVIDER,
    "transcription_provider": settings.TRANSCRIPTION_PROVIDER,
    "redis_enabled": settings.REDIS_ENABLED,
    "needs_migration": needs_migration,
}))
PY
)"
  rc=$?
  set -e

  if [[ "$rc" -ne 0 ]]; then
    if [[ "$env_report" == INVALID_CONFIG:* ]]; then
      log_err "Invalid environment configuration (.env): ${env_report#INVALID_CONFIG:}"
      log_err "Fix the invalid setting(s) in your .env file or environment variables and retry."
      exit 1
    elif [[ "$env_report" == DB_CONNECT_FAILED:* ]]; then
      log_err "Database connection check failed: ${env_report#DB_CONNECT_FAILED:}"
      log_err "Verify DATABASE_URL in .env (for zero-cost local SQLite, unset DATABASE_URL or use sqlite:///./lecturenote_dev.db)."
      exit 1
    else
      log_err "Configuration validation failed (exit $rc). Check .env syntax without exposing secrets."
      exit 1
    fi
  fi

  ENV_SUMMARY_JSON="$env_report"
  local needs_migration
  needs_migration="$("$BACKEND_VENV_PY" -c 'import json, sys; print("1" if json.loads(sys.argv[1])["needs_migration"] else "0")' "$ENV_SUMMARY_JSON")"

  if [[ "$needs_migration" == "1" ]]; then
    if [[ ! -x "$BACKEND_ALEMBIC_BIN" ]]; then
      log_err "Database requires initialization, but alembic binary was not found at $BACKEND_ALEMBIC_BIN."
      exit 1
    fi
    log_info "Initializing database schema with Alembic migrations..."
    if ! (cd "$BACKEND_DIR" && PYTHONPATH="$BACKEND_DIR" "$BACKEND_ALEMBIC_BIN" upgrade head >> "$LOG_DIR/backend.log" 2>&1); then
      log_err "Database schema migration failed. Inspect $LOG_DIR/backend.log for details."
      exit 1
    fi
  fi

  log_ok "Environment configuration and database verified."
}

check_ports_free() {
  if is_port_occupied "$BACKEND_PORT"; then
    local owner
    owner="$(describe_port_owner "$BACKEND_PORT")"
    log_err "Backend port $BACKEND_PORT is already occupied by $owner."
    log_err "Stop the existing service on port $BACKEND_PORT before running ./start.sh."
    exit 1
  fi
  if is_port_occupied "$FRONTEND_PORT"; then
    local owner
    owner="$(describe_port_owner "$FRONTEND_PORT")"
    log_err "Frontend port $FRONTEND_PORT is already occupied by $owner."
    log_err "Stop the existing service on port $FRONTEND_PORT before running ./start.sh."
    exit 1
  fi
}

start_backend_and_wait() {
  log_info "Starting FastAPI backend on http://$BACKEND_HOST:$BACKEND_PORT ..."
  : > "$LOG_DIR/backend.log"

  (
    cd "$BACKEND_DIR"
    export PYTHONPATH="$BACKEND_DIR"
    if [[ "$FRONTEND_PORT" != "5173" && -z "${CORS_ORIGINS:-}" ]]; then
      export CORS_ORIGINS="http://localhost:${FRONTEND_PORT},http://127.0.0.1:${FRONTEND_PORT},http://localhost:5173,http://127.0.0.1:5173"
    fi
    exec "$BACKEND_VENV_PY" -m uvicorn app.main:app --host "$BACKEND_HOST" --port "$BACKEND_PORT"
  ) >> "$LOG_DIR/backend.log" 2>&1 &
  BACKEND_PID=$!
  printf '%s\n' "$BACKEND_PID" > "$BACKEND_PID_FILE"

  local health_url="http://${BACKEND_HOST}:${BACKEND_PORT}/api/v1/health"
  local db_health_url="http://${BACKEND_HOST}:${BACKEND_PORT}/api/v1/health/database"

  local elapsed_ticks=0
  local max_ticks=$((STARTUP_TIMEOUT_SEC * 2))
  while [[ "$elapsed_ticks" -lt "$max_ticks" ]]; do
    if ! is_pid_alive "$BACKEND_PID"; then
      log_err "FastAPI backend exited unexpectedly during startup."
      log_err "Recent backend log ($LOG_DIR/backend.log):"
      tail -n 20 "$LOG_DIR/backend.log" >&2 || true
      BACKEND_PID=""
      exit 1
    fi

    if curl -fsS --max-time 2 "$health_url" >/dev/null 2>&1; then
      local db_json=""
      if db_json="$(curl -fsS --max-time 2 "$db_health_url" 2>/dev/null)"; then
        if printf '%s' "$db_json" | "$BACKEND_VENV_PY" -c 'import json,sys; d=json.load(sys.stdin); sys.exit(0 if d.get("status")=="ok" and d.get("database")=="connected" else 1)' >/dev/null 2>&1; then
          log_ok "FastAPI backend and database health check passed."
          return 0
        fi
      fi
    fi

    sleep 0.5
    elapsed_ticks=$((elapsed_ticks + 1))
  done

  log_err "FastAPI backend did not become healthy within ${STARTUP_TIMEOUT_SEC}s."
  log_err "Recent backend log ($LOG_DIR/backend.log):"
  tail -n 20 "$LOG_DIR/backend.log" >&2 || true
  exit 1
}

start_frontend_and_wait() {
  log_info "Starting Vite frontend on http://$FRONTEND_HOST:$FRONTEND_PORT ..."
  : > "$LOG_DIR/frontend.log"

  local api_url="http://localhost:${BACKEND_PORT}/api/v1"
  (
    cd "$FRONTEND_DIR"
    if [[ -z "${VITE_API_BASE_URL:-}" ]]; then
      export VITE_API_BASE_URL="$api_url"
    fi
    exec "$FRONTEND_VITE_BIN" --host "$FRONTEND_HOST" --port "$FRONTEND_PORT" --strictPort
  ) >> "$LOG_DIR/frontend.log" 2>&1 &
  FRONTEND_PID=$!
  printf '%s\n' "$FRONTEND_PID" > "$FRONTEND_PID_FILE"

  local frontend_probe_url="http://${FRONTEND_HOST}:${FRONTEND_PORT}/"
  local elapsed_ticks=0
  local max_ticks=$((STARTUP_TIMEOUT_SEC * 2))
  while [[ "$elapsed_ticks" -lt "$max_ticks" ]]; do
    if ! is_pid_alive "$FRONTEND_PID"; then
      log_err "Vite frontend exited unexpectedly during startup."
      log_err "Recent frontend log ($LOG_DIR/frontend.log):"
      tail -n 20 "$LOG_DIR/frontend.log" >&2 || true
      FRONTEND_PID=""
      exit 1
    fi

    if curl -fsS --max-time 2 "$frontend_probe_url" >/dev/null 2>&1; then
      log_ok "Vite frontend is ready."
      return 0
    fi

    sleep 0.5
    elapsed_ticks=$((elapsed_ticks + 1))
  done

  log_err "Vite frontend did not respond within ${STARTUP_TIMEOUT_SEC}s."
  log_err "Recent frontend log ($LOG_DIR/frontend.log):"
  tail -n 20 "$LOG_DIR/frontend.log" >&2 || true
  exit 1
}

open_chrome_browser() {
  local app_url="http://localhost:${FRONTEND_PORT}"
  if [[ "$NO_BROWSER" == "1" ]]; then
    log_info "Browser auto-open skipped (LECTURENOTE_NO_BROWSER=1). Open: $app_url"
    return 0
  fi

  if [[ -d "$CHROME_APP_PATH" ]] && command -v open >/dev/null 2>&1; then
    if open -a "$CHROME_APP_PATH" "$app_url" >/dev/null 2>&1; then
      log_ok "Opened TakeNotes in Google Chrome: $app_url"
    else
      log_warn "Could not launch Chrome automatically. Open this URL manually: $app_url"
    fi
  else
    log_warn "Google Chrome was not found at '$CHROME_APP_PATH'. Open this URL manually: $app_url"
  fi
}

print_startup_banner() {
  local app_env db_display ai_provider tx_provider redis_enabled ai_note
  app_env="$("$BACKEND_VENV_PY" -c 'import json,sys; print(json.loads(sys.argv[1])["app_env"])' "$ENV_SUMMARY_JSON")"
  db_display="$("$BACKEND_VENV_PY" -c 'import json,sys; print(json.loads(sys.argv[1])["db_display"])' "$ENV_SUMMARY_JSON")"
  ai_provider="$("$BACKEND_VENV_PY" -c 'import json,sys; print(json.loads(sys.argv[1])["ai_provider"])' "$ENV_SUMMARY_JSON")"
  tx_provider="$("$BACKEND_VENV_PY" -c 'import json,sys; print(json.loads(sys.argv[1])["transcription_provider"])' "$ENV_SUMMARY_JSON")"
  redis_enabled="$("$BACKEND_VENV_PY" -c 'import json,sys; print(json.loads(sys.argv[1])["redis_enabled"])' "$ENV_SUMMARY_JSON")"

  if [[ "$ai_provider" == "mock" ]]; then
    ai_note="mock (local deterministic mode — not live external AI)"
  else
    ai_note="$ai_provider"
  fi

  printf '\n'
  printf '============================================================\n'
  printf ' TakeNotes is ready at http://127.0.0.1:%s\n' "$FRONTEND_PORT"
  printf '============================================================\n'
  printf ' App URL (Chrome):   http://localhost:%s\n' "$FRONTEND_PORT"
  printf ' Backend API:        http://localhost:%s/api/v1\n' "$BACKEND_PORT"
  printf ' API Docs (Swagger): http://localhost:%s/docs\n' "$BACKEND_PORT"
  printf ' Health Endpoints:   /api/v1/health | /api/v1/health/database\n'
  printf ' Environment:        %s (Redis enabled: %s)\n' "$app_env" "$redis_enabled"
  printf ' Database:           %s\n' "$db_display"
  printf ' AI / Transcript:    %s / %s\n' "$ai_note" "$tx_provider"
  printf ' Backend Log:        %s\n' "$LOG_DIR/backend.log"
  printf ' Frontend Log:       %s\n' "$LOG_DIR/frontend.log"
  printf '%s\n' '------------------------------------------------------------'
  printf '%s\n' ' Press Ctrl+C to stop both servers and preserve all data.'
  printf '%s\n' '============================================================'
  printf '\n'
}

main() {
  log_info "Starting TakeNotes..."
  acquire_launcher_lock
  check_dependencies
  validate_environment_and_db
  check_ports_free
  start_backend_and_wait
  start_frontend_and_wait
  open_chrome_browser
  print_startup_banner

  while is_pid_alive "$BACKEND_PID" && is_pid_alive "$FRONTEND_PID"; do
    sleep 2 &
    wait $! || true
  done

  if [[ "$SHUTTING_DOWN" -eq 0 ]]; then
    if ! is_pid_alive "$BACKEND_PID"; then
      log_err "FastAPI backend process stopped unexpectedly. Check $LOG_DIR/backend.log"
      BACKEND_PID=""
    fi
    if ! is_pid_alive "$FRONTEND_PID"; then
      log_err "Vite frontend process stopped unexpectedly. Check $LOG_DIR/frontend.log"
      FRONTEND_PID=""
    fi
    exit 1
  fi
}

main "$@"
