"""Phase 7 End-to-End Workflow, Persistence Across Restart & Concurrency Tests."""

from __future__ import annotations

import hashlib
import io
import time
import tracemalloc
import zipfile
from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.api.dependencies import (
    get_analysis_service,
    get_export_service,
    get_handwriting_service,
    get_ingestion_service,
    get_notes_service,
)
from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.models.export import DocumentExport
from app.db.session import get_db
from app.exports.pdf_renderer import validate_pdf_bytes
from app.handwriting.templates import generate_filled_sample_png_for_font
from app.ingestion.cache import MetadataCache
from app.ingestion.youtube_client import YouTubeClient
from app.main import create_app
from app.middleware.rate_limit import auth_rate_limiter
from app.services.analysis_service import AnalysisService
from app.services.export_service import ExportService
from app.services.handwriting_service import HandwritingService
from app.services.ingestion_service import IngestionService
from app.services.notes_service import NotesService
from app.worker import run_maintenance_cycle


def _youtube_mock_transport() -> httpx.MockTransport:
    def _handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "/videos" in url:
            if "dQw4w9WgXcQ" in url:
                return httpx.Response(
                    200,
                    json={
                        "items": [
                            {
                                "id": "dQw4w9WgXcQ",
                                "snippet": {
                                    "title": "Introduction to Linear Algebra",
                                    "description": "Vectors, span, and basis.",
                                    "channelTitle": "MIT OpenCourseWare Mock",
                                    "channelId": "UC_MOCK_MIT",
                                    "thumbnails": {"high": {"url": "https://img.example/v1.jpg"}},
                                },
                                "contentDetails": {"duration": "PT42M10S"},
                                "status": {"privacyStatus": "public", "embeddable": True},
                            }
                        ]
                    },
                )
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": "vid11111111",
                            "snippet": {
                                "title": "Lecture 1: Matrix Operations",
                                "description": "Matrix multiplication.",
                                "channelTitle": "Linear Series",
                                "channelId": "UC_SERIES",
                            },
                            "contentDetails": {"duration": "PT25M00S"},
                            "status": {"privacyStatus": "public"},
                        },
                        {
                            "id": "vid22222222",
                            "snippet": {
                                "title": "Lecture 2: Eigenvalues",
                                "description": "Characteristic polynomials.",
                                "channelTitle": "Linear Series",
                                "channelId": "UC_SERIES",
                            },
                            "contentDetails": {"duration": "PT31M15S"},
                            "status": {"privacyStatus": "public"},
                        },
                    ]
                },
            )
        if "/playlists" in url:
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": "PL_PHASE7_TEST",
                            "snippet": {
                                "title": "Complete Linear Algebra Course",
                                "description": "Two verified lectures plus 1 unavailable item.",
                                "channelTitle": "Linear Series",
                                "channelId": "UC_SERIES",
                            },
                        }
                    ]
                },
            )
        if "/playlistItems" in url:
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "snippet": {
                                "position": 0,
                                "title": "Lecture 1: Matrix Operations",
                                "resourceId": {"videoId": "vid11111111"},
                            },
                            "status": {"privacyStatus": "public"},
                        },
                        {
                            "snippet": {
                                "position": 1,
                                "title": "Private video",
                                "resourceId": {"videoId": "vid_private1"},
                            },
                            "status": {"privacyStatus": "private"},
                        },
                        {
                            "snippet": {
                                "position": 2,
                                "title": "Lecture 2: Eigenvalues",
                                "resourceId": {"videoId": "vid22222222"},
                            },
                            "status": {"privacyStatus": "public"},
                        },
                    ]
                },
            )
        return httpx.Response(404, json={"error": {"message": "Not found"}})

    return httpx.MockTransport(_handler)


