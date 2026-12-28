from collections.abc import AsyncIterator

import pytest

from api.ai.base import ChatMessage, StreamChunk
from api.ai.providers.fallback import FallbackChainProvider
from api.api.v1.chat import _resolve_chat_model


class _StubProvider:
    def __init__(self, *, fail: bool, name: str, resolved_model: str):
        self.fail = fail
        self.provider_name = name
        self.resolved_model = resolved_model
        self.received_model: str | None = None

    async def stream(
        self,
        messages: list[ChatMessage],
        *,
        model: str,
        system_prompt: str = "",
        temperature: float = 0.2,
        max_steps: int = 10,
        max_output_tokens: int | None = None,
        tools=None,
        response_schema=None,
    ) -> AsyncIterator[StreamChunk]:
        self.received_model = model
        if self.fail:
            raise RuntimeError("provider unavailable")
        yield StreamChunk(text="ok")
        yield StreamChunk(is_final=True, finish_reason="stop")


def test_configured_groq_uses_its_default_for_a_gemini_model_request(monkeypatch) -> None:
    from api.api.v1 import chat

    monkeypatch.setattr(chat.settings, "llm_provider", "groq")
    monkeypatch.setattr(chat.settings, "groq_api_key", "groq-key")
    monkeypatch.setattr(chat.settings, "groq_model", "openai/gpt-oss-120b")
    assert _resolve_chat_model("gemini-2.5-flash") == "openai/gpt-oss-120b"


def test_configured_groq_preserves_a_compatible_requested_model(monkeypatch) -> None:
    from api.api.v1 import chat

    monkeypatch.setattr(chat.settings, "llm_provider", "groq")
    monkeypatch.setattr(chat.settings, "groq_api_key", "groq-key")
    assert _resolve_chat_model("llama-3.3-70b-versatile") == "llama-3.3-70b-versatile"


@pytest.mark.asyncio
async def test_fallback_chain_routes_requested_model_to_its_provider_first() -> None:
    gemini = _StubProvider(fail=False, name="gemini", resolved_model="gemini-2.5-flash")
    groq = _StubProvider(fail=False, name="groq", resolved_model="llama-3.3-70b-versatile")
    chain = FallbackChainProvider([("gemini", gemini), ("groq", groq)])

    chunks = [
        chunk
        async for chunk in chain.stream(
            [ChatMessage(role="user", content="hello")],
            model="llama-3.3-70b-versatile",
        )
    ]
    assert chunks[-1].is_final
    assert groq.received_model == "llama-3.3-70b-versatile"
    assert gemini.received_model is None
    assert chain.provider_name == "groq"
    assert chain.resolved_model == "llama-3.3-70b-versatile"


class _EmptyProvider(_StubProvider):
    async def stream(
        self,
        messages: list[ChatMessage],
        *,
        model: str,
        system_prompt: str = "",
        temperature: float = 0.2,
        max_steps: int = 10,
        max_output_tokens: int | None = None,
        tools=None,
        response_schema=None,
    ) -> AsyncIterator[StreamChunk]:
        self.received_model = model
        if False:
            yield StreamChunk(text="")


@pytest.mark.asyncio
async def test_fallback_chain_uses_next_provider_when_preferred_returns_empty_stream() -> None:
    empty = _EmptyProvider(fail=False, name="gemini", resolved_model="gemini-2.5-flash")
    groq = _StubProvider(fail=False, name="groq", resolved_model="llama-3.3-70b-versatile")
    chain = FallbackChainProvider([("gemini", empty), ("groq", groq)])

    chunks = [
        chunk
        async for chunk in chain.stream(
            [ChatMessage(role="user", content="hello")],
            model="gemini-2.5-flash",
        )
    ]
    assert chunks[-1].is_final
    assert chain.provider_name == "groq"


@pytest.mark.asyncio
async def test_fallback_chain_uses_next_provider_when_preferred_provider_fails() -> None:
    gemini = _StubProvider(fail=True, name="gemini", resolved_model="gemini-2.5-flash")
    groq = _StubProvider(fail=False, name="groq", resolved_model="openai/gpt-oss-120b")
    chain = FallbackChainProvider([("gemini", gemini), ("groq", groq)])

    chunks = [
        chunk
        async for chunk in chain.stream(
            [ChatMessage(role="user", content="hello")],
            model="gemini-2.5-flash",
        )
    ]
    assert chunks[-1].is_final
    assert gemini.received_model == "gemini-2.5-flash"
    assert groq.received_model == ""
    assert chain.provider_name == "groq"
    assert chain.resolved_model == "openai/gpt-oss-120b"
