"""Minimal SSE client for the agent's POST /api/chat responses."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ChatResult:
    status_code: int
    error: dict[str, Any] | None = None
    session_id: str | None = None
    sources: list[dict[str, Any]] = field(default_factory=list)
    answer_text: str = ""
    meta: dict[str, Any] = field(default_factory=dict)
    raw_events: list[tuple[str, dict[str, Any]]] = field(default_factory=list)


def parse_sse(body: str) -> list[tuple[str, dict[str, Any]]]:
    """Parse `event:` / `data:` blocks into (event_name, payload) pairs."""
    events: list[tuple[str, dict[str, Any]]] = []
    event_name = "message"
    data_lines: list[str] = []

    def flush() -> None:
        nonlocal event_name, data_lines
        if not data_lines:
            event_name = "message"
            return
        raw = "\n".join(data_lines)
        data_lines = []
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            payload = {"_raw": raw}
        if not isinstance(payload, dict):
            payload = {"_value": payload}
        events.append((event_name, payload))
        event_name = "message"

    for line in body.splitlines():
        if line == "":
            flush()
            continue
        if line.startswith("event:"):
            event_name = line[len("event:") :].strip() or "message"
        elif line.startswith("data:"):
            data_lines.append(line[len("data:") :].lstrip())
    flush()
    return events


def result_from_response(
    status_code: int,
    body: str,
    content_type: str = "",
) -> ChatResult:
    """Build a ChatResult from HTTP status + body (JSON error or SSE)."""
    if status_code >= 400 and "text/event-stream" not in content_type:
        try:
            err = json.loads(body)
        except json.JSONDecodeError:
            err = {"error": body}
        if not isinstance(err, dict):
            err = {"error": err}
        return ChatResult(status_code=status_code, error=err)

    events = parse_sse(body)
    result = ChatResult(status_code=status_code, raw_events=events)
    chunks: list[str] = []
    for name, payload in events:
        if name == "start":
            result.session_id = payload.get("sessionId") or result.session_id
            sources = payload.get("sources")
            if isinstance(sources, list):
                result.sources = [s for s in sources if isinstance(s, dict)]
        elif name == "chunk":
            text = payload.get("text")
            if isinstance(text, str):
                chunks.append(text)
        elif name == "done":
            result.meta = payload
            sources = payload.get("sources")
            if isinstance(sources, list):
                result.sources = [s for s in sources if isinstance(s, dict)]
        elif name == "error":
            result.error = payload
    result.answer_text = "".join(chunks)
    return result