def _build_persistent_test_app(
    *,
    db_file: Path,
    storage_root: Path,
) -> tuple[TestClient, sessionmaker[Session], Settings]:
    settings = Settings(
        APP_ENV="test",
        DATABASE_URL=f"sqlite:///{db_file}",
        REDIS_ENABLED=False,
        YOUTUBE_CACHE_TTL_SECONDS=0,
        JWT_SECRET_KEY="phase7-e2e-secret-key-at-least-32-characters-long",
        YOUTUBE_API_KEY="AIzaPhase7MockKeyValueShouldBeRedacted",
        AI_DEFAULT_PROVIDER="mock",
        AI_DEFAULT_MODEL="mock-lecture-v1",
        AUTH_RATE_LIMIT_REQUESTS=100,
        INGESTION_RATE_LIMIT_REQUESTS=100,
        EXPORT_RATE_LIMIT_REQUESTS=100,
        UPLOAD_STORAGE_DIR=str(storage_root / "uploads"),
        HANDWRITING_STORAGE_DIR=str(storage_root / "handwriting"),
        EXPORTS_STORAGE_DIR=str(storage_root / "exports"),
    )
    engine = create_engine(
        settings.DATABASE_URL,
        connect_args={"check_same_thread": False, "timeout": 30.0},
    )

    @event.listens_for(engine, "connect")
    def _set_wal(dbapi_conn, _rec) -> None:
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(
        bind=engine, autocommit=False, autoflush=False, expire_on_commit=False
    )

    def _get_db() -> Generator[Session, None, None]:
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    yt_client = YouTubeClient(
        settings=settings,
        cache=MetadataCache(settings=settings),
        transport=_youtube_mock_transport(),
    )

    from fastapi import Depends

    app = create_app(settings=settings)

    def _override_ingestion(db: Session = Depends(_get_db)) -> IngestionService:
        return IngestionService(
            db,
            session_factory=session_factory,
            settings=settings,
            youtube_client=yt_client,
        )

    def _override_analysis(db: Session = Depends(_get_db)) -> AnalysisService:
        return AnalysisService(db, session_factory=session_factory, settings=settings)

    def _override_notes(db: Session = Depends(_get_db)) -> NotesService:
        return NotesService(db, session_factory=session_factory, settings=settings)

    def _override_hw(db: Session = Depends(_get_db)) -> HandwritingService:
        return HandwritingService(db, session_factory=session_factory, settings=settings)

    def _override_export(db: Session = Depends(_get_db)) -> ExportService:
        return ExportService(db, session_factory=session_factory, settings=settings)

    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_db] = _get_db
    app.dependency_overrides[get_ingestion_service] = _override_ingestion
    app.dependency_overrides[get_analysis_service] = _override_analysis
    app.dependency_overrides[get_notes_service] = _override_notes
    app.dependency_overrides[get_handwriting_service] = _override_hw
    app.dependency_overrides[get_export_service] = _override_export

    return TestClient(app), session_factory, settings


