#!/usr/bin/env python3
"""Call the running agent with the v0 baseline question set and save answers.

Usage:
  python run_baseline.py
  AGENT_BASE_URL=http://localhost:3001 python run_baseline.py

Requires the Express API on AGENT_BASE_URL. Does not start Docker or the agent.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from sse_client import result_from_response

ROOT = Path(__file__).resolve().parent
QUESTIONS_PATH = ROOT / "questions" / "v0_baseline.json"
RESULTS_DIR = ROOT / "results"
DEFAULT_BASE = os.getenv("AGENT_BASE_URL", "http://localhost:3001")


def load_questions() -> dict:
    with QUESTIONS_PATH.open(encoding="utf-8") as f:
        return json.load(f)


def write_json(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def post_chat(
    base_url: str,
    message: str,
    timeout_s: float = 120.0,
) -> tuple[int, str, str]:
    url = f"{base_url.rstrip('/')}/api/chat"
    payload = json.dumps({"message": message, "language": "en"}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Accept": "text/event-stream",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            body = resp.read().decode("utf-8", errors="replace")
            content_type = resp.headers.get("Content-Type", "")
            return resp.status, body, content_type
    except urllib.error.HTTPError as err:
        body = err.read().decode("utf-8", errors="replace")
        content_type = err.headers.get("Content-Type", "") if err.headers else ""
        return err.code, body, content_type


def health_ok(base_url: str) -> bool:
    url = f"{base_url.rstrip('/')}/api/health"
    try:
        with urllib.request.urlopen(url, timeout=5) as resp:
            return 200 <= resp.status < 300
    except (urllib.error.URLError, TimeoutError, OSError):
        return False


def main() -> int:
    base = DEFAULT_BASE
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_dir = RESULTS_DIR / f"v0_baseline_{stamp}"
    out_dir.mkdir(parents=True, exist_ok=True)

    if not health_ok(base):
        skip = {
            "status": "skipped",
            "reason": f"Agent health check failed at {base}/api/health",
            "hint": "Start infra with docker compose, then npm run dev.",
            "timestamp": stamp,
        }
        write_json(out_dir / "summary.json", skip)
        write_json(RESULTS_DIR / "latest_summary.json", skip)
        print(json.dumps(skip, indent=2))
        return 2

    bundle = load_questions()
    rows = []
    for item in bundle["questions"]:
        qid = item["id"]
        question = item["question"]
        status, body, content_type = post_chat(base, question)
        parsed = result_from_response(status, body, content_type)
        row = {
            "id": qid,
            "category": item.get("category"),
            "question": question,
            "expected_source_url": item.get("expected_source_url"),
            "http_status": parsed.status_code,
            "error": parsed.error,
            "session_id": parsed.session_id,
            "sources": parsed.sources,
            "answer_text": parsed.answer_text,
            "meta": parsed.meta,
        }
        write_json(out_dir / f"{qid}.json", row)
        rows.append(
            {
                "id": qid,
                "category": item.get("category"),
                "http_status": parsed.status_code,
                "blocked_or_error": bool(parsed.error),
                "answer_chars": len(parsed.answer_text),
                "source_count": len(parsed.sources),
            }
        )
        print(f"{qid} status={parsed.status_code} chars={len(parsed.answer_text)}")

    summary = {
        "status": "ok",
        "timestamp": stamp,
        "agent_base_url": base,
        "question_set": str(QUESTIONS_PATH.name),
        "tag_hint": "v0-prototype",
        "results_dir": str(out_dir),
        "questions": rows,
    }
    write_json(out_dir / "summary.json", summary)
    write_json(RESULTS_DIR / "latest_summary.json", summary)
    print(f"Wrote {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
