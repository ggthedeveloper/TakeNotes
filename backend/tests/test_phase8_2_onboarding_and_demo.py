"""Phase 8.2 verification tests: Onboarding, Provider Status, Offline Demo, Isolation & Exports."""

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.api.dependencies import get_export_service
from app.core.config import Settings
from app.db.session import get_db
from app.main import create_app
from app.middleware.rate_limit import auth_rate_limiter
from app.services.export_service import ExportService


def _register_user(client: TestClient, name: str, email: str) -> tuple[str, dict[str, object]]:
    res = client.post(
        "/api/v1/auth/register",
        json={"name": name, "email": email, "password": "StrongPassword123!"},
    )
    assert res.status_code == 201, res.text
    body = res.json()
    return body["access_token"], body["user"]


def test_onboarding_wizard_skip_resume_complete_and_provider_status(client: TestClient) -> None:
    token, user = _register_user(client, "Onboard User", "onboard@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    assert user["onboarding_status"] == "not_started"
    assert user["onboarding_step"] == 0
    assert user["preferred_language"] == "en"

    state = client.get("/api/v1/auth/onboarding", headers=headers)
    assert state.status_code == 200
    assert state.json()["status"] == "not_started"
    assert state.json()["has_projects"] is False
    assert state.json()["has_demo_project"] is False

    # Step 2 progress saved, then skipped
    res_skip = client.put(
        "/api/v1/auth/onboarding",
        headers=headers,
        json={"status": "skipped", "current_step": 2},
    )
    assert res_skip.status_code == 200
    assert res_skip.json()["status"] == "skipped"
    assert res_skip.json()["current_step"] == 2
    assert res_skip.json()["completed_at"] is None

    # Resume and complete onboarding at Step 4 with Hindi/Hinglish preference
    res_complete = client.put(
        "/api/v1/auth/onboarding",
        headers=headers,
        json={"status": "completed", "current_step": 4, "preferred_language": "hinglish"},
    )
    assert res_complete.status_code == 200
    body = res_complete.json()
    assert body["status"] == "completed"
    assert body["current_step"] == 4
    assert body["preferred_language"] == "hinglish"
    assert body["completed_at"] is not None

    # Verify /auth/me persisted changes
    me = client.get("/api/v1/auth/me", headers=headers).json()
    assert me["onboarding_status"] == "completed"
    assert me["preferred_language"] == "hinglish"

    # Provider status never exposes stored secrets and marks connection_tested=False
    prov_res = client.get("/api/v1/providers")
    assert prov_res.status_code == 200
    prov = prov_res.json()
    assert prov["default_provider"] == "mock"
    by_name = {p["name"]: p for p in prov["providers"]}
    assert by_name["openai"]["has_api_key"] is False
    assert by_name["gemini"]["has_api_key"] is True
    assert "AIzaTestFakeSecretValueShouldNeverAppear" not in str(prov)
    for p in prov["providers"]:
        assert p["connection_tested"] is False

    # Missing-key local mode reports has_live_ai_provider=False cleanly
    from app.core.config import Settings
    from app.main import create_app

    no_key_client = TestClient(
        create_app(
            Settings(
                APP_ENV="test",
                DATABASE_URL="sqlite:///:memory:",
                REDIS_ENABLED=False,
                GEMINI_API_KEY=None,
                OPENAI_API_KEY=None,
                ANTHROPIC_API_KEY=None,
                OPENROUTER_API_KEY=None,
            )
        )
    )
    no_key_prov = no_key_client.get("/api/v1/providers").json()
    assert no_key_prov["has_live_ai_provider"] is False
    assert all(p["has_api_key"] is False for p in no_key_prov["providers"])


def test_demo_seeding_idempotency_isolation_reset_and_all_exports(
    db_session: Session,
    tmp_path: Path,
) -> None:
    auth_rate_limiter.reset()
    export_dir = tmp_path / "demo_exports"
    settings = Settings(
        APP_ENV="test",
        DATABASE_URL="sqlite:///:memory:",
        REDIS_ENABLED=False,
        JWT_SECRET_KEY="test-jwt-secret-key-at-least-32-characters-long",
        EXPORTS_STORAGE_DIR=str(export_dir),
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
    client = TestClient(app)
    token_a, _ = _register_user(client, "Real User A", "reala@example.com")
    headers_a = {"Authorization": f"Bearer {token_a}"}

    # Create a real user project BEFORE demo seeding
    real_proj = client.post(
        "/api/v1/projects",
        headers=headers_a,
        json={"title": "Quantum Computing Real Project", "description": "User-owned real work"},
    )
    assert real_proj.status_code == 201
    real_proj_id = real_proj.json()["id"]
    assert real_proj.json()["is_demo"] is False

    # Initialize demo project idempotently
    init1 = client.post("/api/v1/demo/initialize", headers=headers_a)
    assert init1.status_code == 200, init1.text
    demo1 = init1.json()
    assert demo1["initialized"] is True
    assert demo1["is_demo_fixture"] is True
    assert demo1["project"]["is_demo"] is True
    assert demo1["project"]["title"] == "Linear Algebra — Complete Lecture Series"
    assert len(demo1["lectures"]) == 2
    assert demo1["lectures"][0]["analysis_id"] is not None
    assert demo1["lectures"][0]["notes_document_id"] is not None
    assert demo1["lectures"][1]["analysis_id"] is not None
    assert demo1["lectures"][1]["notes_document_id"] is not None
    assert demo1["combined_notes_document_id"] is not None

    # Repeated initialization does not duplicate demo project
    init2 = client.post("/api/v1/demo/initialize", headers=headers_a)
    assert init2.status_code == 200
    assert init2.json()["project"]["id"] == demo1["project"]["id"]
    projects_list = client.get("/api/v1/projects", headers=headers_a).json()
    assert projects_list["total"] == 2

    # Ownership protection: User B cannot read/delete/export User A's demo workspace
    token_b, _ = _register_user(client, "Other User B", "otherb@example.com")
    headers_b = {"Authorization": f"Bearer {token_b}"}
    assert (
        client.get(f"/api/v1/projects/{demo1['project']['id']}", headers=headers_b).status_code
        == 403
    )
    assert client.get(f"/api/v1/sources/{demo1['source_id']}", headers=headers_b).status_code == 403
    assert (
        client.get(
            f"/api/v1/notes/{demo1['lectures'][0]['notes_document_id']}",
            headers=headers_b,
        ).status_code
        == 403
    )

    # Test all 7 Document Studio exports on Demo Lecture 1 notes document
    doc_id = demo1["lectures"][0]["notes_document_id"]
    preview_html = client.post(
        "/api/v1/exports/preview",
        headers=headers_a,
        json={"document_id": doc_id, "format": "html"},
    )
    assert preview_html.status_code == 200, preview_html.text
    html_text = preview_html.json()["content_text"]
    assert "note-search" in html_text
    assert "Offline Demo" in html_text

    for fmt, prefixes in [
        ("pdf", (b"%PDF",)),
        ("handwritten_pdf", (b"%PDF",)),
        ("markdown", (b"# ",)),
        ("txt", (b"LECTURE", b"Lecture")),
        ("png", (b"\x89PNG", b"PK\x03\x04")),
        ("svg", (b"<svg", b"<?xml", b"PK\x03\x04")),
        ("html", (b"<!DOCTYPE html>",)),
    ]:
        exp_res = client.post(
            "/api/v1/exports",
            headers=headers_a,
            json={"document_id": doc_id, "format": fmt},
        )
        assert exp_res.status_code in {200, 202}, f"{fmt}: {exp_res.text}"
        exp_id = exp_res.json()["id"]
        status_res = client.get(f"/api/v1/exports/{exp_id}", headers=headers_a)
        assert status_res.status_code == 200
        exp = status_res.json()
        assert exp["status"] == "completed", f"{fmt}: {exp}"
        dl = client.get(f"/api/v1/exports/{exp['id']}/download", headers=headers_a)
        assert dl.status_code == 200
        assert any(p in dl.content[:128] for p in prefixes), (
            f"Unexpected content prefix for {fmt}: {dl.content[:64]!r}"
        )

    # Reset Demo resets ONLY demo project, never touching real project
    reset_res = client.post("/api/v1/demo/reset", headers=headers_a)
    assert reset_res.status_code == 200
    reset_demo = reset_res.json()
    assert reset_demo["project"]["id"] != demo1["project"]["id"]
    real_still_there = client.get(f"/api/v1/projects/{real_proj_id}", headers=headers_a)
    assert real_still_there.status_code == 200
    assert real_still_there.json()["title"] == "Quantum Computing Real Project"


def test_guest_demo_session_creation_is_isolated(client: TestClient) -> None:
    s1 = client.post("/api/v1/demo/session")
    assert s1.status_code == 201, s1.text
    b1 = s1.json()
    s2 = client.post("/api/v1/demo/session")
    assert s2.status_code == 201
    b2 = s2.json()

    assert b1["user"]["id"] != b2["user"]["id"]
    assert b1["demo"]["project"]["id"] != b2["demo"]["project"]["id"]

    # Session 2 cannot access Session 1's demo project
    res = client.get(
        f"/api/v1/projects/{b1['demo']['project']['id']}",
        headers={"Authorization": f"Bearer {b2['access_token']}"},
    )
    assert res.status_code == 403
