"""Exact-match chat cache keyed on app, model, params, and messages."""

from __future__ import annotations

import hashlib
import json
import os
import time
from typing import Any, Protocol


class CacheBackend(Protocol):
    def get(self, key: str) -> str | None: ...

    def set(self, key: str, value: str, ttl_s: int) -> None: ...


class MemoryCache:
    def __init__(self) -> None:
        self._data: dict[str, tuple[str, float]] = {}

    def get(self, key: str) -> str | None:
        item = self._data.get(key)
        if item is None:
            return None
        value, expires_at = item
        if expires_at < time.time():
            del self._data[key]
            return None
        return value

    def set(self, key: str, value: str, ttl_s: int) -> None:
        self._data[key] = (value, time.time() + max(1, ttl_s))


class RedisCache:
    def __init__(self, redis_url: str) -> None:
        import redis

        self._client = redis.from_url(
            redis_url,
            decode_responses=True,
            socket_connect_timeout=1,
        )

    def get(self, key: str) -> str | None:
        import redis

        try:
            value = self._client.get(key)
        except redis.RedisError:
            return None
        return value if isinstance(value, str) else None

    def set(self, key: str, value: str, ttl_s: int) -> None:
        import redis

        try:
            self._client.set(key, value, ex=max(1, ttl_s))
        except redis.RedisError:
            return None


_cache: CacheBackend | None = None


def set_cache(cache: CacheBackend) -> None:
    global _cache
    _cache = cache


def get_cache() -> CacheBackend:
    global _cache
    if _cache is not None:
        return _cache
    backend = os.getenv("CACHE_BACKEND", "").strip().lower()
    redis_url = os.getenv("REDIS_URL", "").strip()
    if backend == "redis" or (backend == "" and redis_url):
        _cache = RedisCache(redis_url or "redis://localhost:6379/0")
    else:
        _cache = MemoryCache()
    return _cache


def cache_enabled() -> bool:
    return os.getenv("CACHE_ENABLED", "true").strip().lower() in {
        "1",
        "true",
        "yes",
    }


def cache_ttl_s() -> int:
    try:
        return max(1, int(os.getenv("CACHE_TTL_S", "300")))
    except ValueError:
        return 300


def normalize_messages(messages: list[dict[str, str]]) -> list[dict[str, str]]:
    return [
        {"role": item["role"], "content": item["content"].strip()}
        for item in messages
    ]


def build_chat_cache_key(
    *,
    app: str,
    model: str,
    messages: list[dict[str, str]],
    temperature: float | None,
    max_tokens: int | None,
    response_format: dict[str, str] | None,
) -> str:
    payload = {
        "app": app,
        "model": model,
        "messages": normalize_messages(messages),
        "temperature": temperature,
        "max_tokens": max_tokens,
        "response_format": response_format,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return f"llm:chat:{digest}"


def read_cached_completion(key: str) -> dict[str, Any] | None:
    raw = get_cache().get(key)
    if raw is None:
        return None
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def write_cached_completion(key: str, payload: dict[str, Any]) -> None:
    get_cache().set(key, json.dumps(payload), cache_ttl_s())
