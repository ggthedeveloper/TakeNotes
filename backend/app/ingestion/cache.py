"""TTL metadata cache backed by Redis when enabled, else bounded in-memory store."""

import contextlib
import json
import logging
import time
from functools import lru_cache
from threading import Lock
from typing import Any

from redis.exceptions import RedisError

from app.core.config import Settings, get_settings
from app.db.redis import create_redis_client

logger = logging.getLogger(__name__)


class MetadataCache:
    """Short-lived cache for YouTube API metadata responses."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._lock = Lock()
        self._memory: dict[str, tuple[float, str]] = {}

    def get_json(self, key: str) -> dict[str, Any] | None:
        ttl = self._settings.YOUTUBE_CACHE_TTL_SECONDS
        if ttl <= 0:
            return None

        if self._settings.REDIS_ENABLED:
            client = create_redis_client(self._settings)
            if client is not None:
                try:
                    raw = client.get(f"ytmeta:{key}")
                    if raw:
                        return json.loads(raw)
                except (RedisError, json.JSONDecodeError) as exc:
                    logger.warning("Redis metadata cache read failed: %s", exc)
                finally:
                    with contextlib.suppress(Exception):
                        client.close()

        now = time.monotonic()
        with self._lock:
            entry = self._memory.get(key)
            if entry is None:
                return None
            expires_at, payload = entry
            if expires_at <= now:
                del self._memory[key]
                return None
            return json.loads(payload)

    def set_json(self, key: str, data: dict[str, Any]) -> None:
        ttl = self._settings.YOUTUBE_CACHE_TTL_SECONDS
        if ttl <= 0:
            return
        serialized = json.dumps(data)

        if self._settings.REDIS_ENABLED:
            client = create_redis_client(self._settings)
            if client is not None:
                try:
                    client.setex(f"ytmeta:{key}", ttl, serialized)
                    return
                except RedisError as exc:
                    logger.warning("Redis metadata cache write failed: %s", exc)
                finally:
                    with contextlib.suppress(Exception):
                        client.close()

        now = time.monotonic()
        with self._lock:
            if len(self._memory) > 500:
                expired = [k for k, (exp, _) in self._memory.items() if exp <= now]
                for k in expired:
                    del self._memory[k]
            self._memory[key] = (now + ttl, serialized)


@lru_cache
def get_metadata_cache() -> MetadataCache:
    return MetadataCache(get_settings())
