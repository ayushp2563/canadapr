"""Forward chat requests to an upstream OpenAI-compatible provider."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any

import httpx
from fastapi import APIRouter, Header, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.cache import (
    build_chat_cache_key,
    cache_enabled,
    read_cached_completion,
    write_cached_completion,
)
from app.calls import record_call
from app.config import (
    fallback_model,
    fallback_provider_api_key,
    fallback_provider_base_url,
    provider_api_key,
    provider_base_url,
    provider_max_retries,
    provider_retry_base_s,
    provider_retry_cap_s,
    provider_timeout_s,
)
from app.keys import extract_api_key, resolve_app
from app.limits import check_request_limits, record_spend
from app.pricing import estimate_cost_usd
from app.retry import backoff_delay_s, is_retryable_status, parse_retry_after

router = APIRouter()


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    model: str = "fake-model"
    messages: list[ChatMessage] = Field(min_length=1)
    temperature: float | None = None
    max_tokens: int | None = None
    response_format: dict[str, str] | None = None


@dataclass
class ProviderResult:
    response: Response
    status_code: int
    failed_for_fallback: bool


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


def _usage_tokens(data: Any) -> tuple[int, int]:
    if not isinstance(data, dict):
        return 0, 0
    usage = data.get("usage")
    if not isinstance(usage, dict):
        return 0, 0
    prompt = usage.get("prompt_tokens", 0)
    completion = usage.get("completion_tokens", 0)
    try:
        return max(0, int(prompt)), max(0, int(completion))
    except (TypeError, ValueError):
        return 0, 0


def _should_fallback(status_code: int) -> bool:
    # Client mistakes (4xx except 429) should not burn a second provider.
    return status_code == 429 or status_code >= 500


def _log_attempt(
    *,
    app_name: str,
    provider: str,
    model: str,
    started: float,
    status_code: int,
    input_tokens: int = 0,
    output_tokens: int = 0,
    cache_status: str = "miss",
    estimated_cost_usd: float | None = None,
) -> None:
    latency_ms = max(0, int((time.perf_counter() - started) * 1000))
    cost = estimated_cost_usd
    if cost is None and cache_status != "hit":
        cost = estimate_cost_usd(model, input_tokens, output_tokens)
    if cache_status == "hit":
        cost = 0.0
    record_spend(app_name, cost)
    record_call(
        {
            "app": app_name,
            "provider": provider,
            "model": model,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "latency_ms": latency_ms,
            "estimated_cost_usd": cost,
            "cache_status": cache_status,
            "status_code": status_code,
        }
    )


def _sleep_before_retry(attempt: int, upstream: httpx.Response | None) -> None:
    retry_after = None
    if upstream is not None:
        retry_after = parse_retry_after(upstream.headers.get("retry-after"))
    delay = backoff_delay_s(
        attempt,
        base_s=provider_retry_base_s(),
        cap_s=provider_retry_cap_s(),
        jitter=1.0,
        retry_after_s=retry_after,
    )
    if delay > 0:
        time.sleep(delay)


def _build_payload(body: ChatRequest, model: str) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "model": model,
        "messages": [m.model_dump() for m in body.messages],
    }
    if body.temperature is not None:
        payload["temperature"] = body.temperature
    if body.max_tokens is not None:
        payload["max_tokens"] = body.max_tokens
    if body.response_format is not None:
        payload["response_format"] = body.response_format
    return payload


def _call_provider(
    *,
    base_url: str,
    provider: str,
    model: str,
    body: ChatRequest,
    app_name: str,
    fake_mode: str | None,
    fallback_used: bool,
    api_key: str | None,
) -> ProviderResult:
    url = f"{base_url}/v1/chat/completions"
    payload = _build_payload(body, model)
    headers: dict[str, str] = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    if fake_mode:
        headers["X-Fake-Mode"] = fake_mode

    max_retries = provider_max_retries()
    attempt = 0

    while True:
        started = time.perf_counter()
        try:
            with httpx.Client(timeout=provider_timeout_s()) as client:
                upstream = client.post(url, json=payload, headers=headers)
        except httpx.RequestError:
            _log_attempt(
                app_name=app_name,
                provider=provider,
                model=model,
                started=started,
                status_code=502,
            )
            if attempt < max_retries:
                _sleep_before_retry(attempt, None)
                attempt += 1
                continue
            response = JSONResponse(
                status_code=502,
                content={
                    "error": {
                        "message": "upstream provider unavailable",
                        "type": "upstream_unavailable",
                    }
                },
                headers={
                    "X-App-Name": app_name,
                    "X-Fallback-Used": "true" if fallback_used else "false",
                },
            )
            return ProviderResult(response, 502, True)

        response_headers: dict[str, str] = {
            "X-App-Name": app_name,
            "X-Fallback-Used": "true" if fallback_used else "false",
        }
        retry_after = upstream.headers.get("retry-after")
        if retry_after:
            response_headers["Retry-After"] = retry_after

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
                _log_attempt(
                    app_name=app_name,
                    provider=provider,
                    model=model,
                    started=started,
                    status_code=502,
                )
                response = JSONResponse(
                    status_code=502,
                    content=data,
                    headers=response_headers,
                )
                return ProviderResult(response, 502, True)

            input_tokens, output_tokens = _usage_tokens(data)
            _log_attempt(
                app_name=app_name,
                provider=provider,
                model=model,
                started=started,
                status_code=upstream.status_code,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
            )
            response = JSONResponse(
                status_code=upstream.status_code,
                content=data,
                headers=response_headers,
            )
        else:
            _log_attempt(
                app_name=app_name,
                provider=provider,
                model=model,
                started=started,
                status_code=upstream.status_code,
            )
            response = Response(
                content=upstream.content,
                status_code=upstream.status_code,
                media_type=content_type or "application/octet-stream",
                headers=response_headers,
            )

        if is_retryable_status(upstream.status_code) and attempt < max_retries:
            _sleep_before_retry(attempt, upstream)
            attempt += 1
            continue

        return ProviderResult(
            response,
            upstream.status_code,
            _should_fallback(upstream.status_code),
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

    limited = check_request_limits(app_name)
    if limited is not None:
        return limited

    fake_mode = request.headers.get("x-fake-mode")
    bypass = (request.headers.get("x-cache-bypass") or "").strip().lower() in {
        "1",
        "true",
        "yes",
    }
    messages = [m.model_dump() for m in body.messages]
    cache_key = build_chat_cache_key(
        app=app_name,
        model=body.model,
        messages=messages,
        temperature=body.temperature,
        max_tokens=body.max_tokens,
        response_format=body.response_format,
    )

    if cache_enabled() and not bypass:
        cached = read_cached_completion(cache_key)
        if cached is not None:
            started = time.perf_counter()
            input_tokens, output_tokens = _usage_tokens(cached)
            _log_attempt(
                app_name=app_name,
                provider="cache",
                model=body.model,
                started=started,
                status_code=200,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cache_status="hit",
            )
            return JSONResponse(
                status_code=200,
                content=cached,
                headers={
                    "X-App-Name": app_name,
                    "X-Fallback-Used": "false",
                    "X-Cache": "HIT",
                },
            )

    cache_header = "BYPASS" if bypass or not cache_enabled() else "MISS"
    if not cache_enabled():
        cache_header = "MISS"

    primary = _call_provider(
        base_url=provider_base_url(),
        provider="primary",
        model=body.model,
        body=body,
        app_name=app_name,
        fake_mode=fake_mode,
        fallback_used=False,
        api_key=provider_api_key(),
    )
    if not primary.failed_for_fallback:
        return _finalize_chat_response(
            primary.response,
            cache_key=cache_key,
            cache_header=cache_header if cache_enabled() else "MISS",
            bypass=bypass,
        )

    fallback_url = fallback_provider_base_url()
    if fallback_url is None:
        return _finalize_chat_response(
            primary.response,
            cache_key=cache_key,
            cache_header=cache_header if cache_enabled() else "MISS",
            bypass=bypass,
        )

    fallback = _call_provider(
        base_url=fallback_url,
        provider="fallback",
        model=fallback_model() or body.model,
        body=body,
        app_name=app_name,
        fake_mode=fake_mode,
        fallback_used=True,
        api_key=fallback_provider_api_key(),
    )
    return _finalize_chat_response(
        fallback.response,
        cache_key=cache_key,
        cache_header=cache_header if cache_enabled() else "MISS",
        bypass=bypass,
    )


def _finalize_chat_response(
    response: Response,
    *,
    cache_key: str,
    cache_header: str,
    bypass: bool,
) -> Response:
    header = "BYPASS" if bypass else cache_header
    response.headers["X-Cache"] = header
    if (
        cache_enabled()
        and response.status_code == 200
        and "application/json" in response.headers.get("content-type", "")
    ):
        try:
            payload = json.loads(response.body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError, AttributeError):
            return response
        if isinstance(payload, dict) and "choices" in payload:
            write_cached_completion(cache_key, payload)
    return response

