"""Phase 8.3 security, macOS Keychain, SSRF, model validation & connection-test verification."""

from __future__ import annotations

import logging
import sqlite3
import subprocess
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api.dependencies import (
    get_provider_manager_service,
    get_secret_store,
)
from app.core.config import Settings
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.middleware.rate_limit import auth_rate_limiter
from app.providers.config import validate_ollama_url
from app.providers.exceptions import ProviderConfigurationError
from app.providers.secret_store import (
    InMemorySecretStore,
    MacOSKeychainSecretStore,
    SecretStoreError,
)
from app.services.provider_manager_service import ProviderManagerService


def _register(client: TestClient, name: str, email: str) -> tuple[str, str]:
    res = client.post(
        "/api/v1/auth/register",
        json={"name": name, "email": email, "password": "StrongPassword123!"},
    )
    assert res.status_code == 201, res.text
    body = res.json()
    return body["access_token"], body["user"]["id"]


def test_real_macos_keychain_secret_store_isolated_keychain_and_failures(tmp_path: Path) -> None:
    kc_path = tmp_path / "isolated_test.keychain-db"
    subprocess.run(
        ["/usr/bin/security", "create-keychain", "-p", "test-kc-pw", str(kc_path)],
        check=True,
    )
    subprocess.run(
        ["/usr/bin/security", "unlock-keychain", "-p", "test-kc-pw", str(kc_path)],
        check=True,
    )

    store = MacOSKeychainSecretStore(
        service_name="com.lecturenote.ai.test-suite",
        keychain_path=kc_path,
    )
    fake_secret = "sk-fake-keychain-value-987654"
    assert store.has_secret(user_id="user-1", provider_name="openai") is False
    assert store.get_secret(user_id="user-1", provider_name="openai") is None

    # Save via `security -i` stdin (argv must never receive secret)
    store.save_secret(user_id="user-1", provider_name="openai", secret_value=fake_secret)
    assert store.has_secret(user_id="user-1", provider_name="openai") is True
    retrieved = store.get_secret(user_id="user-1", provider_name="openai")
    assert retrieved is not None
    assert retrieved.get_secret_value() == fake_secret

    # Isolation per user & provider
    assert store.has_secret(user_id="user-2", provider_name="openai") is False
    assert store.has_secret(user_id="user-1", provider_name="gemini") is False

    # Reject control characters in API keys
    with pytest.raises(SecretStoreError):
        store.save_secret(user_id="user-1", provider_name="gemini", secret_value="abc\nxyz")

    # Delete removes entry cleanly
    assert store.delete_secret(user_id="user-1", provider_name="openai") is True
    assert store.delete_secret(user_id="user-1", provider_name="openai") is False
    assert store.has_secret(user_id="user-1", provider_name="openai") is False

    # Unavailable binary -> SecretStoreError, no plaintext fallback
    unavailable_store = MacOSKeychainSecretStore(security_bin="/nonexistent/security-cli")
    with pytest.raises(SecretStoreError):
        unavailable_store.save_secret(
            user_id="user-1", provider_name="openai", secret_value="abc"
        )

    # Simulated subprocess timeout / permission error never leaks secrets
    with (
        patch("subprocess.run", side_effect=subprocess.TimeoutExpired(["security"], 10)),
        pytest.raises(SecretStoreError, match="timed out"),
    ):
        store.get_secret(user_id="user-1", provider_name="openai")


def test_ollama_ssrf_url_validation() -> None:
    assert validate_ollama_url("http://localhost:11434/") == "http://localhost:11434"
    assert validate_ollama_url("http://127.0.0.1:11434") == "http://127.0.0.1:11434"
    assert (
        validate_ollama_url("https://ollama.internal.edu:11434", allow_remote=True)
        == "https://ollama.internal.edu:11434"
    )

    for bad_url in [
        "",
        "file:///etc/passwd",
        "ftp://localhost:11434",
        "http://user:pass@localhost:11434",
        "http://169.254.169.254/latest/meta-data",
        "http://metadata.google.internal:11434",
        "http://0.0.0.0:11434",
        "https://external-host.example.com:11434",  # rejected without allow_remote=True
    ]:
        with pytest.raises(ProviderConfigurationError):
            validate_ollama_url(bad_url, allow_remote=False)


