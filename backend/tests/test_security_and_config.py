"""Tests for security helpers, log redaction, and production config checks."""

import logging

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.logging import SecretRedactingFilter
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


def test_argon2_password_hashing_and_verification() -> None:
    hashed = hash_password("MySecurePassword123!")
    assert hashed.startswith("$argon2")
    assert verify_password("MySecurePassword123!", hashed) is True
    assert verify_password("WrongPassword", hashed) is False


def test_jwt_roundtrip() -> None:
    cfg = Settings(
        APP_ENV="test",
        JWT_SECRET_KEY="unit-test-secret-key-with-sufficient-length",
    )
    token, expires_in = create_access_token("user-123", settings=cfg)
    assert expires_in == cfg.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60
    decoded = decode_access_token(token, settings=cfg)
    assert decoded["sub"] == "user-123"


def test_production_rejects_placeholder_jwt_secret() -> None:
    with pytest.raises(ValueError, match="JWT_SECRET_KEY"):
        Settings(
            APP_ENV="production",
            JWT_SECRET_KEY="replace-with-a-secure-random-secret-key-at-least-32-chars",
        )


def test_production_rejects_wildcard_cors_and_invalid_jwt_alg() -> None:
    with pytest.raises(ValueError, match="CORS"):
        Settings(
            APP_ENV="production",
            JWT_SECRET_KEY="a-very-strong-random-secret-key-for-prod-123456",
            CORS_ORIGINS="*",
        )

    with pytest.raises(ValueError):
        Settings(
            APP_ENV="test",
            JWT_ALGORITHM="none",  # type: ignore[arg-type]
        )


def test_validation_error_never_echoes_raw_password(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/auth/register",
        json={"name": "Ada", "email": "ada@example.com", "password": "123"},
    )
    assert resp.status_code == 422
    assert "123" not in resp.text


def test_secret_redacting_log_filter() -> None:
    log_filter = SecretRedactingFilter(["super-secret-token-value"])
    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="Attempted call with super-secret-token-value and sk-1234567890abcdef",
        args=(),
        exc_info=None,
    )
    assert log_filter.filter(record) is True
    assert "super-secret-token-value" not in record.msg
    assert "sk-1234567890abcdef" not in record.msg
    assert "[REDACTED]" in record.msg


def test_clean_local_defaults_and_env_example_use_sqlite_and_disabled_redis(tmp_path) -> None:
    from pathlib import Path

    env_example = Path(__file__).resolve().parents[2] / ".env.example"
    assert env_example.is_file()

    temp_env = tmp_path / ".env"
    temp_env.write_text(env_example.read_text(encoding="utf-8"), encoding="utf-8")

    clean_defaults = Settings(_env_file=None)
    assert clean_defaults.DATABASE_URL.startswith("sqlite:///")
    assert clean_defaults.REDIS_ENABLED is False
    assert clean_defaults.AI_DEFAULT_PROVIDER == "mock"

    example_settings = Settings(_env_file=temp_env)
    assert example_settings.DATABASE_URL.startswith("sqlite:///")
    assert example_settings.REDIS_ENABLED is False
    assert example_settings.AI_DEFAULT_PROVIDER == "mock"
