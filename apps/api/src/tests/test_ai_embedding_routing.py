"""Routing and schema coverage for learner embedding operations."""

from __future__ import annotations

import uuid
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from pydantic import ValidationError

from api.core.config import settings
from api.core.errors import AppError
from api.schemas.ai_billing import AITaskRoutingPolicyUpsertRequest
from api.services.knowledge_service import KnowledgeService


def _scalar_result(value: object) -> MagicMock:
    result = MagicMock()
    result.scalar_one_or_none.return_value = value
    return result


def _scalars_result(values: list[object]) -> MagicMock:
    result = MagicMock()
    result.scalars.return_value.all.return_value = values
    return result


def test_embedding_routing_policy_does_not_require_output_budget() -> None:
    payload = AITaskRoutingPolicyUpsertRequest(
        task_type="note_embedding",
        plan_key="*",
        primary_model_id=uuid.uuid4(),
        max_input_tokens=2048,
        max_output_tokens=None,
        max_operation_cost_usd=Decimal("0.01"),
        enabled=True,
    )

    assert payload.task_type == "note_embedding"
    assert payload.max_output_tokens is None


def test_quiz_rag_embedding_policy_does_not_require_output_budget() -> None:
    payload = AITaskRoutingPolicyUpsertRequest(
        task_type="quiz_rag_embedding",
        plan_key="*",
        primary_model_id=uuid.uuid4(),
        max_input_tokens=2048,
        max_output_tokens=None,
        max_operation_cost_usd=Decimal("0.01"),
        enabled=True,
    )

    assert payload.task_type == "quiz_rag_embedding"
    assert payload.max_output_tokens is None


def test_chat_routing_policy_still_requires_output_budget() -> None:
    with pytest.raises(ValidationError):
        AITaskRoutingPolicyUpsertRequest(
            task_type="chat",
            plan_key="*",
            primary_model_id=uuid.uuid4(),
            max_input_tokens=2048,
            max_output_tokens=None,
            max_operation_cost_usd=Decimal("0.01"),
            enabled=True,
        )


@pytest.mark.asyncio
async def test_embedding_policy_resolves_ordered_768_dimension_gemini_models(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "ai_model_routing_enabled", True)
    monkeypatch.setattr(settings, "embedding_api_key", "test-embedding-key")
    primary_id = uuid.uuid4()
    fallback_id = uuid.uuid4()
    policy = SimpleNamespace(
        primary_model_id=primary_id,
        fallback_model_ids=[str(fallback_id)],
        allow_fallback=True,
        version=7,
    )
    primary = SimpleNamespace(
        id=primary_id,
        provider_key="gemini",
        model_key="gemini-embedding-001",
        capabilities={"embedding_dimensions": 768},
    )
    fallback = SimpleNamespace(
        id=fallback_id,
        provider_key="gemini",
        model_key="gemini-embedding-002",
        capabilities={"embedding_dimensions": 768},
    )
    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            _scalar_result("free"),
            _scalar_result(policy),
            _scalars_result([fallback, primary]),
        ]
    )
    set_context = AsyncMock()
    monkeypatch.setattr("api.db.session.set_rls_user_context", set_context)

    targets, version = await KnowledgeService._resolve_embedding_targets(
        db,
        user_id=uuid.uuid4(),
        billing_task_type="note_embedding",
    )

    assert targets == [
        ("gemini", "gemini-embedding-001"),
        ("gemini", "gemini-embedding-002"),
    ]
    assert version == "7"
    set_context.assert_awaited_once()


@pytest.mark.asyncio
async def test_embedding_policy_fails_closed_for_non_gemini_primary(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "ai_model_routing_enabled", True)
    monkeypatch.setattr(settings, "embedding_api_key", "test-embedding-key")
    primary_id = uuid.uuid4()
    policy = SimpleNamespace(
        primary_model_id=primary_id,
        fallback_model_ids=[],
        allow_fallback=False,
        version=1,
    )
    primary = SimpleNamespace(
        id=primary_id,
        provider_key="openai",
        model_key="text-embedding-3-small",
        capabilities={"embedding_dimensions": 768},
    )
    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            _scalar_result("free"),
            _scalar_result(policy),
            _scalars_result([primary]),
        ]
    )
    monkeypatch.setattr("api.db.session.set_rls_user_context", AsyncMock())

    with pytest.raises(AppError) as exc_info:
        await KnowledgeService._resolve_embedding_targets(
            db,
            user_id=uuid.uuid4(),
            billing_task_type="rag_query_embedding",
        )

    assert exc_info.value.code == "AI_ROUTING_PRIMARY_EMBEDDING_UNAVAILABLE"
