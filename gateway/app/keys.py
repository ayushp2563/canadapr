"""Hashed app API keys with constant-time compare."""

from __future__ import annotations

import hashlib
import hmac
import os


def hash_api_key(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def parse_key_hashes(raw: str) -> dict[str, str]:
    """Parse `app:hexhash,app2:hexhash` into a mapping."""
    apps: dict[str, str] = {}
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        if ":" not in part:
            continue
        name, digest = part.split(":", 1)
        name, digest = name.strip(), digest.strip().lower()
        if name and digest:
            apps[name] = digest
    return apps


def load_key_hashes() -> dict[str, str]:
    return parse_key_hashes(os.getenv("GATEWAY_KEY_HASHES", ""))


def resolve_app(api_key: str, hashes: dict[str, str] | None = None) -> str | None:
    """Return app name if api_key matches a stored hash, else None."""
    if not api_key:
        return None
    known = hashes if hashes is not None else load_key_hashes()
    if not known:
        return None
    digest = hash_api_key(api_key)
    for app_name, expected in known.items():
        if hmac.compare_digest(digest, expected.lower()):
            return app_name
    return None


def extract_api_key(authorization: str | None, x_api_key: str | None) -> str | None:
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
        return token or None
    if x_api_key and x_api_key.strip():
        return x_api_key.strip()
    return None
