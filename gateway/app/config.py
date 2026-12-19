"""Gateway settings from environment."""

from __future__ import annotations

import os


def provider_base_url() -> str:
    # Default matches Compose service name when both run in the network.
    return os.getenv("PROVIDER_BASE_URL", "http://fake-provider:8090").rstrip("/")


def fallback_provider_base_url() -> str | None:
    raw = os.getenv("FALLBACK_PROVIDER_BASE_URL", "").strip()
    return raw.rstrip("/") or None


def fallback_model() -> str | None:
    raw = os.getenv("FALLBACK_MODEL", "").strip()
    return raw or None


def provider_api_key() -> str | None:
    raw = os.getenv("PROVIDER_API_KEY", "").strip()
    return raw or None


def fallback_provider_api_key() -> str | None:
    raw = os.getenv("FALLBACK_PROVIDER_API_KEY", "").strip()
    return raw or None


def embedding_provider_base_url() -> str:
    raw = os.getenv("EMBEDDING_PROVIDER_BASE_URL", "").strip()
    if raw:
        return raw.rstrip("/")
    return provider_base_url()


def embedding_api_key() -> str | None:
    raw = os.getenv("EMBEDDING_API_KEY", "").strip()
    if raw:
        return raw
    return provider_api_key()


def provider_timeout_s() -> float:
    try:
        return max(0.1, float(os.getenv("PROVIDER_TIMEOUT_S", "30")))
    except ValueError:
        return 30.0


def provider_max_retries() -> int:
    try:
        return max(0, int(os.getenv("PROVIDER_MAX_RETRIES", "3")))
    except ValueError:
        return 3


def provider_retry_base_s() -> float:
    try:
        return max(0.0, float(os.getenv("PROVIDER_RETRY_BASE_MS", "200")) / 1000.0)
    except ValueError:
        return 0.2


def provider_retry_cap_s() -> float:
    try:
        return max(0.0, float(os.getenv("PROVIDER_RETRY_CAP_MS", "5000")) / 1000.0)
    except ValueError:
        return 5.0
