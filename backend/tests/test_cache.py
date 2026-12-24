"""Unit tests for CacheClient fallback behavior and TTL handling."""

import time

import pytest

from app.core.cache import CacheClient


@pytest.mark.unit
def test_cache_set_get_delete_json_fallback() -> None:
    cache = CacheClient(enabled=False)
    assert cache.get_json("missing") is None
    cache.set_json("tenant:1:summary", {"datasets": 4}, ttl_seconds=60)
    assert cache.get_json("tenant:1:summary") == {"datasets": 4}
    cache.delete("tenant:1:summary")
    assert cache.get_json("tenant:1:summary") is None


@pytest.mark.unit
def test_cache_delete_prefix_and_ttl_expiry() -> None:
    cache = CacheClient(enabled=False)
    cache.set_json("org:a:k1", 1, ttl_seconds=60)
    cache.set_json("org:a:k2", 2, ttl_seconds=60)
    cache.set_json("org:b:k1", 3, ttl_seconds=60)
    removed = cache.delete_prefix("org:a:")
    assert removed == 2
    assert cache.get_json("org:a:k1") is None
    assert cache.get_json("org:b:k1") == 3

    cache.set_json("short", "val", ttl_seconds=1)
    with cache._lock:
        cache._fallback["short"] = ('"val"', time.monotonic() - 0.1)
    assert cache.get_json("short") is None


@pytest.mark.unit
def test_cache_increment_with_ttl() -> None:
    cache = CacheClient(enabled=False)
    assert cache.increment_with_ttl("rl:ip:1", 60) == 1
    assert cache.increment_with_ttl("rl:ip:1", 60) == 2
    assert cache.increment_with_ttl("rl:ip:1", 60) == 3
    assert cache.ping() is False
