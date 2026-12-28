"""PostgreSQL integration coverage for atomic AI credit reservations."""

from __future__ import annotations

import os
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from api.db.models.ai_billing import AIUsageEvent, PlanEntitlement
from api.db.models.commerce import Subscription, WalletAccount, WalletLedgerEntry
from api.db.models.identity import User
from api.db.session import set_rls_user_context
from api.services.ai_credit_service import AICreditService

pytestmark = pytest.mark.integration


def _database_url() -> str | None:
    url = os.getenv("INTEGRATION_DATABASE_URL")
    if url and url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+asyncpg://", 1)
    return url


@pytest.mark.asyncio
async def test_reserve_settle_and_release_are_atomic_and_idempotent() -> None:
    database_url = _database_url()
    if not database_url:
        pytest.skip("No INTEGRATION_DATABASE_URL configured.")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    user_id = uuid.uuid4()
    operation_id = uuid.uuid4()
    release_operation_id = uuid.uuid4()
    plan_key = f"billing_test_{uuid.uuid4().hex}"
    today = datetime.now(UTC).date()
    period_start = today.replace(day=1)
    next_month_year = today.year + (1 if today.month == 12 else 0)
    next_month = 1 if today.month == 12 else today.month + 1
    period_end = date(next_month_year, next_month, 1)

    try:
        async with AsyncSession(engine, expire_on_commit=False) as setup:
            setup.add(User(id=user_id, email=f"{user_id}@billing.test", status="active"))
            await setup.flush()
            setup.add_all(
                [
                    PlanEntitlement(
                        plan_key=plan_key,
                        monthly_included_credits=100,
                        max_operation_credits=1000,
                        enabled=True,
                    ),
                    Subscription(
                        id=uuid.uuid4(),
                        user_id=user_id,
                        plan_key=plan_key,
                        status="active",
                    ),
                    WalletAccount(
                        user_id=user_id,
                        balance_tokens=500,
                        included_credits_remaining=100,
                        included_period_start=period_start,
                        included_period_end=period_end,
                    ),
                ]
            )
            await setup.commit()

        async with AsyncSession(engine, expire_on_commit=False) as session:
            await session.execute(text("SET LOCAL ROLE gilani_runtime"))
            await set_rls_user_context(session, user_id)
            service = AICreditService(session)
            reservation = await service.reserve(
                user_id=user_id,
                operation_id=operation_id,
                estimated_credits=200,
            )
            assert reservation.included_credits == 100
            assert reservation.purchased_credits == 100
            await session.commit()

        async with AsyncSession(engine, expire_on_commit=False) as session:
            await session.execute(text("SET LOCAL ROLE gilani_runtime"))
            await set_rls_user_context(session, user_id)
            session.add(
                AIUsageEvent(
                    id=uuid.uuid4(),
                    operation_id=operation_id,
                    provider_call_index=0,
                    user_id=user_id,
                    billing_scope="user",
                    task_type="chat",
                    provider_key="openai",
                    model_key="test-model",
                    status="completed",
                    usage_source="provider",
                    input_tokens=100,
                    output_tokens=50,
                    total_tokens=150,
                    quoted_customer_charge_credits=75,
                    quoted_customer_charge_credits_exact=Decimal("74.4"),
                    created_at=datetime.now(UTC),
                )
            )
            session.add(
                AIUsageEvent(
                    id=uuid.uuid4(),
                    operation_id=operation_id,
                    provider_call_index=1,
                    user_id=user_id,
                    billing_scope="user",
                    task_type="chat",
                    provider_key="openai",
                    model_key="test-model",
                    status="completed",
                    usage_source="provider",
                    input_tokens=1,
                    output_tokens=0,
                    total_tokens=1,
                    quoted_customer_charge_credits=1,
                    quoted_customer_charge_credits_exact=Decimal("0.4"),
                    created_at=datetime.now(UTC),
                )
            )
            await session.commit()

        async with AsyncSession(engine, expire_on_commit=False) as session:
            await session.execute(text("SET LOCAL ROLE gilani_runtime"))
            await set_rls_user_context(session, user_id)
            service = AICreditService(session)
            settled = await service.settle(user_id=user_id, operation_id=operation_id)
            assert settled.status == "settled"
            assert settled.settled_credits == 75
            # A repeated settlement is a read-only idempotent result.
            repeated = await service.settle(user_id=user_id, operation_id=operation_id)
            assert repeated.id == settled.id
            await session.commit()

        async with AsyncSession(engine, expire_on_commit=False) as session:
            await session.execute(text("SET LOCAL ROLE gilani_runtime"))
            await set_rls_user_context(session, user_id)
            wallet = (
                await session.execute(select(WalletAccount).where(WalletAccount.user_id == user_id))
            ).scalar_one()
            ledger = (
                (
                    await session.execute(
                        select(WalletLedgerEntry).where(WalletLedgerEntry.user_id == user_id)
                    )
                )
                .scalars()
                .all()
            )
            assert wallet.balance_tokens == 500
            assert wallet.included_credits_remaining == 25
            assert sum(entry.delta_tokens for entry in ledger) == 0
            assert len(ledger) == 2
            await session.commit()

        async with AsyncSession(engine, expire_on_commit=False) as session:
            await session.execute(text("SET LOCAL ROLE gilani_runtime"))
            await set_rls_user_context(session, user_id)
            service = AICreditService(session)
            released = await service.reserve(
                user_id=user_id,
                operation_id=release_operation_id,
                estimated_credits=20,
            )
            assert released.included_credits == 20
            await session.commit()

        async with AsyncSession(engine, expire_on_commit=False) as session:
            await session.execute(text("SET LOCAL ROLE gilani_runtime"))
            await set_rls_user_context(session, user_id)
            service = AICreditService(session)
            released = await service.release(
                user_id=user_id,
                operation_id=release_operation_id,
            )
            assert released.status == "released"
            repeated = await service.release(user_id=user_id, operation_id=release_operation_id)
            assert repeated.id == released.id
            await session.commit()

    finally:
        async with AsyncSession(engine, expire_on_commit=False) as cleanup:
            await cleanup.execute(
                text(
                    "ALTER TABLE commerce.wallet_ledger_entries "
                    "DISABLE TRIGGER wallet_ledger_entries_immutable"
                )
            )
            await cleanup.execute(
                text(
                    "ALTER TABLE commerce.ai_usage_events DISABLE TRIGGER ai_usage_events_immutable"
                )
            )
            await cleanup.execute(
                text("DELETE FROM commerce.wallet_ledger_entries WHERE user_id = :user_id"),
                {"user_id": user_id},
            )
            await cleanup.execute(
                text("DELETE FROM commerce.ai_usage_events WHERE user_id = :user_id"),
                {"user_id": user_id},
            )
            await cleanup.execute(
                text("DELETE FROM commerce.ai_credit_reservations WHERE user_id = :user_id"),
                {"user_id": user_id},
            )
            await cleanup.execute(
                text("DELETE FROM commerce.wallet_accounts WHERE user_id = :user_id"),
                {"user_id": user_id},
            )
            await cleanup.execute(
                text("DELETE FROM commerce.subscriptions WHERE user_id = :user_id"),
                {"user_id": user_id},
            )
            await cleanup.execute(
                text("DELETE FROM commerce.plan_entitlements WHERE plan_key = :plan_key"),
                {"plan_key": plan_key},
            )
            await cleanup.execute(
                text("DELETE FROM identity.users WHERE id = :user_id"),
                {"user_id": user_id},
            )
            await cleanup.execute(
                text(
                    "ALTER TABLE commerce.ai_usage_events ENABLE TRIGGER ai_usage_events_immutable"
                )
            )
            await cleanup.execute(
                text(
                    "ALTER TABLE commerce.wallet_ledger_entries "
                    "ENABLE TRIGGER wallet_ledger_entries_immutable"
                )
            )
            await cleanup.commit()
        await engine.dispose()
