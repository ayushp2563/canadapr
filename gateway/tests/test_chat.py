"""POST /v1/chat forwards to the upstream provider."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock, patch

import httpx
from fastapi.testclient import TestClient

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


def _mock_response(
    status_code: int,
    payload: dict[str, Any],
    headers: dict[str, str] | None = None,
) -> httpx.Response:
    return httpx.Response(
        status_code=status_code,
        json=payload,
        headers=headers or {"content-type": "application/json"},
        request=httpx.Request("POST", "http://fake/v1/chat/completions"),
    )


def test_chat_forwards_to_provider_and_returns_completion() -> None:
    upstream = {
        "id": "chatcmpl-test",
        "object": "chat.completion",
        "model": "fake-model",
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": "Express Entry is…"},
                "finish_reason": "stop",
            }
        ],
        "usage": {
            "prompt_tokens": 8,
            "completion_tokens": 12,
            "total_tokens": 20,
        },
    }
    mock_client = MagicMock()
    mock_client.post.return_value = _mock_response(200, upstream)
    mock_client.__enter__.return_value = mock_client
    mock_client.__exit__.return_value = False

    with (
        patch.dict("os.environ", KEY_ENV, clear=False),
        patch("app.chat.httpx.Client", return_value=mock_client),
    ):
        response = client.post("/v1/chat", json=CHAT_BODY, headers=AUTH)

    assert response.status_code == 200
    body = response.json()
    assert body["choices"][0]["message"]["content"] == "Express Entry is…"
    mock_client.post.assert_called_once()
    args, kwargs = mock_client.post.call_args
    assert args[0].endswith("/v1/chat/completions")
    assert kwargs["json"]["messages"] == CHAT_BODY["messages"]


def test_chat_rejects_missing_messages() -> None:
    with patch.dict("os.environ", KEY_ENV, clear=False):
        response = client.post(
            "/v1/chat",
            json={"model": "fake-model"},
            headers=AUTH,
        )
    assert response.status_code == 422


def test_chat_maps_provider_connection_error_to_502() -> None:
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
    assert response.json()["error"]["type"] == "upstream_unavailable"


def test_chat_passes_through_provider_429() -> None:
    mock_client = MagicMock()
    mock_client.post.return_value = _mock_response(
        429,
        {"error": {"message": "rate limit", "type": "rate_limit_error"}},
        headers={"retry-after": "1", "content-type": "application/json"},
    )
    mock_client.__enter__.return_value = mock_client
    mock_client.__exit__.return_value = False

    with (
        patch.dict("os.environ", KEY_ENV, clear=False),
        patch("app.chat.httpx.Client", return_value=mock_client),
    ):
        response = client.post("/v1/chat", json=CHAT_BODY, headers=AUTH)

    assert response.status_code == 429
    assert response.headers.get("retry-after") == "1"
