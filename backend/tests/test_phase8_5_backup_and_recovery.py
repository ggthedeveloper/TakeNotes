"""Phase 8.5 Local Backup & Recovery WAL, integrity & staged restore tests."""

from __future__ import annotations

import json
import sqlite3
import stat
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from app.api.dependencies import get_backup_service
from app.core.config import Settings, get_settings
from app.core.exceptions import BadRequestError
from app.core.security import create_access_token
from app.db.base import Base
from app.db.models.export import DocumentExport
from app.db.models.handwriting import HandwritingProfile
from app.db.models.lecture import Lecture
from app.db.models.notes import NotesDocument, NotesDocumentVersion
from app.db.models.project import Project
from app.db.models.source import Source
from app.db.models.transcript import Transcript, TranscriptSegment
from app.db.models.user import User
from app.db.session import build_engine, get_db
from app.db.sqlite_backup import verify_sqlite_integrity
from app.main import create_app
from app.services.backup_service import BackupService


def _seed_isolated_qa_db(db_path: Path, storage_root: Path) -> dict[str, object]:
    """Create a realistic WAL-mode SQLite database + persistent assets inside tmp_path."""
    uploads_dir = storage_root / "uploads"
    hw_dir = storage_root / "handwriting"
    exports_dir = storage_root / "exports"
    uploads_dir.mkdir(parents=True, exist_ok=True)
    hw_dir.mkdir(parents=True, exist_ok=True)
    exports_dir.mkdir(parents=True, exist_ok=True)

    engine = build_engine(f"sqlite:///{db_path}")
    Base.metadata.create_all(bind=engine)
    SessionCls = sessionmaker(
        bind=engine,
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
    )

    with engine.connect() as conn:
        mode = conn.execute(text("PRAGMA journal_mode")).scalar()
        assert str(mode).lower() == "wal"

    sample_audio = uploads_dir / "lecture1_sample.mp3"
    sample_audio.write_bytes(b"ID3FAKEAUDIOBYTESFORQA")
    sample_font = hw_dir / "custom_hand.ttf"
    sample_font.write_bytes(b"FAKEFONTBYTESFORQA")
    sample_export = exports_dir / "notes_pack.pdf"
    sample_export.write_bytes(b"%PDF-1.4\n%QABACKUPTEST\n")

    with SessionCls() as db:
        user = User(
            name="Backup QA User",
            email="backupqa@example.com",
            hashed_password="$argon2id$v=19$m=65536,t=3,p=4$fakehashvalue",
            preferred_language="en",
            onboarding_status="completed",
            onboarding_step=4,
        )
        db.add(user)
        db.flush()

        project = Project(
            user_id=user.id,
            title="Calculus Persistent Course",
            description="User project preserved across backup & restore",
            status="ready",
            source_type="playlist",
            is_demo=False,
        )
        db.add(project)
        db.flush()

        source = Source(
            user_id=user.id,
            project_id=project.id,
            source_type="video",
            source_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            original_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            youtube_video_id="dQw4w9WgXcQ",
            title="Calculus Lecture Source",
            total_videos=1,
        )
        db.add(source)
        db.flush()

        lecture = Lecture(
            source_id=source.id,
            youtube_video_id="dQw4w9WgXcQ",
            title="Derivatives & Limits",
            original_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            playlist_position=1,
            uploaded_audio_path=str(sample_audio.resolve()),
        )
        db.add(lecture)
        db.flush()

        transcript = Transcript(
            lecture_id=lecture.id,
            language="en",
            original_language="en",
            source_method="subtitle_upload_srt",
            full_text="Limit definition of derivative.",
            status="completed",
        )
        db.add(transcript)
        db.flush()

        seg = TranscriptSegment(
            transcript_id=transcript.id,
            sequence_number=1,
            start_time=0.0,
            end_time=12.0,
            text="Limit definition of derivative.",
        )
        db.add(seg)

        notes_doc = NotesDocument(
            user_id=user.id,
            lecture_id=lecture.id,
            source_id=source.id,
            title="Calculus Study Notes",
            generation_mode="detailed",
            language="en",
            status="completed",
            document_content={"title": "Calculus Study Notes", "sections": []},
            version=1,
        )
        db.add(notes_doc)
        db.flush()

        ver = NotesDocumentVersion(
            document_id=notes_doc.id,
            version_number=1,
            change_summary="Initial notes",
            document_content={"title": "Calculus Study Notes", "sections": []},
        )
        db.add(ver)

        hw_profile = HandwritingProfile(
            user_id=user.id,
            profile_name="My Sample Pen",
            language="en",
            font_file_path=str(sample_font.resolve()),
            generation_status="completed",
            current_version=1,
            is_approved=True,
        )
        db.add(hw_profile)

        export_row = DocumentExport(
            user_id=user.id,
            document_id=notes_doc.id,
            format="pdf",
            status="completed",
            progress=100,
            storage_path=str(sample_export.resolve()),
            file_name="notes_pack.pdf",
            mime_type="application/pdf",
            file_size=len(sample_export.read_bytes()),
        )
        db.add(export_row)
        db.commit()
        user_id = user.id

    # Keep another live WAL write uncheckpointed via open connection to verify WAL backup
    wal_conn = sqlite3.connect(str(db_path))
    wal_conn.execute("PRAGMA journal_mode=WAL")
    wal_conn.execute(
        "UPDATE projects SET description = 'Updated inside uncheckpointed WAL frame' "
        "WHERE title = 'Calculus Persistent Course'"
    )
    wal_conn.commit()
    wal_conn.close()
    engine.dispose()

    return {
        "user_id": user_id,
        "uploads_dir": uploads_dir,
        "hw_dir": hw_dir,
        "exports_dir": exports_dir,
    }


