"""Regression tests for AUD-002: deterministic Alembic database target selection."""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

from app.core.config import get_settings
from app.db.alembic_target import redact_database_url, resolve_alembic_database_url


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_explicit_tmp_url_is_honored_over_cached_settings(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    backend_dir = Path(__file__).resolve().parents[1]
    dev_db = backend_dir / "lecturenote_dev.db"
    dev_hash_before = _sha256(dev_db) if dev_db.exists() else None

    # Prime the settings cache with whatever default exists so we prove env.py ignores stale cache.
    get_settings.cache_clear()
    _ = get_settings()
    monkeypatch.delenv("DATABASE_URL", raising=False)

    isolated_db = tmp_path / "isolated_alembic.db"
    isolated_url = f"sqlite:///{isolated_db}"

    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", isolated_url)

    command.upgrade(alembic_cfg, "head")
    captured = capsys.readouterr()

    assert isolated_db.exists() and isolated_db.stat().st_size > 0
    assert str(isolated_db) in captured.err
    if dev_hash_before is not None:
        assert _sha256(dev_db) == dev_hash_before


def test_implicit_dev_db_is_blocked_in_test_context(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(RuntimeError, match="lecturenote_dev.db"):
        resolve_alembic_database_url("sqlite:///./lecturenote_dev.db")


def test_redact_database_url_hides_credentials(caplog: pytest.LogCaptureFixture) -> None:
    raw = "postgresql+psycopg://audit_user:SuperSecretPass123@db.internal:5432/takenotes"
    redacted = redact_database_url(raw)
    assert "SuperSecretPass123" not in redacted
    assert "audit_user:***@db.internal:5432/takenotes" in redacted

    with caplog.at_level(logging.INFO, logger="alembic.env"):
        resolved = resolve_alembic_database_url(raw)
    assert resolved == raw
    assert all("SuperSecretPass123" not in rec.message for rec in caplog.records)
