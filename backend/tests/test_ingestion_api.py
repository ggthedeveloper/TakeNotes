"""End-to-end API tests for Phase 2 sources, lectures, uploads, transcripts, and jobs."""

import io
import wave
from pathlib import Path

import httpx
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker
from tests.conftest import register_and_login

from app.api.dependencies import get_ingestion_service
from app.core.config import Settings
from app.db.session import get_db
from app.ingestion.cache import MetadataCache
from app.ingestion.youtube_client import YouTubeClient
from app.main import create_app
from app.middleware.rate_limit import auth_rate_limiter
from app.services.ingestion_service import IngestionService
from app.transcripts.contracts import (
    TranscriptAvailability,
    TranscriptContract,
    TranscriptSegmentContract,
)
from app.transcripts.interfaces import BaseTranscriptSource


class _FakePermittedTranscriptSource(BaseTranscriptSource):
    source_method = "youtube_captions"

    def __init__(self, *, should_succeed: bool = True) -> None:
        self.should_succeed = should_succeed

    async def get_supported_languages(self, video_id: str) -> list[str]:
        return ["en"]

    async def get_availability(self, video_id: str) -> TranscriptAvailability:
        return TranscriptAvailability(
            is_available=self.should_succeed,
            available_languages=["en"],
            source_method=self.source_method,
            reason=None if self.should_succeed else "OAuth required",
        )

    async def get_transcript(
        self, video_id: str, language: str | None = None
    ) -> TranscriptContract:
        if not self.should_succeed:
            return TranscriptContract(
                video_id=video_id,
                language=language or "en",
                source_method=self.source_method,
                acquisition_status="unavailable",
                failure_reason="Caption download requires video-owner OAuth.",
            )
        return TranscriptContract(
            video_id=video_id,
            language=language or "en",
            original_language="en",
            transcript_text="First concept. Second concept.",
            segments=[
                TranscriptSegmentContract(
                    sequence_number=1, start_time=0.0, end_time=3.0, text="First concept."
                ),
                TranscriptSegmentContract(
                    sequence_number=2, start_time=3.0, end_time=6.0, text="Second concept."
                ),
            ],
            source_method=self.source_method,
            acquisition_status="completed",
        )


def _mock_youtube_transport() -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/playlists"):
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": "PL1234567890",
                            "snippet": {
                                "title": "Algorithms Course",
                                "channelTitle": "CS Dept",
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
                                "resourceId": {"videoId": "vidAAAAAAAA"},
                            },
                            "contentDetails": {"videoId": "vidAAAAAAAA"},
                        },
                        {
                            "snippet": {
                                "position": 1,
                                "title": "Lecture 2",
                                "resourceId": {"videoId": "vidBBBBBBBB"},
                            },
                            "contentDetails": {"videoId": "vidBBBBBBBB"},
                        },
                    ]
                },
            )
        if path.endswith("/videos"):
            ids = request.url.params.get("id", "").split(",")
            items = []
            for vid in ids:
                if vid:
                    items.append(
                        {
                            "id": vid,
                            "snippet": {
                                "title": f"Title for {vid}",
                                "channelTitle": "CS Dept",
                            },
                            "contentDetails": {"duration": "PT15M"},
                            "status": {"privacyStatus": "public", "uploadStatus": "processed"},
                        }
                    )
            return httpx.Response(200, json={"items": items})
        raise AssertionError(f"Unhandled request: {path}")

    return httpx.MockTransport(handler)


def _make_wav() -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(8000)
        wf.writeframes(b"\x00\x00" * 800)
    return buf.getvalue()


