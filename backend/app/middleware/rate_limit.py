"""Rate limiting foundation for authentication endpoints."""

import contextlib
import logging
import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import Request
from redis.exceptions import RedisError

from app.core.config import Settings, get_settings
from app.core.exceptions import RateLimitError
from app.db.redis import create_redis_client

logger = logging.getLogger(__name__)


class AuthRateLimiter:
    """Sliding-window rate limiter backed by Redis when available, else memory."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()

    def check(
        self,
        key: str,
        *,
        settings: Settings,
        limit: int | None = None,
        window: int | None = None,
        error_message: str = "Too many authentication requests. Please try again shortly.",
    ) -> None:
        effective_limit = limit or settings.AUTH_RATE_LIMIT_REQUESTS
        effective_window = window or settings.AUTH_RATE_LIMIT_WINDOW_SECONDS

        if settings.REDIS_ENABLED:
            redis_client = create_redis_client(settings)
            if redis_client is not None:
                try:
                    redis_key = f"ratelimit:{key}"
                    current = redis_client.incr(redis_key)
                    if current == 1:
                        redis_client.expire(redis_key, effective_window)
                    if current > effective_limit:
                        raise RateLimitError(error_message)
                    return
                except RedisError as exc:
                    logger.warning("Redis rate limit fallback to in-memory: %s", exc)
                finally:
                    with contextlib.suppress(Exception):
                        redis_client.close()

        now = time.monotonic()
        cutoff = now - effective_window
        with self._lock:
            bucket = self._buckets[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= effective_limit:
                raise RateLimitError(error_message)
            bucket.append(now)
            # Prune stale keys periodically to bound in-memory store size
            if len(self._buckets) > 1000:
                stale_keys = [
                    k for k, dq in self._buckets.items() if not dq or dq[-1] <= cutoff
                ]
                for stale_key in stale_keys:
                    del self._buckets[stale_key]


auth_rate_limiter = AuthRateLimiter()


def enforce_auth_rate_limit(request: Request) -> None:
    """FastAPI dependency enforcing rate limits on auth endpoints."""
    settings = getattr(request.app.state, "settings", None) or get_settings()
    client_host = request.client.host if request.client else "unknown"
    key = f"auth:{client_host}:{request.url.path}"
    auth_rate_limiter.check(key, settings=settings)


def enforce_ingestion_rate_limit(request: Request) -> None:
    """FastAPI dependency enforcing rate limits on ingestion and upload endpoints."""
    settings = getattr(request.app.state, "settings", None) or get_settings()
    client_host = request.client.host if request.client else "unknown"
    key = f"ingest:{client_host}:{request.url.path}"
    auth_rate_limiter.check(
        key,
        settings=settings,
        limit=settings.INGESTION_RATE_LIMIT_REQUESTS,
        window=settings.INGESTION_RATE_LIMIT_WINDOW_SECONDS,
        error_message="Too many ingestion requests. Please wait a moment and try again.",
    )


def enforce_export_rate_limit(request: Request) -> None:
    """FastAPI dependency enforcing rate limits on document export requests."""
    settings = getattr(request.app.state, "settings", None) or get_settings()
    client_host = request.client.host if request.client else "unknown"
    key = f"export:{client_host}:{request.url.path}"
    auth_rate_limiter.check(
        key,
        settings=settings,
        limit=settings.EXPORT_RATE_LIMIT_REQUESTS,
        window=settings.EXPORT_RATE_LIMIT_WINDOW_SECONDS,
        error_message="Too many export requests. Please wait a moment and try again.",
    )
