"""End-to-end API tests for Phase 3 Lecture & Playlist Understanding endpoints."""

from pathlib import Path

import httpx
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker
from tests.conftest import register_and_login

from app.api.dependencies import get_analysis_service, get_ingestion_service
from app.core.config import Settings
from app.db.session import get_db
from app.ingestion.cache import MetadataCache
from app.ingestion.youtube_client import YouTubeClient
from app.main import create_app
from app.middleware.rate_limit import auth_rate_limiter
from app.services.analysis_service import AnalysisService
from app.services.ingestion_service import IngestionService


def _mock_yt_transport() -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/playlists"):
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": "PL_PHASE3_1234",
                            "snippet": {
                                "title": "Linear Algebra Series",
                                "channelTitle": "MIT OCW",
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
                                "title": "Lecture 1",
                                "resourceId": {"videoId": "vidP3AAAAAA"},
                            },
                            "contentDetails": {"videoId": "vidP3AAAAAA"},
                        },
                        {
                            "snippet": {
                                "position": 1,
                                "title": "Lecture 2",
                                "resourceId": {"videoId": "vidP3BBBBBB"},
                            },
                            "contentDetails": {"videoId": "vidP3BBBBBB"},
                        },
                    ]
                },
            )
        if path.endswith("/videos"):
            ids = request.url.params.get("id", "").split(",")
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": vid,
                            "snippet": {"title": f"Lecture {vid}", "channelTitle": "MIT OCW"},
                            "contentDetails": {"duration": "PT20M"},
                            "status": {"privacyStatus": "public", "uploadStatus": "processed"},
                        }
                        for vid in ids
                        if vid
                    ]
                },
            )
        raise AssertionError(f"Unhandled path {path}")

    return httpx.MockTransport(handler)


def _build_phase3_client(db_session: Session, tmp_path: Path) -> TestClient:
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
    return TestClient(app)


def test_lecture_and_playlist_analysis_lifecycle_versions_and_ownership(
    db_session: Session,
    tmp_path: Path,
) -> None:
    auth_rate_limiter.reset()
    client = _build_phase3_client(db_session, tmp_path)

    with client:
        user_a = register_and_login(client, name="Alice", email="alice.p3@example.com")
        user_b = register_and_login(client, name="Bob", email="bob.p3@example.com")
        headers_a = {"Authorization": f"Bearer {user_a['access_token']}"}
        headers_b = {"Authorization": f"Bearer {user_b['access_token']}"}

        # Create playlist source with 2 lectures
        src = client.post(
            "/api/v1/sources",
            headers=headers_a,
            json={"url": "https://www.youtube.com/playlist?list=PL_PHASE3_1234"},
        ).json()
        source_id = src["id"]
        lec1_id = src["lectures"][0]["id"]
        lec2_id = src["lectures"][1]["id"]

        # Analyzing without transcript fails with 400
        no_tx = client.post(f"/api/v1/lectures/{lec1_id}/analyze", headers=headers_a)
        assert no_tx.status_code == 400

        # Upload SRT transcripts for both lectures with shared concept
        srt1 = (
            b"1\n00:00:00,000 --> 00:00:05,000\n"
            b"Eigenvalues are defined as scalars satisfying A v = lambda v.\n\n"
            b"2\n00:00:05,000 --> 00:00:10,000\n"
            b"For example, consider a 2x2 diagonal matrix.\n"
        )
        srt2 = (
            b"1\n00:00:00,000 --> 00:00:05,000\n"
            b"Eigenvalues are defined as scalars satisfying A v = lambda v.\n\n"
            b"2\n00:00:05,000 --> 00:00:10,000\n"
            b"Important: symmetric matrices have real eigenvalues.\n"
        )
        assert (
            client.post(
                f"/api/v1/lectures/{lec1_id}/transcript/upload",
                headers=headers_a,
                files={"file": ("l1.srt", srt1, "text/plain")},
                data={"language": "en"},
            ).status_code
            == 201
        )
        assert (
            client.post(
                f"/api/v1/lectures/{lec2_id}/transcript/upload",
                headers=headers_a,
                files={"file": ("l2.srt", srt2, "text/plain")},
                data={"language": "en"},
            ).status_code
            == 201
        )

        # Start Lecture 1 analysis (v1)
        a1 = client.post(
            f"/api/v1/lectures/{lec1_id}/analyze",
            headers=headers_a,
            json={"provider": "mock", "output_language": "en", "analysis_depth": "standard"},
        )
        assert a1.status_code == 202
        a1_id = a1.json()["analysis"]["id"]

        latest1 = client.get(f"/api/v1/lectures/{lec1_id}/analysis", headers=headers_a)
        assert latest1.status_code == 200
        assert latest1.json()["status"] == "completed"
        assert latest1.json()["analysis_version"] == 1
        assert latest1.json()["structured_output"]["source_coverage"] > 0.0
        assert len(latest1.json()["chunks"]) >= 1

        # Regenerate Lecture 1 analysis (v2 in Hinglish) without destroying v1
        a1_v2 = client.post(
            f"/api/v1/lectures/{lec1_id}/analyze",
            headers=headers_a,
            json={"provider": "mock", "output_language": "hinglish", "analysis_depth": "deep"},
        )
        assert a1_v2.status_code == 202

        history = client.get(f"/api/v1/lectures/{lec1_id}/analysis/history", headers=headers_a)
        assert history.status_code == 200
        assert history.json()["total"] == 2
        assert [item["analysis_version"] for item in history.json()["items"]] == [2, 1]

        by_id = client.get(f"/api/v1/analyses/{a1_id}", headers=headers_a)
        assert by_id.status_code == 200
        assert by_id.json()["analysis_version"] == 1

        # Analyze Lecture 2
        assert (
            client.post(f"/api/v1/lectures/{lec2_id}/analyze", headers=headers_a).status_code
            == 202
        )

        # Playlist-level analysis
        pl_start = client.post(f"/api/v1/sources/{source_id}/analyze", headers=headers_a)
        assert pl_start.status_code == 202

        pl_get = client.get(f"/api/v1/sources/{source_id}/analysis", headers=headers_a)
        assert pl_get.status_code == 200
        assert pl_get.json()["status"] == "completed"
        pl_out = pl_get.json()["structured_output"]
        assert len(pl_out["lecture_summaries"]) == 2
        assert len(pl_out["repeated_concepts"]) >= 1

        # Ownership checks for User B
        assert (
            client.post(f"/api/v1/lectures/{lec1_id}/analyze", headers=headers_b).status_code == 403
        )
        assert (
            client.get(f"/api/v1/lectures/{lec1_id}/analysis", headers=headers_b).status_code == 403
        )
        assert client.get(f"/api/v1/analyses/{a1_id}", headers=headers_b).status_code == 403
        r_pl_post = client.post(f"/api/v1/sources/{source_id}/analyze", headers=headers_b)
        assert r_pl_post.status_code == 403
        r_pl_get = client.get(f"/api/v1/sources/{source_id}/analysis", headers=headers_b)
        assert r_pl_get.status_code == 403