def _build_env_client(
    db_path: Path,
    storage_root: Path,
    backup_root: Path,
    user_id,
) -> tuple[TestClient, Settings, sessionmaker]:
    settings = Settings(
        APP_ENV="test",
        DATABASE_URL=f"sqlite:///{db_path}",
        REDIS_ENABLED=False,
        JWT_SECRET_KEY="test-jwt-secret-key-at-least-32-characters-long",
        GEMINI_API_KEY="AIzaShouldNeverEnterBackupArchive12345",
        OPENAI_API_KEY="sk-proj-ShouldNeverEnterBackupArchive999",
        UPLOAD_STORAGE_DIR=str(storage_root / "uploads"),
        HANDWRITING_STORAGE_DIR=str(storage_root / "handwriting"),
        EXPORTS_STORAGE_DIR=str(storage_root / "exports"),
        BACKUP_STORAGE_DIR=str(backup_root),
    )
    eng = build_engine(settings.DATABASE_URL)
    Sess = sessionmaker(bind=eng, autocommit=False, autoflush=False, expire_on_commit=False)
    app = create_app(settings=settings)

    def _override_db():
        s = Sess()
        try:
            yield s
        finally:
            s.close()

    def _override_backup():
        s = Sess()
        return BackupService(
            s,
            settings=settings,
            sqlite_db_path=db_path,
            allow_finder_launch=False,
        )

    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_backup_service] = _override_backup
    client = TestClient(app)
    token, _ = create_access_token(user_id, settings=settings)
    client.headers.update({"Authorization": f"Bearer {token}"})
    return client, settings, Sess


