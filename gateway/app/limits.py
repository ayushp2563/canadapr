"""Per-app rate limits (token bucket) and daily budget caps."""

from __future__ import annotations

import math
import os
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Protocol

from fastapi.responses import JSONResponse


@dataclass
class LimitDecision:
    allowed: bool
    retry_after_s: int = 0


class RateLimiter(Protocol):
    def allow(self, app: str, now: float | None = None) -> LimitDecision: ...


class BudgetStore(Protocol):
    def add(self, app: str, amount_usd: float, day: str | None = None) -> None: ...

    def spent(self, app: str, day: str | None = None) -> float: ...

    def would_exceed(
        self, app: str, cap_usd: float, day: str | None = None
    ) -> bool: ...

    def remaining(
        self, app: str, cap_usd: float, day: str | None = None
    ) -> float: ...


def _utc_day(day: str | None = None) -> str:
    if day:
        return day
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


class MemoryTokenBucket:
    def __init__(self, capacity: float, refill_per_sec: float) -> None:
        self.capacity = capacity
        self.refill_per_sec = refill_per_sec
        self._state: dict[str, tuple[float, float]] = {}
        self._lock = threading.Lock()

    def allow(self, app: str, now: float | None = None) -> LimitDecision:
        ts = time.time() if now is None else now
        with self._lock:
            tokens, last = self._state.get(app, (self.capacity, ts))
            elapsed = max(0.0, ts - last)
            tokens = min(self.capacity, tokens + elapsed * self.refill_per_sec)
            if tokens >= 1.0:
                self._state[app] = (tokens - 1.0, ts)
                return LimitDecision(True, 0)
            need = 1.0 - tokens
            retry = (
                math.ceil(need / self.refill_per_sec)
                if self.refill_per_sec > 0
                else 60
            )
            self._state[app] = (tokens, ts)
            return LimitDecision(False, max(1, retry))


class RedisTokenBucket:
    # Atomic refill + consume so two requests cannot both pass a 1-token bucket.
    _SCRIPT = """
    local key = KEYS[1]
    local capacity = tonumber(ARGV[1])
    local refill = tonumber(ARGV[2])
    local now = tonumber(ARGV[3])
    local data = redis.call('HMGET', key, 'tokens', 'ts')
    local tokens = tonumber(data[1])
    local ts = tonumber(data[2])
    if tokens == nil then
      tokens = capacity
      ts = now
    end
    local elapsed = math.max(0, now - ts)
    tokens = math.min(capacity, tokens + elapsed * refill)
    local allowed = 0
    local retry = 0
    if tokens >= 1 then
      tokens = tokens - 1
      allowed = 1
    else
      local need = 1 - tokens
      if refill > 0 then
        retry = math.ceil(need / refill)
      else
        retry = 60
      end
    end
    redis.call('HSET', key, 'tokens', tokens, 'ts', now)
    redis.call('EXPIRE', key, 120)
    return {allowed, retry}
    """

    def __init__(
        self, redis_url: str, capacity: float, refill_per_sec: float
    ) -> None:
        import redis

        self.capacity = capacity
        self.refill_per_sec = refill_per_sec
        self._client = redis.from_url(
            redis_url, decode_responses=True, socket_connect_timeout=1
        )

    def allow(self, app: str, now: float | None = None) -> LimitDecision:
        import redis

        ts = time.time() if now is None else now
        try:
            result = self._client.eval(
                self._SCRIPT,
                1,
                f"ratelimit:{app}",
                str(self.capacity),
                str(self.refill_per_sec),
                str(ts),
            )
        except redis.RedisError:
            # Fail open so a Redis outage does not take chat down.
            return LimitDecision(True, 0)
        allowed = int(result[0]) == 1
        retry = int(result[1])
        return LimitDecision(allowed, 0 if allowed else max(1, retry))


class MemoryBudget:
    def __init__(self) -> None:
        self._spent: dict[str, float] = {}
        self._lock = threading.Lock()

    def add(self, app: str, amount_usd: float, day: str | None = None) -> None:
        if amount_usd <= 0:
            return
        key = f"{app}:{_utc_day(day)}"
        with self._lock:
            self._spent[key] = self._spent.get(key, 0.0) + amount_usd

    def spent(self, app: str, day: str | None = None) -> float:
        key = f"{app}:{_utc_day(day)}"
        with self._lock:
            return self._spent.get(key, 0.0)

    def would_exceed(
        self, app: str, cap_usd: float, day: str | None = None
    ) -> bool:
        return self.spent(app, day) >= cap_usd

    def remaining(
        self, app: str, cap_usd: float, day: str | None = None
    ) -> float:
        return max(0.0, cap_usd - self.spent(app, day))


