"""Fake provider modes: ok, slow, error, rate_limit."""

from unittest.mock import patch

from fastapi.testclient import TestClient

from fake_provider.main import app

client = TestClient(app)

PAYLOAD = {
    "model": "fake-model",
    "messages": [{"role": "user", "content": "What is Express Entry?"}],
}


def test_health() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_ok_returns_openai_shaped_completion() -> None:
    response = client.post(
        "/v1/chat/completions",
        json=PAYLOAD,
        headers={"X-Fake-Mode": "ok"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["object"] == "chat.completion"
    assert body["choices"][0]["message"]["role"] == "assistant"
    assert body["choices"][0]["message"]["content"]
    assert body["usage"]["total_tokens"] == 20


def test_error_returns_500() -> None:
    response = client.post(
        "/v1/chat/completions",
        json=PAYLOAD,
        headers={"X-Fake-Mode": "error"},
    )
    assert response.status_code == 500
    assert response.json()["error"]["type"] == "server_error"


def test_rate_limit_returns_429_with_retry_after() -> None:
    response = client.post(
        "/v1/chat/completions",
        json=PAYLOAD,
        headers={"X-Fake-Mode": "rate_limit"},
    )
    assert response.status_code == 429
    assert response.headers.get("retry-after") == "1"
    assert response.json()["error"]["code"] == "rate_limit_exceeded"


def test_slow_sleeps_then_returns_200() -> None:
    with (
        patch("fake_provider.main.time.sleep") as sleep_mock,
        patch.dict("os.environ", {"FAKE_LATENCY_MS": "1500"}, clear=False),
    ):
        response = client.post(
            "/v1/chat/completions",
            json=PAYLOAD,
            headers={"X-Fake-Mode": "slow"},
        )
    assert response.status_code == 200
    sleep_mock.assert_called_once_with(1.5)
