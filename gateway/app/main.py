"""LLM gateway: health + chat proxy. Keys, cache, and logging come later."""

from __future__ import annotations

import os

import redis
from fastapi import FastAPI

from app import chat
from app.config import provider_base_url

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

app = FastAPI(title="canadapr-gateway", version="0.1.0")
app.include_router(chat.router)


def redis_status() -> str:
    """Ping Redis. Redis connection failures are 'down'; other errors still raise."""
    try:
        client = redis.from_url(REDIS_URL, socket_connect_timeout=1)
        client.ping()
        return "up"
    except redis.RedisError:
        return "down"


@app.get("/health")
def health() -> dict[str, str]:
    # Always 200 so early Compose debugging works; use a later /ready for strict deps.
    return {
        "status": "ok",
        "redis": redis_status(),
        "provider_base_url": provider_base_url(),
    }