def test_provider_manager_security_isolation_redaction_and_test_safety(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    auth_rate_limiter.reset()
    db_path = tmp_path / "p83_providers.db"
    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
    )
    TestingSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    Base.metadata.create_all(bind=engine)
    db = TestingSession()

    settings = Settings(
        APP_ENV="test",
        DATABASE_URL=f"sqlite:///{db_path}",
        REDIS_ENABLED=False,
        JWT_SECRET_KEY="test-jwt-secret-key-at-least-32-characters-long",
        GEMINI_API_KEY=None,
        OPENAI_API_KEY=None,
        ANTHROPIC_API_KEY=None,
        OPENROUTER_API_KEY=None,
    )
    store = InMemorySecretStore()
    calls_made: list[str] = []

    def _mock_handler(request: httpx.Request) -> httpx.Response:
        calls_made.append(str(request.url))
        if "rate-limit-trigger" in (request.content.decode("utf-8", errors="ignore")):
            return httpx.Response(429, json={"error": {"message": "rate limit"}})
        if request.url.host == "api.openai.com":
            return httpx.Response(
                200,
                json={
                    "choices": [{"message": {"content": "OK"}}],
                    "usage": {"prompt_tokens": 2, "completion_tokens": 1},
                },
            )
        if request.url.host == "localhost":
            return httpx.Response(429, json={"error": "rate limit"})
        return httpx.Response(200, json={"models": []})

    transport = httpx.MockTransport(_mock_handler)
    app = create_app(settings=settings)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_secret_store] = lambda: store
    app.dependency_overrides[get_provider_manager_service] = lambda: ProviderManagerService(
        db,
        settings=settings,
        secret_store=store,
        http_transport=transport,
    )
    client = TestClient(app)

    # Unauthorized request blocked
    assert client.get("/api/v1/providers/me").status_code == 401
    assert (
        client.put("/api/v1/providers/openai", json={"api_key": "sk-unauth"}).status_code == 401
    )

    tok_a, _uid_a = _register(client, "Alice Secure", "alice_p83@example.com")
    tok_b, _uid_b = _register(client, "Bob Other", "bob_p83@example.com")
    h_a = {"Authorization": f"Bearer {tok_a}"}
    h_b = {"Authorization": f"Bearer {tok_b}"}

    with caplog.at_level(logging.INFO):
        fake_openai_key = "sk-fake-phase83-secret-never-appear-999"

        # Default active provider is mock
        init_list = client.get("/api/v1/providers/me", headers=h_a)
        assert init_list.status_code == 200
        assert init_list.json()["active_provider"] == "mock"
        assert calls_made == []

        # Invalid provider & invalid model rejected cleanly
        assert (
            client.put(
                "/api/v1/providers/unknown_ai",
                headers=h_a,
                json={"selected_model": "x"},
            ).status_code
            == 400
        )
        assert (
            client.put(
                "/api/v1/providers/openai",
                headers=h_a,
                json={"selected_model": "invented-model-999"},
            ).status_code
            == 400
        )

        # Save OpenAI key via PUT -> NEVER exposes key and makes ZERO outbound HTTP calls
        save_res = client.put(
            "/api/v1/providers/openai",
            headers=h_a,
            json={"api_key": fake_openai_key, "selected_model": "gpt-4.1-mini"},
        )
        assert save_res.status_code == 200, save_res.text
        assert fake_openai_key not in save_res.text
        assert calls_made == []

        by_name_a = {p["name"]: p for p in save_res.json()["providers"]}
        assert by_name_a["openai"]["has_api_key"] is True
        assert by_name_a["openai"]["credential_source"] == "keychain"
        assert by_name_a["openai"]["connection_tested"] is False

        # Cross-user isolation: User B still sees OpenAI unconfigured
        b_list = client.get("/api/v1/providers/me", headers=h_b)
        assert b_list.status_code == 200
        by_name_b = {p["name"]: p for p in b_list.json()["providers"]}
        assert by_name_b["openai"]["has_api_key"] is False
        assert (
            client.post(
                "/api/v1/providers/active",
                headers=h_b,
                json={"provider_name": "openai"},
            ).status_code
            == 400
        )

        # Activating OpenAI for User A succeeds without calling OpenAI
        act_res = client.post(
            "/api/v1/providers/active",
            headers=h_a,
            json={"provider_name": "openai", "selected_model": "gpt-4.1"},
        )
        assert act_res.status_code == 200
        assert act_res.json()["active_provider"] == "openai"
        assert act_res.json()["active_model"] == "gpt-4.1"
        assert calls_made == []

        # Connection test without confirmation rejected cleanly with 0 network calls
        unconfirmed = client.post(
            "/api/v1/providers/openai/test",
            headers=h_a,
            json={"confirm_external_request": False},
        )
        assert unconfirmed.status_code == 400
        assert calls_made == []

        # Confirmed connection test invokes mock transport once and never exposes key
        tested = client.post(
            "/api/v1/providers/openai/test",
            headers=h_a,
            json={"confirm_external_request": True},
        )
        assert tested.status_code == 200, tested.text
        assert tested.json()["status"] == "passed"
        assert fake_openai_key not in tested.text
        assert len(calls_made) == 1

        # Ollama test rate-limit handling (HTTP 429 from mock transport)
        client.put(
            "/api/v1/providers/ollama",
            headers=h_a,
            json={"ollama_base_url": "http://localhost:11434", "selected_model": "llama3.2"},
        )
        ol_test = client.post(
            "/api/v1/providers/ollama/test",
            headers=h_a,
            json={"confirm_external_request": True},
        )
        assert ol_test.status_code == 200
        assert ol_test.json()["status"] == "failed"

        # Delete credential reverts active provider safely back to mock
        del_res = client.delete("/api/v1/providers/openai/credential", headers=h_a)
        assert del_res.status_code == 200
        assert del_res.json()["active_provider"] == "mock"
        del_by_name = {p["name"]: p for p in del_res.json()["providers"]}
        assert del_by_name["openai"]["has_api_key"] is False

    # Verify ZERO secrets persisted in SQLite DB or Python logs
    raw_con = sqlite3.connect(str(db_path))
    rows = raw_con.execute("SELECT * FROM ai_provider_configurations").fetchall()
    raw_con.close()
    assert fake_openai_key not in str(rows)
    assert fake_openai_key not in caplog.text

    # Unconfigured provider analysis request fails clearly without silent mock fallback
    proj = client.post(
        "/api/v1/projects",
        headers=h_a,
        json={"title": "Auth Check"},
    ).json()
    demo_init = client.post("/api/v1/demo/initialize", headers=h_a).json()
    lec_id = demo_init["lectures"][0]["id"]
    bad_analyze = client.post(
        f"/api/v1/lectures/{lec_id}/analyze",
        headers=h_a,
        json={"provider": "gemini"},
    )
    assert bad_analyze.status_code == 400
    assert "settings" in bad_analyze.json()["error"]["message"].lower()
    assert proj["id"]

    db.close()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()
