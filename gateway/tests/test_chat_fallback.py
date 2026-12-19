"""After primary provider failure, chat falls back to a second provider."""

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
BASE_ENV = {
    "GATEWAY_KEY_HASHES": f"agent:{hash_api_key(DEV_KEY)}",
    "PROVIDER_BASE_URL": "http://primary:8090",
    "FALLBACK_PROVIDER_BASE_URL": "http://fallback:8090",
    "FALLBACK_MODEL": "fake-fallback-model",
    "PROVIDER_MAX_RETRIES": "0",
}

CHAT_BODY = {
    "model": "fake-model",
    "messages": [{"role": "user", "content": "hi"}],
}

OK_PRIMARY = {
    "choices": [{"message": {"role": "assistant", "content": "from-primary"}}],
    "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
}
OK_FALLBACK = {
    "choices": [{"message": {"role": "assistant", "content": "from-fallback"}}],
    "usage": {"prompt_tokens": 2, "completion_tokens": 2, "total_tokens": 4},
}


def _response(status: int, payload: dict[str, Any]) -> httpx.Response:
    return httpx.Response(
        status,
        json=payload,
        headers={"content-type": "application/json"},
        request=httpx.Request("POST", "http://example/v1/chat/completions"),
    )


def test_fallback_used_after_primary_503() -> None:
    store = MemoryCallStore()
    set_store(store)
    mock_client = MagicMock()

    def post(url: str, **_kwargs: Any) -> httpx.Response:
        if url.startswith("http://primary"):
            return _response(503, {"error": {"message": "busy"}})
        return _response(200, OK_FALLBACK)

    mock_client.post.side_effect = post
    mock_client.__enter__.return_value = mock_client
    mock_client.__exit__.return_value = False

    with (
        patch.dict("os.environ", BASE_ENV, clear=False),
        patch("app.chat.httpx.Client", return_value=mock_client),
    ):
        response = client.post("/v1/chat", json=CHAT_BODY, headers=AUTH)

    assert response.status_code == 200
    assert response.json()["choices"][0]["message"]["content"] == "from-fallback"
    assert response.headers.get("x-fallback-used") == "true"
    assert mock_client.post.call_count == 2
    assert [row["provider"] for row in store.rows] == ["primary", "fallback"]
    assert store.rows[1]["model"] == "fake-fallback-model"


def test_no_fallback_on_primary_400() -> None:
    mock_client = MagicMock()
    mock_client.post.return_value = _response(
        400, {"error": {"message": "bad request"}}
    )
    mock_client.__enter__.return_value = mock_client
    mock_client.__exit__.return_value = False

    with (
        patch.dict("os.environ", BASE_ENV, clear=False),
        patch("app.chat.httpx.Client", return_value=mock_client),
    ):
        response = client.post("/v1/chat", json=CHAT_BODY, headers=AUTH)

    assert response.status_code == 400
    assert mock_client.post.call_count == 1
    assert response.headers.get("x-fallback-used") in (None, "false")


def test_primary_success_skips_fallback() -> None:
    mock_client = MagicMock()
    mock_client.post.return_value = _response(200, OK_PRIMARY)
    mock_client.__enter__.return_value = mock_client
    mock_client.__exit__.return_value = False

    with (
        patch.dict("os.environ", BASE_ENV, clear=False),
        patch("app.chat.httpx.Client", return_value=mock_client),
    ):
        response = client.post("/v1/chat", json=CHAT_BODY, headers=AUTH)

    assert response.status_code == 200
    assert response.json()["choices"][0]["message"]["content"] == "from-primary"
    assert mock_client.post.call_count == 1
    assert response.headers.get("x-fallback-used") == "false"


def test_without_fallback_url_returns_primary_failure() -> None:
    env = dict(BASE_ENV)
    env.pop("FALLBACK_PROVIDER_BASE_URL")
    mock_client = MagicMock()
    mock_client.post.return_value = _response(503, {"error": {"message": "busy"}})
    mock_client.__enter__.return_value = mock_client
    mock_client.__exit__.return_value = False

    with (
        patch.dict("os.environ", env, clear=False),
        patch("app.chat.httpx.Client", return_value=mock_client),
    ):
        response = client.post("/v1/chat", json=CHAT_BODY, headers=AUTH)

    assert response.status_code == 503
    assert mock_client.post.call_count == 1