def _build_phase2_client(
    db_session: Session,
    tmp_path: Path,
    *,
    caption_succeeds: bool = True,
    rate_limit: int = 50,
):
    settings = Settings(
        APP_ENV="test",
        DATABASE_URL="sqlite:///:memory:",
        REDIS_ENABLED=False,
        JWT_SECRET_KEY="test-jwt-secret-key-at-least-32-characters-long",
        YOUTUBE_API_KEY="AIzaTestKey1234567890",
        UPLOAD_STORAGE_DIR=str(tmp_path / "uploads"),
        TRANSCRIPTION_PROVIDER="mock",
        INGESTION_RATE_LIMIT_REQUESTS=rate_limit,
    )
    session_factory = sessionmaker(
        bind=db_session.get_bind(),
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
    )
    yt_client = YouTubeClient(
        settings,
        cache=MetadataCache(settings),
        transport=_mock_youtube_transport(),
    )
    transcript_src = _FakePermittedTranscriptSource(should_succeed=caption_succeeds)

    app = create_app(settings=settings)
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_ingestion_service] = lambda: IngestionService(
        db_session,
        session_factory=session_factory,
        settings=settings,
        youtube_client=yt_client,
        transcript_source=transcript_src,
    )
    return TestClient(app), settings


def test_source_preview_create_dedup_selection_ownership_and_delete(
    db_session: Session,
    tmp_path: Path,
) -> None:
    auth_rate_limiter.reset()
    client, _ = _build_phase2_client(db_session, tmp_path)

    with client:
        user_a = register_and_login(client, name="Alice", email="alice.p2@example.com")
        user_b = register_and_login(client, name="Bob", email="bob.p2@example.com")
        headers_a = {"Authorization": f"Bearer {user_a['access_token']}"}
        headers_b = {"Authorization": f"Bearer {user_b['access_token']}"}

        # Preview playlist
        preview = client.post(
            "/api/v1/sources/preview",
            headers=headers_a,
            json={"url": "https://www.youtube.com/playlist?list=PL1234567890"},
        )
        assert preview.status_code == 200
        assert preview.json()["total_videos"] == 2
        assert [v["youtube_video_id"] for v in preview.json()["videos"]] == [
            "vidAAAAAAAA",
            "vidBBBBBBBB",
        ]

        # Create playlist source with only 1 video selected
        created = client.post(
            "/api/v1/sources",
            headers=headers_a,
            json={
                "url": "https://www.youtube.com/playlist?list=PL1234567890",
                "selected_video_ids": ["vidAAAAAAAA"],
            },
        )
        assert created.status_code == 201
        source_data = created.json()
        source_id = source_data["id"]
        assert len(source_data["lectures"]) == 2
        assert source_data["lectures"][0]["is_selected"] is True
        assert source_data["lectures"][1]["is_selected"] is False

        # Duplicate source in same workspace returns 409 Conflict
        dup = client.post(
            "/api/v1/sources",
            headers=headers_a,
            json={"url": "https://www.youtube.com/playlist?list=PL1234567890"},
        )
        assert dup.status_code == 409
        assert dup.json()["error"]["details"]["existing_source_id"] == source_id

        # Update selection -> select all
        sel = client.patch(
            f"/api/v1/sources/{source_id}/selection",
            headers=headers_a,
            json={"select_all": True},
        )
        assert sel.status_code == 200
        assert all(lec["is_selected"] for lec in sel.json()["lectures"])

        # Ownership enforcement for User B
        assert client.get(f"/api/v1/sources/{source_id}", headers=headers_b).status_code == 403
        assert client.delete(f"/api/v1/sources/{source_id}", headers=headers_b).status_code == 403

        # Delete source
        assert client.delete(f"/api/v1/sources/{source_id}", headers=headers_a).status_code == 204
        assert client.get(f"/api/v1/sources/{source_id}", headers=headers_a).status_code == 404


