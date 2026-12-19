"""Exact-match chat cache: hit skips provider; bypass forces miss."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import httpx
from fastapi.testclient import TestClient

from app.cache import MemoryCache, set_cache
from app.calls import MemoryCallStore, set_store
from app.keys import hash_api_key
from app.main import app

client = TestClient(app)

DEV_KEY = "dev-agent-key-not-for-prod"
AUTH = {"X-API-Key": DEV_KEY}
KEY_ENV = {
    "GATEWAY_KEY_HASHES": f"agent:{hash_api_key(DEV_KEY)}",
    "CACHE_ENABLED": "true",
    "CACHE_TTL_S": "60",
}

CHAT_BODY = {
    "model": "fake-model",
    "messages": [{"role": "user", "content": "What is Express Entry?"}],
}

UPSTREAM = {
    "id": "chatcmpl-test",
    "object": "chat.completion",
    "model": "fake-model",
    "choices": [
        {
            "index": 0,
            "message": {"role": "assistant", "content": "cached-answer"},
            "finish_reason": "stop",
        }
    ],
    "usage": {"prompt_tokens": 8, "completion_tokens": 4, "total_tokens": 12},
}


def _mock_client() -> MagicMock:
    mock_client = MagicMock()
    mock_client.post.return_value = httpx.Response(
        200,
        json=UPSTREAM,
        headers={"content-type": "application/json"},
        request=httpx.Request("POST", "http://fake/v1/chat/completions"),
    )
    mock_client.__enter__.return_value = mock_client
    mock_client.__exit__.return_value = False
    return mock_client


def test_second_identical_chat_is_cache_hit() -> None:
    store = MemoryCallStore()
    set_store(store)
    set_cache(MemoryCache())
    mock_client = _mock_client()

    with (
        patch.dict("os.environ", KEY_ENV, clear=False),
        patch("app.chat.httpx.Client", return_value=mock_client),
    ):
        first = client.post("/v1/chat", json=CHAT_BODY, headers=AUTH)
        second = client.post("/v1/chat", json=CHAT_BODY, headers=AUTH)

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.headers.get("x-cache") == "MISS"
    assert second.headers.get("x-cache") == "HIT"
    assert second.json()["choices"][0]["message"]["content"] == "cached-answer"
    assert mock_client.post.call_count == 1
    assert [row["cache_status"] for row in store.rows] == ["miss", "hit"]
    assert store.rows[1]["estimated_cost_usd"] == 0.0


def test_cache_bypass_calls_provider_again() -> None:
    set_cache(MemoryCache())
    mock_client = _mock_client()

    with (
        patch.dict("os.environ", KEY_ENV, clear=False),
        patch("app.chat.httpx.Client", return_value=mock_client),
    ):
        client.post("/v1/chat", json=CHAT_BODY, headers=AUTH)
        bypass = client.post(
            "/v1/chat",
            json=CHAT_BODY,
            headers={**AUTH, "X-Cache-Bypass": "true"},
        )

    assert bypass.status_code == 200
    assert bypass.headers.get("x-cache") == "BYPASS"
    assert mock_client.post.call_count == 2


def test_cache_disabled_always_misses() -> None:
    set_cache(MemoryCache())
    mock_client = _mock_client()
    env = {**KEY_ENV, "CACHE_ENABLED": "false"}

    with (
        patch.dict("os.environ", env, clear=False),
        patch("app.chat.httpx.Client", return_value=mock_client),
    ):
        first = client.post("/v1/chat", json=CHAT_BODY, headers=AUTH)
        second = client.post("/v1/chat", json=CHAT_BODY, headers=AUTH)

    assert first.headers.get("x-cache") == "MISS"
    assert second.headers.get("x-cache") == "MISS"
    assert mock_client.post.call_count == 2
