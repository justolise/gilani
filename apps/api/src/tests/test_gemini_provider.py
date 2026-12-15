from __future__ import annotations

from types import SimpleNamespace

from api.ai.providers.gemini import _extract_candidate_parts


class ChunkWithUnsafeTextAccessor:
    """Mimics the SDK warning path when chunk.text is accessed."""

    def __init__(self, parts: list[object]) -> None:
        self.candidates = [SimpleNamespace(content=SimpleNamespace(parts=parts))]

    @property
    def text(self) -> str:
        raise AssertionError("Gemini chunk.text must not be accessed")


def test_extracts_text_and_function_calls_without_chunk_text_accessor() -> None:
    text_part = SimpleNamespace(text="Hello ", thought=False, function_call=None)
    function_call = SimpleNamespace(id="call-1", name="lookup", args={"query": "math"})
    call_part = SimpleNamespace(text=None, thought=False, function_call=function_call)
    thought_part = SimpleNamespace(text="internal reasoning", thought=True, function_call=None)
    chunk = ChunkWithUnsafeTextAccessor([text_part, call_part, thought_part])

    text, model_parts, pending_calls, finish_reason = _extract_candidate_parts(
        chunk,
        step=2,
        pending_call_count=0,
    )

    assert text == "Hello "
    assert model_parts == [text_part, call_part, thought_part]
    assert pending_calls == [("call-1", "lookup", {"query": "math"})]
    assert finish_reason is None


def test_extracts_multiple_text_parts_in_order_and_generates_call_id() -> None:
    first = SimpleNamespace(text="A", thought=False, function_call=None)
    second = SimpleNamespace(text="B", thought=False, function_call=None)
    function_call = SimpleNamespace(name="lookup", args={})
    call_part = SimpleNamespace(text=None, thought=False, function_call=function_call)
    chunk = ChunkWithUnsafeTextAccessor([first, second, call_part])

    text, _, pending_calls, _ = _extract_candidate_parts(chunk, step=3, pending_call_count=4)

    assert text == "AB"
    assert pending_calls == [("call_3_5", "lookup", {})]