def test_phase8_5_full_backup_validation_restore_assets_and_secret_exclusion(
    tmp_path: Path,
) -> None:
    src_db = tmp_path / "src_qa.db"
    src_storage = tmp_path / "src_storage"
    backups_dir = tmp_path / "backups"
    custom_dest = tmp_path / "custom_dest"

    seeded = _seed_isolated_qa_db(src_db, src_storage)
    user_id = seeded["user_id"]
    client, _, _ = _build_env_client(src_db, src_storage, backups_dir, user_id)

    # Requires auth
    anon_client = TestClient(create_app(Settings(APP_ENV="test", DATABASE_URL="sqlite:///:memory:")))
    assert anon_client.get("/api/v1/backups/status").status_code == 401

    # Inspect status scope & secret notes
    status_res = client.get("/api/v1/backups/status")
    assert status_res.status_code == 200
    st = status_res.json()
    assert st["total_backups"] == 0
    assert any("SQLite database" in s for s in st["included_scope"])
    assert any("Keychain" in s for s in st["excluded_scope"])
    assert "AIzaShouldNeverEnterBackupArchive" not in str(st)
    assert "sk-proj-ShouldNeverEnterBackupArchive" not in str(st)

    # Create verified ZIP backup in user-chosen destination
    create_res = client.post("/api/v1/backups", json={"destination_dir": str(custom_dest)})
    assert create_res.status_code == 200, create_res.text
    created = create_res.json()["backup"]
    archive_path = Path(created["file_path"])
    assert archive_path.is_file()
    assert archive_path.parent == custom_dest.resolve()
    assert archive_path.name.startswith("lecturenote_backup_")
    assert created["integrity_status"] == "verified"
    assert created["db_integrity_ok"] is True
    assert created["foreign_key_violations"] == 0
    assert created["file_count"] == 5  # db + config + audio + font + export pdf

    # Verify ZIP contents directly: WAL update present, ZERO secrets present
    with zipfile.ZipFile(archive_path, "r") as zf:
        names = set(zf.namelist())
        assert "manifest.json" in names
        assert "database/lecturenote.db" in names
        assert "config/app_settings.json" in names
        assert "storage/uploads/lecture1_sample.mp3" in names
        assert "storage/handwriting/custom_hand.ttf" in names
        assert "storage/exports/notes_pack.pdf" in names
        cfg_text = zf.read("config/app_settings.json").decode("utf-8")
        assert "AIzaShouldNeverEnterBackupArchive" not in cfg_text
        assert "sk-proj-ShouldNeverEnterBackupArchive" not in cfg_text
        assert "test-jwt-secret-key" not in cfg_text

    # Verify endpoint validates manifest + SHA-256 + SQLite + FK checks
    verify_res = client.post("/api/v1/backups/verify", json={"backup_id": created["backup_id"]})
    assert verify_res.status_code == 200
    ver = verify_res.json()
    assert ver["valid"] is True
    assert ver["checksums_verified"] == 5
    assert ver["total_manifest_files"] == 5
    assert ver["excluded_secrets_confirmed"] is True
    assert ver["schema_compatible"] is True
    assert ver["table_counts"]["projects"] == 1
    assert ver["table_counts"]["notes_documents"] == 1

    # Restore into a COMPLETELY SEPARATE target QA database & storage workspace
    dst_db = tmp_path / "dst_qa.db"
    dst_storage = tmp_path / "dst_storage"
    dst_backups = tmp_path / "dst_backups"
    # Give dst_db an older/different initial user & DB so we verify safety backup + replacement
    dst_eng = build_engine(f"sqlite:///{dst_db}")
    Base.metadata.create_all(bind=dst_eng)
    DstSess = sessionmaker(bind=dst_eng, autocommit=False, autoflush=False, expire_on_commit=False)
    with DstSess() as dst_s:
        dst_s.add(
            User(
                id=user_id,
                name="Backup QA User",
                email="backupqa@example.com",
                hashed_password="$argon2id$v=19$m=65536,t=3,p=4$fakehashvalue",
                preferred_language="en",
                onboarding_status="completed",
                onboarding_step=4,
            )
        )
        dst_s.commit()
    dst_eng.dispose()
    dst_client, _, _ = _build_env_client(dst_db, dst_storage, dst_backups, user_id)

    # Confirm required guard: restore without confirm_restore=True must be rejected
    no_confirm = dst_client.post(
        "/api/v1/backups/restore",
        json={"backup_path": str(archive_path), "confirm_restore": False},
    )
    assert no_confirm.status_code == 400

    # Perform real controlled staged restore into dst_db + dst_storage
    restore_res = dst_client.post(
        "/api/v1/backups/restore",
        json={"backup_path": str(archive_path), "confirm_restore": True},
    )
    assert restore_res.status_code == 200, restore_res.text
    rbody = restore_res.json()
    assert rbody["restored"] is True
    assert rbody["db_integrity_ok"] is True
    assert rbody["foreign_key_violations"] == 0
    assert rbody["restored_file_count"] == 3
    assert Path(rbody["safety_backup_path"]).is_file()
    assert Path(rbody["safety_backup_filename"]).name.startswith("safety_pre_restore_")

    # Verify restored SQLite DB integrity, WAL contents, FK integrity, and remapped storage paths
    assert verify_sqlite_integrity(dst_db)["ok"] is True
    conn = sqlite3.connect(str(dst_db))
    try:
        desc = conn.execute("SELECT description FROM projects LIMIT 1").fetchone()[0]
        assert desc == "Updated inside uncheckpointed WAL frame"
        audio_p = conn.execute("SELECT uploaded_audio_path FROM lectures LIMIT 1").fetchone()[0]
        export_p = conn.execute("SELECT storage_path FROM document_exports LIMIT 1").fetchone()[0]
        font_p = conn.execute(
            "SELECT font_file_path FROM handwriting_profiles LIMIT 1"
        ).fetchone()[0]
    finally:
        conn.close()

    assert Path(audio_p).is_file()
    assert Path(export_p).is_file()
    assert Path(font_p).is_file()
    assert Path(audio_p).is_relative_to(dst_storage.resolve())
    assert Path(export_p).is_relative_to(dst_storage.resolve())
    assert Path(font_p).is_relative_to(dst_storage.resolve())

    # Deletion requires confirmation & deletes only managed archive
    no_del = client.delete(f"/api/v1/backups/{created['backup_id']}")
    assert no_del.status_code == 400
    assert archive_path.is_file()

    ok_del = client.delete(f"/api/v1/backups/{created['backup_id']}?confirm=true")
    assert ok_del.status_code == 200
    assert not archive_path.exists()


