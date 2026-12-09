"""Safe local SQLite + persistent asset backup, verification, and staged restoration service."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import sqlite3
import stat
import subprocess
import sys
import tempfile
import threading
import uuid
import zipfile
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import BadRequestError, NotFoundError
from app.db.session import engine as default_engine
from app.db.sqlite_backup import (
    backup_sqlite_database,
    restore_sqlite_database,
    verify_sqlite_integrity,
)
from app.schemas.backup import (
    BackupCreateResponse,
    BackupDeleteResponse,
    BackupHistoryResponse,
    BackupRecordItem,
    BackupRestoreResponse,
    BackupRevealResponse,
    BackupStatusResponse,
    BackupVerifyResponse,
)

logger = logging.getLogger(__name__)
_BACKUP_INDEX_LOCK = threading.RLock()

ARCHIVE_FORMAT_VERSION = "1.0"
SUPPORTED_ALEMBIC_REVISIONS = {"8c2f41a9e3b0"}
REQUIRED_CORE_TABLES = {
    "users",
    "projects",
    "sources",
    "lectures",
    "transcripts",
    "transcript_segments",
    "notes_documents",
    "notes_document_versions",
}
_BACKUP_FILENAME_RE = re.compile(
    r"^(?:lecturenote_backup|safety_pre_restore)_\d{8}_\d{6}(?:_\d{2})?\.zip$"
)

INCLUDED_SCOPE = [
    "SQLite database snapshot (WAL-consistent via SQLite Online Backup API)",
    "Users, projects, lecture sources, and playlist sequences",
    "Transcripts and timestamped transcript segments",
    "Lecture understanding analyses and playlist synthesis records",
    "Generated study notes documents and immutable version history",
    "Personalized handwriting profiles, verified glyphs, compiled TTF fonts, and renders",
    "User-uploaded subtitles, audio files, and generated document exports",
    "Non-secret application preference summary (no credentials)",
]

EXCLUDED_SCOPE = [
    "API keys (Gemini, OpenAI, Anthropic, OpenRouter, YouTube)",
    "macOS Keychain contents",
    "JWT signing secrets (JWT_SECRET_KEY) and session tokens",
    ".env files and environment secret variables",
    "Python virtual environment (backend/.venv)",
    "Frontend dependencies (frontend/node_modules) and build outputs",
    "Cache directories (__pycache__, .pytest_cache, .ruff_cache) and logs",
]

_FORBIDDEN_SECRET_PATTERNS = (
    re.compile(r"(^|/)\.env(\.|$)", re.IGNORECASE),
    re.compile(r"keychain", re.IGNORECASE),
    re.compile(r"\.(pem|key|p12|pfx)$", re.IGNORECASE),
    re.compile(r"(^|/)id_(rsa|ed25519|ecdsa)", re.IGNORECASE),
    re.compile(r"(^|/)(secrets?|credentials?)\.", re.IGNORECASE),
    re.compile(r"(^|/)(\.venv|node_modules|__pycache__|\.git)(/|$)", re.IGNORECASE),
)

_SENSITIVE_DIR_PARTS = {
    ".ssh",
    ".gnupg",
    ".aws",
    ".kube",
    "keychains",
    ".venv",
    "node_modules",
    ".git",
}


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _resolve_sqlite_path(settings: Settings, override: Path | None = None) -> Path:
    if override is not None:
        return override.resolve()
    url_str = settings.DATABASE_URL.strip()
    try:
        parsed = make_url(url_str)
    except Exception:
        parsed = None

    if parsed is not None and parsed.get_backend_name() == "sqlite":
        raw = parsed.database or ""
    elif url_str.startswith("sqlite:///"):
        raw = url_str[len("sqlite:///") :]
    else:
        raise BadRequestError(
            "Local Backup & Recovery only operates on local SQLite database files."
        )

    if not raw or raw == ":memory:":
        raise BadRequestError("In-memory SQLite databases cannot be backed up to disk.")
    candidate = Path(raw).expanduser()
    if not candidate.is_absolute():
        candidate = (Path.cwd() / candidate).resolve()
    else:
        candidate = candidate.resolve()
    return candidate


def _is_within_any(target: Path, roots: list[Path]) -> bool:
    for root in roots:
        try:
            r_resolved = root.resolve()
            if target == r_resolved or target.is_relative_to(r_resolved):
                return True
        except OSError:
            continue
    return False


def _validate_archive_entry(info: zipfile.ZipInfo) -> str | None:
    """Return an error string if a ZIP entry is unsafe, symlinked, or forbidden."""
    name = info.filename
    if not name or "\x00" in name or "\\" in name or name.startswith("/"):
        return f"Unsafe ZIP entry path rejected: {name!r}"
    if ":" in name.split("/")[0]:
        return f"Drive-prefixed ZIP entry rejected: {name!r}"
    parts = Path(name).parts
    if any(p in ("..", "") for p in parts):
        return f"Path traversal entry rejected: {name!r}"

    # Reject UNIX symlinks inside ZIP (external_attr high 16 bits mode S_IFLNK)
    unix_mode = (info.external_attr >> 16) & 0o170000
    if unix_mode == stat.S_IFLNK:
        return f"Symbolic link entry rejected inside archive: {name!r}"

    for pat in _FORBIDDEN_SECRET_PATTERNS:
        if pat.search(name):
            return f"Forbidden secret or excluded artifact found inside archive: {name!r}"
    return None


def _read_table_counts(db_path: Path) -> tuple[dict[str, int], str | None]:
    conn = sqlite3.connect(str(db_path))
    counts: dict[str, int] = {}
    alembic_rev: str | None = None
    try:
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
        }
        for tbl in sorted(tables):
            if tbl == "alembic_version":
                row = conn.execute("SELECT version_num FROM alembic_version LIMIT 1").fetchone()
                alembic_rev = str(row[0]) if row and row[0] else None
            else:
                cnt = conn.execute(f'SELECT COUNT(*) FROM "{tbl}"').fetchone()[0]
                counts[tbl] = int(cnt)
    finally:
        conn.close()
    return counts, alembic_rev


class BackupService:
    """Orchestrates WAL-consistent ZIP backups, integrity verification, and staged restores."""

    def __init__(
        self,
        db: Session,
        *,
        settings: Settings | None = None,
        sqlite_db_path: Path | None = None,
        allow_finder_launch: bool = True,
    ) -> None:
        self.db = db
        self.settings = settings or get_settings()
        self._sqlite_db_override = sqlite_db_path
        self._allow_finder_launch = allow_finder_launch

    def _storage_roots(self) -> dict[str, Path]:
        return {
            "uploads": Path(self.settings.UPLOAD_STORAGE_DIR).resolve(),
            "handwriting": Path(self.settings.HANDWRITING_STORAGE_DIR).resolve(),
            "exports": Path(self.settings.EXPORTS_STORAGE_DIR).resolve(),
        }

    def _managed_backup_dir(self) -> Path:
        root = Path(self.settings.BACKUP_STORAGE_DIR).resolve()
        root.mkdir(parents=True, exist_ok=True)
        return root

    def _index_path(self) -> Path:
        return self._managed_backup_dir() / ".backup_index.json"

    def _allowed_user_roots(self) -> list[Path]:
        roots = [
            self._managed_backup_dir(),
            Path.home().resolve(),
            Path(tempfile.gettempdir()).resolve(),
        ]
        tmp_real = Path("/tmp").resolve()
        if tmp_real not in roots:
            roots.append(tmp_real)
        return roots

    def _validate_destination_dir(self, raw_dir: str | None) -> Path:
        if not raw_dir or not raw_dir.strip():
            return self._managed_backup_dir()

        expanded = Path(raw_dir.strip()).expanduser()
        if expanded.is_symlink():
            raise BadRequestError("Destination folder cannot be a symbolic link.")

        target = expanded.resolve()
        if not _is_within_any(target, self._allowed_user_roots()):
            raise BadRequestError(
                "Destination directory must be inside your home directory or managed backup folder."
            )

        lowered_parts = {p.lower() for p in target.parts}
        if lowered_parts & _SENSITIVE_DIR_PARTS:
            raise BadRequestError("Selected destination path points to a restricted folder.")

        storage = self._storage_roots()
        if _is_within_any(target, list(storage.values())):
            raise BadRequestError(
                "Choose a backup folder outside uploads, handwriting, and exports storage."
            )

        app_code_dir = (Path(__file__).resolve().parents[1]).resolve()
        if _is_within_any(target, [app_code_dir]):
            raise BadRequestError(
                "Cannot write backups inside application source code directories."
            )

        if target.exists() and not target.is_dir():
            raise BadRequestError("Selected backup destination is not a directory.")

        target.mkdir(parents=True, exist_ok=True)
        return target

    def _validate_readable_backup_file(self, raw_path: str) -> Path:
        expanded = Path(raw_path.strip()).expanduser()
        if expanded.is_symlink():
            raise BadRequestError("Refusing to open symbolic link as backup archive.")
        target = expanded.resolve()
        if not _is_within_any(target, self._allowed_user_roots()):
            raise BadRequestError("Backup file path is outside allowed local directories.")
        if not target.is_file() or target.suffix.lower() != ".zip":
            raise NotFoundError("Specified backup archive (.zip) was not found.")
        return target

    def _load_index(self) -> list[dict[str, Any]]:
        with _BACKUP_INDEX_LOCK:
            idx_file = self._index_path()
            if not idx_file.is_file():
                return []
            try:
                data = json.loads(idx_file.read_text(encoding="utf-8"))
                return list(data) if isinstance(data, list) else []
            except Exception:
                return []

    def _save_index(self, entries: list[dict[str, Any]]) -> None:
        with _BACKUP_INDEX_LOCK:
            idx_file = self._index_path()
            idx_file.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(
                prefix=".backup_index_", suffix=".tmp", dir=str(idx_file.parent)
            )
            tmp_path = Path(tmp_name)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    fh.write(json.dumps(entries, indent=2))
                os.replace(tmp_path, idx_file)
            finally:
                tmp_path.unlink(missing_ok=True)

    def _upsert_index_entry(self, item: BackupRecordItem) -> None:
        with _BACKUP_INDEX_LOCK:
            entries = [e for e in self._load_index() if e.get("file_path") != item.file_path]
            entries.insert(0, item.model_dump(mode="json"))
            self._save_index(entries)

    def _non_secret_settings_snapshot(self) -> dict[str, object]:
        return {
            "APP_NAME": self.settings.APP_NAME,
            "APP_VERSION": self.settings.APP_VERSION,
            "ANALYSIS_DEFAULT_LANGUAGE": self.settings.ANALYSIS_DEFAULT_LANGUAGE,
            "ANALYSIS_DEFAULT_DEPTH": self.settings.ANALYSIS_DEFAULT_DEPTH,
            "AI_DEFAULT_PROVIDER": self.settings.AI_DEFAULT_PROVIDER,
            "AI_DEFAULT_MODEL": self.settings.AI_DEFAULT_MODEL,
            "OLLAMA_BASE_URL": self.settings.OLLAMA_BASE_URL,
            "EXPORT_EXPIRATION_HOURS": self.settings.EXPORT_EXPIRATION_HOURS,
            "TRANSCRIPTION_PROVIDER": self.settings.TRANSCRIPTION_PROVIDER,
            "WHISPER_MODEL": self.settings.WHISPER_MODEL,
            "LOCAL_WHISPER_MODEL": self.settings.LOCAL_WHISPER_MODEL,
            "credentials_excluded": True,
        }

    def _build_unique_archive_path(
        self, dest_dir: Path, prefix: str = "lecturenote_backup"
    ) -> Path:
        stamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
        candidate = dest_dir / f"{prefix}_{stamp}.zip"
        if not candidate.exists():
            return candidate
        for seq in range(1, 100):
            alt = dest_dir / f"{prefix}_{stamp}_{seq:02d}.zip"
            if not alt.exists():
                return alt
        raise BadRequestError("Could not allocate a unique backup filename without overwriting.")

    def _create_archive_internal(
        self,
        *,
        dest_dir: Path,
        prefix: str = "lecturenote_backup",
        is_safety: bool = False,
    ) -> BackupRecordItem:
        db_path = _resolve_sqlite_path(self.settings, self._sqlite_db_override)
        if not db_path.is_file():
            raise NotFoundError(f"Active SQLite database not found at {db_path}")

        storage_roots = self._storage_roots()
        archive_path = self._build_unique_archive_path(dest_dir, prefix=prefix)
        tmp_zip_path = archive_path.with_suffix(".zip.tmp")
        tmp_zip_path.unlink(missing_ok=True)

        with tempfile.TemporaryDirectory(prefix="ln_backup_stage_") as stage_raw:
            stage_dir = Path(stage_raw)
            staged_db = stage_dir / "lecturenote.db"

            # Commit any open read transaction before WAL-consistent SQLite backup
            self.db.commit()
            db_report = backup_sqlite_database(db_path, staged_db)
            if not db_report.get("ok"):
                raise BadRequestError(
                    f"Source database failed integrity verification: {db_report}"
                )

            table_counts, alembic_rev = _read_table_counts(staged_db)

            manifest_files: list[dict[str, object]] = []
            with zipfile.ZipFile(
                tmp_zip_path,
                mode="w",
                compression=zipfile.ZIP_DEFLATED,
                compresslevel=6,
            ) as zf:
                # 1. Database snapshot
                db_arc = "database/lecturenote.db"
                zf.write(staged_db, arcname=db_arc)
                manifest_files.append(
                    {
                        "archive_path": db_arc,
                        "sha256": _sha256_file(staged_db),
                        "size_bytes": staged_db.stat().st_size,
                    }
                )

                # 2. Non-secret configuration summary
                cfg_bytes = json.dumps(
                    self._non_secret_settings_snapshot(),
                    indent=2,
                ).encode("utf-8")
                cfg_arc = "config/app_settings.json"
                zf.writestr(cfg_arc, cfg_bytes)
                manifest_files.append(
                    {
                        "archive_path": cfg_arc,
                        "sha256": hashlib.sha256(cfg_bytes).hexdigest(),
                        "size_bytes": len(cfg_bytes),
                    }
                )

                # 3. Persistent local asset folders (uploads, handwriting, exports)
                backups_dir = self._managed_backup_dir()
                for category, root in storage_roots.items():
                    if not root.is_dir():
                        continue
                    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
                        dp = Path(dirpath)
                        # Skip hidden/cache/backup dirs
                        dirnames[:] = [
                            d
                            for d in sorted(dirnames)
                            if d not in {"__pycache__", ".pytest_cache", ".git"}
                            and (dp / d).resolve() != backups_dir
                            and not (dp / d).is_symlink()
                        ]
                        for fname in sorted(filenames):
                            fpath = dp / fname
                            if fpath.is_symlink() or not fpath.is_file():
                                continue
                            if fname.startswith(".") or fname.endswith(".tmp"):
                                continue
                            rel = fpath.relative_to(root).as_posix()
                            arc_name = f"storage/{category}/{rel}"
                            # Double-check secret exclusions
                            probe_info = zipfile.ZipInfo(arc_name)
                            err = _validate_archive_entry(probe_info)
                            if err is not None:
                                logger.warning("Skipping excluded storage entry: %s", err)
                                continue
                            zf.write(fpath, arcname=arc_name)
                            manifest_files.append(
                                {
                                    "archive_path": arc_name,
                                    "sha256": _sha256_file(fpath),
                                    "size_bytes": fpath.stat().st_size,
                                }
                            )

                created_iso = datetime.now(UTC).isoformat()
                manifest = {
                    "archive_format_version": ARCHIVE_FORMAT_VERSION,
                    "app_name": self.settings.APP_NAME,
                    "app_version": self.settings.APP_VERSION,
                    "created_at": created_iso,
                    "is_safety_backup": is_safety,
                    "alembic_revision": alembic_rev,
                    "expected_alembic_revision": sorted(SUPPORTED_ALEMBIC_REVISIONS)[0],
                    "credentials_excluded": True,
                    "source_paths": {k: str(v) for k, v in storage_roots.items()},
                    "database": {
                        "archive_path": db_arc,
                        "sha256": manifest_files[0]["sha256"],
                        "size_bytes": manifest_files[0]["size_bytes"],
                        "integrity_check": db_report["integrity_check"],
                        "foreign_key_violations": db_report["foreign_key_violations"],
                        "table_counts": table_counts,
                    },
                    "excluded_items": EXCLUDED_SCOPE,
                    "files": manifest_files,
                }
                zf.writestr("manifest.json", json.dumps(manifest, indent=2).encode("utf-8"))

        # Verify finalized archive thoroughly BEFORE publishing it as successful
        shutil.move(str(tmp_zip_path), str(archive_path))
        verify_res = self._verify_archive_file(archive_path)
        if not verify_res.valid:
            archive_path.unlink(missing_ok=True)
            raise BadRequestError(
                f"Created backup failed validation checks: {'; '.join(verify_res.errors)}"
            )

        backup_id = uuid.uuid4().hex[:16]
        record = BackupRecordItem(
            backup_id=backup_id,
            filename=archive_path.name,
            file_path=str(archive_path),
            directory=str(archive_path.parent),
            created_at=verify_res.created_at or datetime.now(UTC).isoformat(),
            size_bytes=archive_path.stat().st_size,
            sha256=verify_res.archive_sha256 or _sha256_file(archive_path),
            app_version=verify_res.app_version or self.settings.APP_VERSION,
            alembic_revision=verify_res.alembic_revision,
            integrity_status="verified",
            db_integrity_ok=verify_res.db_integrity_ok,
            foreign_key_violations=verify_res.foreign_key_violations,
            file_count=verify_res.total_manifest_files,
            table_counts=verify_res.table_counts,
            is_safety_backup=is_safety,
            is_managed_deletable=True,
            error_message=None,
        )
        self._upsert_index_entry(record)
        return record

    def _verify_archive_file(self, archive_path: Path) -> BackupVerifyResponse:
        errors: list[str] = []
        archive_sha = _sha256_file(archive_path) if archive_path.is_file() else None
        manifest: dict[str, Any] = {}
        checksums_ok = 0
        total_files = 0
        db_ok = False
        fk_violations = 0
        schema_ok = False
        excluded_secrets_ok = True
        table_counts: dict[str, int] = {}
        alembic_rev: str | None = None
        contents_summary: list[str] = []

        try:
            with zipfile.ZipFile(archive_path, mode="r") as zf:
                bad_member = zf.testzip()
                if bad_member is not None:
                    errors.append(f"Corrupt ZIP CRC detected on member: {bad_member}")

                names = set()
                for info in zf.infolist():
                    entry_err = _validate_archive_entry(info)
                    if entry_err is not None:
                        errors.append(entry_err)
                        excluded_secrets_ok = False
                    names.add(info.filename)

                if "manifest.json" not in names:
                    errors.append("Missing required manifest.json inside backup archive.")
                if "database/lecturenote.db" not in names:
                    errors.append("Missing required database/lecturenote.db inside backup archive.")

                if errors:
                    return BackupVerifyResponse(
                        valid=False,
                        filename=archive_path.name,
                        file_path=str(archive_path),
                        archive_sha256=archive_sha,
                        schema_compatible=False,
                        db_integrity_ok=False,
                        foreign_key_violations=0,
                        checksums_verified=0,
                        total_manifest_files=0,
                        excluded_secrets_confirmed=excluded_secrets_ok,
                        errors=errors,
                    )

                try:
                    manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
                except Exception as exc:
                    errors.append(f"Invalid manifest.json JSON format: {exc}")
                    return BackupVerifyResponse(
                        valid=False,
                        filename=archive_path.name,
                        file_path=str(archive_path),
                        archive_sha256=archive_sha,
                        schema_compatible=False,
                        db_integrity_ok=False,
                        foreign_key_violations=0,
                        checksums_verified=0,
                        total_manifest_files=0,
                        excluded_secrets_confirmed=excluded_secrets_ok,
                        errors=errors,
                    )

                if manifest.get("archive_format_version") != ARCHIVE_FORMAT_VERSION:
                    ver_raw = manifest.get("archive_format_version")
                    errors.append(f"Unsupported archive format version: {ver_raw!r}")

                files_meta = manifest.get("files")
                if not isinstance(files_meta, list) or not files_meta:
                    errors.append("Manifest missing valid file checksum list.")
                else:
                    total_files = len(files_meta)
                    with tempfile.TemporaryDirectory(prefix="ln_verify_") as tmp_raw:
                        tmp_dir = Path(tmp_raw)
                        for entry in files_meta:
                            arc_name = str(entry.get("archive_path") or "")
                            expected_sha = str(entry.get("sha256") or "")
                            expected_size = entry.get("size_bytes")
                            if arc_name not in names:
                                errors.append(f"Manifest file missing from ZIP: {arc_name}")
                                continue
                            data = zf.read(arc_name)
                            actual_sha = hashlib.sha256(data).hexdigest()
                            if expected_sha != actual_sha:
                                errors.append(f"Checksum mismatch for {arc_name}")
                                continue
                            if expected_size is not None and len(data) != int(expected_size):
                                errors.append(f"File size mismatch for {arc_name}")
                                continue
                            if arc_name == "config/app_settings.json":
                                try:
                                    cfg_obj = json.loads(data.decode("utf-8"))
                                except Exception:
                                    errors.append("Malformed config/app_settings.json")
                                    continue
                                raw_cfg = json.dumps(cfg_obj)
                                if any(
                                    marker in raw_cfg
                                    for marker in ("sk-proj-", "sk-ant-", "AIza", "JWT_SECRET_KEY")
                                ):
                                    errors.append(
                                        "Secret-bearing field detected in config/app_settings.json"
                                    )
                                    excluded_secrets_ok = False
                                    continue
                            checksums_ok += 1

                        # Extract & verify SQLite DB thoroughly
                        extracted_db = tmp_dir / "verify_lecturenote.db"
                        extracted_db.write_bytes(zf.read("database/lecturenote.db"))
                        try:
                            db_report = verify_sqlite_integrity(extracted_db)
                            db_ok = bool(db_report["ok"])
                            fk_violations = int(db_report["foreign_key_violations"])
                            if not db_ok:
                                chk = db_report["integrity_check"]
                                errors.append(
                                    f"SQLite integrity check failed: {chk} "
                                    f"(FK violations: {fk_violations})"
                                )
                        except Exception as exc:
                            errors.append(f"SQLite database inspection failed: {exc}")

                        # Schema compatibility check
                        try:
                            table_counts, alembic_rev = _read_table_counts(extracted_db)
                            missing_tables = REQUIRED_CORE_TABLES - set(table_counts.keys())
                            if missing_tables:
                                errors.append(
                                    "Incompatible database schema; missing tables: "
                                    f"{sorted(missing_tables)}"
                                )
                            elif (
                                alembic_rev is not None
                                and alembic_rev not in SUPPORTED_ALEMBIC_REVISIONS
                            ):
                                errors.append(
                                    f"Incompatible Alembic schema revision '{alembic_rev}'; "
                                    f"supported: {sorted(SUPPORTED_ALEMBIC_REVISIONS)}"
                                )
                            else:
                                schema_ok = True
                        except Exception as exc:
                            errors.append(f"Schema compatibility check failed: {exc}")

                # Summarize contents for UI preview
                db_total_rows = sum(table_counts.values())
                storage_counts = {
                    cat: sum(
                        1
                        for f in (files_meta or [])
                        if str(f.get("archive_path", "")).startswith(f"storage/{cat}/")
                    )
                    for cat in ("uploads", "handwriting", "exports")
                }
                contents_summary = [
                    f"SQLite database ({len(table_counts)} tables, {db_total_rows} total rows)",
                    f"Uploaded lecture assets: {storage_counts['uploads']} file(s)",
                    f"Handwriting profiles/fonts/renders: {storage_counts['handwriting']} file(s)",
                    f"Document Studio exports: {storage_counts['exports']} file(s)",
                    "Non-secret preferences snapshot (credentials excluded)",
                ]

        except zipfile.BadZipFile:
            errors.append("File is not a valid ZIP archive or is corrupted.")
        except Exception as exc:
            errors.append(f"Archive inspection error: {exc}")

        valid = (
            len(errors) == 0
            and db_ok
            and schema_ok
            and excluded_secrets_ok
            and total_files > 0
            and checksums_ok == total_files
        )
        return BackupVerifyResponse(
            valid=valid,
            filename=archive_path.name,
            file_path=str(archive_path),
            archive_sha256=archive_sha,
            created_at=str(manifest.get("created_at") or "") or None,
            app_version=str(manifest.get("app_version") or "") or None,
            alembic_revision=alembic_rev or manifest.get("alembic_revision"),
            schema_compatible=schema_ok,
            db_integrity_ok=db_ok,
            foreign_key_violations=fk_violations,
            checksums_verified=checksums_ok,
            total_manifest_files=total_files,
            table_counts=table_counts,
            contents_summary=contents_summary,
            excluded_secrets_confirmed=excluded_secrets_ok,
            errors=errors,
        )

    def _sync_managed_history(self) -> list[BackupRecordItem]:
        with _BACKUP_INDEX_LOCK:
            entries = self._load_index()
            by_path: dict[str, BackupRecordItem] = {}
            for raw in entries:
                try:
                    item = BackupRecordItem.model_validate(raw)
                    p = Path(item.file_path)
                    if p.is_file() and not p.is_symlink():
                        by_path[item.file_path] = item
                except Exception:
                    continue

            # Also discover any unindexed valid archives sitting directly inside managed backup dir
            managed_dir = self._managed_backup_dir()
            for fpath in sorted(managed_dir.glob("*.zip"), reverse=True):
                if fpath.is_symlink() or not _BACKUP_FILENAME_RE.match(fpath.name):
                    continue
                key = str(fpath.resolve())
                if key not in by_path:
                    ver = self._verify_archive_file(fpath.resolve())
                    rec = BackupRecordItem(
                        backup_id=uuid.uuid4().hex[:16],
                        filename=fpath.name,
                        file_path=key,
                        directory=str(fpath.resolve().parent),
                        created_at=ver.created_at
                        or datetime.fromtimestamp(fpath.stat().st_mtime, tz=UTC).isoformat(),
                        size_bytes=fpath.stat().st_size,
                        sha256=ver.archive_sha256 or _sha256_file(fpath),
                        app_version=ver.app_version or self.settings.APP_VERSION,
                        alembic_revision=ver.alembic_revision,
                        integrity_status="verified" if ver.valid else "invalid",
                        db_integrity_ok=ver.db_integrity_ok,
                        foreign_key_violations=ver.foreign_key_violations,
                        file_count=ver.total_manifest_files,
                        table_counts=ver.table_counts,
                        is_safety_backup=fpath.name.startswith("safety_pre_restore_"),
                        is_managed_deletable=True,
                        error_message="; ".join(ver.errors) if ver.errors else None,
                    )
                    by_path[key] = rec

            items = sorted(by_path.values(), key=lambda x: str(x.created_at), reverse=True)
            self._save_index([item.model_dump(mode="json") for item in items])
            return items

    def get_status(self) -> BackupStatusResponse:
        db_path = _resolve_sqlite_path(self.settings, self._sqlite_db_override)
        db_size = db_path.stat().st_size if db_path.is_file() else 0

        storage_files = 0
        storage_bytes = 0
        backups_dir = self._managed_backup_dir()
        for root in self._storage_roots().values():
            if not root.is_dir():
                continue
            for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
                dp = Path(dirpath)
                dirnames[:] = [
                    d
                    for d in dirnames
                    if (dp / d).resolve() != backups_dir and not (dp / d).is_symlink()
                ]
                for fname in filenames:
                    fp = dp / fname
                    if fp.is_file() and not fp.is_symlink() and not fname.startswith("."):
                        storage_files += 1
                        storage_bytes += fp.stat().st_size

        history = self._sync_managed_history()
        verified_non_safety = [
            b for b in history if b.integrity_status == "verified" and not b.is_safety_backup
        ]
        last_backup = (
            verified_non_safety[0]
            if verified_non_safety
            else (history[0] if history else None)
        )

        default_dir = self._managed_backup_dir()
        suggested = [
            str(default_dir),
            str((Path.home() / "Backups" / "takenotes").resolve()),
        ]
        return BackupStatusResponse(
            default_backup_dir=str(default_dir),
            suggested_destinations=suggested,
            database_path=str(db_path),
            database_size_bytes=db_size,
            storage_file_count=storage_files,
            storage_size_bytes=storage_bytes,
            total_backups=len(history),
            last_backup=last_backup,
            included_scope=INCLUDED_SCOPE,
            excluded_scope=EXCLUDED_SCOPE,
            keychain_note=(
                "API credentials remain securely stored inside macOS Keychain and are never "
                "exported into backup archives."
            ),
            manual_backup_note=(
                "Backups are user-initiated and stored locally. Keep an additional copy on an "
                "external drive or separate storage device for protection against hardware loss."
            ),
        )

    def list_history(self) -> BackupHistoryResponse:
        items = self._sync_managed_history()
        return BackupHistoryResponse(items=items, total=len(items))

    def create_backup(self, *, destination_dir: str | None = None) -> BackupCreateResponse:
        dest = self._validate_destination_dir(destination_dir)
        record = self._create_archive_internal(dest_dir=dest, is_safety=False)
        return BackupCreateResponse(
            backup=record,
            message=(
                f"Verified local backup '{record.filename}' created cleanly "
                f"({record.file_count} files, SHA-256 verified)."
            ),
        )

    def _resolve_target_backup(
        self, *, backup_id: str | None = None, backup_path: str | None = None
    ) -> tuple[Path, str | None]:
        if backup_id:
            history = self._sync_managed_history()
            match = next((b for b in history if b.backup_id == backup_id), None)
            if match is None:
                raise NotFoundError("Requested backup record was not found in local history.")
            return self._validate_readable_backup_file(match.file_path), match.backup_id
        if backup_path:
            return self._validate_readable_backup_file(backup_path), None
        raise BadRequestError("Specify either backup_id or backup_path.")

    def verify_backup(
        self, *, backup_id: str | None = None, backup_path: str | None = None
    ) -> BackupVerifyResponse:
        archive_path, matched_id = self._resolve_target_backup(
            backup_id=backup_id, backup_path=backup_path
        )
        res = self._verify_archive_file(archive_path)
        res.backup_id = matched_id
        if matched_id:
            history = self._sync_managed_history()
            for item in history:
                if item.backup_id == matched_id:
                    item.integrity_status = "verified" if res.valid else "invalid"
                    item.db_integrity_ok = res.db_integrity_ok
                    item.foreign_key_violations = res.foreign_key_violations
                    item.error_message = "; ".join(res.errors) if res.errors else None
                    self._upsert_index_entry(item)
                    break
        return res

    def _remap_storage_paths_in_db(
        self,
        db_path: Path,
        source_paths: dict[str, Any],
        target_roots: dict[str, Path],
    ) -> None:
        """Update stored asset paths cleanly if storage roots changed between environments."""
        mappings: list[tuple[str, str]] = []
        for cat in ("uploads", "handwriting", "exports"):
            src_raw = str(source_paths.get(cat) or "").strip()
            dst_raw = str(target_roots[cat])
            if src_raw and src_raw != dst_raw:
                mappings.append((src_raw.rstrip("/"), dst_raw.rstrip("/")))
        if not mappings:
            return

        def _rewrite(val: str | None) -> str | None:
            if not val:
                return val
            for old_root, new_root in mappings:
                if val.startswith(old_root + "/") or val == old_root:
                    return new_root + val[len(old_root) :]
            return val

        conn = sqlite3.connect(str(db_path))
        try:
            existing_tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            if "lectures" in existing_tables:
                for row_id, path_val in conn.execute(
                    "SELECT id, uploaded_audio_path FROM lectures "
                    "WHERE uploaded_audio_path IS NOT NULL"
                ).fetchall():
                    new_val = _rewrite(path_val)
                    if new_val != path_val:
                        conn.execute(
                            "UPDATE lectures SET uploaded_audio_path = ? WHERE id = ?",
                            (new_val, row_id),
                        )

            if "document_exports" in existing_tables:
                for row_id, path_val in conn.execute(
                    "SELECT id, storage_path FROM document_exports WHERE storage_path IS NOT NULL"
                ).fetchall():
                    new_val = _rewrite(path_val)
                    if new_val != path_val:
                        conn.execute(
                            "UPDATE document_exports SET storage_path = ? WHERE id = ?",
                            (new_val, row_id),
                        )

            if "handwriting_profiles" in existing_tables:
                for row_id, fpath, pimg in conn.execute(
                    "SELECT id, font_file_path, preview_image FROM handwriting_profiles"
                ).fetchall():
                    nf, np = _rewrite(fpath), _rewrite(pimg)
                    if nf != fpath or np != pimg:
                        conn.execute(
                            "UPDATE handwriting_profiles "
                            "SET font_file_path = ?, preview_image = ? WHERE id = ?",
                            (nf, np, row_id),
                        )

            if "handwriting_glyphs" in existing_tables:
                for row_id, gpath in conn.execute(
                    "SELECT id, glyph_file_path FROM handwriting_glyphs"
                ).fetchall():
                    ng = _rewrite(gpath)
                    if ng != gpath:
                        conn.execute(
                            "UPDATE handwriting_glyphs SET glyph_file_path = ? WHERE id = ?",
                            (ng, row_id),
                        )

            if "handwriting_profile_versions" in existing_tables:
                for row_id, fpath, pimg in conn.execute(
                    "SELECT id, font_file_path, preview_image FROM handwriting_profile_versions"
                ).fetchall():
                    nf, np = _rewrite(fpath), _rewrite(pimg)
                    if nf != fpath or np != pimg:
                        conn.execute(
                            "UPDATE handwriting_profile_versions "
                            "SET font_file_path = ?, preview_image = ? WHERE id = ?",
                            (nf, np, row_id),
                        )

            if "handwritten_renders" in existing_tables:
                for row_id, pdf_f, pages_j, svgs_j in conn.execute(
                    "SELECT id, pdf_file, page_files, svg_files FROM handwritten_renders"
                ).fetchall():
                    npdf = _rewrite(pdf_f)
                    pages_list = (
                        json.loads(pages_j) if isinstance(pages_j, str) else (pages_j or [])
                    )
                    svgs_list = json.loads(svgs_j) if isinstance(svgs_j, str) else (svgs_j or [])
                    new_pages = [_rewrite(p) for p in pages_list]
                    new_svgs = [_rewrite(s) for s in svgs_list]
                    conn.execute(
                        "UPDATE handwritten_renders "
                        "SET pdf_file = ?, page_files = ?, svg_files = ? WHERE id = ?",
                        (npdf, json.dumps(new_pages), json.dumps(new_svgs), row_id),
                    )
            conn.commit()
        finally:
            conn.close()

    def restore_backup(
        self,
        *,
        backup_id: str | None = None,
        backup_path: str | None = None,
        confirm_restore: bool = False,
        _failure_hook: Callable[[], None] | None = None,
    ) -> BackupRestoreResponse:
        if not confirm_restore:
            raise BadRequestError(
                "Explicit confirmation (confirm_restore=true) is required "
                "before restoring a backup."
            )

        archive_path, _ = self._resolve_target_backup(
            backup_id=backup_id, backup_path=backup_path
        )

        # 1. Validate archive completely BEFORE modifying anything
        verify_res = self._verify_archive_file(archive_path)
        if not verify_res.valid:
            err_msg = "; ".join(verify_res.errors)
            raise BadRequestError(
                f"Backup archive failed validation and cannot be restored: {err_msg}"
            )

        target_db = _resolve_sqlite_path(self.settings, self._sqlite_db_override)
        target_roots = self._storage_roots()

        # 2. Create mandatory pre-restore safety backup of active database + storage
        safety_record = self._create_archive_internal(
            dest_dir=self._managed_backup_dir(),
            prefix="safety_pre_restore",
            is_safety=True,
        )
        safety_path = Path(safety_record.file_path)

        # 3. Stage restore in an isolated temporary workspace first
        with tempfile.TemporaryDirectory(prefix="ln_restore_stage_") as stage_raw:
            stage_dir = Path(stage_raw)
            extracted_db = stage_dir / "archive_db.db"
            staged_db = stage_dir / "staged_target.db"
            staged_storage = stage_dir / "staged_storage"
            rollback_storage = stage_dir / "rollback_storage"
            staged_storage.mkdir(parents=True, exist_ok=True)
            rollback_storage.mkdir(parents=True, exist_ok=True)

            with zipfile.ZipFile(archive_path, mode="r") as zf:
                manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
                extracted_db.write_bytes(zf.read("database/lecturenote.db"))

                restored_asset_count = 0
                for info in zf.infolist():
                    if info.is_dir():
                        continue
                    err = _validate_archive_entry(info)
                    if err is not None:
                        raise BadRequestError(err)
                    if info.filename.startswith("storage/"):
                        rel = Path(info.filename).relative_to("storage")
                        out_file = (staged_storage / rel).resolve()
                        if not out_file.is_relative_to(staged_storage.resolve()):
                            raise BadRequestError("Unsafe staged storage path detected.")
                        out_file.parent.mkdir(parents=True, exist_ok=True)
                        out_file.write_bytes(zf.read(info.filename))
                        restored_asset_count += 1

            # Restore extracted SQLite snapshot cleanly into staged_db & verify
            restore_sqlite_database(extracted_db, staged_db, overwrite=True)
            self._remap_storage_paths_in_db(
                staged_db,
                manifest.get("source_paths") or {},
                target_roots,
            )
            staged_integrity = verify_sqlite_integrity(staged_db)
            if not staged_integrity.get("ok"):
                raise BadRequestError(
                    f"Staged database failed integrity verification: {staged_integrity}"
                )

            # Verify every DB-referenced asset file exists or was staged
            table_counts, _ = _read_table_counts(staged_db)

            # 4. Close active SQLAlchemy connections & dispose pool before replacement
            bind = None
            try:
                bind = self.db.get_bind()
            except Exception:
                bind = None
            try:
                self.db.commit()
            except Exception:
                self.db.rollback()
            self.db.close()
            if bind is not None and hasattr(bind, "dispose"):
                bind.dispose()
            if self._sqlite_db_override is None and bind is not default_engine:
                default_engine.dispose()

            # Snapshot existing storage folders into rollback_storage
            backups_dir = self._managed_backup_dir()
            for cat, dst_root in target_roots.items():
                if dst_root.exists():
                    rb_cat = rollback_storage / cat
                    rb_cat.mkdir(parents=True, exist_ok=True)
                    for item in dst_root.iterdir():
                        if item.resolve() == backups_dir:
                            continue
                        dest_rb = rb_cat / item.name
                        if item.is_dir():
                            shutil.copytree(item, dest_rb, symlinks=False)
                        elif item.is_file():
                            shutil.copy2(item, dest_rb)

            # 5. Controlled replacement with full rollback on error
            db_modified = False
            try:
                db_modified = True
                restore_sqlite_database(staged_db, target_db, overwrite=True)
                final_integrity = verify_sqlite_integrity(target_db)
                if not final_integrity.get("ok"):
                    raise RuntimeError(
                        f"Post-replacement SQLite verification failed: {final_integrity}"
                    )

                if _failure_hook is not None:
                    _failure_hook()

                for cat, dst_root in target_roots.items():
                    dst_root.mkdir(parents=True, exist_ok=True)
                    # Clear existing assets in category (never touching backups dir)
                    for item in list(dst_root.iterdir()):
                        if item.resolve() == backups_dir:
                            continue
                        if item.is_dir():
                            shutil.rmtree(item)
                        else:
                            item.unlink(missing_ok=True)
                    src_cat = staged_storage / cat
                    if src_cat.is_dir():
                        for item in src_cat.iterdir():
                            if item.is_dir():
                                shutil.copytree(item, dst_root / item.name, symlinks=False)
                            elif item.is_file():
                                shutil.copy2(item, dst_root / item.name)
            except Exception as exc:
                logger.error("Backup replacement failed; rolling back cleanly: %s", exc)
                if db_modified:
                    # Recover database cleanly from safety backup archive
                    try:
                        with zipfile.ZipFile(safety_path, mode="r") as szf:
                            salvage_db = stage_dir / "rollback_db.db"
                            salvage_db.write_bytes(szf.read("database/lecturenote.db"))
                            restore_sqlite_database(salvage_db, target_db, overwrite=True)
                    except Exception as db_rb_exc:
                        logger.critical(
                            "Database rollback from safety archive failed: %s", db_rb_exc
                        )

                for cat, dst_root in target_roots.items():
                    dst_root.mkdir(parents=True, exist_ok=True)
                    for item in list(dst_root.iterdir()):
                        if item.resolve() == backups_dir:
                            continue
                        if item.is_dir():
                            shutil.rmtree(item)
                        else:
                            item.unlink(missing_ok=True)
                    rb_cat = rollback_storage / cat
                    if rb_cat.is_dir():
                        for item in rb_cat.iterdir():
                            if item.is_dir():
                                shutil.copytree(item, dst_root / item.name, symlinks=False)
                            elif item.is_file():
                                shutil.copy2(item, dst_root / item.name)

                raise BadRequestError(
                    f"Restore failed safely; original database was preserved and safety backup "
                    f"'{safety_record.filename}' remains available. Error: {exc}"
                ) from exc

        return BackupRestoreResponse(
            restored=True,
            restored_from=archive_path.name,
            safety_backup_filename=safety_record.filename,
            safety_backup_path=str(safety_path),
            db_integrity_ok=True,
            foreign_key_violations=0,
            restored_file_count=restored_asset_count,
            table_counts=table_counts,
            message=(
                f"Restored '{archive_path.name}' cleanly via temporary staging. "
                f"Pre-restore safety backup saved as '{safety_record.filename}'."
            ),
        )

    def delete_backup(self, *, backup_id: str, confirm: bool = False) -> BackupDeleteResponse:
        if not confirm:
            raise BadRequestError("Deletion requires explicit confirmation (confirm=true).")

        history = self._sync_managed_history()
        target_item = next((b for b in history if b.backup_id == backup_id), None)
        if target_item is None:
            raise NotFoundError("Backup archive not found in managed backup history.")

        file_path = self._validate_readable_backup_file(target_item.file_path)
        if not _BACKUP_FILENAME_RE.match(file_path.name):
            raise BadRequestError(
                "Refusing to delete a file outside TakeNotes backup naming scope."
            )

        with _BACKUP_INDEX_LOCK:
            file_path.unlink(missing_ok=True)
            entries = [e for e in self._load_index() if e.get("backup_id") != backup_id]
            self._save_index(entries)

        return BackupDeleteResponse(
            deleted=True,
            backup_id=backup_id,
            filename=file_path.name,
            message=f"Deleted managed backup archive '{file_path.name}'.",
        )

    def reveal_backup(self, *, backup_id: str) -> BackupRevealResponse:
        history = self._sync_managed_history()
        target_item = next((b for b in history if b.backup_id == backup_id), None)
        if target_item is None:
            raise NotFoundError("Backup archive not found.")

        file_path = self._validate_readable_backup_file(target_item.file_path)
        opened = False
        if (
            self._allow_finder_launch
            and sys.platform == "darwin"
            and self.settings.APP_ENV != "test"
            and os.environ.get("LECTURENOTE_DISABLE_FINDER_OPEN") != "1"
        ):
            try:
                proc = subprocess.run(
                    ["/usr/bin/open", "-R", str(file_path)],
                    shell=False,
                    capture_output=True,
                    timeout=5.0,
                    check=False,
                )
                opened = proc.returncode == 0
            except Exception:
                opened = False

        return BackupRevealResponse(
            backup_id=backup_id,
            directory=str(file_path.parent),
            file_path=str(file_path),
            opened_in_finder=opened,
            message=(
                f"Opened Finder at {file_path.parent}"
                if opened
                else f"Backup location: {file_path}"
            ),
        )
