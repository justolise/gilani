from __future__ import annotations

import uuid
from decimal import Decimal
from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from api.ai.base import ChatMessage, LLMProvider, StreamChunk
from api.ai.factory import get_task_llm_provider
from api.ai.providers.fallback import FallbackChainProvider
from api.core.errors import AppError


def _scalar_result(value: object) -> MagicMock:
    result = MagicMock()
    result.scalar_one_or_none.return_value = value
    return result


def _models_result(values: list[object]) -> MagicMock:
    result = MagicMock()
    result.scalars.return_value.all.return_value = values
    return result


@pytest.mark.asyncio
async def test_disabled_routing_keeps_legacy_provider() -> None:
    db = MagicMock()
    legacy_provider = object()
    with (
        patch("api.ai.factory.settings.ai_model_routing_enabled", False),
        patch("api.ai.factory.get_llm_provider", return_value=legacy_provider) as legacy,
    ):
        provider = await get_task_llm_provider(
            db,
            task_type="chat",
            user_id=uuid.uuid4(),
        )

    assert provider is legacy_provider
    legacy.assert_called_once()


@pytest.mark.asyncio
async def test_plan_task_policy_controls_order_and_budget_metadata() -> None:
    user_id = uuid.uuid4()
    primary_id = uuid.uuid4()
    fallback_id = uuid.uuid4()
    policy = SimpleNamespace(
        primary_model_id=primary_id,
        fallback_model_ids=[str(fallback_id)],
        allow_fallback=True,
        version=7,
        max_input_tokens=1000,
        max_output_tokens=400,
        max_operation_cost_usd=Decimal("0.025"),
        max_operation_credits=250,
    )
    primary_model = SimpleNamespace(
        id=primary_id,
        provider_key="openai",
        model_key="gpt-5",
    )
    fallback_model = SimpleNamespace(
        id=fallback_id,
        provider_key="anthropic",
        model_key="claude-sonnet",
    )
    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            _scalar_result("pro"),
            _scalar_result(policy),
            _models_result([fallback_model, primary_model]),
        ]
    )
    primary_provider = SimpleNamespace(resolved_model="gpt-5")
    fallback_provider = SimpleNamespace(resolved_model="claude-sonnet")

    with (
        patch("api.ai.factory.settings.ai_model_routing_enabled", True),
        patch("api.db.session.set_rls_user_context", new=AsyncMock()),
        patch(
            "api.ai.factory._provider_for_catalog_model",
            side_effect=[primary_provider, fallback_provider],
        ),
    ):
        provider = await get_task_llm_provider(
            db,
            task_type="chat",
            user_id=user_id,
            preferred_model="claude-sonnet",
        )

    assert isinstance(provider, FallbackChainProvider)
    assert provider.get_provider_models("claude-sonnet") == [
        ("openai", "gpt-5"),
        ("anthropic", "claude-sonnet"),
    ]
    assert provider.routing_policy_version == "7"
    assert provider.max_input_tokens == 1000
    assert provider.max_output_tokens == 400
    assert provider.max_operation_cost_usd == Decimal("0.025")
    assert provider.max_operation_credits == 250
    assert provider._respect_order is True


@pytest.mark.asyncio
async def test_missing_enabled_policy_fails_closed() -> None:
    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            _scalar_result("free"),
            _scalar_result(None),
            _scalar_result(None),
        ]
    )

    with (
        patch("api.ai.factory.settings.ai_model_routing_enabled", True),
        patch("api.db.session.set_rls_user_context", new=AsyncMock()),
        pytest.raises(AppError, match="No enabled AI routing policy"),
    ):
        await get_task_llm_provider(
            db,
            task_type="quiz_generation",
            user_id=uuid.uuid4(),
        )


@pytest.mark.asyncio
async def test_policy_without_fallback_uses_only_primary_model() -> None:
    user_id = uuid.uuid4()
    primary_id = uuid.uuid4()
    policy = SimpleNamespace(
        primary_model_id=primary_id,
        fallback_model_ids=[str(uuid.uuid4())],
        allow_fallback=False,
        version=3,
        max_input_tokens=800,
        max_output_tokens=200,
        max_operation_cost_usd=Decimal("0.01"),
        max_operation_credits=None,
    )
    primary_model = SimpleNamespace(
        id=primary_id,
        provider_key="gemini",
        model_key="gemini-2.5-pro",
    )
    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            _scalar_result("free"),
            _scalar_result(policy),
            _models_result([primary_model]),
        ]
    )
    provider_adapter = SimpleNamespace(resolved_model="gemini-2.5-pro")

    with (
        patch("api.ai.factory.settings.ai_model_routing_enabled", True),
        patch("api.db.session.set_rls_user_context", new=AsyncMock()),
        patch("api.ai.factory._provider_for_catalog_model", return_value=provider_adapter),
    ):
        provider = await get_task_llm_provider(
            db,
            task_type="study_plan_generation",
            user_id=user_id,
        )

    assert isinstance(provider, FallbackChainProvider)
    assert provider.get_provider_models() == [("gemini", "gemini-2.5-pro")]


@pytest.mark.asyncio
async def test_fallback_chain_passes_policy_output_limit_to_provider() -> None:
    captured: dict[str, object] = {}

    async def fake_stream(_messages: object, **kwargs: object):
        captured.update(kwargs)
        yield StreamChunk(text="bounded response", is_final=True)

    provider = cast(LLMProvider, SimpleNamespace(resolved_model="gpt-5", stream=fake_stream))
    chain = FallbackChainProvider(
        [("openai", provider)],
        allow_unlisted_model=False,
        respect_order=True,
        max_output_tokens=128,
    )

    chunks = [
        chunk
        async for chunk in chain.stream(
            cast(list[ChatMessage], [{"role": "user", "content": "Explain billing."}]),
            model="",
        )
    ]

    assert [chunk.text for chunk in chunks] == ["bounded response"]
    assert captured["max_output_tokens"] == 128
