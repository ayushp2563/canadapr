"""Chat retries transient provider failures and logs each attempt."""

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
KEY_ENV = {
    "GATEWAY_KEY_HASHES": f"agent:{hash_api_key(DEV_KEY)}",
    "PROVIDER_MAX_RETRIES": "2",
    "PROVIDER_RETRY_BASE_MS": "10",
    "PROVIDER_RETRY_CAP_MS": "50",
}

CHAT_BODY = {
    "model": "fake-model",
    "messages": [{"role": "user", "content": "hi"}],
}

OK = {
    "id": "chatcmpl-test",
    "object": "chat.completion",
    "choices": [
        {
            "index": 0,
            "message": {"role": "assistant", "content": "recovered"},
            "finish_reason": "stop",
        }
    ],
    "usage": {"prompt_tokens": 3, "completion_tokens": 2, "total_tokens": 5},
}


def _response(
    status: int,
    payload: dict[str, Any],
    headers: dict[str, str] | None = None,
) -> httpx.Response:
    return httpx.Response(
        status,
        json=payload,
        headers=headers or {"content-type": "application/json"},
        request=httpx.Request("POST", "http://fake/v1/chat/completions"),
    )


def test_retries_503_then_returns_success() -> None:
    store = MemoryCallStore()
    set_store(store)
    mock_client = MagicMock()
    mock_client.post.side_effect = [
        _response(503, {"error": {"message": "busy", "type": "server_error"}}),
        _response(200, OK),
    ]
    mock_client.__enter__.return_value = mock_client
    mock_client.__exit__.return_value = False

    with (
        patch.dict("os.environ", KEY_ENV, clear=False),
        patch("app.chat.httpx.Client", return_value=mock_client),
        patch("app.chat.time.sleep") as sleep_mock,
    ):
        response = client.post("/v1/chat", json=CHAT_BODY, headers=AUTH)

    assert response.status_code == 200
    assert response.json()["choices"][0]["message"]["content"] == "recovered"
    assert mock_client.post.call_count == 2
    sleep_mock.assert_called_once()
    assert [row["status_code"] for row in store.rows] == [503, 200]


def test_does_not_retry_400() -> None:
    mock_client = MagicMock()
    mock_client.post.return_value = _response(
        400, {"error": {"message": "bad request", "type": "invalid_request"}}
    )
    mock_client.__enter__.return_value = mock_client
    mock_client.__exit__.return_value = False

    with (
        patch.dict("os.environ", KEY_ENV, clear=False),
        patch("app.chat.httpx.Client", return_value=mock_client),
        patch("app.chat.time.sleep") as sleep_mock,
    ):
        response = client.post("/v1/chat", json=CHAT_BODY, headers=AUTH)

    assert response.status_code == 400
    assert mock_client.post.call_count == 1
    sleep_mock.assert_not_called()


def test_exhausted_retries_return_last_429() -> None:
    store = MemoryCallStore()
    set_store(store)
    mock_client = MagicMock()
    mock_client.post.return_value = _response(
        429,
        {"error": {"message": "rate limit", "type": "rate_limit_error"}},
        headers={"retry-after": "1", "content-type": "application/json"},
    )
    mock_client.__enter__.return_value = mock_client
    mock_client.__exit__.return_value = False

    with (
        patch.dict("os.environ", KEY_ENV, clear=False),
        patch("app.chat.httpx.Client", return_value=mock_client),
        patch("app.chat.time.sleep"),
    ):
        response = client.post("/v1/chat", json=CHAT_BODY, headers=AUTH)

    assert response.status_code == 429
    # 1 first try + 2 retries
    assert mock_client.post.call_count == 3
    assert len(store.rows) == 3
    assert all(row["status_code"] == 429 for row in store.rows)
