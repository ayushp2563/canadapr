"""Minimal gateway stub: health only. Chat proxy comes in Phase 1."""

from __future__ import annotations

import os

import redis
from fastapi import FastAPI

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

app = FastAPI(title="canadapr-gateway", version="0.0.1")


def redis_status() -> str:
    """Ping Redis. Failures are reported as 'down', not raised."""
    try:
        client = redis.from_url(REDIS_URL, socket_connect_timeout=1)
        client.ping()
        return "up"
    except Exception:
        return "down"


@app.get("/health")
def health() -> dict[str, str]:
    # Always 200 so early Compose debugging works; use a later /ready for strict deps.
    return {"status": "ok", "redis": redis_status()}
