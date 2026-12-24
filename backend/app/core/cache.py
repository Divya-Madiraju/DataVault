"""Redis caching and coordination client with safe in-memory fallback."""

import json
import threading
import time
from typing import Any

import redis

from app.core.config import Settings, get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class CacheClient:
    """Thin JSON cache wrapper backed by Redis with graceful fallback."""

    def __init__(self, redis_url: str | None = None, *, enabled: bool = True) -> None:
        self._redis_url = redis_url or get_settings().redis_url
        self._enabled = enabled
        self._client: redis.Redis | None = None
        self._fallback: dict[str, tuple[str, float | None]] = {}
        self._lock = threading.Lock()

    def _get_client(self) -> redis.Redis | None:
        if not self._enabled:
            return None
        if self._client is None:
            try:
                self._client = redis.Redis.from_url(
                    self._redis_url,
                    decode_responses=True,
                    socket_connect_timeout=1.5,
                    socket_timeout=1.5,
                )
            except Exception as exc:
                logger.warning("Redis client initialization failed: %s", exc)
                return None
        return self._client

    def ping(self) -> bool:
        """Check whether Redis is reachable."""
        client = self._get_client()
        if client is None:
            return False
        try:
            return bool(client.ping())
        except Exception:
            return False

    def get_json(self, key: str) -> Any | None:
        client = self._get_client()
        if client is not None:
            try:
                raw = client.get(key)
                return json.loads(raw) if raw is not None else None
            except Exception as exc:
                logger.debug("Redis GET failed for key %s; falling back: %s", key, exc)
        with self._lock:
            entry = self._fallback.get(key)
            if entry is None:
                return None
            payload, expires_at = entry
            if expires_at is not None and time.monotonic() > expires_at:
                del self._fallback[key]
                return None
            return json.loads(payload)

    def set_json(self, key: str, value: Any, ttl_seconds: int = 300) -> bool:
        payload = json.dumps(value, default=str)
        client = self._get_client()
        if client is not None:
            try:
                client.set(key, payload, ex=ttl_seconds)
                return True
            except Exception as exc:
                logger.debug("Redis SET failed for key %s; falling back: %s", key, exc)
        with self._lock:
            expires_at = time.monotonic() + ttl_seconds if ttl_seconds > 0 else None
            self._fallback[key] = (payload, expires_at)
        return True

    def delete(self, key: str) -> None:
        client = self._get_client()
        if client is not None:
            try:
                client.delete(key)
            except Exception as exc:
                logger.debug("Redis DELETE failed for key %s; falling back: %s", key, exc)
        with self._lock:
            self._fallback.pop(key, None)

    def delete_prefix(self, prefix: str) -> int:
        deleted = 0
        client = self._get_client()
        if client is not None:
            try:
                keys = list(client.scan_iter(match=f"{prefix}*", count=200))
                if keys:
                    deleted += int(client.delete(*keys))
            except Exception as exc:
                logger.debug("Redis prefix delete failed for %s; falling back: %s", prefix, exc)
        with self._lock:
            matching = [k for k in self._fallback if k.startswith(prefix)]
            for k in matching:
                del self._fallback[k]
                deleted += 1
        return deleted

    def increment_with_ttl(self, key: str, ttl_seconds: int) -> int:
        """Increment a counter key atomically for rate limiting."""
        client = self._get_client()
        if client is not None:
            try:
                pipe = client.pipeline()
                pipe.incr(key)
                pipe.expire(key, ttl_seconds, nx=True)
                result = pipe.execute()
                return int(result[0])
            except Exception as exc:
                logger.debug("Redis INCR failed for key %s; falling back: %s", key, exc)
        now = time.monotonic()
        with self._lock:
            entry = self._fallback.get(key)
            if entry is None or (entry[1] is not None and now > entry[1]):
                self._fallback[key] = ("1", now + ttl_seconds)
                return 1
            count = int(entry[0]) + 1
            self._fallback[key] = (str(count), entry[1])
            return count


_cache_client: CacheClient | None = None


def get_cache(settings: Settings | None = None) -> CacheClient:
    """Return cached singleton CacheClient instance."""
    global _cache_client
    if _cache_client is None:
        cfg = settings or get_settings()
        _cache_client = CacheClient(redis_url=cfg.redis_url, enabled=cfg.app_env != "test")
    return _cache_client


def reset_cache() -> None:
    """Reset singleton cache client (useful for tests)."""
    global _cache_client
    _cache_client = None
