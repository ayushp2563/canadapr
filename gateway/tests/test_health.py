"""Health endpoint behaviour for the gateway stub."""

from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_health_returns_200_when_redis_is_up() -> None:
    mock_redis = MagicMock()
    mock_redis.ping.return_value = True

    with patch("app.main.redis.from_url", return_value=mock_redis):
        response = client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["redis"] == "up"


def test_health_returns_200_when_redis_is_down() -> None:
    with patch(
        "app.main.redis.from_url",
        side_effect=ConnectionError("refused"),
    ):
        response = client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["redis"] == "down"
