"""API key hashing and lookup."""

import hashlib

from app.keys import hash_api_key, parse_key_hashes, resolve_app


def test_hash_api_key_is_sha256_hex() -> None:
    assert hash_api_key("secret") == hashlib.sha256(b"secret").hexdigest()


def test_parse_key_hashes() -> None:
    raw = "agent:aaaa, admin:bbbb"
    assert parse_key_hashes(raw) == {"agent": "aaaa", "admin": "bbbb"}


def test_resolve_app_accepts_matching_key() -> None:
    digest = hash_api_key("dev-agent-key-not-for-prod")
    apps = {"agent": digest}
    assert resolve_app("dev-agent-key-not-for-prod", apps) == "agent"


def test_resolve_app_rejects_wrong_key() -> None:
    apps = {"agent": hash_api_key("dev-agent-key-not-for-prod")}
    assert resolve_app("wrong", apps) is None


def test_resolve_app_rejects_empty() -> None:
    apps = {"agent": hash_api_key("dev-agent-key-not-for-prod")}
    assert resolve_app("", apps) is None
