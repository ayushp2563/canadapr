"""Retry helpers: which failures to retry, and how long to wait."""

from __future__ import annotations

import random
from collections.abc import Callable

RETRYABLE_STATUSES = frozenset({429, 502, 503, 504})


def is_retryable_status(status_code: int) -> bool:
    # 500 is left alone: the provider may already have billed a partial completion.
    return status_code in RETRYABLE_STATUSES


def backoff_delay_s(
    attempt: int,
    *,
    base_s: float,
    cap_s: float,
    jitter: float = 1.0,
    retry_after_s: float | None = None,
    rand: Callable[[], float] | None = None,
) -> float:
    """Exponential backoff with optional full jitter.

    attempt 0 is the wait before the first retry.
    jitter=0 returns the plain exponential delay; jitter=1 uses full jitter.
    """
    if attempt < 0:
        raise ValueError("attempt must be non-negative")
    exp = min(cap_s, base_s * (2**attempt))
    if jitter <= 0:
        delay = exp
    else:
        draw = (rand or random.random)()
        # Blend: jitter=1 => uniform(0, exp); jitter=0 handled above.
        delay = exp * (1.0 - jitter) + exp * jitter * draw
    if retry_after_s is not None and retry_after_s > delay:
        delay = min(cap_s, retry_after_s)
    return delay


def parse_retry_after(header_value: str | None) -> float | None:
    if header_value is None:
        return None
    try:
        seconds = float(header_value.strip())
    except ValueError:
        return None
    if seconds < 0:
        return None
    return seconds
