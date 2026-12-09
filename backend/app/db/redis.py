"""Redis integration foundation with graceful optional fallback."""

import contextlib
import logging

from redis import Redis
from redis.exceptions import RedisError

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)


def create_redis_client(settings: Settings | None = None) -> Redis | None:
    """Create a Redis client when REDIS_ENABLED is true."""
    cfg = settings or get_settings()
    if not cfg.REDIS_ENABLED:
        return None
    return Redis.from_url(
        cfg.REDIS_URL,
        decode_responses=True,
        socket_connect_timeout=2,
        socket_timeout=2,
    )


def check_redis_connection(settings: Settings | None = None) -> dict[str, object]:
    """Check Redis availability without failing app startup when optional."""
    cfg = settings or get_settings()
    if not cfg.REDIS_ENABLED:
        return {
            "enabled": False,
            "status": "disabled",
            "detail": "Redis is disabled by configuration",
        }

    client = create_redis_client(cfg)
    if client is None:
        return {"enabled": False, "status": "disabled", "detail": "Redis client unavailable"}

    try:
        pong = client.ping()
        return {
            "enabled": True,
            "status": "healthy" if pong else "degraded",
            "detail": "Connected (redis)",
        }
    except RedisError as exc:
        logger.warning("Redis ping failed: %s", exc)
        return {
            "enabled": True,
            "status": "unhealthy",
            "detail": "Redis connection failed",
        }
    finally:
        with contextlib.suppress(Exception):
            client.close()
