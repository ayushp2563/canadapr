"""Unit tests for SSE parsing — no live agent required."""

from sse_client import parse_sse, result_from_response


def test_parse_sse_start_chunk_done() -> None:
    body = (
        'event: start\n'
        'data: {"sessionId":"abc","sources":[{"url":"https://example.com"}]}\n'
        "\n"
        "event: chunk\n"
        'data: {"text":"Hello "}\n'
        "\n"
        "event: chunk\n"
        'data: {"text":"world"}\n'
        "\n"
        "event: done\n"
        'data: {"model_used":"fake","provider":"groq"}\n'
        "\n"
    )
    events = parse_sse(body)
    assert [name for name, _ in events] == ["start", "chunk", "chunk", "done"]

    result = result_from_response(200, body, "text/event-stream")
    assert result.session_id == "abc"
    assert result.answer_text == "Hello world"
    assert result.sources[0]["url"] == "https://example.com"
    assert result.meta["model_used"] == "fake"
    assert result.error is None


def test_result_from_json_error() -> None:
    body = '{"error":"off topic","code":"off_topic"}'
    result = result_from_response(400, body, "application/json")
    assert result.status_code == 400
    assert result.error is not None
    assert result.error["code"] == "off_topic"
    assert result.answer_text == ""
