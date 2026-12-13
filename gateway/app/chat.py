"""Forward chat requests to an upstream OpenAI-compatible provider."""

from __future__ import annotations

from typing import Any

import httpx
from fastapi import APIRouter, Header, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.config import provider_base_url, provider_timeout_s
from app.keys import extract_api_key, resolve_app

router = APIRouter()


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    model: str = "fake-model"
    messages: list[ChatMessage] = Field(min_length=1)
    temperature: float | None = None
    max_tokens: int | None = None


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


@router.post("/v1/chat")
def chat(
    body: ChatRequest,
    request: Request,
    authorization: str | None = Header(default=None),
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> Response:
    presented = extract_api_key(authorization, x_api_key)
    app_name = resolve_app(presented or "")
    if app_name is None:
        return _unauthorized()

    url = f"{provider_base_url()}/v1/chat/completions"
    payload: dict[str, Any] = {
        "model": body.model,
        "messages": [m.model_dump() for m in body.messages],
    }
    if body.temperature is not None:
        payload["temperature"] = body.temperature
    if body.max_tokens is not None:
        payload["max_tokens"] = body.max_tokens

    headers: dict[str, str] = {"Content-Type": "application/json"}
    # Tests / Compose can force fake-provider modes without changing env.
    fake_mode = request.headers.get("x-fake-mode")
    if fake_mode:
        headers["X-Fake-Mode"] = fake_mode

    try:
        with httpx.Client(timeout=provider_timeout_s()) as client:
            upstream = client.post(url, json=payload, headers=headers)
    except httpx.RequestError:
        return JSONResponse(
            status_code=502,
            content={
                "error": {
                    "message": "upstream provider unavailable",
                    "type": "upstream_unavailable",
                }
            },
        )

    response_headers: dict[str, str] = {}
    retry_after = upstream.headers.get("retry-after")
    if retry_after:
        response_headers["Retry-After"] = retry_after
    # Stash app name for future llm_calls logging (Phase 1.3).
    response_headers["X-App-Name"] = app_name

    content_type = upstream.headers.get("content-type", "")
    if "application/json" in content_type:
        try:
            data: Any = upstream.json()
        except ValueError:
            data = {
                "error": {
                    "message": "invalid upstream JSON",
                    "type": "bad_gateway",
                }
            }
            return JSONResponse(
                status_code=502,
                content=data,
                headers=response_headers,
            )
        return JSONResponse(
            status_code=upstream.status_code,
            content=data,
            headers=response_headers,
        )

    return Response(
        content=upstream.content,
        status_code=upstream.status_code,
        media_type=content_type or "application/octet-stream",
        headers=response_headers,
    )
