"""Chat returns 429 with Retry-After when rate or budget limits trip."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import httpx
from fastapi.testclient import TestClient

from app.keys import hash_api_key
from app.limits import MemoryBudget, MemoryTokenBucket, set_budget, set_rate_limiter
from app.main import app

client = TestClient(app)

DEV_KEY = "dev-agent-key-not-for-prod"
AUTH = {"X-API-Key": DEV_KEY}
CHAT_BODY = {
    "model": "fake-model",
    "messages": [{"role": "user", "content": "hi"}],
}
UPSTREAM = {
    "choices": [{"message": {"role": "assistant", "content": "ok"}}],
    "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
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


def test_rate_limit_returns_429_with_retry_after() -> None:
    set_rate_limiter(MemoryTokenBucket(capacity=1, refill_per_sec=0.5))
    set_budget(MemoryBudget())
    mock_client = _mock_client()
    env = {
        "GATEWAY_KEY_HASHES": f"agent:{hash_api_key(DEV_KEY)}",
        "RATE_LIMIT_ENABLED": "true",
        "BUDGET_ENABLED": "false",
    }

    with (
        patch.dict("os.environ", env, clear=False),
        patch("app.chat.httpx.Client", return_value=mock_client),
    ):
        first = client.post("/v1/chat", json=CHAT_BODY, headers=AUTH)
        second = client.post("/v1/chat", json=CHAT_BODY, headers=AUTH)

    assert first.status_code == 200
    assert second.status_code == 429
    assert second.headers.get("retry-after") is not None
    assert second.json()["error"]["type"] == "rate_limit_exceeded"
    assert mock_client.post.call_count == 1


def test_budget_cap_returns_429() -> None:
    budget = MemoryBudget()
    budget.add("agent", 5.0, day=None)
    set_budget(budget)
    set_rate_limiter(MemoryTokenBucket(capacity=100, refill_per_sec=100))
    mock_client = _mock_client()
    env = {
        "GATEWAY_KEY_HASHES": f"agent:{hash_api_key(DEV_KEY)}",
        "RATE_LIMIT_ENABLED": "false",
        "BUDGET_ENABLED": "true",
        "DAILY_BUDGET_USD": "5.0",
    }

    with (
        patch.dict("os.environ", env, clear=False),
        patch("app.chat.httpx.Client", return_value=mock_client),
    ):
        response = client.post("/v1/chat", json=CHAT_BODY, headers=AUTH)

    assert response.status_code == 429
    assert response.json()["error"]["type"] == "budget_exceeded"
    assert mock_client.post.call_count == 0
