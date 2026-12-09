"""End-to-end API tests for Phase 6 Document Studio, Multi-Format Exports, Cleanup & Security."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker
from tests.conftest import register_and_login

from app.api.dependencies import get_export_service
from app.core.config import Settings
from app.db.models.export import DocumentExport
from app.db.models.notes import NotesDocument
from app.db.models.source import Source
from app.db.session import get_db
from app.main import create_app
from app.middleware.rate_limit import auth_rate_limiter
from app.notes.schemas import ContentBlock, LectureNotesDocument, NotesSection
from app.services.export_service import ExportService


def _build_phase6_client(
    db_session: Session, tmp_path: Path
) -> tuple[TestClient, sessionmaker[Session], Path]:
    export_dir = tmp_path / "exports_private"
    settings = Settings(
        APP_ENV="test",
        DATABASE_URL="sqlite:///:memory:",
        REDIS_ENABLED=False,
        JWT_SECRET_KEY="test-jwt-secret-key-at-least-32-characters-long",
        EXPORTS_STORAGE_DIR=str(export_dir),
        EXPORT_RATE_LIMIT_REQUESTS=30,
        EXPORT_RATE_LIMIT_WINDOW_SECONDS=60,
    )
    session_factory = sessionmaker(
        bind=db_session.get_bind(),
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
    )
    app = create_app(settings=settings)
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_export_service] = lambda: ExportService(
        db_session,
        session_factory=session_factory,
        settings=settings,
    )
    return TestClient(app), session_factory, export_dir


def _seed_notes(
    db_session: Session, user_id: UUID, *, source_id: UUID | None = None
) -> NotesDocument:
    notes_model = LectureNotesDocument(
        title="Fourier Transforms & Signal Processing",
        subtitle="Phase 6 Export Verification",
        overview="Continuous and discrete Fourier analysis.",
        scope="playlist" if source_id else "lecture",
        source_id=str(source_id) if source_id else None,
        sections=[
            NotesSection(
                section_id="sec-1",
                title="Continuous Fourier Transform",
                sequence_number=1,
                lecture_id="lec-1",
                lecture_title="Lecture 1",
                blocks=[
                    ContentBlock(
                        block_id="b-1",
                        block_type="definition",
                        title="Fourier Integral",
                        text="Decomposes a time-domain signal into constituent frequencies.",
                    ),
                    ContentBlock(
                        block_id="b-2",
                        block_type="equation",
                        title="Transform Pair",
                        latex=r"X(\omega) = \int_{-\infty}^{\infty} x(t)e^{-j\omega t}dt",
                    ),
                ],
            ),
            NotesSection(
                section_id="sec-2",
                title="Discrete Sampling Theorem",
                sequence_number=2,
                lecture_id="lec-2",
                lecture_title="Lecture 2",
                blocks=[
                    ContentBlock(
                        block_id="b-3",
                        block_type="paragraph",
                        title="Nyquist Rate",
                        text="Sample at least twice the highest signal bandwidth.",
                    )
                ],
            ),
        ],
    )
    row = NotesDocument(
        user_id=user_id,
        source_id=source_id,
        title=notes_model.title,
        generation_mode="detailed",
        language="en",
        status="completed",
        document_content=notes_model.model_dump(mode="json"),
        version=1,
    )
    db_session.add(row)
    db_session.commit()
    db_session.refresh(row)
    return row


def test_phase6_exports_full_api_lifecycle_and_ownership(
    db_session: Session,
    tmp_path: Path,
) -> None:
    auth_rate_limiter.reset()
    client, _session_factory, export_dir = _build_phase6_client(db_session, tmp_path)

    with client:
        user_a = register_and_login(
            client, name="Alice Export", email="alice_exp@example.com", password="Password123!"
        )
        user_b = register_and_login(
            client, name="Bob Export", email="bob_exp@example.com", password="Password123!"
        )
        headers_a = {"Authorization": f"Bearer {user_a['access_token']}"}
        headers_b = {"Authorization": f"Bearer {user_b['access_token']}"}
        uid_a = UUID(str(user_a["user"]["id"]))

        source_row = Source(
            user_id=uid_a,
            source_type="youtube_playlist",
            source_url="https://www.youtube.com/playlist?list=PLTEST123",
            original_url="https://www.youtube.com/playlist?list=PLTEST123",
            title="Signals Playlist",
        )
        db_session.add(source_row)
        db_session.commit()
        db_session.refresh(source_row)

        doc_a = _seed_notes(db_session, uid_a, source_id=source_row.id)

        # 1. User A can list notes, User B sees empty list
        list_notes_a = client.get("/api/v1/notes", headers=headers_a)
        assert list_notes_a.status_code == 200
        assert list_notes_a.json()["total"] == 1
        assert client.get("/api/v1/notes", headers=headers_b).json()["total"] == 0

        # 2. Preview endpoints across formats
        for fmt in ("pdf", "handwritten_pdf", "html", "markdown", "txt", "svg"):
            prev = client.post(
                "/api/v1/exports/preview",
                headers=headers_a,
                json={"document_id": str(doc_a.id), "format": fmt},
            )
            assert prev.status_code == 200, f"Preview failed for {fmt}: {prev.text}"
            pdata = prev.json()
            if fmt in {"pdf", "handwritten_pdf"}:
                assert len(pdata["preview_base64"]) > 100
            else:
                assert pdata["content_text"]

        # 3. Create actual PDF, handwritten_pdf, HTML, Markdown, TXT, PNG, SVG exports & download
        for fmt in ("pdf", "handwritten_pdf", "html", "markdown", "txt", "png", "svg"):
            create_res = client.post(
                "/api/v1/exports",
                headers=headers_a,
                json={
                    "document_id": str(doc_a.id),
                    "format": fmt,
                    "theme": "modern",
                    "page_size": "A4",
                },
            )
            assert create_res.status_code == 202, create_res.text
            exp_id = create_res.json()["id"]

            detail = client.get(f"/api/v1/exports/{exp_id}", headers=headers_a)
            assert detail.status_code == 200
            djson = detail.json()
            assert djson["status"] == "completed", djson
            assert "storage_path" not in djson

            # Cross-user isolation
            assert client.get(f"/api/v1/exports/{exp_id}", headers=headers_b).status_code == 403
            assert (
                client.get(f"/api/v1/exports/{exp_id}/download", headers=headers_b).status_code
                == 403
            )
            assert client.delete(f"/api/v1/exports/{exp_id}", headers=headers_b).status_code == 403

            dl = client.get(f"/api/v1/exports/{exp_id}/download", headers=headers_a)
            assert dl.status_code == 200
            assert hashlib.sha256(dl.content).hexdigest() == djson["checksum"]

            if fmt in {"pdf", "handwritten_pdf"}:
                assert dl.content[:5] == b"%PDF-"
            elif fmt == "html":
                assert "<!DOCTYPE html>" in dl.text

        # 4. Playlist convenience export endpoint (separate lectures ZIP)
        pl_res = client.post(
            f"/api/v1/sources/{source_row.id}/exports",
            headers=headers_a,
            json={
                "format": "pdf",
                "theme": "textbook",
                "playlist_separate_lectures": True,
            },
        )
        assert pl_res.status_code == 202, pl_res.text
        pl_id = pl_res.json()["id"]
        pl_detail = client.get(f"/api/v1/exports/{pl_id}", headers=headers_a).json()
        assert pl_detail["status"] == "completed"
        assert pl_detail["file_name"].endswith(".zip")

        # 5. Expiration check + cleanup + delete
        row = db_session.get(DocumentExport, UUID(pl_id))
        assert row is not None
        stored_path = Path(row.storage_path or "")
        assert stored_path.exists()
        assert stored_path.is_relative_to(export_dir.resolve())

        row.expires_at = datetime.now(UTC) - timedelta(hours=1)
        db_session.add(row)
        db_session.commit()

        expired_dl = client.get(f"/api/v1/exports/{pl_id}/download", headers=headers_a)
        assert expired_dl.status_code == 400

        cleanup_res = client.post("/api/v1/exports/cleanup", headers=headers_a)
        assert cleanup_res.status_code == 200
        assert cleanup_res.json()["cleaned"] >= 1
        assert not stored_path.exists()

        # Delete removes DB entry
        del_res = client.delete(f"/api/v1/exports/{pl_id}", headers=headers_a)
        assert del_res.status_code == 204
        assert client.get(f"/api/v1/exports/{pl_id}", headers=headers_a).status_code == 404
