"""Unit tests for AI credit reservation and settlement invariants."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock, MagicMock

import pytest

from api.core.errors import AppError, ConflictError
from api.db.models.ai_billing import (
    AICreditReservation,
    AIModelCatalog,
    AIModelPriceVersion,
    PlanEntitlement,
)
from api.services.ai_credit_billing_service import AICreditBillingService


def _scalar_result(value):
    result = MagicMock()
    result.scalar_one_or_none.return_value = value
    return result


def _scalars_result(values):
    result = MagicMock()
    result.scalars.return_value.all.return_value = values
    return result


def _rows_result(values):
    result = MagicMock()
    result.all.return_value = values
    return result


def _one_result(value):
    result = MagicMock()
    result.one.return_value = value
    return result


def _db(monkeypatch: pytest.MonkeyPatch, results: list[object]):
    session = AsyncMock()
    session.execute = AsyncMock(side_effect=[*results, MagicMock(), _rows_result([])])
    session.add = MagicMock()
    session.flush = AsyncMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    monkeypatch.setattr("api.db.session.set_rls_user_context", AsyncMock())
    monkeypatch.setattr("api.core.config.settings.ai_billing_enabled", True)
    return session


def _entitlement(
    *,
    billing_enabled: bool = True,
    monthly_credit_spend_cap: int | None = None,
) -> PlanEntitlement:
    return PlanEntitlement(
        plan_key="free",
        monthly_included_credits=50,
        max_operation_credits=100,
        monthly_credit_spend_cap=monthly_credit_spend_cap,
        enabled=True,
        billing_enabled=billing_enabled,
    )


def test_reservation_estimator_accounts_for_tool_steps_and_fallback_models() -> None:
    primary = AIModelCatalog(
        id=uuid.uuid4(),
        provider_key="gemini",
        model_key="gemini-flash",
        display_name="Gemini Flash",
        supported_tasks=["chat"],
        capabilities={},
        context_window_tokens=4096,
        max_output_tokens=100,
        enabled=True,
        routing_priority=1,
        metadata_={},
    )
    fallback = AIModelCatalog(
        id=uuid.uuid4(),
        provider_key="openai",
        model_key="gpt-fallback",
        display_name="Fallback",
        supported_tasks=["chat"],
        capabilities={},
        context_window_tokens=4096,
        max_output_tokens=100,
        enabled=True,
        routing_priority=2,
        metadata_={},
    )
    primary_price = AIModelPriceVersion(
        input_credits_per_million=Decimal("1000000"),
        output_credits_per_million=Decimal("2000000"),
    )
    fallback_price = AIModelPriceVersion(
        input_credits_per_million=Decimal("2000000"),
        output_credits_per_million=Decimal("1000000"),
    )

    estimate = AICreditBillingService._estimate_operation_credits(
        "x" * 200,
        [(primary, primary_price), (fallback, fallback_price)],
        max_tool_steps=2,
        policy_max_input_tokens=600,
        policy_max_output_tokens=400,
    )

    # 100 estimated prompt tokens + 100/200 per step, for each fallback candidate.
    # Raw estimate is 1,500 credits; the 20% safety buffer reserves 1,800.
    assert estimate == 1800


def test_reservation_estimator_rejects_policy_budget_overflow() -> None:
    model = AIModelCatalog(
        id=uuid.uuid4(),
        provider_key="gemini",
        model_key="gemini-flash",
        display_name="Gemini Flash",
        supported_tasks=["chat"],
        capabilities={},
        context_window_tokens=4096,
        max_output_tokens=100,
        enabled=True,
        routing_priority=1,
        metadata_={},
    )
    price = AIModelPriceVersion(
        input_credits_per_million=Decimal("1000000"),
        output_credits_per_million=Decimal("1000000"),
    )

    with pytest.raises(AppError, match="input-token budget"):
        AICreditBillingService._estimate_operation_credits(
            "x" * 200,
            [(model, price)],
            max_tool_steps=2,
            policy_max_input_tokens=299,
            policy_max_output_tokens=200,
        )


def test_reservation_estimator_rejects_context_window_overflow() -> None:
    model = AIModelCatalog(
        id=uuid.uuid4(),
        provider_key="gemini",
        model_key="gemini-flash",
        display_name="Gemini Flash",
        supported_tasks=["chat"],
        capabilities={},
        context_window_tokens=150,
        max_output_tokens=100,
        enabled=True,
        routing_priority=1,
        metadata_={},
    )
    price = AIModelPriceVersion(
        input_credits_per_million=Decimal("1000000"),
        output_credits_per_million=Decimal("1000000"),
    )

    with pytest.raises(AppError, match="context window"):
        AICreditBillingService._estimate_operation_credits(
            "x" * 200,
            [(model, price)],
            max_tool_steps=1,
            policy_max_input_tokens=None,
            policy_max_output_tokens=None,
        )


@pytest.mark.asyncio
async def test_reservation_allocates_included_credits_before_purchased_credits(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id = uuid.uuid4()
    operation_id = uuid.uuid4()
    wallet = SimpleNamespace(
        user_id=user_id,
        balance_tokens=120,
        included_credits_remaining=0,
        included_period_start=None,
        included_period_end=None,
        billing_hold=False,
    )
    model = AIModelCatalog(
        id=uuid.uuid4(),
        provider_key="gemini",
        model_key="gemini-2.5-flash",
        display_name="Gemini Flash",
        supported_tasks=["chat"],
        capabilities={},
        enabled=True,
        routing_priority=100,
        metadata_={},
    )
    price = SimpleNamespace(
        input_usd_per_million=Decimal("1.0"),
        output_usd_per_million=Decimal("2.0"),
        input_credits_per_million=Decimal("10"),
        output_credits_per_million=Decimal("20"),
    )
    db = _db(
        monkeypatch,
        [
            _scalar_result(None),  # no existing operation reservation
            _scalar_result(False),  # wallet is not on billing hold
            _scalar_result(None),  # no active subscription: free plan
            _scalar_result(_entitlement()),
            _scalar_result(model),  # exact enabled provider model for the task
            _scalar_result(price),  # active customer price
            MagicMock(),  # wallet upsert
            _scalar_result(wallet),  # locked wallet
            _scalar_result(None),  # idempotency recheck after wallet lock
        ],
    )

    reservation = await AICreditBillingService(db).reserve(
        user_id=user_id,
        operation_id=operation_id,
        task_type="chat",
        provider_key="gemini",
        model_key="gemini-2.5-flash",
    )

    assert reservation is not None
    assert reservation.reserved_credits == 100
    assert reservation.included_credits == 50
    assert reservation.purchased_credits == 50
    assert reservation.plan_key == "free"
    assert wallet.included_credits_remaining == 0
    assert wallet.balance_tokens == 70
    assert db.commit.await_count == 1

    entries = [
        call.args[0] for call in db.add.call_args_list if hasattr(call.args[0], "entry_type")
    ]
    assert {entry.entry_type for entry in entries} == {
        "monthly_allowance",
        "ai_reserve_included",
        "ai_reserve_purchased",
    }
    assert sum(entry.delta_tokens for entry in entries) == -50


@pytest.mark.asyncio
async def test_text_reservation_uses_preflight_estimate_instead_of_full_operation_cap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id = uuid.uuid4()
    wallet = SimpleNamespace(
        user_id=user_id,
        balance_tokens=120,
        included_credits_remaining=50,
        included_period_start=date(2026, 12, 1),
        included_period_end=date(2027, 1, 1),
        billing_hold=False,
    )
    model = AIModelCatalog(
        id=uuid.uuid4(),
        provider_key="gemini",
        model_key="gemini-2.5-flash",
        display_name="Gemini Flash",
        supported_tasks=["chat"],
        capabilities={},
        context_window_tokens=4096,
        max_output_tokens=100,
        enabled=True,
        routing_priority=100,
        metadata_={},
    )
    price = SimpleNamespace(
        input_usd_per_million=Decimal("1.0"),
        output_usd_per_million=Decimal("2.0"),
        input_credits_per_million=Decimal("100000"),
        output_credits_per_million=Decimal("200000"),
        cached_input_credits_per_million=None,
        cache_write_credits_per_million=None,
        reasoning_credits_per_million=None,
    )
    db = _db(
        monkeypatch,
        [
            _scalar_result(None),
            _scalar_result(False),
            _scalar_result(None),
            _scalar_result(_entitlement()),
            _scalar_result(model),
            _scalar_result(price),
            MagicMock(),
            _scalar_result(wallet),
            _scalar_result(None),
        ],
    )

    reservation = await AICreditBillingService(db).reserve(
        user_id=user_id,
        operation_id=uuid.uuid4(),
        task_type="chat",
        provider_key="gemini",
        model_key="gemini-2.5-flash",
        prompt_text="x" * 200,
        max_tool_steps=1,
    )

    assert reservation is not None
    assert reservation.reserved_credits == 36
    assert reservation.reserved_credits < _entitlement().max_operation_credits
    assert reservation.included_credits == 36
    assert reservation.purchased_credits == 0
    assert wallet.included_credits_remaining == 14
    assert wallet.balance_tokens == 120
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_billing_disabled_plan_keeps_metering_only_without_wallet_changes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id = uuid.uuid4()
    db = _db(
        monkeypatch,
        [
            _scalar_result(None),
            _scalar_result(False),  # wallet is not on billing hold
            _scalar_result(None),
            _scalar_result(_entitlement(billing_enabled=False)),
        ],
    )

    reservation = await AICreditBillingService(db).reserve(
        user_id=user_id,
        operation_id=uuid.uuid4(),
    )

    assert reservation is None
    db.add.assert_not_called()
    db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_insufficient_purchased_credits_rolls_back_reservation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id = uuid.uuid4()
    wallet = SimpleNamespace(
        user_id=user_id,
        balance_tokens=10,
        included_credits_remaining=0,
        included_period_start=None,
        included_period_end=None,
        billing_hold=False,
    )
    db = _db(
        monkeypatch,
        [
            _scalar_result(None),
            _scalar_result(False),  # wallet is not on billing hold
            _scalar_result(None),
            _scalar_result(_entitlement()),
            _scalar_result(
                AIModelCatalog(
                    id=uuid.uuid4(),
                    provider_key="gemini",
                    model_key="gemini-2.5-flash",
                    display_name="Gemini Flash",
                    supported_tasks=["chat"],
                    capabilities={},
                    enabled=True,
                    routing_priority=100,
                    metadata_={},
                )
            ),
            _scalar_result(
                SimpleNamespace(
                    input_usd_per_million=Decimal("1.0"),
                    output_usd_per_million=Decimal("2.0"),
                    input_credits_per_million=Decimal("10"),
                    output_credits_per_million=Decimal("20"),
                )
            ),
            MagicMock(),
            _scalar_result(wallet),
            _scalar_result(None),
        ],
    )

    with pytest.raises(AppError, match="not enough AI credits"):
        await AICreditBillingService(db).reserve(
            user_id=user_id,
            operation_id=uuid.uuid4(),
            task_type="chat",
            provider_key="gemini",
            model_key="gemini-2.5-flash",
        )

    db.rollback.assert_awaited_once()
    db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_settlement_refunds_unused_reservation_to_original_credit_buckets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id = uuid.uuid4()
    operation_id = uuid.uuid4()
    reservation = AICreditReservation(
        id=uuid.uuid4(),
        operation_id=operation_id,
        user_id=user_id,
        plan_key="free",
        reserved_credits=100,
        settled_credits=0,
        unpaid_credits=0,
        included_credits=50,
        purchased_credits=50,
        included_period_start=None,
        included_period_end=date.today() + timedelta(days=10),
        status="reserved",
        expires_at=datetime.now(UTC) + timedelta(minutes=10),
        created_at=datetime.now(UTC),
    )
    wallet = SimpleNamespace(
        user_id=user_id,
        balance_tokens=0,
        included_credits_remaining=0,
        included_period_start=None,
        included_period_end=date.today() + timedelta(days=10),
        billing_hold=False,
    )
    db = _db(
        monkeypatch,
        [
            _scalar_result(reservation),
            _scalar_result(_entitlement()),
            MagicMock(),
            _scalar_result(wallet),
        ],
    )

    settled = await AICreditBillingService(db).settle(
        user_id=user_id,
        operation_id=operation_id,
        actual_credits=30,
    )

    assert settled.status == "settled"
    assert settled.settled_credits == 30
    assert settled.unpaid_credits == 0
    assert wallet.included_credits_remaining == 20
    assert wallet.balance_tokens == 50
    assert wallet.billing_hold is False
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_settlement_shortfall_places_wallet_on_billing_hold(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id = uuid.uuid4()
    operation_id = uuid.uuid4()
    reservation = AICreditReservation(
        id=uuid.uuid4(),
        operation_id=operation_id,
        user_id=user_id,
        plan_key="free",
        reserved_credits=100,
        settled_credits=0,
        unpaid_credits=0,
        included_credits=50,
        purchased_credits=50,
        included_period_start=None,
        included_period_end=date.today() + timedelta(days=10),
        status="reserved",
        expires_at=datetime.now(UTC) + timedelta(minutes=10),
        created_at=datetime.now(UTC),
    )
    wallet = SimpleNamespace(
        user_id=user_id,
        balance_tokens=5,
        included_credits_remaining=0,
        included_period_start=None,
        included_period_end=date.today() + timedelta(days=10),
        billing_hold=False,
    )
    db = _db(
        monkeypatch,
        [
            _scalar_result(reservation),
            _scalar_result(SimpleNamespace(max_operation_credits=200)),
            MagicMock(),
            _scalar_result(wallet),
        ],
    )

    settled = await AICreditBillingService(db).settle(
        user_id=user_id,
        operation_id=operation_id,
        actual_credits=120,
    )

    assert settled.status == "needs_review"
    assert settled.settled_credits == 120
    assert settled.unpaid_credits == 15
    assert wallet.balance_tokens == 0
    assert wallet.billing_hold is True
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_missing_usage_events_put_expired_reservation_on_review_hold(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id = uuid.uuid4()
    operation_id = uuid.uuid4()
    reservation = AICreditReservation(
        id=uuid.uuid4(),
        operation_id=operation_id,
        user_id=user_id,
        plan_key="free",
        reserved_credits=100,
        settled_credits=0,
        unpaid_credits=0,
        included_credits=50,
        purchased_credits=50,
        included_period_start=None,
        included_period_end=date.today() + timedelta(days=10),
        status="reserved",
        expires_at=datetime.now(UTC) - timedelta(minutes=30),
        created_at=datetime.now(UTC),
    )
    wallet = SimpleNamespace(
        user_id=user_id,
        balance_tokens=0,
        included_credits_remaining=0,
        billing_hold=False,
    )
    db = _db(
        monkeypatch,
        [
            _scalars_result([]),
            _scalar_result(reservation),
            MagicMock(),
            _scalar_result(wallet),
        ],
    )

    result = await AICreditBillingService(db).settle_from_usage(
        user_id=user_id,
        operation_id=operation_id,
    )

    assert result.status == "needs_review"
    assert result.settled_at is not None
    assert wallet.billing_hold is True
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_unknown_provider_quote_holds_reservation_instead_of_treating_it_as_free(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id = uuid.uuid4()
    operation_id = uuid.uuid4()
    reservation = AICreditReservation(
        id=uuid.uuid4(),
        operation_id=operation_id,
        user_id=user_id,
        plan_key="free",
        reserved_credits=100,
        settled_credits=0,
        unpaid_credits=0,
        included_credits=50,
        purchased_credits=50,
        included_period_end=date.today() + timedelta(days=10),
        status="reserved",
        expires_at=datetime.now(UTC) + timedelta(minutes=10),
        created_at=datetime.now(UTC),
    )
    wallet = SimpleNamespace(
        user_id=user_id,
        balance_tokens=0,
        included_credits_remaining=0,
        billing_hold=False,
    )
    unknown_event = SimpleNamespace(
        id=uuid.uuid4(),
        quoted_customer_charge_credits=None,
        quoted_customer_charge_exact=None,
    )
    db = _db(
        monkeypatch,
        [
            _scalars_result([unknown_event]),
            _scalar_result(reservation),
            MagicMock(),
            _scalar_result(wallet),
        ],
    )

    result = await AICreditBillingService(db).settle_from_usage(
        user_id=user_id,
        operation_id=operation_id,
    )

    assert result.status == "needs_review"
    assert wallet.billing_hold is True
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_operation_rounds_aggregate_decimal_quotes_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id = uuid.uuid4()
    operation_id = uuid.uuid4()
    reservation = AICreditReservation(
        id=uuid.uuid4(),
        operation_id=operation_id,
        user_id=user_id,
        plan_key="free",
        reserved_credits=100,
        settled_credits=0,
        unpaid_credits=0,
        included_credits=100,
        purchased_credits=0,
        included_period_start=None,
        included_period_end=date.today() + timedelta(days=10),
        status="reserved",
        expires_at=datetime.now(UTC) + timedelta(minutes=10),
        created_at=datetime.now(UTC),
    )
    wallet = SimpleNamespace(
        user_id=user_id,
        balance_tokens=0,
        included_credits_remaining=0,
        included_period_start=None,
        included_period_end=date.today() + timedelta(days=10),
        billing_hold=False,
    )
    events = [
        SimpleNamespace(
            id=uuid.uuid4(),
            quoted_customer_charge_credits=1,
            quoted_customer_charge_exact=Decimal("0.4000000000"),
        ),
        SimpleNamespace(
            id=uuid.uuid4(),
            quoted_customer_charge_credits=1,
            quoted_customer_charge_exact=Decimal("0.4000000000"),
        ),
    ]
    db = _db(
        monkeypatch,
        [
            _scalars_result(events),
            _scalar_result(reservation),  # link provider calls to the reservation
            _scalar_result(reservation),  # settlement lock
            _scalar_result(_entitlement()),
            MagicMock(),
            _scalar_result(wallet),
        ],
    )

    result = await AICreditBillingService(db).settle_from_usage(
        user_id=user_id,
        operation_id=operation_id,
    )

    assert result.settled_credits == 1
    assert result.status == "settled"
    assert wallet.included_credits_remaining == 99


def test_embedding_reservation_estimate_uses_input_only_rates_and_safety_buffer() -> None:
    model = SimpleNamespace(context_window_tokens=2048, model_key="gemini-embedding-001")
    price = SimpleNamespace(
        input_credits_per_million=Decimal("1000000"),
        cached_input_credits_per_million=None,
        cache_write_credits_per_million=None,
    )

    estimate = AICreditBillingService._estimate_embedding_operation_credits(
        "0123456789",
        cast(list[tuple[AIModelCatalog, AIModelPriceVersion]], [(model, price)]),
        policy_max_input_tokens=100,
    )

    # Ten UTF-8 bytes estimate to five input tokens, then apply the 20% buffer.
    assert estimate == 6


def test_embedding_reservation_estimate_rejects_input_over_policy_budget() -> None:
    model = SimpleNamespace(context_window_tokens=2048, model_key="gemini-embedding-001")
    price = SimpleNamespace(
        input_credits_per_million=Decimal("1000000"),
        cached_input_credits_per_million=None,
        cache_write_credits_per_million=None,
    )

    with pytest.raises(AppError, match="embedding input exceeds the configured task policy limit"):
        AICreditBillingService._estimate_embedding_operation_credits(
            "0123456789",
            cast(
                list[tuple[AIModelCatalog, AIModelPriceVersion]],
                [(model, price), (model, price)],
            ),
            policy_max_input_tokens=9,
        )


@pytest.mark.asyncio
async def test_wallet_billing_hold_blocks_ai_even_when_plan_billing_is_off(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = _db(monkeypatch, [_scalar_result(None), _scalar_result(True)])

    with pytest.raises(AppError, match="paused while a previous billing shortfall"):
        await AICreditBillingService(db).reserve(
            user_id=uuid.uuid4(),
            operation_id=uuid.uuid4(),
        )

    assert db.execute.await_count == 2
    db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_actual_usage_above_plan_operation_cap_requires_review(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id = uuid.uuid4()
    operation_id = uuid.uuid4()
    reservation = AICreditReservation(
        id=uuid.uuid4(),
        operation_id=operation_id,
        user_id=user_id,
        plan_key="free",
        reserved_credits=80,
        settled_credits=0,
        unpaid_credits=0,
        included_credits=50,
        purchased_credits=30,
        included_period_start=None,
        included_period_end=date.today() + timedelta(days=10),
        status="reserved",
        expires_at=datetime.now(UTC) + timedelta(minutes=10),
        created_at=datetime.now(UTC),
    )
    wallet = SimpleNamespace(
        user_id=user_id,
        balance_tokens=70,
        included_credits_remaining=10,
        billing_hold=False,
    )
    db = _db(
        monkeypatch,
        [
            _scalar_result(reservation),
            _scalar_result(_entitlement()),
            MagicMock(),
            _scalar_result(wallet),
        ],
    )

    result = await AICreditBillingService(db).settle(
        user_id=user_id,
        operation_id=operation_id,
        actual_credits=120,
    )

    assert result.status == "needs_review"
    assert result.settled_credits == 0
    assert wallet.balance_tokens == 70
    assert wallet.included_credits_remaining == 10
    assert wallet.billing_hold is True
    db.commit.assert_awaited_once()


@pytest.mark.parametrize(
    ("provider_cost", "input_tokens", "output_tokens", "event_policy_version"),
    [
        (Decimal("0.02"), 10, 10, "7"),
        (Decimal("0.005"), 101, 10, "7"),
        (Decimal("0.005"), 10, 51, "7"),
        (Decimal("0.005"), 10, 10, "6"),
    ],
)
@pytest.mark.asyncio
async def test_policy_budget_or_version_violation_requires_review(
    monkeypatch: pytest.MonkeyPatch,
    provider_cost: Decimal,
    input_tokens: int,
    output_tokens: int,
    event_policy_version: str,
) -> None:
    user_id = uuid.uuid4()
    operation_id = uuid.uuid4()
    reservation = AICreditReservation(
        id=uuid.uuid4(),
        operation_id=operation_id,
        user_id=user_id,
        plan_key="pro",
        reserved_credits=100,
        settled_credits=0,
        unpaid_credits=0,
        included_credits=100,
        purchased_credits=0,
        included_period_start=None,
        included_period_end=date.today() + timedelta(days=10),
        routing_policy_version="7",
        max_operation_cost_usd=Decimal("0.01"),
        max_operation_credits=100,
        max_input_tokens=100,
        max_output_tokens=50,
        status="reserved",
        expires_at=datetime.now(UTC) + timedelta(minutes=10),
        created_at=datetime.now(UTC),
    )
    event = SimpleNamespace(
        id=uuid.uuid4(),
        quoted_customer_charge_exact=Decimal("1.0000000000"),
        quoted_customer_charge_credits=1,
        provider_cost_usd=provider_cost,
        routing_policy_version=event_policy_version,
        input_tokens=input_tokens,
        cached_input_tokens=0,
        output_tokens=output_tokens,
        reasoning_tokens=0,
    )
    wallet = SimpleNamespace(
        user_id=user_id,
        balance_tokens=0,
        included_credits_remaining=0,
        billing_hold=False,
    )
    db = _db(
        monkeypatch,
        [
            _scalars_result([event]),
            _scalar_result(reservation),
            MagicMock(),
            _scalar_result(wallet),
        ],
    )

    result = await AICreditBillingService(db).settle_from_usage(
        user_id=user_id,
        operation_id=operation_id,
    )

    assert result.status == "needs_review"
    assert wallet.billing_hold is True
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_reservation_snapshots_task_policy_and_uses_its_lower_credit_cap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id = uuid.uuid4()
    operation_id = uuid.uuid4()
    model_id = uuid.uuid4()
    model = AIModelCatalog(
        id=model_id,
        provider_key="openai",
        model_key="gpt-5",
        display_name="GPT 5",
        supported_tasks=["chat"],
        enabled=True,
        routing_priority=10,
        metadata_={},
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    entitlement = PlanEntitlement(
        plan_key="pro",
        monthly_included_credits=500,
        max_operation_credits=100,
        enabled=True,
        billing_enabled=True,
    )
    policy = SimpleNamespace(
        primary_model_id=model_id,
        fallback_model_ids=[],
        allow_fallback=False,
        version=7,
        max_operation_cost_usd=Decimal("0.02"),
        max_operation_credits=50,
        max_input_tokens=1000,
        max_output_tokens=300,
    )
    price = SimpleNamespace(
        input_usd_per_million=Decimal("1.0"),
        output_usd_per_million=Decimal("2.0"),
        input_credits_per_million=Decimal("10000"),
        output_credits_per_million=Decimal("20000"),
    )
    wallet = SimpleNamespace(
        user_id=user_id,
        balance_tokens=100,
        included_credits_remaining=100,
        included_period_start=None,
        included_period_end=None,
        billing_hold=False,
    )
    db = _db(
        monkeypatch,
        [
            _scalar_result(None),
            _scalar_result(False),
            _scalar_result(entitlement),
            _scalar_result(policy),
            _scalars_result([model]),
            _scalar_result(model),
            _scalar_result(price),
            _scalar_result(None),
        ],
    )

    service = AICreditBillingService(db)
    monkeypatch.setattr(service, "_active_plan_key", AsyncMock(return_value="pro"))
    monkeypatch.setattr(service, "_wallet_for_update", AsyncMock(return_value=wallet))
    monkeypatch.setattr(
        "api.core.config.settings.ai_model_routing_enabled",
        True,
    )

    reservation = await service.reserve(
        user_id=user_id,
        operation_id=operation_id,
        task_type="chat",
        provider_models=[("openai", "gpt-5")],
    )

    assert reservation is not None
    assert reservation.reserved_credits == 50
    assert reservation.max_operation_credits == 50
    assert reservation.max_operation_cost_usd == Decimal("0.02")
    assert reservation.max_input_tokens == 1000
    assert reservation.max_output_tokens == 300
    assert reservation.routing_policy_version == "7"


@pytest.mark.asyncio
async def test_global_billing_flag_keeps_reservations_disabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = _db(monkeypatch, [])
    monkeypatch.setattr("api.core.config.settings.ai_billing_enabled", False)

    result = await AICreditBillingService(db).reserve(
        user_id=uuid.uuid4(),
        operation_id=uuid.uuid4(),
        task_type="chat",
        provider_models=[("openai", "gpt-5")],
    )

    assert result is None
    db.execute.assert_not_awaited()


@pytest.mark.asyncio
async def test_admin_can_release_reviewed_reservation_only_when_no_usage_exists(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id = uuid.uuid4()
    admin_id = uuid.uuid4()
    operation_id = uuid.uuid4()
    period_start = date.today().replace(day=1)
    period_end = date.today() + timedelta(days=10)
    reservation = AICreditReservation(
        id=uuid.uuid4(),
        operation_id=operation_id,
        user_id=user_id,
        plan_key="free",
        reserved_credits=50,
        settled_credits=0,
        unpaid_credits=0,
        included_credits=20,
        purchased_credits=30,
        included_period_start=period_start,
        included_period_end=period_end,
        status="needs_review",
        expires_at=datetime.now(UTC) - timedelta(minutes=30),
        created_at=datetime.now(UTC),
    )
    wallet = SimpleNamespace(
        user_id=user_id,
        balance_tokens=0,
        included_credits_remaining=0,
        included_period_start=period_start,
        included_period_end=period_end,
        billing_hold=True,
    )
    other_reviews = MagicMock()
    other_reviews.scalar_one.return_value = 0
    db = _db(
        monkeypatch,
        [
            _scalar_result(reservation),
            _scalar_result(None),
            MagicMock(),
            _scalar_result(wallet),
            other_reviews,
        ],
    )

    released = await AICreditBillingService(db).release_reviewed_unused(
        user_id=user_id,
        operation_id=operation_id,
        admin_actor_id=admin_id,
        reason="Verified provider request never started",
    )

    assert released.status == "released"
    assert wallet.balance_tokens == 30
    assert wallet.included_credits_remaining == 20
    assert wallet.billing_hold is False
    assert db.add.call_count == 3
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_admin_cannot_release_reservation_when_provider_usage_exists(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id = uuid.uuid4()
    operation_id = uuid.uuid4()
    reservation = AICreditReservation(
        id=uuid.uuid4(),
        operation_id=operation_id,
        user_id=user_id,
        plan_key="free",
        reserved_credits=50,
        settled_credits=0,
        unpaid_credits=0,
        included_credits=50,
        purchased_credits=0,
        included_period_start=None,
        included_period_end=date.today() + timedelta(days=10),
        status="needs_review",
        expires_at=datetime.now(UTC) - timedelta(minutes=30),
        created_at=datetime.now(UTC),
    )
    usage_event = SimpleNamespace(id=uuid.uuid4())
    db = _db(
        monkeypatch,
        [_scalar_result(reservation), _scalar_result(usage_event)],
    )

    with pytest.raises(ConflictError, match="Provider usage exists"):
        await AICreditBillingService(db).release_reviewed_unused(
            user_id=user_id,
            operation_id=operation_id,
            admin_actor_id=uuid.uuid4(),
            reason="Verified provider request never started",
        )

    db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_global_provider_spend_ceiling_counts_actual_and_reserved_costs() -> None:
    limit = SimpleNamespace(provider_key="*", monthly_limit_usd=Decimal("10.00"))
    db = AsyncMock()
    db.execute = AsyncMock(
        side_effect=[
            MagicMock(),
            _rows_result([limit]),
            MagicMock(),
            _rows_result([limit]),
            _one_result((Decimal("6.00"), Decimal("3.00"), 0)),
        ]
    )

    with pytest.raises(AppError, match="global monthly AI provider budget"):
        await AICreditBillingService(db)._enforce_provider_spend_limits(
            provider_keys=["gemini"],
            operation_cost_cap=Decimal("2.00"),
            now=datetime(2026, 12, 29, tzinfo=UTC),
        )

    assert db.execute.await_count == 5


@pytest.mark.asyncio
async def test_provider_spend_ceiling_counts_reserved_fallback_cost() -> None:
    limit = SimpleNamespace(provider_key="gemini", monthly_limit_usd=Decimal("5.00"))
    db = AsyncMock()
    db.execute = AsyncMock(
        side_effect=[
            MagicMock(),
            _rows_result([limit]),
            MagicMock(),
            _rows_result([limit]),
            _one_result((Decimal("2.00"), Decimal("2.50"), 0)),
        ]
    )

    with pytest.raises(AppError, match="monthly AI provider budget for gemini"):
        await AICreditBillingService(db)._enforce_provider_spend_limits(
            provider_keys=["gemini", "openai"],
            operation_cost_cap=Decimal("1.00"),
            now=datetime(2026, 12, 29, tzinfo=UTC),
        )

    assert db.execute.await_count == 5


@pytest.mark.asyncio
async def test_provider_spend_guard_fails_closed_without_operation_cost_cap() -> None:
    limit = SimpleNamespace(provider_key="*", monthly_limit_usd=Decimal("10.00"))
    db = AsyncMock()
    db.execute = AsyncMock(
        side_effect=[
            MagicMock(),
            _rows_result([limit]),
            MagicMock(),
            _rows_result([limit]),
        ]
    )

    with pytest.raises(AppError, match="no provider-cost reservation cap"):
        await AICreditBillingService(db)._enforce_provider_spend_limits(
            provider_keys=["gemini"],
            operation_cost_cap=None,
            now=datetime(2026, 12, 29, tzinfo=UTC),
        )

    assert db.execute.await_count == 4


@pytest.mark.asyncio
async def test_provider_spend_guard_blocks_unbounded_legacy_reservations() -> None:
    limit = SimpleNamespace(provider_key="*", monthly_limit_usd=Decimal("10.00"))
    db = AsyncMock()
    db.execute = AsyncMock(
        side_effect=[
            MagicMock(),
            _rows_result([limit]),
            MagicMock(),
            _rows_result([limit]),
            _one_result((Decimal("0"), Decimal("0"), 1)),
        ]
    )

    with pytest.raises(AppError, match="without provider-cost caps"):
        await AICreditBillingService(db)._enforce_provider_spend_limits(
            provider_keys=["gemini"],
            operation_cost_cap=Decimal("1.00"),
            now=datetime(2026, 12, 29, tzinfo=UTC),
        )


@pytest.mark.asyncio
async def test_monthly_credit_spend_cap_blocks_new_reservations(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id = uuid.uuid4()
    wallet = SimpleNamespace(
        user_id=user_id,
        balance_tokens=100,
        included_credits_remaining=100,
        included_period_start=date(2026, 12, 1),
        included_period_end=date(2027, 1, 1),
        billing_hold=False,
    )
    model = AIModelCatalog(
        id=uuid.uuid4(),
        provider_key="gemini",
        model_key="gemini-2.5-flash",
        display_name="Gemini Flash",
        supported_tasks=["chat"],
        capabilities={},
        enabled=True,
        routing_priority=100,
        metadata_={},
    )
    price = SimpleNamespace(
        input_usd_per_million=Decimal("1.0"),
        output_usd_per_million=Decimal("2.0"),
        input_credits_per_million=Decimal("10"),
        output_credits_per_million=Decimal("20"),
    )
    db = _db(
        monkeypatch,
        [
            _scalar_result(None),
            _scalar_result(False),
            _scalar_result(None),
            _scalar_result(_entitlement(monthly_credit_spend_cap=50)),
            _scalar_result(model),
            _scalar_result(price),
            MagicMock(),
            _scalar_result(wallet),
            _scalar_result(None),
            MagicMock(),  # shared spend-guard sentinel lock
            _rows_result([]),  # no global or provider spend ceilings configured
            _scalar_result(45),
        ],
    )

    with pytest.raises(AppError, match="monthly AI credit spending limit"):
        await AICreditBillingService(db).reserve(
            user_id=user_id,
            operation_id=uuid.uuid4(),
            requested_credits=10,
            task_type="chat",
            provider_key="gemini",
            model_key="gemini-2.5-flash",
        )

    db.rollback.assert_awaited_once()
    db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_monthly_credit_spend_cap_holds_settlement_overrun(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id = uuid.uuid4()
    operation_id = uuid.uuid4()
    reservation = AICreditReservation(
        id=uuid.uuid4(),
        operation_id=operation_id,
        user_id=user_id,
        plan_key="free",
        reserved_credits=10,
        settled_credits=0,
        unpaid_credits=0,
        included_credits=10,
        purchased_credits=0,
        monthly_credit_spend_cap=50,
        status="reserved",
        expires_at=datetime.now(UTC) + timedelta(minutes=10),
        created_at=datetime.now(UTC),
    )
    wallet = SimpleNamespace(
        user_id=user_id,
        balance_tokens=100,
        included_credits_remaining=40,
        included_period_start=date(2026, 12, 1),
        included_period_end=date(2027, 1, 1),
        billing_hold=False,
    )
    db = _db(
        monkeypatch,
        [
            _scalar_result(reservation),
            _scalar_result(_entitlement()),
            MagicMock(),
            _scalar_result(wallet),
            _scalar_result(45),
        ],
    )

    result = await AICreditBillingService(db).settle(
        user_id=user_id,
        operation_id=operation_id,
        actual_credits=10,
    )

    assert result.status == "needs_review"
    assert result.settled_credits == 0
    assert wallet.billing_hold is True
    db.commit.assert_awaited_once()