def test_phase7_full_single_lecture_e2e_persistence_and_worker(tmp_path: Path) -> None:
    auth_rate_limiter.reset()
    db_file = tmp_path / "phase7_e2e.db"
    storage_root = tmp_path / "storage"

    srt_content = (
        b"1\n00:00:02,000 --> 00:00:15,000\n"
        b"Welcome to linear algebra. A vector space V satisfies closure under addition.\n\n"
        b"2\n00:00:16,000 --> 00:00:35,000\n"
        b"The linear combination c1*v1 + c2*v2 spans a subspace of R^n.\n\n"
        b"3\n00:00:36,000 --> 00:00:55,000\n"
        b"For example, solve 2x + 3y = 6 with basis vectors e1 and e2.\n"
    )

    client1, session_factory, settings = _build_persistent_test_app(
        db_file=db_file, storage_root=storage_root
    )
    with client1:
        # 1. Register & Login
        reg = client1.post(
            "/api/v1/auth/register",
            json={
                "name": "Phase7 Learner",
                "email": "p7_learner@example.com",
                "password": "StrongPassword123!",
            },
        )
        assert reg.status_code == 201, reg.text
        headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

        # 2. Create Project
        proj = client1.post(
            "/api/v1/projects",
            headers=headers,
            json={"title": "Linear Algebra Fall", "description": "Phase 7 E2E course"},
        )
        assert proj.status_code == 201
        project_id = proj.json()["id"]

        # 3-4. Submit valid YouTube URL -> creates Source + Lecture
        src = client1.post(
            "/api/v1/sources",
            headers=headers,
            json={
                "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                "project_id": project_id,
            },
        )
        assert src.status_code == 201, src.text
        lecture_id = src.json()["lectures"][0]["id"]

        # 5. Upload authorized SRT subtitle transcript
        up = client1.post(
            f"/api/v1/lectures/{lecture_id}/transcript/upload",
            headers=headers,
            files={"file": ("lecture1.srt", srt_content, "application/x-subrip")},
        )
        assert up.status_code == 201, up.text

        # 6-7. Analyze lecture understanding
        ana = client1.post(
            f"/api/v1/lectures/{lecture_id}/analyze",
            headers=headers,
            json={"language": "en", "depth": "standard"},
        )
        assert ana.status_code == 202, ana.text
        ana_res = client1.get(f"/api/v1/lectures/{lecture_id}/analysis", headers=headers)
        assert ana_res.status_code == 200
        assert ana_res.json()["status"] == "completed"

        # 8. Generate Notes
        notes_start = client1.post(
            f"/api/v1/lectures/{lecture_id}/notes",
            headers=headers,
            json={"generation_mode": "detailed", "language": "en"},
        )
        assert notes_start.status_code == 202, notes_start.text
        doc_id = notes_start.json()["document"]["id"]
        doc_res = client1.get(f"/api/v1/notes/{doc_id}", headers=headers)
        assert doc_res.status_code == 200
        doc_data = doc_res.json()
        assert doc_data["status"] == "completed"

        # 9. Edit generated notes -> increments version 1 -> 2
        content = dict(doc_data["document_content"])
        content["overview"] = "Edited in Phase 7 E2E Verification."
        edit_res = client1.patch(
            f"/api/v1/notes/{doc_id}",
            headers=headers,
            json={
                "expected_version": 1,
                "document_content": content,
                "change_summary": "Updated overview",
            },
        )
        assert edit_res.status_code == 200
        assert edit_res.json()["version"] == 2

        # 10. Create My Handwriting profile, upload sample, compile TTF, approve
        prof = client1.post(
            "/api/v1/handwriting/profiles",
            headers=headers,
            json={"profile_name": "My Phase7 Pen", "language": "en"},
        )
        assert prof.status_code == 201
        profile_id = prof.json()["id"]

        fonts_dir = (
            Path(__file__).resolve().parents[1] / "app" / "handwriting" / "assets" / "fonts"
        )
        sample_png = generate_filled_sample_png_for_font(
            language="en",
            font_path=str(fonts_dir / "PatrickHand-Regular.ttf"),
        )
        samp_up = client1.post(
            f"/api/v1/handwriting/profiles/{profile_id}/samples",
            headers=headers,
            files=[("files", ("filled_sample.png", sample_png, "image/png"))],
        )
        assert samp_up.status_code == 200, samp_up.text
        comp = client1.post(
            f"/api/v1/handwriting/profiles/{profile_id}/generate-font",
            headers=headers,
        )
        assert comp.status_code == 202, comp.text
        appr = client1.patch(
            f"/api/v1/handwriting/profiles/{profile_id}",
            headers=headers,
            json={"is_approved": True},
        )
        assert appr.status_code == 200 and appr.json()["is_approved"] is True

        # 11-13. Export PDF, Handwritten PDF (personal profile), PNG, HTML, Markdown, TXT, SVG
        export_ids: dict[str, str] = {}
        t0 = time.perf_counter()
        tracemalloc.start()
        for fmt in ("pdf", "handwritten_pdf", "png", "html", "markdown", "txt", "svg"):
            payload: dict[str, object] = {"document_id": doc_id, "format": fmt}
            if fmt in {"handwritten_pdf", "png"}:
                payload["handwriting_profile_id"] = profile_id
            exp_res = client1.post("/api/v1/exports", headers=headers, json=payload)
            assert exp_res.status_code == 202, exp_res.text
            exp_id = exp_res.json()["id"]
            detail = client1.get(f"/api/v1/exports/{exp_id}", headers=headers)
            assert detail.status_code == 200
            djson = detail.json()
            assert djson["status"] == "completed", djson
            dl = client1.get(f"/api/v1/exports/{exp_id}/download", headers=headers)
            assert dl.status_code == 200
            assert hashlib.sha256(dl.content).hexdigest() == djson["checksum"]
            if fmt in {"pdf", "handwritten_pdf"}:
                assert validate_pdf_bytes(dl.content)["valid"] is True
            export_ids[fmt] = exp_id
        _cur_mem, peak_mem = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        elapsed_exports = time.perf_counter() - t0
        assert peak_mem > 0 and elapsed_exports > 0

        # Concurrent export burst test (5 parallel PNG/TXT/MD/HTML requests)
        def _burst(i: int) -> int:
            r = client1.post(
                "/api/v1/exports",
                headers=headers,
                json={"document_id": doc_id, "format": "txt", "watermark_text": f"BURST-{i}"},
            )
            return r.status_code

        with ThreadPoolExecutor(max_workers=5) as pool:
            statuses = list(pool.map(_burst, range(5)))
        assert all(st == 202 for st in statuses)

    # 14. Simulate full application restart with a fresh TestClient on the SAME DB & storage
    client2, session_factory2, _ = _build_persistent_test_app(
        db_file=db_file, storage_root=storage_root
    )
    with client2:
        login = client2.post(
            "/api/v1/auth/login",
            json={"email": "p7_learner@example.com", "password": "StrongPassword123!"},
        )
        assert login.status_code == 200
        headers2 = {"Authorization": f"Bearer {login.json()['access_token']}"}

        persisted_proj = client2.get(f"/api/v1/projects/{project_id}", headers=headers2)
        assert persisted_proj.status_code == 200

        persisted_doc = client2.get(f"/api/v1/notes/{doc_id}", headers=headers2)
        assert persisted_doc.status_code == 200
        assert persisted_doc.json()["version"] == 2
        assert (
            persisted_doc.json()["document_content"]["overview"]
            == "Edited in Phase 7 E2E Verification."
        )

        history = client2.get(f"/api/v1/exports?document_id={doc_id}", headers=headers2)
        assert history.status_code == 200
        assert history.json()["total"] >= 7

        # Re-download original PDF after simulated restart
        dl_after_restart = client2.get(
            f"/api/v1/exports/{export_ids['pdf']}/download", headers=headers2
        )
        assert dl_after_restart.status_code == 200
        assert dl_after_restart.content[:5] == b"%PDF-"

        # Worker maintenance cycle cleans up expired export
        with session_factory2() as db:
            row = db.get(DocumentExport, UUID(export_ids["txt"]))
            assert row is not None
            row.expires_at = datetime.now(UTC) - timedelta(minutes=10)
            db.add(row)
            db.commit()

        summary = run_maintenance_cycle(session_factory=session_factory2, settings=settings)
        assert summary["cleaned_exports"] >= 1
        assert summary["database_ok"] is True


