"""End-to-end API tests for Phase 5 Handwriting Profiles, Glyphs, TTF Compilation & Rendering."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker
from tests.conftest import register_and_login

from app.api.dependencies import get_handwriting_service
from app.core.config import Settings
from app.db.models.notes import NotesDocument
from app.db.session import get_db
from app.handwriting.registry import FONTS_DIR
from app.handwriting.templates import generate_filled_sample_png_for_font
from app.main import create_app
from app.middleware.rate_limit import auth_rate_limiter
from app.notes.schemas import ContentBlock, LectureNotesDocument, NotesSection
from app.services.handwriting_service import HandwritingService


def _build_phase5_client(
    db_session: Session, tmp_path: Path
) -> tuple[TestClient, sessionmaker[Session]]:
    settings = Settings(
        APP_ENV="test",
        DATABASE_URL="sqlite:///:memory:",
        REDIS_ENABLED=False,
        JWT_SECRET_KEY="test-jwt-secret-key-at-least-32-characters-long",
        HANDWRITING_STORAGE_DIR=str(tmp_path / "handwriting"),
    )
    session_factory = sessionmaker(
        bind=db_session.get_bind(),
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
    )
    app = create_app(settings=settings)
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_handwriting_service] = lambda: HandwritingService(
        db_session,
        session_factory=session_factory,
        settings=settings,
    )
    return TestClient(app), session_factory


def test_phase5_handwriting_api_full_lifecycle_and_ownership(
    db_session: Session,
    tmp_path: Path,
) -> None:
    auth_rate_limiter.reset()
    client, _session_factory = _build_phase5_client(db_session, tmp_path)

    with client:
        user_a = register_and_login(
            client, name="Alice HW", email="alice_hw@example.com", password="Password123!"
        )
        user_b = register_and_login(
            client, name="Bob HW", email="bob_hw@example.com", password="Password123!"
        )
        headers_a = {"Authorization": f"Bearer {user_a['access_token']}"}
        headers_b = {"Authorization": f"Bearer {user_b['access_token']}"}

        # 1. List ready-made fonts + fetch preview PNG
        fonts_res = client.get("/api/v1/handwriting/fonts", headers=headers_a)
        assert fonts_res.status_code == 200
        fonts = fonts_res.json()
        assert len(fonts) == 6
        assert any(f["font_id"] == "organized_academic" for f in fonts)

        prev_font = client.get(
            "/api/v1/handwriting/fonts/neat_student/preview", headers=headers_a
        )
        assert prev_font.status_code == 200
        assert prev_font.content[:8] == b"\x89PNG\r\n\x1a\n"

        # 2. Download A4 sample templates
        tpl_en = client.get("/api/v1/handwriting/templates/en", headers=headers_a)
        assert tpl_en.status_code == 200
        assert tpl_en.content[:5] == b"%PDF-"

        tpl_hi = client.get("/api/v1/handwriting/templates/hi", headers=headers_a)
        assert tpl_hi.status_code == 200
        assert tpl_hi.content[:5] == b"%PDF-"

        # 3. Create My Handwriting profile
        create_res = client.post(
            "/api/v1/handwriting/profiles",
            headers=headers_a,
            json={"profile_name": "Alice Notebook", "language": "en"},
        )
        assert create_res.status_code == 201
        profile_id = create_res.json()["id"]

        # Cannot approve before font generation
        assert (
            client.patch(
                f"/api/v1/handwriting/profiles/{profile_id}",
                headers=headers_a,
                json={"is_approved": True},
            ).status_code
            == 400
        )

        # 4. Upload real filled sample sheet PNG
        sample_png = generate_filled_sample_png_for_font(
            language="en",
            font_path=str(FONTS_DIR / "PatrickHand-Regular.ttf"),
        )
        upload_res = client.post(
            f"/api/v1/handwriting/profiles/{profile_id}/samples",
            headers=headers_a,
            files=[("files", ("sample_en.png", sample_png, "image/png"))],
        )
        assert upload_res.status_code == 200, upload_res.text
        upload_json = upload_res.json()
        assert len(upload_json["glyphs"]) >= 75
        assert upload_json["sample_quality_score"] > 0.7
        first_glyph_id = upload_json["glyphs"][0]["id"]

        # Fetch glyph PNG & verify mapping
        glyph_img = client.get(
            f"/api/v1/handwriting/glyphs/{first_glyph_id}/image", headers=headers_a
        )
        assert glyph_img.status_code == 200
        assert glyph_img.content[:8] == b"\x89PNG\r\n\x1a\n"

        patch_glyph = client.patch(
            f"/api/v1/handwriting/glyphs/{first_glyph_id}",
            headers=headers_a,
            json={"character": "A", "is_verified": True},
        )
        assert patch_glyph.status_code == 200
        assert patch_glyph.json()["is_verified"] is True

        # 5. Compile personal TTF font
        gen_res = client.post(
            f"/api/v1/handwriting/profiles/{profile_id}/generate-font",
            headers=headers_a,
        )
        assert gen_res.status_code == 202
        gen_job_id = gen_res.json()["job"]["id"]
        job_status = client.get(f"/api/v1/handwriting/jobs/{gen_job_id}", headers=headers_a)
        assert job_status.status_code == 200
        assert job_status.json()["status"] == "completed"

        versions_res = client.get(
            f"/api/v1/handwriting/profiles/{profile_id}/versions", headers=headers_a
        )
        assert versions_res.status_code == 200
        assert len(versions_res.json()) == 1
        assert versions_res.json()[0]["version_number"] == 1

        # 6. Preview custom font with mixed English + Devanagari (missing Hindi glyphs flagged)
        preview_res = client.post(
            f"/api/v1/handwriting/profiles/{profile_id}/preview",
            headers=headers_a,
            json={"sample_text": "Hello 123\nविज्ञान"},
        )
        assert preview_res.status_code == 200
        prev_data = preview_res.json()
        assert len(prev_data["preview_base64"]) > 100
        assert len(prev_data["missing_characters"]) > 0
        assert len(prev_data["warnings"]) > 0

        # Approve profile
        approve_res = client.patch(
            f"/api/v1/handwriting/profiles/{profile_id}",
            headers=headers_a,
            json={"is_approved": True},
        )
        assert approve_res.status_code == 200
        assert approve_res.json()["is_approved"] is True

        # 7. Seed a completed Phase 4 NotesDocument and render with custom font
        from uuid import UUID

        notes_model = LectureNotesDocument(
            title="Differential Equations Study Guide",
            subtitle="Math Lecture 1",
            overview="First-order separable equations.",
            sections=[
                NotesSection(
                    section_id="sec-1",
                    title="Separable ODEs",
                    sequence_number=1,
                    blocks=[
                        ContentBlock(
                            block_id="b-1",
                            block_type="definition",
                            title="Separable ODE",
                            text="Can be written as dy/dx = g(x)h(y).",
                        ),
                        ContentBlock(
                            block_id="b-2",
                            block_type="equation",
                            title="Integral Form",
                            latex=r"\int \frac{dy}{h(y)} = \int g(x)\,dx",
                        ),
                    ],
                )
            ],
        )
        notes_row = NotesDocument(
            user_id=UUID(str(user_a["user"]["id"])),
            title=notes_model.title,
            generation_mode="detailed",
            language="en",
            status="completed",
            document_content=notes_model.model_dump(mode="json"),
            version=1,
        )
        db_session.add(notes_row)
        db_session.commit()
        db_session.refresh(notes_row)

        render_custom = client.post(
            f"/api/v1/handwriting/notes/{notes_row.id}/render",
            headers=headers_a,
            json={
                "config": {
                    "font_id": "custom",
                    "profile_id": profile_id,
                    "page_style": "grid",
                    "page_size": "A4",
                    "pen_color": "blue_ballpoint",
                }
            },
        )
        assert render_custom.status_code == 202, render_custom.text
        render_id = render_custom.json()["render"]["id"]

        r_status = client.get(f"/api/v1/handwriting/renders/{render_id}", headers=headers_a)
        assert r_status.status_code == 200
        assert r_status.json()["status"] == "completed"
        assert r_status.json()["page_count"] >= 1

        page1 = client.get(
            f"/api/v1/handwriting/renders/{render_id}/pages/1", headers=headers_a
        )
        assert page1.status_code == 200
        assert page1.content[:8] == b"\x89PNG\r\n\x1a\n"

        pdf_dl = client.get(f"/api/v1/handwriting/renders/{render_id}/pdf", headers=headers_a)
        assert pdf_dl.status_code == 200
        assert pdf_dl.content[:5] == b"%PDF-"

        # 8. Cross-user authorization isolation checks (User B -> 403 Forbidden)
        assert (
            client.get(f"/api/v1/handwriting/profiles/{profile_id}", headers=headers_b).status_code
            == 403
        )
        assert (
            client.get(
                f"/api/v1/handwriting/glyphs/{first_glyph_id}/image", headers=headers_b
            ).status_code
            == 403
        )
        assert (
            client.get(
                f"/api/v1/handwriting/renders/{render_id}/pdf", headers=headers_b
            ).status_code
            == 403
        )
        assert (
            client.post(
                f"/api/v1/handwriting/notes/{notes_row.id}/render",
                headers=headers_b,
                json={"config": {"font_id": "neat_student"}},
            ).status_code
            == 403
        )

        # 9. Complete deletion and disk cleanup
        profile_disk_dir = tmp_path / "handwriting" / str(user_a["user"]["id"]) / profile_id
        assert profile_disk_dir.exists()
        del_res = client.delete(f"/api/v1/handwriting/profiles/{profile_id}", headers=headers_a)
        assert del_res.status_code == 204
        assert not profile_disk_dir.exists()
