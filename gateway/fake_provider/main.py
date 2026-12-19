"""OpenAI-compatible chat stub with failure switches.

Modes (env FAKE_MODE or request header X-Fake-Mode):
  ok          — 200 with a fixed completion (default)
  slow        — sleep FAKE_LATENCY_MS then 200
  error       — 500
  rate_limit  — 429 with Retry-After
"""

from __future__ import annotations

import hashlib
import os
import time
import uuid
from typing import Any

from fastapi import FastAPI, Header, Request, Response
from fastapi.responses import JSONResponse

VALID_MODES = frozenset({"ok", "slow", "error", "rate_limit"})

app = FastAPI(title="canadapr-fake-provider", version="0.0.1")


def _mode(header_value: str | None) -> str:
    raw = (header_value or os.getenv("FAKE_MODE", "ok")).strip().lower()
    return raw if raw in VALID_MODES else "ok"


def _latency_ms() -> float:
    try:
        return max(0.0, float(os.getenv("FAKE_LATENCY_MS", "2000")))
    except ValueError:
        return 2000.0


def _completion(model: str, content: str) -> dict[str, Any]:
    return {
        "id": f"chatcmpl-fake-{uuid.uuid4().hex[:12]}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": model,
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": content},
                "finish_reason": "stop",
            }
        ],
        "usage": {
            "prompt_tokens": 8,
            "completion_tokens": 12,
            "total_tokens": 20,
        },
    }


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "fake-provider"}


def _fake_embedding(text: str, dims: int = 8) -> list[float]:
    digest = hashlib.sha256(text.encode("utf-8")).digest()
    values: list[float] = []
    for i in range(dims):
        # Map a byte to [-1, 1] so vectors are stable and comparable in tests.
        values.append((digest[i] / 127.5) - 1.0)
    return values


@app.post("/v1/embeddings")
async def embeddings(request: Request) -> dict[str, Any]:
    body = await request.json()
    model = str(body.get("model") or "fake-embed")
    raw_input = body.get("input", [])
    texts = [raw_input] if isinstance(raw_input, str) else list(raw_input)
    data = [
        {
            "object": "embedding",
            "index": index,
            "embedding": _fake_embedding(str(text)),
        }
        for index, text in enumerate(texts)
    ]
    token_estimate = sum(max(1, len(str(text).split())) for text in texts)
    return {
        "object": "list",
        "model": model,
        "data": data,
        "usage": {
            "prompt_tokens": token_estimate,
            "total_tokens": token_estimate,
        },
    }


@app.post("/v1/chat/completions")
async def chat_completions(
    request: Request,
    response: Response,
    x_fake_mode: str | None = Header(default=None, alias="X-Fake-Mode"),
) -> Any:
    mode = _mode(x_fake_mode)
    body = await request.json()
    model = str(body.get("model") or "fake-model")

    if mode == "error":
        return JSONResponse(
            status_code=500,
            content={
                "error": {
                    "message": "fake provider forced error",
                    "type": "server_error",
                }
            },
        )

    if mode == "rate_limit":
        return JSONResponse(
            status_code=429,
            content={
                "error": {
                    "message": "fake provider rate limit",
                    "type": "rate_limit_error",
                    "code": "rate_limit_exceeded",
                }
            },
            headers={"Retry-After": "1"},
        )

    if mode == "slow":
        time.sleep(_latency_ms() / 1000.0)

    content = (
        "This is a fake-provider reply. "
        "It is not immigration advice and cites no real IRCC page."
    )
    response.status_code = 200
    return _completion(model, content)
