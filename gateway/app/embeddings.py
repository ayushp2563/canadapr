"""Forward embedding requests to an OpenAI-compatible provider."""

from __future__ import annotations

import time
from typing import Any

import httpx
from fastapi import APIRouter, Header
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.calls import record_call
from app.config import (
    embedding_api_key,
    embedding_provider_base_url,
    provider_timeout_s,
)
from app.keys import extract_api_key, resolve_app
from app.limits import check_request_limits, record_spend
from app.pricing import estimate_cost_usd

router = APIRouter()


class EmbeddingRequest(BaseModel):
    model: str = "fake-embed"
    input: str | list[str] = Field(...)


def _unauthorized() -> JSONResponse:
    return JSONResponse(
        status_code=401,
        content={
            "error": {
                "message": "Invalid or missing API key",
                "type": "unauthorized",
            }
        },
    )


def _prompt_tokens(data: Any) -> int:
    if not isinstance(data, dict):
        return 0
    usage = data.get("usage")
    if not isinstance(usage, dict):
        return 0
    raw = usage.get("prompt_tokens", usage.get("total_tokens", 0))
    try:
        return max(0, int(raw))
    except (TypeError, ValueError):
        return 0


@router.post("/v1/embeddings")
def create_embeddings(
    body: EmbeddingRequest,
    authorization: str | None = Header(default=None),
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> JSONResponse:
    presented = extract_api_key(authorization, x_api_key)
    app_name = resolve_app(presented or "")
    if app_name is None:
        return _unauthorized()

    limited = check_request_limits(app_name)
    if limited is not None:
        return limited

    url = f"{embedding_provider_base_url()}/v1/embeddings"
    payload = {"model": body.model, "input": body.input}
    headers: dict[str, str] = {"Content-Type": "application/json"}
    api_key = embedding_api_key()
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    started = time.perf_counter()
    try:
        with httpx.Client(timeout=provider_timeout_s()) as client:
            upstream = client.post(url, json=payload, headers=headers)
    except httpx.RequestError:
        latency_ms = max(0, int((time.perf_counter() - started) * 1000))
        record_call(
            {
                "app": app_name,
                "provider": "embedding",
                "model": body.model,
                "input_tokens": 0,
                "output_tokens": 0,
                "latency_ms": latency_ms,
                "estimated_cost_usd": estimate_cost_usd(body.model, 0, 0),
                "cache_status": "miss",
                "status_code": 502,
            }
        )
        return JSONResponse(
            status_code=502,
            content={
                "error": {
                    "message": "upstream provider unavailable",
                    "type": "upstream_unavailable",
                }
            },
        )

    latency_ms = max(0, int((time.perf_counter() - started) * 1000))
    try:
        data: Any = upstream.json()
    except ValueError:
        data = {
            "error": {
                "message": "invalid upstream JSON",
                "type": "bad_gateway",
            }
        }
        record_call(
            {
                "app": app_name,
                "provider": "embedding",
                "model": body.model,
                "input_tokens": 0,
                "output_tokens": 0,
                "latency_ms": latency_ms,
                "estimated_cost_usd": estimate_cost_usd(body.model, 0, 0),
                "cache_status": "miss",
                "status_code": 502,
            }
        )
        return JSONResponse(status_code=502, content=data)

    tokens = _prompt_tokens(data)
    cost = estimate_cost_usd(body.model, tokens, 0)
    record_spend(app_name, cost)
    record_call(
        {
            "app": app_name,
            "provider": "embedding",
            "model": body.model,
            "input_tokens": tokens,
            "output_tokens": 0,
            "latency_ms": latency_ms,
            "estimated_cost_usd": cost,
            "cache_status": "miss",
            "status_code": upstream.status_code,
        }
    )
    return JSONResponse(status_code=upstream.status_code, content=data)
