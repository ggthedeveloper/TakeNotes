# Backup Archive Format Specification

TakeNotes writes versioned, self-verifying ZIP archives produced by `BackupService` (`backend/app/services/backup_service.py`).

## Naming Convention

- Standard user-initiated backups: `lecturenote_backup_YYYYMMDD_HHMMSS.zip` (with `_01`..`_99` sequence suffix if created within the same second)
- Automatic pre-restore safety snapshots: `safety_pre_restore_YYYYMMDD_HHMMSS.zip`

## Archive Structure

```text
lecturenote_backup_YYYYMMDD_HHMMSS.zip
├── manifest.json                 # Format version, timestamps, Alembic revision, SHA-256 map, table counts
├── settings_non_secret.json      # Non-secret configuration snapshot (APP_NAME, default language, model names)
├── database/
│   └── lecturenote.db            # Atomic WAL-consistent SQLite online backup snapshot
└── storage/                      # Optional persistent storage subtrees (excluded: storage/backups)
    ├── uploads/...
    ├── handwriting/...
    └── exports/...
```

## Manifest Fields (`manifest.json`)

- `format_version`: `"1.0"`
- `app_name`: `"TakeNotes"`
- `app_version`: Application version string
- `created_at`: UTC ISO-8601 timestamp
- `alembic_revision`: Recorded Alembic schema revision (`version_num`)
- `credentials_excluded`: `true`
- `db_integrity`: Result dictionary from `verify_sqlite_integrity` (`integrity_check`, `foreign_key_violations`, `ok`)
- `table_counts`: Row count per non-system SQLite table
- `files`: Mapping of archive relative path -> `{ "sha256": "<hex>", "size_bytes": <int> }`

## Excluded Artifacts

Before finalizing or accepting any archive for restore, `BackupService` scans entries and rejects:
- Path traversal (`..`, absolute paths, backslash paths) and symlinks (`stat.S_IFLNK`)
- `.env*`, `*keychain*`, `*.pem`, `*.key`, `*.p12`, `*.pfx`, `id_rsa*`, `id_ed25519*`, `secrets.*`, `credentials.*`
- `.venv/`, `node_modules/`, `__pycache__/`, `.git/`
