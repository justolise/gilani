"""Unit tests for AI credit reservation and settlement invariants."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from api.core.errors import AppError
from api.db.models.ai_billing import AICreditReservation, AIModelCatalog, PlanEntitlement
from api.services.ai_credit_billing_service import AICreditBillingService


def _scalar_result(value):
    result = MagicMock()
    result.scalar_one_or_none.return_value = value
    return result


def _scalars_result(values):
    result = MagicMock()
    result.scalars.return_value.all.return_value = values
    return result


def _db(monkeypatch: pytest.MonkeyPatch, results: list[object]):
    session = AsyncMock()
    session.execute = AsyncMock(side_effect=results)
    session.add = MagicMock()
    session.flush = AsyncMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    monkeypatch.setattr("api.db.session.set_rls_user_context", AsyncMock())
    return session


def _entitlement(*, billing_enabled: bool = True) -> PlanEntitlement:
    return PlanEntitlement(
        plan_key="free",
        monthly_included_credits=50,
        max_operation_credits=100,
        enabled=True,
        billing_enabled=billing_enabled,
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
