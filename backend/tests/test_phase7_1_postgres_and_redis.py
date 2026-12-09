"""Phase 7.1 real PostgreSQL 16 and Redis 7 integration tests.

These tests never silently fall back to SQLite when PostgreSQL is required.
When POSTGRES_INTEGRATION_URL / REDIS_INTEGRATION_URL are unset (e.g. offline
macOS workstation without local containers), they skip explicitly and run in
GitHub Actions against ephemeral PostgreSQL 16 and Redis 7 service containers.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.api.dependencies import (
    get_analysis_service,
    get_export_service,
    get_handwriting_service,
    get_ingestion_service,
    get_notes_service,
)
from app.core.config import Settings, get_settings
from app.core.exceptions import RateLimitError
from app.db.models.export import DocumentExport
from app.db.models.lecture import Lecture
from app.db.models.project import Project
from app.db.models.source import Source
from app.db.redis import check_redis_connection, create_redis_client
from app.db.session import build_engine, get_db
from app.ingestion.cache import MetadataCache
from app.jobs.runner import JobRunner
from app.main import create_app
from app.middleware.rate_limit import AuthRateLimiter
from app.services.analysis_service import AnalysisService
from app.services.export_service import ExportService
from app.services.handwriting_service import HandwritingService
from app.services.ingestion_service import IngestionService
from app.services.notes_service import NotesService
from app.worker import run_maintenance_cycle

POSTGRES_URL = os.environ.get("POSTGRES_INTEGRATION_URL", "").strip()
REDIS_URL = os.environ.get("REDIS_INTEGRATION_URL", "").strip()


def _require_postgres_url() -> str:
    if not POSTGRES_URL:
        pytest.skip("POSTGRES_INTEGRATION_URL unset — executed in CI against PostgreSQL 16.")
    if not POSTGRES_URL.startswith("postgresql"):
        pytest.fail("Refusing non-PostgreSQL DSN in PostgreSQL 16 integration test.")
    return POSTGRES_URL


def _build_pg_settings(pg_url: str, storage_root: Path, *, redis_url: str = "") -> Settings:
    return Settings(
        APP_ENV="test",
        DATABASE_URL=pg_url,
        REDIS_ENABLED=bool(redis_url),
        REDIS_URL=redis_url or "redis://localhost:6379/0",
        JWT_SECRET_KEY="ci-ephemeral-jwt-secret-key-at-least-32-characters-long",
        AI_DEFAULT_PROVIDER="mock",
        AI_DEFAULT_MODEL="mock-lecture-v1",
        AUTH_RATE_LIMIT_REQUESTS=100,
        INGESTION_RATE_LIMIT_REQUESTS=100,
        EXPORT_RATE_LIMIT_REQUESTS=100,
        UPLOAD_STORAGE_DIR=str(storage_root / "uploads"),
        HANDWRITING_STORAGE_DIR=str(storage_root / "handwriting"),
        EXPORTS_STORAGE_DIR=str(storage_root / "exports"),
    )


def _wire_pg_app(settings: Settings) -> tuple[TestClient, sessionmaker[Session]]:
    engine = build_engine(settings.DATABASE_URL)
    sf = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)

    def _get_db() -> Generator[Session, None, None]:
        db = sf()
        try:
            yield db
        finally:
            db.close()

    def _ing(db: Session = Depends(_get_db)) -> IngestionService:
        return IngestionService(db, session_factory=sf, settings=settings)

    def _ana(db: Session = Depends(_get_db)) -> AnalysisService:
        return AnalysisService(db, session_factory=sf, settings=settings)

    def _notes(db: Session = Depends(_get_db)) -> NotesService:
        return NotesService(db, session_factory=sf, settings=settings)

    def _hw(db: Session = Depends(_get_db)) -> HandwritingService:
        return HandwritingService(db, session_factory=sf, settings=settings)

    def _exp(db: Session = Depends(_get_db)) -> ExportService:
        return ExportService(db, session_factory=sf, settings=settings)

    app = create_app(settings=settings)
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_db] = _get_db
    app.dependency_overrides[get_ingestion_service] = _ing
    app.dependency_overrides[get_analysis_service] = _ana
    app.dependency_overrides[get_notes_service] = _notes
    app.dependency_overrides[get_handwriting_service] = _hw
    app.dependency_overrides[get_export_service] = _exp
    return TestClient(app), sf


def test_phase7_1_postgresql16_migrations_constraints_isolation_and_persistence(
    tmp_path: Path,
) -> None:
    pg_url = _require_postgres_url()
    backend_dir = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "alembic"))

    prev_db = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = pg_url
    get_settings.cache_clear()
    try:
        # 1. Verify upgrade/downgrade/upgrade from clean database
        command.upgrade(alembic_cfg, "head")
        command.downgrade(alembic_cfg, "-1")
        command.upgrade(alembic_cfg, "head")
    finally:
        if prev_db is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = prev_db
        get_settings.cache_clear()

    # 2. Schema, dialect types (UUID/JSONB), foreign keys & rollback check
    engine = create_engine(pg_url, pool_pre_ping=True)
    insp = inspect(engine)
    tables = set(insp.get_table_names())
    expected_tables = {
        "users",
        "projects",
        "sources",
        "lectures",
        "transcripts",
        "lecture_analyses",
        "notes_documents",
        "notes_document_versions",
        "handwriting_profiles",
        "document_exports",
    }
    assert expected_tables.issubset(tables)
    export_cols = {c["name"]: c for c in insp.get_columns("document_exports")}
    assert "JSONB" in str(export_cols["configuration"]["type"]).upper()
    assert "UUID" in str(export_cols["id"]["type"]).upper()
    assert len(insp.get_foreign_keys("document_exports")) >= 2
    assert len(insp.get_indexes("document_exports")) >= 2

    sf_raw = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    with sf_raw() as db:
        with pytest.raises(IntegrityError):
            db.add(Project(user_id=uuid.uuid4(), title="Orphan PG Project"))
            db.commit()
        db.rollback()
        db.execute(text("SELECT 1"))

    # 3. Full E2E persistence + user isolation + concurrent requests across app restart
    settings = _build_pg_settings(pg_url, tmp_path / "pg_storage")
    client1, sf1 = _wire_pg_app(settings)
    with client1:
        reg_a = client1.post(
            "/api/v1/auth/register",
            json={
                "name": "PG Alice",
                "email": f"pg_alice_{uuid.uuid4().hex[:6]}@example.com",
                "password": "StrongPassword123!",
            },
        )
        assert reg_a.status_code == 201, reg_a.text
        tok_a = reg_a.json()["access_token"]
        uid_a = uuid.UUID(reg_a.json()["user"]["id"])
        hdr_a = {"Authorization": f"Bearer {tok_a}"}

        reg_b = client1.post(
            "/api/v1/auth/register",
            json={
                "name": "PG Bob",
                "email": f"pg_bob_{uuid.uuid4().hex[:6]}@example.com",
                "password": "StrongPassword123!",
            },
        )
        assert reg_b.status_code == 201
        hdr_b = {"Authorization": f"Bearer {reg_b.json()['access_token']}"}

        proj = client1.post(
            "/api/v1/projects",
            headers=hdr_a,
            json={"title": "PG 16 Verification", "description": "Real Postgres persistence"},
        )
        assert proj.status_code == 201
        project_id = proj.json()["id"]
        assert client1.get(f"/api/v1/projects/{project_id}", headers=hdr_b).status_code == 403

        with sf1() as db:
            src = Source(
                user_id=uid_a,
                project_id=uuid.UUID(project_id),
                source_type="youtube_video",
                source_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                original_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                youtube_video_id="dQw4w9WgXcQ",
                title="PG Vector Lecture",
            )
            db.add(src)
            db.flush()
            lec = Lecture(
                source_id=src.id,
                youtube_video_id="dQw4w9WgXcQ",
                title="PG Lecture 1",
                original_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                playlist_position=0,
            )
            db.add(lec)
            db.commit()
            lecture_id = str(lec.id)

        srt = (
            b"1\n00:00:01,000 --> 00:00:15,000\n"
            b"Postgres JSONB and UUID transactional integrity.\n"
        )
        assert (
            client1.post(
                f"/api/v1/lectures/{lecture_id}/transcript/upload",
                headers=hdr_a,
                files={"file": ("pg.srt", srt, "application/x-subrip")},
            ).status_code
            == 201
        )
        assert (
            client1.post(
                f"/api/v1/lectures/{lecture_id}/analyze", headers=hdr_a, json={"language": "en"}
            ).status_code
            == 202
        )
        notes_res = client1.post(
            f"/api/v1/lectures/{lecture_id}/notes",
            headers=hdr_a,
            json={"generation_mode": "detailed", "language": "en"},
        )
        assert notes_res.status_code == 202
        doc_id = notes_res.json()["document"]["id"]
        doc_body = client1.get(f"/api/v1/notes/{doc_id}", headers=hdr_a).json()["document_content"]
        doc_body["overview"] = "PG Restart Persisted Edit"
        patch_res = client1.patch(
            f"/api/v1/notes/{doc_id}",
            headers=hdr_a,
            json={"expected_version": 1, "document_content": doc_body, "change_summary": "PG v2"},
        )
        assert patch_res.status_code == 200
        assert patch_res.json()["version"] == 2

        def _concurrent_export(i: int) -> int:
            return client1.post(
                "/api/v1/exports",
                headers=hdr_a,
                json={"document_id": doc_id, "format": "txt", "watermark_text": f"PG-{i}"},
            ).status_code

        with ThreadPoolExecutor(max_workers=4) as pool:
            assert all(code == 202 for code in pool.map(_concurrent_export, range(4)))

    # 4. Simulated restart on fresh FastAPI instance against the same PostgreSQL 16 DB
    client2, sf2 = _wire_pg_app(settings)
    with client2:
        health_ready = client2.get("/api/v1/health/ready")
        assert health_ready.status_code == 200
        assert "postgresql" in health_ready.json()["detail"].lower()
        assert client2.get(f"/api/v1/notes/{doc_id}", headers=hdr_a).json()["version"] == 2
        exports_hist = client2.get(f"/api/v1/exports?document_id={doc_id}", headers=hdr_a).json()
        assert exports_hist["total"] >= 4
        with sf2() as db:
            first_exp = db.get(DocumentExport, uuid.UUID(exports_hist["items"][0]["id"]))
            assert first_exp is not None
            first_exp.expires_at = datetime.now(UTC) - timedelta(minutes=5)
            db.add(first_exp)
            db.commit()
        cycle = run_maintenance_cycle(session_factory=sf2, settings=settings)
        assert cycle["cleaned_exports"] >= 1
        assert cycle["database_ok"] is True


def test_phase7_1_redis7_connection_rate_limit_cache_worker_and_degradation(
    tmp_path: Path,
) -> None:
    if not REDIS_URL:
        pytest.skip("REDIS_INTEGRATION_URL unset — executed in CI against Redis 7.")

    cfg = Settings(
        APP_ENV="test",
        DATABASE_URL=POSTGRES_URL or f"sqlite:///{tmp_path / 'redis_test.db'}",
        REDIS_ENABLED=True,
        REDIS_URL=REDIS_URL,
        YOUTUBE_CACHE_TTL_SECONDS=30,
        AUTH_RATE_LIMIT_REQUESTS=2,
        AUTH_RATE_LIMIT_WINDOW_SECONDS=30,
        EXPORTS_STORAGE_DIR=str(tmp_path / "redis_exports"),
    )

    conn_status = check_redis_connection(cfg)
    assert conn_status == {
        "enabled": True,
        "status": "healthy",
        "detail": "Connected (redis)",
    }

    r_client = create_redis_client(cfg)
    assert r_client is not None
    key_prefix = f"p71_{uuid.uuid4().hex[:8]}"
    try:
        # 1. Rate limiter enforcement in real Redis 7
        limiter = AuthRateLimiter()
        limiter.check(f"{key_prefix}_rl", settings=cfg, limit=2, window=30)
        limiter.check(f"{key_prefix}_rl", settings=cfg, limit=2, window=30)
        with pytest.raises(RateLimitError):
            limiter.check(f"{key_prefix}_rl", settings=cfg, limit=2, window=30)
        assert r_client.ttl(f"ratelimit:{key_prefix}_rl") > 0

        # 2. MetadataCache roundtrip in real Redis 7
        cache = MetadataCache(settings=cfg)
        cache.set_json(f"{key_prefix}_yt", {"title": "Redis Cached Video"})
        assert r_client.get(f"ytmeta:{key_prefix}_yt") is not None
        assert cache.get_json(f"{key_prefix}_yt") == {"title": "Redis Cached Video"}

        # 3. JobRunner reports redis_assisted mode when Redis is healthy
        engine = build_engine(cfg.DATABASE_URL)
        sf = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)
        runner = JobRunner(session_factory=sf, settings=cfg)
        assert runner._execution_mode() == "redis_assisted"
    finally:
        r_client.delete(f"ratelimit:{key_prefix}_rl", f"ytmeta:{key_prefix}_yt")
        r_client.close()

    # 4. Graceful degradation when Redis is unavailable
    bad_cfg = Settings(
        APP_ENV="test",
        REDIS_ENABLED=True,
        REDIS_URL="redis://127.0.0.1:16399/0",
    )
    assert check_redis_connection(bad_cfg)["status"] == "unhealthy"
