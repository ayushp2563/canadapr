"""Cache keys must include model, params, and normalised messages."""

from app.cache import build_chat_cache_key, normalize_messages


def test_normalize_strips_message_content() -> None:
    messages = [{"role": "user", "content": "  hi  "}]
    assert normalize_messages(messages) == [{"role": "user", "content": "hi"}]


def test_same_inputs_same_key() -> None:
    a = build_chat_cache_key(
        app="agent",
        model="fake-model",
        messages=[{"role": "user", "content": "hi"}],
        temperature=0.2,
        max_tokens=100,
        response_format=None,
    )
    b = build_chat_cache_key(
        app="agent",
        model="fake-model",
        messages=[{"role": "user", "content": " hi "}],
        temperature=0.2,
        max_tokens=100,
        response_format=None,
    )
    assert a == b
    assert a.startswith("llm:chat:")


def test_model_or_temperature_changes_key() -> None:
    base = dict(
        app="agent",
        model="fake-model",
        messages=[{"role": "user", "content": "hi"}],
        temperature=0.2,
        max_tokens=100,
        response_format=None,
    )
    key = build_chat_cache_key(**base)
    assert build_chat_cache_key(**{**base, "model": "other"}) != key
    assert build_chat_cache_key(**{**base, "temperature": 0.9}) != key
    assert build_chat_cache_key(**{**base, "app": "other"}) != key
