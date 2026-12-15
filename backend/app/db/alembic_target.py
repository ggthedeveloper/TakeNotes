"""Deterministic database target resolution and credential-safe logging for Alembic."""

from __future__ import annotations

import logging
import os
from urllib.parse import urlsplit, urlunsplit

from app.core.config import Settings

DEFAULT_ALEMBIC_INI_URL = "sqlite:///./lecturenote_dev.db"
logger = logging.getLogger("alembic.env")


def redact_database_url(url: str) -> str:
    """Mask embedded credentials in a database URL before logging."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return "<invalid-database-url>"
    if parts.password is None and parts.username is None:
        return url
    host = parts.hostname or ""
    if parts.port is not None:
        host = f"{host}:{parts.port}"
    user = parts.username or ""
    netloc = f"{user}:***@{host}" if parts.password is not None else f"{user}@{host}"
    return urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))


def resolve_alembic_database_url(
    configured_url: str | None,
    *,
    x_args: dict[str, str] | None = None,
) -> str:
    """Resolve the target database URL deterministically without stale settings cache.

    Precedence:
    1. Explicit Alembic `-x sqlalchemy.url=...` or `-x database_url=...`
    2. Explicit `config.set_main_option("sqlalchemy.url", ...)` when different from
       the static `alembic.ini` placeholder (`sqlite:///./lecturenote_dev.db`)
    3. Live `DATABASE_URL` environment variable
    4. Fresh `Settings().DATABASE_URL` (un-cached `.env` / defaults)
    """
    args = x_args or {}
    x_url = (args.get("sqlalchemy.url") or args.get("database_url") or "").strip()
    cfg_url = (configured_url or "").strip()
    env_url = os.environ.get("DATABASE_URL", "").strip()

    if x_url:
        resolved = x_url
    elif cfg_url and cfg_url != DEFAULT_ALEMBIC_INI_URL:
        resolved = cfg_url
    elif env_url:
        resolved = env_url
    else:
        resolved = Settings().DATABASE_URL.strip()

    is_test_context = (
        os.environ.get("APP_ENV", "").strip().lower() == "test"
        or bool(os.environ.get("PYTEST_CURRENT_TEST"))
    )
    allow_dev_db = (args.get("allow_dev_db") or "").strip().lower() in {"1", "true", "yes"}
    if (
        is_test_context
        and not allow_dev_db
        and resolved.rstrip("/").endswith("lecturenote_dev.db")
    ):
        raise RuntimeError(
            "Refusing to run Alembic migrations against lecturenote_dev.db in test/pytest "
            "context without an explicit isolated database URL."
        )

    logger.info("Alembic resolved database target: %s", redact_database_url(resolved))
    return resolved
