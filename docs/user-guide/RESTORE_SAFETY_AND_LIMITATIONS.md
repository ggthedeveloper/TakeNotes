# Restore Safety & Known Limitations

TakeNotes protects active local data during restoration through a **verify-before-replace** staged pipeline in `BackupService.restore_backup`.

## Staged Restoration Safeguards

1. **Pre-Restore Validation**: Verifies ZIP integrity, `manifest.json` structure, every listed file's SHA-256 digest, SQLite `PRAGMA integrity_check`, `0` foreign-key violations, required core tables, Alembic revision compatibility, and absence of secret/traversal/symlink entries.
2. **Temporary Staging**: Extracts and checks the database and storage files inside an isolated temporary directory without modifying the active database or live storage files.
3. **Automatic Safety Snapshot**: Before replacing active data, creates a verified `safety_pre_restore_YYYYMMDD_HHMMSS.zip` archive in the managed backup folder containing the current database and persistent assets.
4. **Controlled Replacement & Rollback**: Disposes active SQLAlchemy engine connections, clears stale `-wal`/`-shm` sidecars, writes the validated database via `sqlite3` backup/move, restores storage trees, and immediately verifies the replaced database. If replacement fails at any step, TakeNotes automatically restores from the safety snapshot before raising an error.
5. **User Confirmation**: Restoration requires explicit preview inspection and confirmation in the UI (`confirm_restore: true`).

## Limitations

- **SQLite Only**: Local Backup & Recovery targets local file-backed SQLite databases (`sqlite:///` or `sqlite+pysqlite:///`); in-memory databases (`:memory:`) and external PostgreSQL instances are rejected cleanly (use `pg_dump` / `pg_restore` for PostgreSQL deployments).
- **Manual Only**: Backups are user-initiated by design to avoid background CPU/disk spikes; there is no scheduled daemon or automatic cloud sync.
- **Keychain Credentials Not Backed Up**: By security design, API keys live strictly in macOS Keychain and are never exported inside backup archives. After restoring on a new Mac, re-enter provider API keys in **Settings → AI Providers**.
- **In-Flight Background Jobs**: Avoid initiating a restore while long-running uploads, font compilations, or exports are actively running.
