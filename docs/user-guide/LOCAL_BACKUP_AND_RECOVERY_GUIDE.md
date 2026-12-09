# TakeNotes — Local Backup & Recovery Guide

This guide covers safe, zero-cost local backup, integrity verification, and recovery for TakeNotes's SQLite database and private file storage on macOS.

## 1. Local Data Locations

When running locally with default settings (`backend/app/core/config.py`):

- **Primary SQLite database:** `backend/lecturenote_dev.db` (`DATABASE_URL=sqlite:///./lecturenote_dev.db`)
  - SQLite runs in WAL (`Write-Ahead Logging`) mode when active, which can produce sidecar files `lecturenote_dev.db-wal` and `lecturenote_dev.db-shm` alongside the `.db` file.
- **Private local file storage:** `backend/storage/`
  - Uploaded subtitles & audio: `backend/storage/uploads` (`UPLOAD_STORAGE_DIR`)
  - Personalized handwriting samples & compiled TTF fonts: `backend/storage/handwriting` (`HANDWRITING_STORAGE_DIR`)
  - Generated export artifacts (PDF, HTML, SVG, Markdown, TXT): `backend/storage/exports` (`EXPORTS_STORAGE_DIR`)

## 2. Why Raw `cp` Alone Is Unsafe While Running

If the FastAPI server is running or closed uncleanly while SQLite is in WAL mode, recent committed writes live inside `lecturenote_dev.db-wal` before checkpointing into `lecturenote_dev.db`. Copying only `lecturenote_dev.db` with `cp` risks creating an inconsistent or stale snapshot missing committed rows or breaking foreign keys.

Use TakeNotes's built-in WAL-consistent online backup utility ([sqlite_backup.py](../../backend/app/db/sqlite_backup.py)), which uses Python `sqlite3.Connection.backup()` to stream an atomic snapshot to a staging `.tmp` file, moves it atomically, and runs `PRAGMA integrity_check` and `PRAGMA foreign_key_check`.

## 3. Verifying Database Integrity (Read-Only)

Run before backups, before upgrades, or after unexpected shutdowns:

```bash
cd backend
.venv/bin/python -m app.db.sqlite_backup verify lecturenote_dev.db
```

Expected healthy output:

```text
{'database': '.../backend/lecturenote_dev.db', 'integrity_check': ['ok'], 'foreign_key_violations': 0, 'ok': True}
```

## 4. Creating a Full Local Backup (DB + Storage)

Create a timestamped backup directory outside the active `backend/` folder (for example, `~/Backups/lecturenote-ai/`):

```bash
STAMP="$(date +%Y%m%d_%H%M%S)"
BACKUP_DIR="$HOME/Backups/lecturenote-ai/$STAMP"
mkdir -p "$BACKUP_DIR"

cd backend
.venv/bin/python -m app.db.sqlite_backup backup lecturenote_dev.db "$BACKUP_DIR/lecturenote_dev.db"

# Mirror private file storage alongside the database snapshot
rsync -a --delete ./storage/ "$BACKUP_DIR/storage/"
```

Both `lecturenote_dev.db` (verified automatically by `backup`) and `./storage/` should always be backed up together so database export/sample records stay matched to their files on disk.

## 5. Testing a Restore Safely (Without Overwriting Live Data)

Always validate a backup into `/tmp` first rather than touching `backend/lecturenote_dev.db`:

```bash
BACKUP_DB="$HOME/Backups/lecturenote-ai/<TIMESTAMP>/lecturenote_dev.db"
cd backend

.venv/bin/python -m app.db.sqlite_backup restore "$BACKUP_DB" /tmp/lecturenote_restore_test.db --overwrite
.venv/bin/python -m app.db.sqlite_backup verify /tmp/lecturenote_restore_test.db
rm -f /tmp/lecturenote_restore_test.db*
```

## 6. Restoring Into the Active Local Environment

1. **Stop** any running FastAPI (`uvicorn`) and Vite processes first so no open writers remain.
2. **Preserve a safety copy** of the current database before overwriting:

```bash
cd backend
cp lecturenote_dev.db "lecturenote_dev.db.pre_restore.$(date +%Y%m%d_%H%M%S)"
```

3. **Restore the database cleanly** (automatically removes stale `-wal` and `-shm` sidecars when restoring):

```bash
BACKUP_DIR="$HOME/Backups/lecturenote-ai/<TIMESTAMP>"
cd backend
.venv/bin/python -m app.db.sqlite_backup restore "$BACKUP_DIR/lecturenote_dev.db" lecturenote_dev.db --overwrite
```

4. **Restore private storage** if needed:

```bash
rsync -a "$BACKUP_DIR/storage/" "./backend/storage/"
```

5. **Verify integrity** and restart the app:

```bash
cd backend
.venv/bin/python -m app.db.sqlite_backup verify lecturenote_dev.db
```

## 7. Quick Corruption Recovery Triage

If `verify` reports non-`ok` output after an abrupt power loss:

1. Do **not** delete `lecturenote_dev.db-wal` manually before checking.
2. Try opening via sqlite backup (`backup lecturenote_dev.db /tmp/salvage.db`) so SQLite replays valid WAL frames into a fresh file.
3. If `verify /tmp/salvage.db` fails, restore from the latest verified timestamped backup directory under `$HOME/Backups/lecturenote-ai/`.