def test_phase8_5_rejects_corrupt_traversal_secret_incompatible_and_rolls_back_failed_restore(
    tmp_path: Path,
) -> None:
    live_db = tmp_path / "live_safe.db"
    live_storage = tmp_path / "live_storage"
    backups_dir = tmp_path / "live_backups"
    seeded = _seed_isolated_qa_db(live_db, live_storage)
    user_id = seeded["user_id"]

    client, settings, Sess = _build_env_client(live_db, live_storage, backups_dir, user_id)

    # Create a baseline clean backup archive to clone/mutate for security & failure tests
    valid_res = client.post("/api/v1/backups", json={})
    assert valid_res.status_code == 200
    valid_zip = Path(valid_res.json()["backup"]["file_path"])

    # 1. Corrupted non-zip archive
    corrupt_zip = tmp_path / "corrupt_test.zip"
    corrupt_zip.write_bytes(b"NOT_A_VALID_ZIP_BYTES_AT_ALL")
    assert (
        client.post(
            "/api/v1/backups/verify", json={"backup_path": str(corrupt_zip)}
        ).json()["valid"]
        is False
    )
    assert (
        client.post(
            "/api/v1/backups/restore",
            json={"backup_path": str(corrupt_zip), "confirm_restore": True},
        ).status_code
        == 400
    )

    # 2. Missing database archive
    missing_db_zip = tmp_path / "missing_db.zip"
    with zipfile.ZipFile(valid_zip, "r") as src, zipfile.ZipFile(missing_db_zip, "w") as dst:
        for info in src.infolist():
            if info.filename != "database/lecturenote.db":
                dst.writestr(info, src.read(info.filename))
    v_missing = client.post(
        "/api/v1/backups/verify", json={"backup_path": str(missing_db_zip)}
    ).json()
    assert v_missing["valid"] is False
    assert any("database/lecturenote.db" in e for e in v_missing["errors"])

    # 3. Invalid / tampered manifest checksum
    tampered_zip = tmp_path / "tampered_manifest.zip"
    with zipfile.ZipFile(valid_zip, "r") as src, zipfile.ZipFile(tampered_zip, "w") as dst:
        for info in src.infolist():
            if info.filename == "manifest.json":
                mf = json.loads(src.read("manifest.json").decode("utf-8"))
                mf["files"][0]["sha256"] = "0" * 64
                dst.writestr("manifest.json", json.dumps(mf))
            else:
                dst.writestr(info, src.read(info.filename))
    v_tamper = client.post("/api/v1/backups/verify", json={"backup_path": str(tampered_zip)}).json()
    assert v_tamper["valid"] is False
    assert any("Checksum mismatch" in e for e in v_tamper["errors"])

    # 4. Path traversal ZIP entry
    traversal_zip = tmp_path / "traversal.zip"
    with zipfile.ZipFile(valid_zip, "r") as src, zipfile.ZipFile(traversal_zip, "w") as dst:
        for info in src.infolist():
            dst.writestr(info, src.read(info.filename))
        dst.writestr("../../outside_pwn.txt", b"evil")
    v_trav = client.post("/api/v1/backups/verify", json={"backup_path": str(traversal_zip)}).json()
    assert v_trav["valid"] is False
    assert any("traversal" in e.lower() for e in v_trav["errors"])

    # 5. Symbolic link ZIP entry
    symlink_zip = tmp_path / "symlink.zip"
    with zipfile.ZipFile(valid_zip, "r") as src, zipfile.ZipFile(symlink_zip, "w") as dst:
        for info in src.infolist():
            dst.writestr(info, src.read(info.filename))
        sym_info = zipfile.ZipInfo("storage/uploads/sym_link")
        sym_info.create_system = 3  # Unix
        sym_info.external_attr = (stat.S_IFLNK | 0o777) << 16
        dst.writestr(sym_info, b"/etc/passwd")
    v_sym = client.post("/api/v1/backups/verify", json={"backup_path": str(symlink_zip)}).json()
    assert v_sym["valid"] is False
    assert any("symbolic link" in e.lower() for e in v_sym["errors"])

    # 6. Secret-bearing archive (.env / keychain / token)
    secret_zip = tmp_path / "secret_leak.zip"
    with zipfile.ZipFile(valid_zip, "r") as src, zipfile.ZipFile(secret_zip, "w") as dst:
        for info in src.infolist():
            dst.writestr(info, src.read(info.filename))
        dst.writestr("storage/uploads/.env", b"OPENAI_API_KEY=sk-secret")
    v_sec = client.post("/api/v1/backups/verify", json={"backup_path": str(secret_zip)}).json()
    assert v_sec["valid"] is False
    assert v_sec["excluded_secrets_confirmed"] is False

    # 7. Incompatible Alembic schema version inside archive DB
    incompat_zip = tmp_path / "incompatible_schema.zip"
    temp_bad_db = tmp_path / "bad_schema.db"
    with zipfile.ZipFile(valid_zip, "r") as src:
        temp_bad_db.write_bytes(src.read("database/lecturenote.db"))
    bconn = sqlite3.connect(str(temp_bad_db))
    bconn.execute("CREATE TABLE IF NOT EXISTS alembic_version (version_num VARCHAR(32) NOT NULL)")
    bconn.execute("DELETE FROM alembic_version")
    bconn.execute("INSERT INTO alembic_version (version_num) VALUES ('future_v9999_incompatible')")
    bconn.commit()
    bconn.close()
    import hashlib

    bad_db_bytes = temp_bad_db.read_bytes()
    with zipfile.ZipFile(valid_zip, "r") as src, zipfile.ZipFile(incompat_zip, "w") as dst:
        for info in src.infolist():
            if info.filename == "database/lecturenote.db":
                dst.writestr("database/lecturenote.db", bad_db_bytes)
            elif info.filename == "manifest.json":
                mf = json.loads(src.read("manifest.json").decode("utf-8"))
                mf["files"][0]["sha256"] = hashlib.sha256(bad_db_bytes).hexdigest()
                mf["files"][0]["size_bytes"] = len(bad_db_bytes)
                dst.writestr("manifest.json", json.dumps(mf))
            else:
                dst.writestr(info, src.read(info.filename))
    v_incompat = client.post(
        "/api/v1/backups/verify", json={"backup_path": str(incompat_zip)}
    ).json()
    assert v_incompat["valid"] is False
    assert v_incompat["schema_compatible"] is False
    assert (
        client.post(
            "/api/v1/backups/restore",
            json={"backup_path": str(incompat_zip), "confirm_restore": True},
        ).status_code
        == 400
    )

    # 8. Simulated failure preserves original DB and keeps safety pre-restore backup
    # Mutate live_db AFTER valid_zip so we prove rollback preserves newer live work
    lconn = sqlite3.connect(str(live_db))
    lconn.execute("UPDATE projects SET title = 'Post-Backup Live Work Should Survive Failure'")
    lconn.commit()
    lconn.close()

    def _boom() -> None:
        raise OSError("Simulated disk I/O failure mid-replacement")

    with Sess() as db_sess:
        svc = BackupService(
            db_sess,
            settings=settings,
            sqlite_db_path=live_db,
            allow_finder_launch=False,
        )
        with pytest.raises(BadRequestError, match="original database was preserved"):
            svc.restore_backup(
                backup_path=str(valid_zip),
                confirm_restore=True,
                _failure_hook=_boom,
            )

    # Original DB title & storage untouched, plus safety pre-restore archive exists cleanly
    check_conn = sqlite3.connect(str(live_db))
    try:
        title_after = check_conn.execute("SELECT title FROM projects LIMIT 1").fetchone()[0]
    finally:
        check_conn.close()
    assert title_after == "Post-Backup Live Work Should Survive Failure"
    assert (live_storage / "uploads" / "lecture1_sample.mp3").is_file()
    safety_archives = list(backups_dir.glob("safety_pre_restore_*.zip"))
    assert len(safety_archives) >= 1
    assert (
        client.post("/api/v1/backups/verify", json={"backup_path": str(safety_archives[0])}).json()[
            "valid"
        ]
        is True
    )
