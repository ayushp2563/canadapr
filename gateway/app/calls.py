"""Record llm_calls rows. Prompts, keys, and user text are never stored."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any, Protocol

SCHEMA_PATH = Path(__file__).resolve().parent.parent / "sql" / "001_llm_calls.sql"


class CallStore(Protocol):
    def ensure_schema(self) -> None: ...

    def record(self, row: dict[str, Any]) -> None: ...


class MemoryCallStore:
    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []

    def ensure_schema(self) -> None:
        return None

    def record(self, row: dict[str, Any]) -> None:
        self.rows.append(dict(row))


class PostgresCallStore:
    def __init__(self, database_url: str) -> None:
        self._database_url = database_url

    def ensure_schema(self) -> None:
        import psycopg

        sql = SCHEMA_PATH.read_text(encoding="utf-8")
        statements = [part.strip() for part in sql.split(";") if part.strip()]
        with psycopg.connect(self._database_url) as conn:
            with conn.cursor() as cur:
                for statement in statements:
                    cur.execute(statement)
            conn.commit()

    def record(self, row: dict[str, Any]) -> None:
        import psycopg

        with psycopg.connect(self._database_url) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO llm_calls (
                      app, provider, model, input_tokens, output_tokens,
                      latency_ms, estimated_cost_usd, cache_status, status_code
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        row["app"],
                        row.get("provider", "primary"),
                        row["model"],
                        row["input_tokens"],
                        row["output_tokens"],
                        row["latency_ms"],
                        row["estimated_cost_usd"],
                        row["cache_status"],
                        row["status_code"],
                    ),
                )
            conn.commit()


_store: CallStore | None = None


def set_store(store: CallStore) -> None:
    global _store
    _store = store


def get_store() -> CallStore:
    global _store
    if _store is not None:
        return _store
    backend = os.getenv("LLM_CALLS_BACKEND", "").strip().lower()
    database_url = os.getenv("DATABASE_URL", "").strip()
    if backend == "postgres" or (backend == "" and database_url):
        if not database_url:
            raise RuntimeError("DATABASE_URL is required for postgres llm_calls")
        _store = PostgresCallStore(database_url)
    else:
        _store = MemoryCallStore()
    return _store


def record_call(row: dict[str, Any]) -> None:
    """Persist one call. Failures are reported without failing the chat response."""
    try:
        get_store().record(row)
    except Exception as err:  # noqa: BLE001 — chat reply must still return
        # Chat already happened; dropping the reply would hide the real result.
        print(f"llm_calls record failed: {type(err).__name__}", file=sys.stderr)
