"""LLM gateway: health, chat/embeddings proxy, exact-match cache."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import redis
from fastapi import FastAPI

from app import chat, embeddings
from app.calls import get_store
from app.config import provider_base_url

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    get_store().ensure_schema()
    yield


app = FastAPI(title="canadapr-gateway", version="0.1.0", lifespan=lifespan)
app.include_router(chat.router)
app.include_router(embeddings.router)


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
