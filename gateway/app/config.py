"""Gateway settings from environment."""

from __future__ import annotations

import os


def provider_base_url() -> str:
    # Default matches Compose service name when both run in the network.
    return os.getenv("PROVIDER_BASE_URL", "http://fake-provider:8090").rstrip("/")


def provider_timeout_s() -> float:
    try:
        return max(0.1, float(os.getenv("PROVIDER_TIMEOUT_S", "30")))
    except ValueError:
        return 30.0
