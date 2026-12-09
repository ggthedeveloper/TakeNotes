# TakeNotes — Update & Restart Guide

Follow these steps whenever you pull or edit code locally, update dependencies, or want to restart safely while preserving `backend/lecturenote_dev.db` and `backend/storage/`.

## 1. Stop Any Running Instance First

If TakeNotes is running in Terminal, press **`Ctrl+C`** and wait for:

```text
[OK] Shutdown complete. SQLite database and user files were preserved.
```

## 2. Back Up Your SQLite Database & Storage Before Upgrades

Before updating dependencies or applying migrations, verify integrity and take an online WAL-consistent snapshot (see [LOCAL_BACKUP_AND_RECOVERY_GUIDE.md](../user-guide/LOCAL_BACKUP_AND_RECOVERY_GUIDE.md)):

```bash
cd backend
.venv/bin/python -m app.db.sqlite_backup verify lecturenote_dev.db

STAMP="$(date +%Y%m%d_%H%M%S)"
mkdir -p "$HOME/Backups/lecturenote-ai/$STAMP"
.venv/bin/python -m app.db.sqlite_backup backup lecturenote_dev.db "$HOME/Backups/lecturenote-ai/$STAMP/lecturenote_dev.db"
rsync -a ./storage/ "$HOME/Backups/lecturenote-ai/$STAMP/storage/"
```

## 3. Update Dependencies (Only When Needed)

`./start.sh` intentionally does **not** install or upgrade packages automatically. Update manually if `requirements.txt` or `package.json` changed:

### Backend Python Packages

```bash
cd backend
.venv/bin/pip install -r requirements.txt
.venv/bin/alembic upgrade head
```

### Frontend Node Packages

```bash
cd frontend
npm install
```

## 4. Run Verification Checks (Optional Recommended Check)

```bash
cd backend
.venv/bin/ruff check app tests
.venv/bin/pytest -v

cd frontend
npm run lint
npm test
npx tsc -b --noEmit
```

## 5. Restart With One Command

```bash
cd <repo-root>
./start.sh
```

Wait until Chrome opens at `http://localhost:5173` and the terminal displays `TakeNotes is running locally`.
