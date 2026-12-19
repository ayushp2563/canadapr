"""Authenticated chat attempts are recorded without prompts or keys."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock, patch

import httpx
from fastapi.testclient import TestClient

from app.calls import MemoryCallStore, set_store
from app.keys import hash_api_key
from app.main import app

client = TestClient(app)

DEV_KEY = "dev-agent-key-not-for-prod"
AUTH = {"X-API-Key": DEV_KEY}
KEY_ENV = {"GATEWAY_KEY_HASHES": f"agent:{hash_api_key(DEV_KEY)}"}

CHAT_BODY = {
    "model": "fake-model",
    "messages": [{"role": "user", "content": "What is Express Entry?"}],
}

UPSTREAM_OK = {
    "id": "chatcmpl-test",
    "object": "chat.completion",
    "model": "fake-model",
    "choices": [
        {
            "index": 0,
            "message": {"role": "assistant", "content": "ok"},
            "finish_reason": "stop",
        }
    ],
    "usage": {
        "prompt_tokens": 8,
        "completion_tokens": 12,
        "total_tokens": 20,
    },
}


def _mock_client(
    status_code: int = 200,
    payload: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
) -> MagicMock:
    mock_client = MagicMock()
    mock_client.post.return_value = httpx.Response(
        status_code,
        json=payload or UPSTREAM_OK,
        headers=headers or {"content-type": "application/json"},
        request=httpx.Request("POST", "http://fake/v1/chat/completions"),
    )
    mock_client.__enter__.return_value = mock_client
    mock_client.__exit__.return_value = False
    return mock_client


def test_successful_chat_records_tokens_cost_and_status() -> None:
    store = MemoryCallStore()
    set_store(store)
    mock_client = _mock_client()

    with (
        patch.dict("os.environ", KEY_ENV, clear=False),
        patch("app.chat.httpx.Client", return_value=mock_client),
    ):
        response = client.post("/v1/chat", json=CHAT_BODY, headers=AUTH)

    assert response.status_code == 200
    assert len(store.rows) == 1
    row = store.rows[0]
    assert row["app"] == "agent"
    assert row["model"] == "fake-model"
    assert row["input_tokens"] == 8
    assert row["output_tokens"] == 12
    assert row["status_code"] == 200
    assert row["cache_status"] == "miss"
    assert row["estimated_cost_usd"] == 0.0
    assert row["latency_ms"] >= 0
    assert "messages" not in row
    assert "api_key" not in row
    assert DEV_KEY not in str(row)
    assert "Express Entry" not in str(row)


def test_unauthorized_chat_is_not_recorded() -> None:
    store = MemoryCallStore()
    set_store(store)

    with patch.dict("os.environ", KEY_ENV, clear=False):
        response = client.post("/v1/chat", json=CHAT_BODY)

    assert response.status_code == 401
    assert store.rows == []


def test_provider_429_is_recorded() -> None:
    store = MemoryCallStore()
    set_store(store)
    mock_client = _mock_client(
        429,
        {"error": {"message": "rate limit", "type": "rate_limit_error"}},
        headers={"retry-after": "1", "content-type": "application/json"},
    )

    with (
        patch.dict("os.environ", KEY_ENV, clear=False),
        patch("app.chat.httpx.Client", return_value=mock_client),
    ):
        response = client.post("/v1/chat", json=CHAT_BODY, headers=AUTH)

    assert response.status_code == 429
    assert len(store.rows) == 1
    assert store.rows[0]["status_code"] == 429
    assert store.rows[0]["input_tokens"] == 0
    assert store.rows[0]["output_tokens"] == 0


def test_upstream_unavailable_is_recorded_as_502() -> None:
    store = MemoryCallStore()
    set_store(store)
    mock_client = MagicMock()
    mock_client.post.side_effect = httpx.ConnectError("refused")
    mock_client.__enter__.return_value = mock_client
    mock_client.__exit__.return_value = False

    with (
        patch.dict("os.environ", KEY_ENV, clear=False),
        patch("app.chat.httpx.Client", return_value=mock_client),
    ):
        response = client.post("/v1/chat", json=CHAT_BODY, headers=AUTH)

    assert response.status_code == 502
    assert len(store.rows) == 1
    assert store.rows[0]["status_code"] == 502


def test_store_failure_does_not_hide_chat_response() -> None:
    class BoomStore:
        def record(self, _row: dict[str, Any]) -> None:
            raise RuntimeError("db down")

        def ensure_schema(self) -> None:
            return None

    set_store(BoomStore())
    mock_client = _mock_client()

    with (
        patch.dict("os.environ", KEY_ENV, clear=False),
        patch("app.chat.httpx.Client", return_value=mock_client),
    ):
        response = client.post("/v1/chat", json=CHAT_BODY, headers=AUTH)

    assert response.status_code == 200
    assert response.json()["choices"][0]["message"]["content"] == "ok"
