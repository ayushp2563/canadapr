"""Gateway forwards optional response_format to the provider."""

from unittest.mock import MagicMock, patch

import httpx
from fastapi.testclient import TestClient

from app.keys import hash_api_key
from app.main import app

client = TestClient(app)

DEV_KEY = "dev-agent-key-not-for-prod"
AUTH = {"X-API-Key": DEV_KEY}


def test_response_format_is_forwarded() -> None:
    mock_client = MagicMock()
    mock_client.post.return_value = httpx.Response(
        200,
        json={
            "choices": [{"message": {"role": "assistant", "content": "{}"}}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
        },
        headers={"content-type": "application/json"},
        request=httpx.Request("POST", "http://example/v1/chat/completions"),
    )
    mock_client.__enter__.return_value = mock_client
    mock_client.__exit__.return_value = False

    body = {
        "model": "fake-model",
        "messages": [{"role": "user", "content": "extract"}],
        "response_format": {"type": "json_object"},
    }
    with (
        patch.dict(
            "os.environ",
            {"GATEWAY_KEY_HASHES": f"agent:{hash_api_key(DEV_KEY)}"},
            clear=False,
        ),
        patch("app.chat.httpx.Client", return_value=mock_client),
    ):
        response = client.post("/v1/chat", json=body, headers=AUTH)

    assert response.status_code == 200
    _args, kwargs = mock_client.post.call_args
    assert kwargs["json"]["response_format"] == {"type": "json_object"}
