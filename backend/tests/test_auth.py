"""Tests for registration, login, JWT authentication, and rate limiting."""

from fastapi.testclient import TestClient
from tests.conftest import register_and_login

from app.core.config import Settings
from app.middleware.rate_limit import auth_rate_limiter


def test_register_success_and_duplicate_conflict(client: TestClient) -> None:
    payload = {
        "name": "Grace Hopper",
        "email": "grace@example.com",
        "password": "Compiler123!",
    }
    first = client.post("/api/v1/auth/register", json=payload)
    assert first.status_code == 201
    body = first.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert body["user"]["email"] == "grace@example.com"
    assert "hashed_password" not in body["user"]

    duplicate = client.post("/api/v1/auth/register", json=payload)
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "conflict"


def test_login_success_and_invalid_credentials(client: TestClient) -> None:
    register_and_login(
        client,
        name="Alan Turing",
        email="alan@example.com",
        password="EnigmaPassword123!",
    )

    ok = client.post(
        "/api/v1/auth/login",
        json={"email": "alan@example.com", "password": "EnigmaPassword123!"},
    )
    assert ok.status_code == 200
    assert ok.json()["access_token"]

    bad_pw = client.post(
        "/api/v1/auth/login",
        json={"email": "alan@example.com", "password": "WrongPassword!"},
    )
    assert bad_pw.status_code == 401
    assert bad_pw.json()["error"]["code"] == "authentication_failed"

    missing_user = client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@example.com", "password": "EnigmaPassword123!"},
    )
    assert missing_user.status_code == 401


def test_protected_me_route_and_profile_update(client: TestClient) -> None:
    unauthenticated = client.get("/api/v1/auth/me")
    assert unauthenticated.status_code == 401

    invalid_token = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer not-a-valid-jwt"},
    )
    assert invalid_token.status_code == 401

    auth = register_and_login(client, name="Katherine Johnson", email="kj@example.com")
    headers = {"Authorization": f"Bearer {auth['access_token']}"}

    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["name"] == "Katherine Johnson"
    assert me.json()["email"] == "kj@example.com"

    updated = client.patch("/api/v1/auth/me", headers=headers, json={"name": "K. Johnson"})
    assert updated.status_code == 200
    assert updated.json()["name"] == "K. Johnson"


def test_auth_rate_limiter_enforces_limit(test_settings: Settings) -> None:
    auth_rate_limiter.reset()
    tight_settings = test_settings.model_copy(
        update={"AUTH_RATE_LIMIT_REQUESTS": 2, "AUTH_RATE_LIMIT_WINDOW_SECONDS": 60}
    )
    auth_rate_limiter.check("127.0.0.1:/api/v1/auth/login", settings=tight_settings)
    auth_rate_limiter.check("127.0.0.1:/api/v1/auth/login", settings=tight_settings)

    try:
        auth_rate_limiter.check("127.0.0.1:/api/v1/auth/login", settings=tight_settings)
        raise AssertionError("Expected RateLimitError")
    except Exception as exc:
        assert exc.status_code == 429
    finally:
        auth_rate_limiter.reset()
