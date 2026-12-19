"""Backoff, jitter, and which failures are safe to retry."""

from app.retry import backoff_delay_s, is_retryable_status


def test_retryable_statuses() -> None:
    assert is_retryable_status(429) is True
    assert is_retryable_status(502) is True
    assert is_retryable_status(503) is True
    assert is_retryable_status(504) is True
    assert is_retryable_status(500) is False
    assert is_retryable_status(400) is False
    assert is_retryable_status(200) is False


def test_backoff_grows_and_stays_within_cap() -> None:
    # attempt 0 -> up to base; attempt 1 -> up to 2*base; never above cap
    assert backoff_delay_s(0, base_s=1.0, cap_s=8.0, jitter=0.0) == 1.0
    assert backoff_delay_s(1, base_s=1.0, cap_s=8.0, jitter=0.0) == 2.0
    assert backoff_delay_s(5, base_s=1.0, cap_s=8.0, jitter=0.0) == 8.0


def test_full_jitter_is_between_zero_and_backoff() -> None:
    delay = backoff_delay_s(2, base_s=1.0, cap_s=8.0, jitter=1.0, rand=lambda: 0.25)
    # exp delay is 4.0; full jitter scales by rand()
    assert delay == 1.0


def test_retry_after_overrides_when_larger() -> None:
    delay = backoff_delay_s(
        0,
        base_s=1.0,
        cap_s=8.0,
        jitter=0.0,
        retry_after_s=3.0,
    )
    assert delay == 3.0
