# Backup & Recovery User Guide

TakeNotes stores your workspace data locally on your Mac inside a WAL-enabled SQLite database and private storage directories, while keeping AI provider API keys isolated in **macOS Keychain**. The **Settings → Backup & Recovery** panel provides user-initiated ZIP backup creation, integrity verification, and staged restoration at **₹0 cost** with zero cloud uploads.

## Creating a Backup

1. Open **Settings** and scroll to **Backup & Recovery**.
2. Review the current metrics strip (Last Successful Backup, Backup Integrity, Backups Available, and Backup Location).
3. Click **Create Backup** to open the scope and destination confirmation panel.
4. Review what is **included** and **excluded**:
   - **Included**: WAL-consistent SQLite database snapshot (`users`, `projects`, `sources`, `lectures`, `transcripts`, `analyses`, `notes`, `note_versions`, `handwriting_profiles`, `exports`), uploaded lecture/handwriting assets, generated `.ttf` fonts, exported files, and non-secret preferences.
   - **Excluded**: API keys, macOS Keychain items, JWT signing secrets, `.env` credential files, `.venv`, `node_modules`, caches, and logs.
5. Keep the default managed location (`backend/storage/backups` or the configured `BACKUP_STORAGE_DIR`) or choose a custom local folder inside your home directory (for example `~/Backups/takenotes`).
6. Click **Confirm & Create Backup**. TakeNotes streams an online SQLite snapshot, packages assets, computes SHA-256 checksums, verifies SQLite integrity + foreign keys, and adds the verified archive to **Local Backup History**.

## Verifying an Existing Archive

Click **Verify** next to any backup in **Local Backup History** to inspect:
- ZIP readability and per-file SHA-256 verification count
- SQLite `PRAGMA integrity_check` and `PRAGMA foreign_key_check` results
- Schema Alembic revision compatibility
- Confirmation that no `.env`, key, or forbidden secret files exist inside the archive

## Deleting a Managed Backup

Click the delete icon next to a managed archive and confirm deletion. Backups are never auto-deleted, and TakeNotes refuses to delete any file outside its managed backup scope.

## Keeping an Off-Device Copy

Backups live locally on your Mac. To protect against hardware failure or disk loss, copy important verified `.zip` archives to an external drive or encrypted offline storage medium.