class RedisBudget:
    def __init__(self, redis_url: str) -> None:
        import redis

        self._client = redis.from_url(
            redis_url, decode_responses=True, socket_connect_timeout=1
        )

    def add(self, app: str, amount_usd: float, day: str | None = None) -> None:
        import redis

        if amount_usd <= 0:
            return
        key = f"budget:{app}:{_utc_day(day)}"
        try:
            self._client.incrbyfloat(key, amount_usd)
            self._client.expire(key, 60 * 60 * 48)
        except redis.RedisError:
            return None

    def spent(self, app: str, day: str | None = None) -> float:
        import redis

        key = f"budget:{app}:{_utc_day(day)}"
        try:
            raw = self._client.get(key)
        except redis.RedisError:
            return 0.0
        if raw is None:
            return 0.0
        try:
            return float(raw)
        except ValueError:
            return 0.0

    def would_exceed(
        self, app: str, cap_usd: float, day: str | None = None
    ) -> bool:
        return self.spent(app, day) >= cap_usd

    def remaining(
        self, app: str, cap_usd: float, day: str | None = None
    ) -> float:
        return max(0.0, cap_usd - self.spent(app, day))


_rate_limiter: RateLimiter | None = None
_budget: BudgetStore | None = None


def set_rate_limiter(limiter: RateLimiter) -> None:
    global _rate_limiter
    _rate_limiter = limiter


def set_budget(budget: BudgetStore) -> None:
    global _budget
    _budget = budget


def rate_limit_enabled() -> bool:
    return os.getenv("RATE_LIMIT_ENABLED", "true").strip().lower() in {
        "1",
        "true",
        "yes",
    }


def budget_enabled() -> bool:
    return os.getenv("BUDGET_ENABLED", "true").strip().lower() in {
        "1",
        "true",
        "yes",
    }


def rate_limit_capacity() -> float:
    try:
        return max(1.0, float(os.getenv("RATE_LIMIT_CAPACITY", "60")))
    except ValueError:
        return 60.0


def rate_limit_refill_per_sec() -> float:
    try:
        return max(0.001, float(os.getenv("RATE_LIMIT_REFILL_PER_SEC", "1")))
    except ValueError:
        return 1.0


def daily_budget_usd() -> float:
    try:
        return max(0.0, float(os.getenv("DAILY_BUDGET_USD", "0")))
    except ValueError:
        return 0.0


def get_rate_limiter() -> RateLimiter:
    global _rate_limiter
    if _rate_limiter is not None:
        return _rate_limiter
    backend = os.getenv("RATE_LIMIT_BACKEND", "").strip().lower()
    redis_url = os.getenv("REDIS_URL", "").strip()
    capacity = rate_limit_capacity()
    refill = rate_limit_refill_per_sec()
    if backend == "redis" or (backend == "" and redis_url):
        _rate_limiter = RedisTokenBucket(
            redis_url or "redis://localhost:6379/0", capacity, refill
        )
    else:
        _rate_limiter = MemoryTokenBucket(capacity, refill)
    return _rate_limiter


def get_budget() -> BudgetStore:
    global _budget
    if _budget is not None:
        return _budget
    backend = os.getenv("BUDGET_BACKEND", "").strip().lower()
    redis_url = os.getenv("REDIS_URL", "").strip()
    if backend == "redis" or (backend == "" and redis_url):
        _budget = RedisBudget(redis_url or "redis://localhost:6379/0")
    else:
        _budget = MemoryBudget()
    return _budget


def check_request_limits(app_name: str) -> JSONResponse | None:
    if rate_limit_enabled():
        decision = get_rate_limiter().allow(app_name)
        if not decision.allowed:
            return JSONResponse(
                status_code=429,
                content={
                    "error": {
                        "message": "Rate limit exceeded",
                        "type": "rate_limit_exceeded",
                    }
                },
                headers={"Retry-After": str(decision.retry_after_s)},
            )

    if budget_enabled():
        cap = daily_budget_usd()
        if cap > 0 and get_budget().would_exceed(app_name, cap):
            return JSONResponse(
                status_code=429,
                content={
                    "error": {
                        "message": "Daily budget exceeded",
                        "type": "budget_exceeded",
                    }
                },
                headers={"Retry-After": "3600"},
            )
    return None


def record_spend(app_name: str, amount_usd: float | None) -> None:
    if amount_usd is None or amount_usd <= 0:
        return
    if not budget_enabled():
        return
    get_budget().add(app_name, amount_usd)