def test_subtitle_upload_transcript_download_and_audio_job_workflow(
    db_session: Session,
    tmp_path: Path,
) -> None:
    auth_rate_limiter.reset()
    client, settings = _build_phase2_client(db_session, tmp_path, caption_succeeds=True)

    with client:
        user_a = register_and_login(client, name="Alice", email="alice.tx@example.com")
        user_b = register_and_login(client, name="Bob", email="bob.tx@example.com")
        headers_a = {"Authorization": f"Bearer {user_a['access_token']}"}
        headers_b = {"Authorization": f"Bearer {user_b['access_token']}"}

        created = client.post(
            "/api/v1/sources",
            headers=headers_a,
            json={"url": "https://www.youtube.com/watch?v=vidCCCCCCCC"},
        )
        assert created.status_code == 201
        source = created.json()
        lecture_id = source["lectures"][0]["id"]

        # 1. Request permitted transcript acquisition (runs in background via TestClient)
        req_job = client.post(
            f"/api/v1/lectures/{lecture_id}/transcript",
            headers=headers_a,
            json={"language": "en"},
        )
        assert req_job.status_code == 202
        job_id = req_job.json()["id"]

        job_status = client.get(f"/api/v1/jobs/{job_id}", headers=headers_a)
        assert job_status.status_code == 200
        assert job_status.json()["status"] == "completed"

        tx = client.get(f"/api/v1/lectures/{lecture_id}/transcript", headers=headers_a)
        assert tx.status_code == 200
        assert len(tx.json()["segments"]) == 2

        # User B cannot access transcript or job
        assert (
            client.get(f"/api/v1/lectures/{lecture_id}/transcript", headers=headers_b).status_code
            == 403
        )
        assert client.get(f"/api/v1/jobs/{job_id}", headers=headers_b).status_code == 403

        # 2. Upload SRT file and verify download formats
        srt_bytes = b"1\n00:00:01,000 --> 00:00:03,000\nUploaded subtitle line.\n"
        up_srt = client.post(
            f"/api/v1/lectures/{lecture_id}/transcript/upload",
            headers=headers_a,
            files={"file": ("lecture.srt", srt_bytes, "application/x-subrip")},
            data={"language": "en"},
        )
        assert up_srt.status_code == 201
        assert up_srt.json()["source_method"] == "subtitle_upload_srt"

        dl_txt = client.get(
            f"/api/v1/lectures/{lecture_id}/transcript/download?format=txt",
            headers=headers_a,
        )
        assert dl_txt.status_code == 200
        assert "Uploaded subtitle line." in dl_txt.text

        dl_vtt = client.get(
            f"/api/v1/lectures/{lecture_id}/transcript/download?format=vtt",
            headers=headers_a,
        )
        assert dl_vtt.status_code == 200
        assert dl_vtt.text.startswith("WEBVTT")

        # 3. Audio upload requires authorization confirmation
        wav = _make_wav()
        unauth_audio = client.post(
            f"/api/v1/lectures/{lecture_id}/audio",
            headers=headers_a,
            files={"file": ("lecture.wav", wav, "audio/wav")},
            data={"user_authorized": "false"},
        )
        assert unauth_audio.status_code == 400

        # Authorized audio upload creates transcription job & stores file securely
        ok_audio = client.post(
            f"/api/v1/lectures/{lecture_id}/audio",
            headers=headers_a,
            files={"file": ("lecture.wav", wav, "audio/wav")},
            data={"user_authorized": "true", "language": "en"},
        )
        assert ok_audio.status_code == 202
        audio_job_id = ok_audio.json()["id"]
        audio_job = client.get(f"/api/v1/jobs/{audio_job_id}", headers=headers_a)
        assert audio_job.status_code == 200
        assert audio_job.json()["status"] == "completed"

        audio_dir = Path(settings.UPLOAD_STORAGE_DIR) / "audio"
        assert len(list(audio_dir.iterdir())) == 1

        # Deleting source cleans up stored audio file from disk
        del_resp = client.delete(f"/api/v1/sources/{source['id']}", headers=headers_a)
        assert del_resp.status_code == 204
        assert len(list(audio_dir.iterdir())) == 0


