import uuid
from datetime import UTC, date, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from api.api.v1.ai_billing import get_ai_credit_summary, get_ai_usage_history
from api.auth.provisioning import AuthenticatedPrincipal


@pytest.mark.asyncio
async def test_credit_summary_returns_wallet_and_plan_allowance() -> None:
    user_id = uuid.uuid4()
    subscription = SimpleNamespace(plan_key="pro")
    wallet = SimpleNamespace(
        balance_tokens=450,
        included_credits_remaining=75,
        included_period_start=date(2026, 12, 1),
        included_period_end=date(2027, 1, 1),
    )
    entitlement = SimpleNamespace(
        monthly_included_credits=1000,
        max_operation_credits=250,
    )
    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            SimpleNamespace(scalar_one_or_none=lambda: subscription),
            SimpleNamespace(scalar_one_or_none=lambda: wallet),
            SimpleNamespace(scalar_one_or_none=lambda: entitlement),
        ]
    )

    result = await get_ai_credit_summary(
        principal=AuthenticatedPrincipal(
            user_id=user_id, email=None, roles=("student",), status="active"
        ),
        db=db,
    )

    assert result.active_plan == "pro"
    assert result.purchased_credits == 450
    assert result.included_credits_remaining == 75
    assert result.monthly_included_credits == 1000
    assert result.max_operation_credits == 250


@pytest.mark.asyncio
async def test_usage_history_is_limited_to_safe_learner_fields() -> None:
    user_id = uuid.uuid4()
    event = SimpleNamespace(
        id=uuid.uuid4(),
        task_type="chat",
        provider_key="openai",
        model_key="model-x",
        status="completed",
        input_tokens=100,
        output_tokens=50,
        cached_input_tokens=10,
        reasoning_tokens=5,
        total_tokens=150,
        quoted_customer_charge_credits=2,
        created_at=datetime.now(UTC),
        provider_cost_usd="0.0001",
        provider_usage={"sensitive": "provider-internal"},
    )
    scalars = MagicMock()
    scalars.all.return_value = [event]
    db = MagicMock()
    db.execute = AsyncMock(return_value=SimpleNamespace(scalars=lambda: scalars))

    result = await get_ai_usage_history(
        limit=25,
        principal=AuthenticatedPrincipal(
            user_id=user_id, email=None, roles=("student",), status="active"
        ),
        db=db,
    )

    assert result.limit == 25
    assert len(result.items) == 1
    item = result.items[0]
    assert item.customer_charge_credits == 2
    assert item.total_tokens == 150
    assert not hasattr(item, "provider_cost_usd")
    assert not hasattr(item, "provider_usage")
