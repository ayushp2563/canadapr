"""POST /v1/embeddings requires an app key and forwards to the provider."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import httpx
from fastapi.testclient import TestClient

from app.calls import MemoryCallStore, set_store
from app.keys import hash_api_key
from app.main import app
from fake_provider.main import app as fake_app

client = TestClient(app)
fake_client = TestClient(fake_app)

DEV_KEY = "dev-agent-key-not-for-prod"
AUTH = {"X-API-Key": DEV_KEY}
KEY_ENV = {"GATEWAY_KEY_HASHES": f"agent:{hash_api_key(DEV_KEY)}"}

EMBED_BODY = {"model": "fake-embed", "input": ["Express Entry", "CRS"]}


def test_fake_provider_embeddings_are_deterministic() -> None:
    first = fake_client.post("/v1/embeddings", json=EMBED_BODY)
    second = fake_client.post("/v1/embeddings", json=EMBED_BODY)
    assert first.status_code == 200
    assert second.status_code == 200
    a = first.json()["data"]
    b = second.json()["data"]
    assert len(a) == 2
    assert a[0]["embedding"] == b[0]["embedding"]
    assert a[0]["embedding"] != a[1]["embedding"]
    assert len(a[0]["embedding"]) == 8


def test_embeddings_require_api_key() -> None:
    with patch.dict("os.environ", KEY_ENV, clear=False):
        response = client.post("/v1/embeddings", json=EMBED_BODY)
    assert response.status_code == 401


def test_embeddings_forward_and_log_without_input_text() -> None:
    store = MemoryCallStore()
    set_store(store)
    upstream = {
        "object": "list",
        "model": "fake-embed",
        "data": [
            {"object": "embedding", "index": 0, "embedding": [0.1, 0.2]},
            {"object": "embedding", "index": 1, "embedding": [0.3, 0.4]},
        ],
        "usage": {"prompt_tokens": 4, "total_tokens": 4},
    }
    mock_client = MagicMock()
    mock_client.post.return_value = httpx.Response(
        200,
        json=upstream,
        headers={"content-type": "application/json"},
        request=httpx.Request("POST", "http://fake/v1/embeddings"),
    )
    mock_client.__enter__.return_value = mock_client
    mock_client.__exit__.return_value = False

    with (
        patch.dict("os.environ", KEY_ENV, clear=False),
        patch("app.embeddings.httpx.Client", return_value=mock_client),
    ):
        response = client.post("/v1/embeddings", json=EMBED_BODY, headers=AUTH)

    assert response.status_code == 200
    assert response.json()["data"][0]["embedding"] == [0.1, 0.2]
    args, kwargs = mock_client.post.call_args
    assert args[0].endswith("/v1/embeddings")
    assert kwargs["json"]["input"] == EMBED_BODY["input"]
    assert len(store.rows) == 1
    row = store.rows[0]
    assert row["model"] == "fake-embed"
    assert row["input_tokens"] == 4
    assert row["output_tokens"] == 0
    assert "Express Entry" not in str(row)
    assert "CRS" not in str(row)
