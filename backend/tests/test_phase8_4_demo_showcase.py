"""Phase 8.4 Interactive Demo & Product Showcase backend verification."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.api.dependencies import get_export_service, get_handwriting_service
from app.core.config import Settings
from app.db.session import get_db
from app.main import create_app
from app.middleware.rate_limit import auth_rate_limiter
from app.services.export_service import ExportService
from app.services.handwriting_service import HandwritingService


def _register(client: TestClient, name: str, email: str) -> str:
    res = client.post(
        "/api/v1/auth/register",
        json={"name": name, "email": email, "password": "StrongPassword123!"},
    )
    assert res.status_code == 201, res.text
    return res.json()["access_token"]


def test_phase8_4_demo_fixture_integrity_handwriting_exports_and_isolation(
    db_session: Session,
    tmp_path: Path,
) -> None:
    auth_rate_limiter.reset()
    export_dir = tmp_path / "exports"
    hw_dir = tmp_path / "handwriting"
    settings = Settings(
        APP_ENV="test",
        DATABASE_URL="sqlite:///:memory:",
        REDIS_ENABLED=False,
        JWT_SECRET_KEY="test-jwt-secret-key-at-least-32-characters-long",
        EXPORTS_STORAGE_DIR=str(export_dir),
        HANDWRITING_STORAGE_DIR=str(hw_dir),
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
    app.dependency_overrides[get_handwriting_service] = lambda: HandwritingService(
        db_session,
        session_factory=session_factory,
        settings=settings,
    )
    client = TestClient(app)

    token_a = _register(client, "Showcase User A", "showcasea@example.com")
    headers_a = {"Authorization": f"Bearer {token_a}"}
    token_b = _register(client, "Other User B", "showcaseb@example.com")
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # Real user project stays strictly isolated from demo course
    real_proj = client.post(
        "/api/v1/projects",
        headers=headers_a,
        json={"title": "Real Bioengineering Course", "description": "Non-demo user work"},
    )
    assert real_proj.status_code == 201
    real_proj_id = real_proj.json()["id"]

    # Initialize Demo Course
    demo_res = client.post("/api/v1/demo/initialize", headers=headers_a)
    assert demo_res.status_code == 200
    demo = demo_res.json()
    assert demo["is_demo_fixture"] is True
    assert "deterministic local fixtures" in demo["disclaimer"].lower()
    assert len(demo["lectures"]) == 2
    lec1, lec2 = demo["lectures"]

    # Verify Transcripts + Analyses + Notes for BOTH sample lectures + Combined Playlist
    for lec in (lec1, lec2):
        tr = client.get(f"/api/v1/lectures/{lec['id']}/transcript", headers=headers_a)
        assert tr.status_code == 200
        tr_body = tr.json()
        assert tr_body["source_method"] == "demo_fixture"
        assert len(tr_body["segments"]) >= 5

        an = client.get(f"/api/v1/lectures/{lec['id']}/analysis", headers=headers_a)
        assert an.status_code == 200
        assert an.json()["provider"] == "demo_fixture"
        assert an.json()["config_metadata"]["is_demo_fixture"] is True
        assert len(an.json()["structured_output"]["equations"]) >= 1

        note = client.get(f"/api/v1/notes/{lec['notes_document_id']}", headers=headers_a)
        assert note.status_code == 200
        assert len(note.json()["document_content"]["sections"]) >= 1

        # Cross-user ownership enforced on transcript, analysis, and notes
        assert (
            client.get(f"/api/v1/lectures/{lec['id']}/transcript", headers=headers_b).status_code
            == 403
        )
        assert (
            client.get(f"/api/v1/lectures/{lec['id']}/analysis", headers=headers_b).status_code
            == 403
        )
        assert (
            client.get(f"/api/v1/notes/{lec['notes_document_id']}", headers=headers_b).status_code
            == 403
        )

    pl = client.get(f"/api/v1/sources/{demo['source_id']}/analysis", headers=headers_a)
    assert pl.status_code == 200
    assert pl.json()["provider"] == "demo_fixture"
    assert len(pl.json()["structured_output"]["repeated_concepts"]) >= 1

    # Ready-made handwriting fonts & sample preview PNG work offline
    fonts_res = client.get("/api/v1/handwriting/fonts", headers=headers_a)
    assert fonts_res.status_code == 200
    fonts = fonts_res.json()
    assert len(fonts) >= 3
    first_font_id = fonts[0]["font_id"]
    preview_png = client.get(
        f"/api/v1/handwriting/fonts/{first_font_id}/preview",
        headers=headers_a,
    )
    assert preview_png.status_code == 200
    assert preview_png.content.startswith(b"\x89PNG")

    # Actual handwritten render job on Demo Lecture 1 notes
    render_res = client.post(
        f"/api/v1/handwriting/notes/{lec1['notes_document_id']}/render",
        headers=headers_a,
        json={"font_id": first_font_id, "page_style": "ruled"},
    )
    assert render_res.status_code in {200, 202}, render_res.text
    render_id = render_res.json()["render"]["id"]
    page_png = client.get(
        f"/api/v1/handwriting/renders/{render_id}/pages/1",
        headers=headers_a,
    )
    assert page_png.status_code == 200
    assert page_png.content.startswith(b"\x89PNG")
    # Ownership check on handwriting render
    assert (
        client.get(
            f"/api/v1/handwriting/renders/{render_id}/pages/1",
            headers=headers_b,
        ).status_code
        == 403
    )

    # All 7 export formats produce valid downloadable files on Combined Study Pack too
    combined_id = demo["combined_notes_document_id"]
    for fmt, expected_ext in [
        ("pdf", ".pdf"),
        ("handwritten_pdf", ".pdf"),
        ("html", ".html"),
        ("markdown", ".md"),
        ("txt", ".txt"),
        ("png", (".png", ".zip")),
        ("svg", (".svg", ".zip")),
    ]:
        exp_create = client.post(
            "/api/v1/exports",
            headers=headers_a,
            json={"document_id": combined_id, "format": fmt},
        )
        assert exp_create.status_code in {200, 202}, f"{fmt}: {exp_create.text}"
        exp_id = exp_create.json()["id"]
        dl = client.get(f"/api/v1/exports/{exp_id}/download", headers=headers_a)
        assert dl.status_code == 200
        disp = dl.headers.get("content-disposition", "")
        if isinstance(expected_ext, tuple):
            assert any(ext in disp.lower() for ext in expected_ext), disp
        else:
            assert expected_ext in disp.lower(), disp
        # Ownership protection on download
        assert (
            client.get(f"/api/v1/exports/{exp_id}/download", headers=headers_b).status_code == 403
        )

    # Real project remains untouched
    real_check = client.get(f"/api/v1/projects/{real_proj_id}", headers=headers_a)
    assert real_check.status_code == 200
    assert real_check.json()["is_demo"] is False