def test_phase7_playlist_e2e_ordering_and_combined_plus_separate_exports(tmp_path: Path) -> None:
    auth_rate_limiter.reset()
    client, _sf, _cfg = _build_persistent_test_app(
        db_file=tmp_path / "phase7_playlist.db", storage_root=tmp_path / "pl_storage"
    )
    with client:
        reg = client.post(
            "/api/v1/auth/register",
            json={
                "name": "Playlist Learner",
                "email": "p7_playlist@example.com",
                "password": "StrongPassword123!",
            },
        )
        assert reg.status_code == 201
        headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

        src = client.post(
            "/api/v1/sources",
            headers=headers,
            json={"url": "https://www.youtube.com/playlist?list=PL_PHASE7_TEST"},
        )
        assert src.status_code == 201, src.text
        source_id = src.json()["id"]
        lectures = src.json()["lectures"]
        # Unavailable item order preserved cleanly without crash
        assert len(lectures) == 3
        assert [lec["playlist_position"] for lec in lectures] == [0, 1, 2]
        selected = [lec for lec in lectures if lec["youtube_video_id"] != "vid_private1"]
        assert [lec["title"] for lec in selected] == [
            "Lecture 1: Matrix Operations",
            "Lecture 2: Eigenvalues",
        ]

        # Upload distinct SRTs & run per-lecture understanding before playlist synthesis
        for idx, lec in enumerate(selected, start=1):
            srt = (
                f"1\n00:00:01,000 --> 00:00:20,000\n"
                f"Playlist topic {idx}: Linear transformation and rank matrix invariants.\n"
            ).encode()
            up = client.post(
                f"/api/v1/lectures/{lec['id']}/transcript/upload",
                headers=headers,
                files={"file": (f"pl_{idx}.srt", srt, "application/x-subrip")},
            )
            assert up.status_code == 201
            ana_one = client.post(
                f"/api/v1/lectures/{lec['id']}/analyze",
                headers=headers,
                json={"language": "en", "depth": "standard"},
            )
            assert ana_one.status_code == 202
            assert (
                client.get(f"/api/v1/lectures/{lec['id']}/analysis", headers=headers).json()[
                    "status"
                ]
                == "completed"
            )

        # Analyze playlist (cross-lecture concepts & order preservation)
        pl_ana = client.post(
            f"/api/v1/sources/{source_id}/analyze",
            headers=headers,
            json={"language": "en", "depth": "standard"},
        )
        assert pl_ana.status_code == 202, pl_ana.text
        pl_ana_res = client.get(f"/api/v1/sources/{source_id}/analysis", headers=headers)
        assert pl_ana_res.status_code == 200
        assert pl_ana_res.json()["status"] == "completed"

        # Generate Combined Playlist Notes
        pl_notes = client.post(
            f"/api/v1/sources/{source_id}/notes",
            headers=headers,
            json={"generation_mode": "detailed", "language": "en"},
        )
        assert pl_notes.status_code == 202, pl_notes.text
        pl_doc_id = pl_notes.json()["document"]["id"]
        doc_detail = client.get(f"/api/v1/notes/{pl_doc_id}", headers=headers).json()
        assert len(doc_detail["document_content"]["table_of_contents"]) >= 2

        # Export combined + per-lecture ZIP via playlist endpoint
        zip_exp = client.post(
            f"/api/v1/sources/{source_id}/exports",
            headers=headers,
            json={"format": "pdf", "theme": "academic", "playlist_separate_lectures": True},
        )
        assert zip_exp.status_code == 202
        exp_id = zip_exp.json()["id"]
        dl = client.get(f"/api/v1/exports/{exp_id}/download", headers=headers)
        assert dl.status_code == 200
        with zipfile.ZipFile(io.BytesIO(dl.content), "r") as zf:
            names = sorted(n for n in zf.namelist() if n.endswith(".pdf"))
            assert names[0] == "00_combined_playlist.pdf"
            assert len(names) >= 2
            for n in names:
                assert validate_pdf_bytes(zf.read(n))["valid"] is True
