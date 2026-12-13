"""Chat endpoint requires a valid app API key."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import httpx
from fastapi.testclient import TestClient

from app.keys import hash_api_key
from app.main import app

client = TestClient(app)

CHAT_BODY = {
    "model": "fake-model",
    "messages": [{"role": "user", "content": "hi"}],
}
DEV_KEY = "dev-agent-key-not-for-prod"
DEV_HASH = hash_api_key(DEV_KEY)


def _mock_ok_client() -> MagicMock:
    upstream = {
        "id": "chatcmpl-test",
        "object": "chat.completion",
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": "ok"},
                "finish_reason": "stop",
            }
        ],
    }
    mock_client = MagicMock()
    mock_client.post.return_value = httpx.Response(
        200,
        json=upstream,
        request=httpx.Request("POST", "http://fake/v1/chat/completions"),
    )
    mock_client.__enter__.return_value = mock_client
    mock_client.__exit__.return_value = False
    return mock_client


def test_chat_without_key_returns_401() -> None:
    with patch.dict(
        "os.environ",
        {"GATEWAY_KEY_HASHES": f"agent:{DEV_HASH}"},
        clear=False,
    ):
        response = client.post("/v1/chat", json=CHAT_BODY)
    assert response.status_code == 401
    assert response.json()["error"]["type"] == "unauthorized"


def test_chat_with_wrong_key_returns_401() -> None:
    with patch.dict(
        "os.environ",
        {"GATEWAY_KEY_HASHES": f"agent:{DEV_HASH}"},
        clear=False,
    ):
        response = client.post(
            "/v1/chat",
            json=CHAT_BODY,
            headers={"X-API-Key": "wrong"},
        )
    assert response.status_code == 401


def test_chat_with_valid_key_reaches_provider() -> None:
    mock_client = _mock_ok_client()
    with (
        patch.dict(
            "os.environ",
            {"GATEWAY_KEY_HASHES": f"agent:{DEV_HASH}"},
            clear=False,
        ),
        patch("app.chat.httpx.Client", return_value=mock_client),
    ):
        response = client.post(
            "/v1/chat",
            json=CHAT_BODY,
            headers={"X-API-Key": DEV_KEY},
        )
    assert response.status_code == 200
    assert response.json()["choices"][0]["message"]["content"] == "ok"


def test_chat_accepts_bearer_token() -> None:
    mock_client = _mock_ok_client()
    with (
        patch.dict(
            "os.environ",
            {"GATEWAY_KEY_HASHES": f"agent:{DEV_HASH}"},
            clear=False,
        ),
        patch("app.chat.httpx.Client", return_value=mock_client),
    ):
        response = client.post(
            "/v1/chat",
            json=CHAT_BODY,
            headers={"Authorization": f"Bearer {DEV_KEY}"},
        )
    assert response.status_code == 200
