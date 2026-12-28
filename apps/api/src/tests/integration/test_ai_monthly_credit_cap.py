"""PostgreSQL integration coverage for concurrent monthly AI credit caps."""

from __future__ import annotations

import asyncio
import os
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from api.core.errors import AppError
from api.db.models.ai_billing import (
    AICreditReservation,
    AIModelCatalog,
    AIModelPriceVersion,
    PlanEntitlement,
)
from api.db.models.commerce import (
    Subscription,
    WalletAccount,
    WalletLedgerEntry,
)
from api.db.models.identity import User
from api.db.session import set_rls_user_context
from api.services.ai_credit_billing_service import AICreditBillingService


def _integration_database_url() -> str | None:
    if os.getenv("RUN_AI_MONTHLY_CAP_INTEGRATION") != "1":
        return None
    return os.getenv("INTEGRATION_DATABASE_URL")


@pytest.mark.asyncio
async def test_concurrent_reservations_cannot_exceed_monthly_credit_cap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    database_url = _integration_database_url()
    if not database_url:
        pytest.skip("INTEGRATION_DATABASE_URL is not configured.")

    monkeypatch.setattr(
        "api.services.ai_credit_billing_service.settings.ai_billing_enabled",
        True,
    )
    monkeypatch.setattr(
        "api.services.ai_credit_billing_service.settings.ai_model_routing_enabled",
        False,
    )
    engine = create_async_engine(database_url, pool_pre_ping=True)
    learner_id = uuid.uuid4()
    model_id = uuid.uuid4()
    price_id = uuid.uuid4()
    model_key = f"monthly-cap-{uuid.uuid4().hex[:12]}"
    plan_key = f"monthly-cap-{uuid.uuid4().hex[:10]}"
    operation_ids = [uuid.uuid4(), uuid.uuid4()]
    now = datetime.now(UTC)

    try:
        async with AsyncSession(engine, expire_on_commit=False) as setup_session:
            setup_session.add(
                User(
                    id=learner_id,
                    email=f"{learner_id}@monthly-cap.test",
                    status="active",
                )
            )
            await setup_session.commit()
            setup_session.add_all(
                [
                    PlanEntitlement(
                        plan_key=plan_key,
                        monthly_included_credits=500,
                        max_operation_credits=300,
                        monthly_credit_spend_cap=500,
                        enabled=True,
                        billing_enabled=True,
                    ),
                    Subscription(
                        id=uuid.uuid4(),
                        user_id=learner_id,
                        plan_key=plan_key,
                        status="active",
                        expires_at=now + timedelta(days=1),
                    ),
                    WalletAccount(
                        user_id=learner_id,
                        balance_tokens=0,
                        included_credits_remaining=0,
                        billing_hold=False,
                    ),
                    AIModelCatalog(
                        id=model_id,
                        provider_key="openai",
                        model_key=model_key,
                        display_name="Monthly cap integration model",
                        supported_tasks=["chat"],
                        capabilities={},
                        context_window_tokens=32768,
                        max_output_tokens=4096,
                        enabled=True,
                        routing_priority=10,
                        metadata_={"integration_test": True},
                    ),
                ]
            )
            await setup_session.commit()
            setup_session.add(
                AIModelPriceVersion(
                    id=price_id,
                    model_id=model_id,
                    version=1,
                    currency="USD",
                    input_usd_per_million=Decimal("1000.00"),
                    output_usd_per_million=Decimal("3000.00"),
                    cached_input_usd_per_million=Decimal("0"),
                    reasoning_usd_per_million=Decimal("0"),
                    cache_write_usd_per_million=Decimal("0"),
                    input_credits_per_million=Decimal("1000000"),
                    output_credits_per_million=Decimal("500000"),
                    cached_input_credits_per_million=Decimal("0"),
                    reasoning_credits_per_million=Decimal("0"),
                    cache_write_credits_per_million=Decimal("0"),
                    effective_from=now - timedelta(days=1),
                    effective_to=None,
                    source_reference="https://provider.example/pricing",
                    created_at=now,
                )
            )
            await setup_session.commit()

        async def reserve(operation_id: uuid.UUID) -> AICreditReservation:
            async with AsyncSession(engine, expire_on_commit=False) as session:
                await session.execute(text("SET ROLE gilani_runtime"))
                await set_rls_user_context(session, learner_id)
                reservation = await AICreditBillingService(session).reserve(
                    user_id=learner_id,
                    operation_id=operation_id,
                    requested_credits=300,
                    task_type="chat",
                    provider_key="openai",
                    model_key=model_key,
                    provider_models=[("openai", model_key)],
                )
                if reservation is None:
                    raise AssertionError("Billing-enabled plan did not create a reservation.")
                return reservation

        results = await asyncio.gather(
            *(reserve(operation_id) for operation_id in operation_ids),
            return_exceptions=True,
        )
        reservations = [result for result in results if isinstance(result, AICreditReservation)]
        errors = [result for result in results if isinstance(result, AppError)]

        assert len(reservations) == 1
        assert len(errors) == 1
        assert errors[0].code == "AI_MONTHLY_CREDIT_LIMIT"
        assert reservations[0].reserved_credits == 300

        async with AsyncSession(engine, expire_on_commit=False) as verify_session:
            await verify_session.execute(text("SET ROLE gilani_runtime"))
            await set_rls_user_context(verify_session, learner_id)
            result = await verify_session.execute(
                select(AICreditReservation).where(
                    AICreditReservation.user_id == learner_id,
                    AICreditReservation.status == "reserved",
                )
            )
            persisted = list(result.scalars().all())
            assert len(persisted) == 1
            assert sum(item.reserved_credits for item in persisted) == 300
    finally:
        async with AsyncSession(engine, expire_on_commit=False) as cleanup_session:
            await cleanup_session.execute(
                delete(WalletLedgerEntry).where(WalletLedgerEntry.user_id == learner_id)
            )
            await cleanup_session.execute(
                delete(AICreditReservation).where(AICreditReservation.user_id == learner_id)
            )
            await cleanup_session.execute(
                delete(WalletAccount).where(WalletAccount.user_id == learner_id)
            )
            await cleanup_session.execute(
                delete(Subscription).where(Subscription.user_id == learner_id)
            )
            await cleanup_session.execute(
                delete(PlanEntitlement).where(PlanEntitlement.plan_key == plan_key)
            )
            await cleanup_session.execute(
                delete(AIModelPriceVersion).where(AIModelPriceVersion.id == price_id)
            )
            await cleanup_session.execute(
                delete(AIModelCatalog).where(AIModelCatalog.id == model_id)
            )
            await cleanup_session.execute(delete(User).where(User.id == learner_id))
            await cleanup_session.commit()
        await engine.dispose()
