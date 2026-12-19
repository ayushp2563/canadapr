"""Token-bucket rate limits and daily budget caps."""

from app.limits import MemoryBudget, MemoryTokenBucket


def test_token_bucket_allows_capacity_then_blocks() -> None:
    bucket = MemoryTokenBucket(capacity=2, refill_per_sec=1.0)
    assert bucket.allow("agent", now=100.0).allowed is True
    assert bucket.allow("agent", now=100.0).allowed is True
    blocked = bucket.allow("agent", now=100.0)
    assert blocked.allowed is False
    assert blocked.retry_after_s >= 1


def test_token_bucket_refills_over_time() -> None:
    bucket = MemoryTokenBucket(capacity=1, refill_per_sec=1.0)
    assert bucket.allow("agent", now=50.0).allowed is True
    assert bucket.allow("agent", now=50.0).allowed is False
    assert bucket.allow("agent", now=51.0).allowed is True


def test_apps_have_separate_buckets() -> None:
    bucket = MemoryTokenBucket(capacity=1, refill_per_sec=0.1)
    assert bucket.allow("agent", now=1.0).allowed is True
    assert bucket.allow("other", now=1.0).allowed is True
    assert bucket.allow("agent", now=1.0).allowed is False


def test_budget_blocks_when_spend_reaches_cap() -> None:
    budget = MemoryBudget()
    budget.add("agent", 1.5, day="2026-12-19")
    assert budget.remaining("agent", cap_usd=2.0, day="2026-12-19") == 0.5
    assert budget.would_exceed("agent", cap_usd=1.5, day="2026-12-19") is True
    assert budget.would_exceed("agent", cap_usd=2.0, day="2026-12-19") is False
