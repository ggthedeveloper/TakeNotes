"""Safe atomic SQLite online backup and restore utilities (WAL-consistent)."""

from __future__ import annotations

import argparse
import shutil
import sqlite3
import sys
from pathlib import Path


def verify_sqlite_integrity(db_path: Path) -> dict[str, object]:
    """Run PRAGMA integrity_check and PRAGMA foreign_key_check on a SQLite file."""
    resolved = db_path.resolve()
    if not resolved.is_file():
        raise FileNotFoundError(f"SQLite database not found: {resolved}")

    conn = sqlite3.connect(str(resolved))
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        integrity_rows = [row[0] for row in conn.execute("PRAGMA integrity_check").fetchall()]
        fk_violations = conn.execute("PRAGMA foreign_key_check").fetchall()
    finally:
        conn.close()

    ok = integrity_rows == ["ok"] and len(fk_violations) == 0
    return {
        "database": str(resolved),
        "integrity_check": integrity_rows,
        "foreign_key_violations": len(fk_violations),
        "ok": ok,
    }


def backup_sqlite_database(source_db: Path, backup_db: Path) -> dict[str, object]:
    """Create a WAL-consistent online SQLite backup using sqlite3.Connection.backup()."""
    src_path = source_db.resolve()
    dst_path = backup_db.resolve()
    if not src_path.is_file():
        raise FileNotFoundError(f"Source SQLite database not found: {src_path}")
    if src_path == dst_path:
        raise ValueError("Backup destination must be different from source database.")

    dst_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_dst = dst_path.with_suffix(f"{dst_path.suffix}.tmp")
    tmp_dst.unlink(missing_ok=True)

    src_conn = sqlite3.connect(str(src_path), timeout=30.0)
    dst_conn = sqlite3.connect(str(tmp_dst))
    try:
        src_conn.backup(dst_conn)
        dst_conn.commit()
    finally:
        dst_conn.close()
        src_conn.close()

    shutil.move(str(tmp_dst), str(dst_path))
    report = verify_sqlite_integrity(dst_path)
    report["size_bytes"] = dst_path.stat().st_size
    return report


def restore_sqlite_database(
    backup_db: Path,
    target_db: Path,
    *,
    overwrite: bool = False,
) -> dict[str, object]:
    """Verify backup integrity and restore cleanly into target_db path."""
    src_backup = backup_db.resolve()
    dst_target = target_db.resolve()
    integrity = verify_sqlite_integrity(src_backup)
    if not integrity["ok"]:
        raise RuntimeError(f"Backup failed integrity check: {integrity}")
    if dst_target.exists() and not overwrite:
        raise FileExistsError(f"Target database already exists: {dst_target}")

    dst_target.parent.mkdir(parents=True, exist_ok=True)
    for sidecar in (
        dst_target.with_name(f"{dst_target.name}-wal"),
        dst_target.with_name(f"{dst_target.name}-shm"),
    ):
        sidecar.unlink(missing_ok=True)

    src_conn = sqlite3.connect(str(src_backup))
    dst_conn = sqlite3.connect(str(dst_target))
    try:
        src_conn.backup(dst_conn)
        dst_conn.commit()
    finally:
        dst_conn.close()
        src_conn.close()

    return verify_sqlite_integrity(dst_target)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="TakeNotes SQLite WAL backup/restore tool.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    b_cmd = sub.add_parser("backup", help="Create an atomic online SQLite backup.")
    b_cmd.add_argument("source", type=Path)
    b_cmd.add_argument("destination", type=Path)

    r_cmd = sub.add_parser("restore", help="Verify and restore a SQLite backup.")
    r_cmd.add_argument("backup", type=Path)
    r_cmd.add_argument("target", type=Path)
    r_cmd.add_argument("--overwrite", action="store_true")

    c_cmd = sub.add_parser("verify", help="Run integrity and FK checks on a SQLite file.")
    c_cmd.add_argument("database", type=Path)

    args = parser.parse_args(argv)
    if args.cmd == "backup":
        res = backup_sqlite_database(args.source, args.destination)
    elif args.cmd == "restore":
        res = restore_sqlite_database(args.backup, args.target, overwrite=args.overwrite)
    else:
        res = verify_sqlite_integrity(args.database)
    print(res)
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