def test_failed_job_retry_and_ingestion_rate_limit(
    db_session: Session,
    tmp_path: Path,
) -> None:
    auth_rate_limiter.reset()
    client, _ = _build_phase2_client(
        db_session,
        tmp_path,
        caption_succeeds=False,
        rate_limit=5,
    )

    with client:
        user = register_and_login(client, name="Alice", email="alice.rl@example.com")
        headers = {"Authorization": f"Bearer {user['access_token']}"}

        created = client.post(
            "/api/v1/sources",
            headers=headers,
            json={"url": "https://www.youtube.com/watch?v=vidDDDDDDDD"},
        )
        assert created.status_code == 201
        lecture_id = created.json()["lectures"][0]["id"]

        # Caption fails cleanly with OAuth message
        failed_job = client.post(
            f"/api/v1/lectures/{lecture_id}/transcript",
            headers=headers,
        )
        assert failed_job.status_code == 202
        job_id = failed_job.json()["id"]
        checked = client.get(f"/api/v1/jobs/{job_id}", headers=headers)
        assert checked.json()["status"] == "failed"
        assert "OAuth" in checked.json()["error_message"]

        # Retry creates a new job
        retried = client.post(f"/api/v1/jobs/{job_id}/retry", headers=headers)
        assert retried.status_code == 202

        # Exceed rate limit (5 requests/window on /sources/preview)
        for _ in range(5):
            r = client.post(
                "/api/v1/sources/preview",
                headers=headers,
                json={"url": "https://www.youtube.com/watch?v=vidDDDDDDDD"},
            )
            assert r.status_code == 200
        throttled = client.post(
            "/api/v1/sources/preview",
            headers=headers,
            json={"url": "https://www.youtube.com/watch?v=vidDDDDDDDD"},
        )
        assert throttled.status_code == 429


