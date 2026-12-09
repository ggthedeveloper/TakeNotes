"""End-to-end API tests for Phase 4 Notes Generation, Versioning, Concurrency, and Auth."""

from __future__ import annotations

from pathlib import Path

import httpx
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker
from tests.conftest import register_and_login

from app.api.dependencies import (
    get_analysis_service,
    get_ingestion_service,
    get_notes_service,
)
from app.core.config import Settings
from app.db.session import get_db
from app.ingestion.cache import MetadataCache
from app.ingestion.youtube_client import YouTubeClient
from app.main import create_app
from app.middleware.rate_limit import auth_rate_limiter
from app.services.analysis_service import AnalysisService
from app.services.ingestion_service import IngestionService
from app.services.notes_service import NotesService


def _mock_yt_transport() -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/playlists"):
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": "PL_PHASE4_9999",
                            "snippet": {
                                "title": "Calculus Foundations",
                                "channelTitle": "Professor X",
                            },
                        }
                    ]
                },
            )
        if path.endswith("/playlistItems"):
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "snippet": {
                                "position": 0,
                                "title": "Limits",
                                "resourceId": {"videoId": "vidP4AAAAAA"},
                            },
                            "contentDetails": {"videoId": "vidP4AAAAAA"},
                        },
                        {
                            "snippet": {
                                "position": 1,
                                "title": "Derivatives",
                                "resourceId": {"videoId": "vidP4BBBBBB"},
                            },
                            "contentDetails": {"videoId": "vidP4BBBBBB"},
                        },
                    ]
                },
            )
        if path.endswith("/videos"):
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": "vidP4AAAAAA",
                            "snippet": {"title": "Limits", "channelTitle": "Professor X"},
                            "contentDetails": {"duration": "PT10M"},
                        },
                        {
                            "id": "vidP4BBBBBB",
                            "snippet": {"title": "Derivatives", "channelTitle": "Professor X"},
                            "contentDetails": {"duration": "PT12M"},
                        },
                    ]
                },
            )
        return httpx.Response(404, json={})

    return httpx.MockTransport(handler)


def _build_phase4_client(db_session: Session, tmp_path: Path) -> TestClient:
    settings = Settings(
        APP_ENV="test",
        DATABASE_URL="sqlite:///:memory:",
        REDIS_ENABLED=False,
        JWT_SECRET_KEY="test-jwt-secret-key-at-least-32-characters-long",
        YOUTUBE_API_KEY="AIzaTestKey1234567890",
        UPLOAD_STORAGE_DIR=str(tmp_path / "uploads"),
        AI_DEFAULT_PROVIDER="mock",
        AI_DEFAULT_MODEL="mock-lecture-v1",
        ANALYSIS_CACHE_TTL_SECONDS=0,
    )
    session_factory = sessionmaker(
        bind=db_session.get_bind(),
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
    )
    cache = MetadataCache(settings)
    yt_client = YouTubeClient(settings, cache=cache, transport=_mock_yt_transport())

    app = create_app(settings=settings)
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_ingestion_service] = lambda: IngestionService(
        db_session,
        session_factory=session_factory,
        settings=settings,
        youtube_client=yt_client,
    )
    app.dependency_overrides[get_analysis_service] = lambda: AnalysisService(
        db_session,
        session_factory=session_factory,
        settings=settings,
        cache=cache,
    )
    app.dependency_overrides[get_notes_service] = lambda: NotesService(
        db_session,
        session_factory=session_factory,
        settings=settings,
        cache=cache,
    )
    return TestClient(app)


