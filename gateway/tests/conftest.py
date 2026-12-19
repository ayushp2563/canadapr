"""Reset the call store so tests do not share rows or a live DATABASE_URL."""

from collections.abc import Iterator

import pytest

from app.cache import MemoryCache, set_cache
from app.calls import MemoryCallStore, set_store
from app.limits import MemoryBudget, MemoryTokenBucket, set_budget, set_rate_limiter


@pytest.fixture(autouse=True)
def _memory_call_store(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("LLM_CALLS_BACKEND", "memory")
    # Existing chat tests expect a single provider call unless a test opts in.
    monkeypatch.setenv("PROVIDER_MAX_RETRIES", "0")
    # Keep existing chat tests independent of cache hits unless a test opts in.
    monkeypatch.setenv("CACHE_ENABLED", "false")
    monkeypatch.setenv("CACHE_BACKEND", "memory")
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "false")
    monkeypatch.setenv("BUDGET_ENABLED", "false")
    monkeypatch.setenv("RATE_LIMIT_BACKEND", "memory")
    monkeypatch.setenv("BUDGET_BACKEND", "memory")
    set_store(MemoryCallStore())
    set_cache(MemoryCache())
    set_rate_limiter(MemoryTokenBucket(capacity=1000, refill_per_sec=1000))
    set_budget(MemoryBudget())
    yield
    set_store(MemoryCallStore())
    set_cache(MemoryCache())
    set_rate_limiter(MemoryTokenBucket(capacity=1000, refill_per_sec=1000))
    set_budget(MemoryBudget())
