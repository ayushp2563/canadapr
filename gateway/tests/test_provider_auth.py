"""Gateway attaches provider API keys upstream and never echoes them."""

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
PROVIDER_SECRET = "provider-secret-not-for-logs"
FALLBACK_SECRET = "fallback-secret-not-for-logs"

CHAT_BODY = {
    "model": "fake-model",
    "messages": [{"role": "user", "content": "hi"}],
}

OK = {
    "choices": [{"message": {"role": "assistant", "content": "ok"}}],
    "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
}


def _ok_response() -> httpx.Response:
    return httpx.Response(
        200,
        json=OK,
        headers={"content-type": "application/json"},
        request=httpx.Request("POST", "http://example/v1/chat/completions"),
    )


def test_primary_request_includes_bearer_when_key_set() -> None:
    mock_client = MagicMock()
    mock_client.post.return_value = _ok_response()
    mock_client.__enter__.return_value = mock_client
    mock_client.__exit__.return_value = False

    env = {
        "GATEWAY_KEY_HASHES": f"agent:{hash_api_key(DEV_KEY)}",
        "PROVIDER_API_KEY": PROVIDER_SECRET,
    }
    with (
        patch.dict("os.environ", env, clear=False),
        patch("app.chat.httpx.Client", return_value=mock_client),
    ):
        response = client.post("/v1/chat", json=CHAT_BODY, headers=AUTH)

    assert response.status_code == 200
    _args, kwargs = mock_client.post.call_args
    assert kwargs["headers"]["Authorization"] == f"Bearer {PROVIDER_SECRET}"
    assert PROVIDER_SECRET not in response.text
    assert PROVIDER_SECRET not in str(response.headers)


def test_no_authorization_header_when_provider_key_unset() -> None:
    mock_client = MagicMock()
    mock_client.post.return_value = _ok_response()
    mock_client.__enter__.return_value = mock_client
    mock_client.__exit__.return_value = False

    env = {"GATEWAY_KEY_HASHES": f"agent:{hash_api_key(DEV_KEY)}"}
    with (
        patch.dict("os.environ", env, clear=False),
        patch("app.chat.httpx.Client", return_value=mock_client),
    ):
        # Ensure leftover keys from other tests do not leak into this case.
        with patch.dict(
            "os.environ",
            {"PROVIDER_API_KEY": "", "FALLBACK_PROVIDER_API_KEY": ""},
            clear=False,
        ):
            response = client.post("/v1/chat", json=CHAT_BODY, headers=AUTH)

    assert response.status_code == 200
    _args, kwargs = mock_client.post.call_args
    assert "Authorization" not in kwargs["headers"]


def test_fallback_uses_fallback_provider_key() -> None:
    store = MemoryCallStore()
    set_store(store)
    mock_client = MagicMock()
    seen_auth: list[str | None] = []

    def post(url: str, **kwargs: Any) -> httpx.Response:
        headers = kwargs.get("headers") or {}
        seen_auth.append(headers.get("Authorization"))
        if "primary" in url:
            return httpx.Response(
                503,
                json={"error": {"message": "busy"}},
                headers={"content-type": "application/json"},
                request=httpx.Request("POST", url),
            )
        return _ok_response()

    mock_client.post.side_effect = post
    mock_client.__enter__.return_value = mock_client
    mock_client.__exit__.return_value = False

    env = {
        "GATEWAY_KEY_HASHES": f"agent:{hash_api_key(DEV_KEY)}",
        "PROVIDER_BASE_URL": "http://primary:8090",
        "FALLBACK_PROVIDER_BASE_URL": "http://fallback:8090",
        "PROVIDER_API_KEY": PROVIDER_SECRET,
        "FALLBACK_PROVIDER_API_KEY": FALLBACK_SECRET,
        "PROVIDER_MAX_RETRIES": "0",
    }
    with (
        patch.dict("os.environ", env, clear=False),
        patch("app.chat.httpx.Client", return_value=mock_client),
    ):
        response = client.post("/v1/chat", json=CHAT_BODY, headers=AUTH)

    assert response.status_code == 200
    assert seen_auth == [
        f"Bearer {PROVIDER_SECRET}",
        f"Bearer {FALLBACK_SECRET}",
    ]
    assert PROVIDER_SECRET not in str(store.rows)
    assert FALLBACK_SECRET not in str(store.rows)