def test_phase4_notes_api_lifecycle_concurrency_and_ownership(
    db_session: Session,
    tmp_path: Path,
) -> None:
    auth_rate_limiter.reset()
    client = _build_phase4_client(db_session, tmp_path)

    with client:
        user_a = register_and_login(
            client, name="User A", email="usera_p4@example.com", password="Password123!"
        )
        user_b = register_and_login(
            client, name="User B", email="userb_p4@example.com", password="Password123!"
        )
        headers_a = {"Authorization": f"Bearer {user_a['access_token']}"}
        headers_b = {"Authorization": f"Bearer {user_b['access_token']}"}

        src = client.post(
            "/api/v1/sources",
            headers=headers_a,
            json={"url": "https://www.youtube.com/playlist?list=PL_PHASE4_9999"},
        )
        assert src.status_code == 201, src.text
        source_id = src.json()["id"]
        lectures = sorted(src.json()["lectures"], key=lambda item: item["playlist_position"])
        lec1_id, lec2_id = lectures[0]["id"], lectures[1]["id"]

        # Reject notes generation before Phase 3 analysis exists
        pre_check = client.post(f"/api/v1/lectures/{lec1_id}/notes", headers=headers_a)
        assert pre_check.status_code == 400

        # Upload transcripts and run Phase 3 understanding
        srt = (
            b"1\n00:00:00,000 --> 00:00:06,000\n"
            b"Today we define limits: f(x) approaches L as x approaches c.\n\n"
            b"2\n00:00:06,000 --> 00:00:12,000\n"
            b"For example, 2 + 3 = 5 shows constant limit evaluation.\n"
        )
        for lid in (lec1_id, lec2_id):
            assert (
                client.post(
                    f"/api/v1/lectures/{lid}/transcript/upload",
                    headers=headers_a,
                    files={"file": ("lec.srt", srt, "text/plain")},
                    data={"language": "en"},
                ).status_code
                == 201
            )
            assert (
                client.post(
                    f"/api/v1/lectures/{lid}/analyze",
                    headers=headers_a,
                    json={"provider": "mock", "output_language": "en"},
                ).status_code
                == 202
            )

        # Generate lecture notes (v1)
        start_resp = client.post(
            f"/api/v1/lectures/{lec1_id}/notes",
            headers=headers_a,
            json={"generation_mode": "detailed", "language": "en", "provider": "mock"},
        )
        assert start_resp.status_code == 202
        doc_id = start_resp.json()["document"]["id"]
        job_id = start_resp.json()["job"]["id"]

        job_res = client.get(f"/api/v1/notes/jobs/{job_id}", headers=headers_a)
        assert job_res.status_code == 200
        assert job_res.json()["status"] == "completed"
        assert job_res.json()["progress"] == 100

        doc_res = client.get(f"/api/v1/notes/{doc_id}", headers=headers_a)
        assert doc_res.status_code == 200
        doc_data = doc_res.json()
        assert doc_data["status"] == "completed"
        assert doc_data["version"] == 1
        assert len(doc_data["document_content"]["sections"]) >= 1

        cov_res = client.get(f"/api/v1/notes/{doc_id}/coverage", headers=headers_a)
        assert cov_res.status_code == 200
        assert cov_res.json()["coverage_score"] == 1.0

        # Optimistic edit -> creates v2
        edited_content = dict(doc_data["document_content"])
        edited_content["title"] = "Custom Edited Calculus Notes"
        patch_ok = client.patch(
            f"/api/v1/notes/{doc_id}",
            headers=headers_a,
            json={
                "expected_version": 1,
                "title": "Custom Edited Calculus Notes",
                "document_content": edited_content,
                "change_summary": "Updated document title",
            },
        )
        assert patch_ok.status_code == 200
        assert patch_ok.json()["version"] == 2

        # Stale edit with expected_version=1 -> 409 Conflict
        patch_stale = client.patch(
            f"/api/v1/notes/{doc_id}",
            headers=headers_a,
            json={
                "expected_version": 1,
                "title": "Conflicting Edit",
                "document_content": edited_content,
                "change_summary": "Should conflict",
            },
        )
        assert patch_stale.status_code == 409

        # Restore v1 -> creates v3
        restore_res = client.post(
            f"/api/v1/notes/{doc_id}/restore",
            headers=headers_a,
            json={"version_number": 1},
        )
        assert restore_res.status_code == 200
        assert restore_res.json()["version"] == 3

        # Regenerate in Hinglish Exam Mode -> creates v4
        regen_res = client.post(
            f"/api/v1/notes/{doc_id}/regenerate",
            headers=headers_a,
            json={"generation_mode": "exam", "language": "hinglish"},
        )
        assert regen_res.status_code == 202
        versions_res = client.get(f"/api/v1/notes/{doc_id}/versions", headers=headers_a)
        assert versions_res.status_code == 200
        assert [v["version_number"] for v in versions_res.json()] == [4, 3, 2, 1]

        # Generate combined playlist notes
        pl_notes = client.post(
            f"/api/v1/sources/{source_id}/notes",
            headers=headers_a,
            json={"generation_mode": "professor", "language": "en"},
        )
        assert pl_notes.status_code == 202
        pl_doc_id = pl_notes.json()["document"]["id"]
        pl_doc = client.get(f"/api/v1/notes/{pl_doc_id}", headers=headers_a)
        assert pl_doc.status_code == 200
        assert pl_doc.json()["document_content"]["scope"] == "playlist"

        list_lec = client.get(f"/api/v1/lectures/{lec1_id}/notes", headers=headers_a)
        assert list_lec.status_code == 200
        assert list_lec.json()["total"] == 1

        list_src = client.get(f"/api/v1/sources/{source_id}/notes", headers=headers_a)
        assert list_src.status_code == 200
        assert list_src.json()["total"] >= 2

        # Cross-user authorization checks (User B -> 403 Forbidden)
        assert client.get(f"/api/v1/notes/{doc_id}", headers=headers_b).status_code == 403
        assert (
            client.patch(
                f"/api/v1/notes/{doc_id}",
                headers=headers_b,
                json={
                    "expected_version": 4,
                    "title": "Hijack",
                    "document_content": edited_content,
                    "change_summary": "Hijack",
                },
            ).status_code
            == 403
        )
        assert client.get(f"/api/v1/notes/jobs/{job_id}", headers=headers_b).status_code == 403
        assert (
            client.post(f"/api/v1/sources/{source_id}/notes", headers=headers_b).status_code
            == 403
        )
