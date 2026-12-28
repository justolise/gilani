import uuid
from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from pydantic import ValidationError

from api.api.v1.admin_ai_billing import (
    create_ai_model,
    get_ai_usage_cost_report,
    update_ai_model,
)
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.errors import BadRequestError
from api.schemas.admin_ai_billing import AIModelCreateRequest, AIModelUpdateRequest


def _admin(user_id: uuid.UUID) -> AuthenticatedPrincipal:
    return AuthenticatedPrincipal(
        user_id=user_id,
        email="admin@example.test",
        roles=("admin",),
        status="active",
    )


def test_model_schema_rejects_unrecognized_task_types() -> None:
    with pytest.raises(ValidationError, match="Unsupported AI task types"):
        AIModelCreateRequest(
            provider_key="openai",
            model_key="model-test",
            display_name="Test model",
            supported_tasks=["chat", "arbitrary_task"],
        )


@pytest.mark.asyncio
async def test_admin_model_creation_always_starts_disabled() -> None:
    user_id = uuid.uuid4()
    db = MagicMock()
    db.execute = AsyncMock(return_value=SimpleNamespace(scalar_one_or_none=lambda: None))
    db.commit = AsyncMock()
    db.refresh = AsyncMock()

    result = await create_ai_model(
        payload=AIModelCreateRequest(
            provider_key="openai",
            model_key="gpt-test",
            display_name="Test model",
            supported_tasks=["chat", "quiz_generation"],
            enabled=False,
        ),
        principal=_admin(user_id),
        db=db,
    )

    model = db.add.call_args_list[0].args[0]
    assert result.enabled is False
    assert model.enabled is False
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_admin_cannot_enable_model_without_current_customer_price() -> None:
    model = SimpleNamespace(
        id=uuid.uuid4(),
        provider_key="openai",
        model_key="gpt-test",
        display_name="Test model",
        supported_tasks=["chat"],
        capabilities={},
        context_window_tokens=100000,
        max_output_tokens=2048,
        enabled=False,
        routing_priority=10,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            SimpleNamespace(scalar_one_or_none=lambda: model),
            SimpleNamespace(scalar_one_or_none=lambda: None),
        ]
    )
    db.commit = AsyncMock()

    with pytest.raises(BadRequestError, match="customer-credit schedule"):
        await update_ai_model(
            model_id=model.id,
            payload=AIModelUpdateRequest(enabled=True),
            principal=_admin(uuid.uuid4()),
            db=db,
        )

    db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_admin_cost_report_rounds_exact_credits_after_aggregation() -> None:
    start_at = datetime(2026, 12, 1, tzinfo=UTC)
    end_at = datetime(2027, 1, 1, tzinfo=UTC)
    row = (
        "user",
        "openai",
        "gpt-test",
        2,
        100,
        50,
        0,
        0,
        Decimal("0.0001"),
        Decimal("0.8"),
        2,
        2,
    )
    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            SimpleNamespace(all=lambda: [row]),
            SimpleNamespace(scalar_one=lambda: 20),
            SimpleNamespace(scalar_one=lambda: 1),
            SimpleNamespace(scalar_one=lambda: 2),
        ]
    )

    report = await get_ai_usage_cost_report(
        start_at=start_at,
        end_at=end_at,
        db=db,
    )

    assert len(report.groups) == 1
    assert report.groups[0].billing_scope == "user"
    assert report.groups[0].quoted_customer_credits == Decimal("0.8")
    assert report.settled_customer_credits == 20
    assert report.operations_needing_review == 1
    assert report.unpriced_provider_calls == 2