def test_manual_transcript_source_creation_upload_analysis_and_security(
    db_session: Session,
    tmp_path: Path,
) -> None:
    from app.api.dependencies import get_analysis_service, get_notes_service
    from app.services.analysis_service import AnalysisService
    from app.services.notes_service import NotesService

    auth_rate_limiter.reset()
    no_yt_settings = Settings(
        APP_ENV="test",
        DATABASE_URL="sqlite:///:memory:",
        REDIS_ENABLED=False,
        JWT_SECRET_KEY="test-jwt-secret-key-at-least-32-characters-long",
        YOUTUBE_API_KEY=None,
        UPLOAD_STORAGE_DIR=str(tmp_path / "uploads"),
        AI_DEFAULT_PROVIDER="mock",
        TRANSCRIPTION_PROVIDER="mock",
    )
    session_factory = sessionmaker(
        bind=db_session.get_bind(),
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
    )
    app = create_app(settings=no_yt_settings)
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_ingestion_service] = lambda: IngestionService(
        db_session, session_factory=session_factory, settings=no_yt_settings
    )
    app.dependency_overrides[get_analysis_service] = lambda: AnalysisService(
        db_session, session_factory=session_factory, settings=no_yt_settings
    )
    app.dependency_overrides[get_notes_service] = lambda: NotesService(
        db_session, session_factory=session_factory, settings=no_yt_settings
    )
    client = TestClient(app)

    with client:
        alice = register_and_login(client, name="Alice Manual", email="alice.manual@example.com")
        bob = register_and_login(client, name="Bob Manual", email="bob.manual@example.com")
        headers_a = {"Authorization": f"Bearer {alice['access_token']}"}
        headers_b = {"Authorization": f"Bearer {bob['access_token']}"}

        # Confirm YouTube preview returns 503 when YOUTUBE_API_KEY is absent
        yt_preview = client.post(
            "/api/v1/sources/preview",
            headers=headers_a,
            json={"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"},
        )
        assert yt_preview.status_code == 503

        # 1. Create project inline + manual Hindi/Hinglish plain-text lecture without YouTube key
        plain_text = (
            "Welcome to Lecture 1 on Vector Spaces and Eigenvalues.\n"
            "रैखिक बीजगणित में अभिलक्षणिक समीकरण det(A - lambda I) = 0 होता है।\n"
            "Hinglish check: Eigenvector sirf lambda se scale hota hai."
        )
        resp_manual = client.post(
            "/api/v1/sources/manual",
            headers=headers_a,
            json={
                "title": "Linear Algebra Manual Lecture",
                "new_project_title": "Offline Course Workspace",
                "language": "hinglish",
                "transcript_text": plain_text,
                "transcript_format": "text",
            },
        )
        assert resp_manual.status_code == 201
        manual_src = resp_manual.json()
        assert manual_src["source_type"] == "manual_transcript"
        assert manual_src["project_id"] is not None
        assert len(manual_src["lectures"]) == 1
        lec_id = manual_src["lectures"][0]["id"]
        assert manual_src["lectures"][0]["has_transcript"] is True

        tr_resp = client.get(f"/api/v1/lectures/{lec_id}/transcript", headers=headers_a)
        assert tr_resp.status_code == 200
        assert tr_resp.json()["source_method"] == "manual_transcript_text"
        assert len(tr_resp.json()["segments"]) == 3

        # 2. Verify downstream AI Mock analysis & notes generation work on manual lecture
        ana_resp = client.post(
            f"/api/v1/lectures/{lec_id}/analyze",
            headers=headers_a,
            json={"language": "hinglish", "depth": "standard"},
        )
        assert ana_resp.status_code == 202
        notes_resp = client.post(
            f"/api/v1/lectures/{lec_id}/notes",
            headers=headers_a,
            json={"generation_mode": "detailed", "language": "hinglish"},
        )
        assert notes_resp.status_code == 202
        listed_notes = client.get("/api/v1/notes", headers=headers_a)
        assert listed_notes.status_code == 200
        assert listed_notes.json()["total"] == 1

        # 3. Upload SRT & VTT manual sources directly via /sources/manual/upload
        srt_bytes = b"1\n00:00:00,000 --> 00:00:06,000\nFirst manual SRT line.\n"
        up_srt = client.post(
            "/api/v1/sources/manual/upload",
            headers=headers_a,
            files={"file": ("notes.srt", srt_bytes, "application/x-subrip")},
            data={
                "title": "Uploaded SRT Lecture",
                "project_id": manual_src["project_id"],
                "language": "en",
                "transcript_format": "auto",
            },
        )
        assert up_srt.status_code == 201
        srt_lec = up_srt.json()["lectures"][0]["id"]
        assert (
            client.get(f"/api/v1/lectures/{srt_lec}/transcript", headers=headers_a).json()[
                "source_method"
            ]
            == "manual_transcript_srt"
        )

        vtt_bytes = b"WEBVTT\n\n00:00:00.000 --> 00:00:05.000\nManual VTT cue.\n"
        up_vtt = client.post(
            "/api/v1/sources/manual/upload",
            headers=headers_a,
            files={"file": ("notes.vtt", vtt_bytes, "text/vtt")},
            data={"title": "Uploaded VTT Lecture", "language": "en", "transcript_format": "vtt"},
        )
        assert up_vtt.status_code == 201

        # 4. Security: reject binary executable & reject Bob writing into Alice's project
        bad_bin = client.post(
            "/api/v1/sources/manual/upload",
            headers=headers_a,
            files={"file": ("evil.txt", b"MZ\x90\x00binary", "text/plain")},
            data={"title": "Bad Binary", "language": "en", "transcript_format": "auto"},
        )
        assert bad_bin.status_code == 400

        cross_proj = client.post(
            "/api/v1/sources/manual",
            headers=headers_b,
            json={
                "title": "Intrusion",
                "project_id": manual_src["project_id"],
                "language": "en",
                "transcript_text": "Attempt",
                "transcript_format": "text",
            },
        )
        assert cross_proj.status_code == 403
