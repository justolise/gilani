"""PostgreSQL billing coverage for failed fallback attempts and partial stream usage."""

from __future__ import annotations

import os
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import delete, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from api.db.models.ai_billing import (
    AICreditReservation,
    AIModelCatalog,
    AIModelPriceVersion,
    AITaskRoutingPolicy,
    AIUsageEvent,
    PlanEntitlement,
)
from api.db.models.commerce import Subscription, WalletAccount, WalletLedgerEntry
from api.db.models.identity import User
from api.db.session import set_rls_user_context
from api.services.ai_credit_billing_service import AICreditBillingService
from api.services.ai_usage_service import AIUsageService


def _integration_database_url() -> str | None:
    if os.getenv("RUN_AI_BILLING_E2E_INTEGRATION") != "1":
        return None
    return os.getenv("INTEGRATION_DATABASE_URL")


@pytest.mark.asyncio
async def test_failed_primary_and_partial_fallback_settle_only_measured_usage(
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
        True,
    )
    engine = create_async_engine(database_url, pool_pre_ping=True)
    admin_id = uuid.uuid4()
    learner_id = uuid.uuid4()
    primary_model_id = uuid.uuid4()
    fallback_model_id = uuid.uuid4()
    primary_price_id = uuid.uuid4()
    fallback_price_id = uuid.uuid4()
    policy_id = uuid.uuid4()
    operation_id = uuid.uuid4()
    primary_model_key = f"fallback-primary-{uuid.uuid4().hex[:12]}"
    fallback_model_key = f"fallback-gemini-{uuid.uuid4().hex[:12]}"
    plan_key = f"fallback-e2e-{uuid.uuid4().hex[:10]}"
    now = datetime.now(UTC)

    try:
        async with AsyncSession(engine, expire_on_commit=False) as setup_session:
            setup_session.add_all(
                [
                    User(
                        id=admin_id,
                        email=f"{admin_id}@billing-fallback.test",
                        status="active",
                    ),
                    User(
                        id=learner_id,
                        email=f"{learner_id}@billing-fallback.test",
                        status="active",
                    ),
                ]
            )
            await setup_session.commit()
            setup_session.add_all(
                [
                    PlanEntitlement(
                        plan_key=plan_key,
                        monthly_included_credits=2000,
                        max_operation_credits=1000,
                        monthly_credit_spend_cap=2000,
                        enabled=True,
                        billing_enabled=True,
                        updated_by=admin_id,
                    ),
                    Subscription(
                        id=uuid.uuid4(),
                        user_id=learner_id,
                        plan_key=plan_key,
                        status="active",
                        expires_at=now + timedelta(days=1),
                    ),
                    AIModelCatalog(
                        id=primary_model_id,
                        provider_key="openai",
                        model_key=primary_model_key,
                        display_name="Fallback primary integration model",
                        supported_tasks=["chat"],
                        capabilities={},
                        context_window_tokens=32768,
                        max_output_tokens=512,
                        enabled=True,
                        routing_priority=10,
                        metadata_={"integration_test": True},
                    ),
                    AIModelCatalog(
                        id=fallback_model_id,
                        provider_key="gemini",
                        model_key=fallback_model_key,
                        display_name="Fallback secondary integration model",
                        supported_tasks=["chat"],
                        capabilities={},
                        context_window_tokens=32768,
                        max_output_tokens=512,
                        enabled=True,
                        routing_priority=20,
                        metadata_={"integration_test": True},
                    ),
                ]
            )
            await setup_session.commit()
            setup_session.add_all(
                [
                    AIModelPriceVersion(
                        id=primary_price_id,
                        model_id=primary_model_id,
                        version=1,
                        currency="USD",
                        input_usd_per_million=Decimal("1"),
                        output_usd_per_million=Decimal("2"),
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
                        source_reference="https://provider.example/openai-pricing",
                        created_by=admin_id,
                        created_at=now,
                    ),
                    AIModelPriceVersion(
                        id=fallback_price_id,
                        model_id=fallback_model_id,
                        version=1,
                        currency="USD",
                        input_usd_per_million=Decimal("1"),
                        output_usd_per_million=Decimal("2"),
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
                        source_reference="https://provider.example/gemini-pricing",
                        created_by=admin_id,
                        created_at=now,
                    ),
                ]
            )
            await setup_session.commit()
            setup_session.add(
                AITaskRoutingPolicy(
                    id=policy_id,
                    task_type="chat",
                    plan_key=plan_key,
                    primary_model_id=primary_model_id,
                    fallback_model_ids=[str(fallback_model_id)],
                    allow_fallback=True,
                    max_input_tokens=2048,
                    max_output_tokens=1024,
                    max_operation_cost_usd=Decimal("0.5"),
                    max_operation_credits=1000,
                    version=1,
                    enabled=True,
                    created_by=admin_id,
                    updated_by=admin_id,
                )
            )
            await setup_session.commit()

        async with AsyncSession(engine, expire_on_commit=False) as learner_session:
            await learner_session.execute(text("SET ROLE gilani_runtime"))
            await set_rls_user_context(learner_session, learner_id)
            billing = AICreditBillingService(learner_session)
            reservation = await billing.reserve(
                user_id=learner_id,
                operation_id=operation_id,
                task_type="chat",
                provider_models=[
                    ("openai", primary_model_key),
                    ("gemini", fallback_model_key),
                ],
                prompt_text="Explain one short concept with a concise answer.",
                max_tool_steps=1,
            )
            if reservation is None:
                pytest.fail("The billing-enabled fallback operation did not reserve credits.")
            assert reservation.status == "reserved"
            assert reservation.routing_policy_version == "1"

            await set_rls_user_context(learner_session, learner_id)
            usage = AIUsageService(learner_session)
            failed_primary = await usage.record_provider_call(
                operation_id=operation_id,
                provider_call_index=0,
                user_id=learner_id,
                task_type="chat",
                provider_key="openai",
                model_key=primary_model_key,
                raw_usage={
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "total_tokens": 0,
                },
                status="failed",
                error_code="PROVIDER_UNAVAILABLE",
                routing_policy_version="1",
                request_id=f"fallback-failed-{uuid.uuid4().hex}",
            )
            partial_fallback = await usage.record_provider_call(
                operation_id=operation_id,
                provider_call_index=1,
                user_id=learner_id,
                task_type="chat",
                provider_key="gemini",
                model_key=fallback_model_key,
                raw_usage={
                    "prompt_token_count": 100,
                    "candidates_token_count": 20,
                    "total_token_count": 120,
                },
                status="partial",
                latency_ms=250,
                routing_policy_version="1",
                request_id=f"fallback-partial-{uuid.uuid4().hex}",
            )
            await learner_session.commit()

            settled = await billing.settle_from_usage(
                user_id=learner_id,
                operation_id=operation_id,
            )
            assert settled.status == "settled"
            assert settled.settled_credits == 110
            assert failed_primary.status == "failed"
            assert failed_primary.quoted_customer_charge_credits == 0
            assert failed_primary.quoted_customer_charge_exact == Decimal("0")
            assert failed_primary.provider_cost_usd == Decimal("0")
            assert partial_fallback.status == "partial"
            assert partial_fallback.quoted_customer_charge_credits == 110

            await set_rls_user_context(learner_session, learner_id)
            event_result = await learner_session.execute(
                select(AIUsageEvent)
                .where(AIUsageEvent.operation_id == operation_id)
                .order_by(AIUsageEvent.provider_call_index)
            )
            events = list(event_result.scalars().all())
            assert len(events) == 2
            assert [event.status for event in events] == ["failed", "partial"]
            assert [event.provider_key for event in events] == ["openai", "gemini"]

            reservation_result = await learner_session.execute(
                select(AICreditReservation).where(AICreditReservation.operation_id == operation_id)
            )
            persisted_reservation = reservation_result.scalar_one()
            ledger_result = await learner_session.execute(
                select(WalletLedgerEntry).where(
                    WalletLedgerEntry.user_id == learner_id,
                    WalletLedgerEntry.ai_credit_reservation_id == reservation.id,
                )
            )
            ledger_entries = list(ledger_result.scalars().all())
            wallet_result = await learner_session.execute(
                select(WalletAccount).where(WalletAccount.user_id == learner_id)
            )
            wallet = wallet_result.scalar_one()
            assert persisted_reservation.status == "settled"
            assert sum(entry.delta_tokens for entry in ledger_entries) == -110
            assert wallet.included_credits_remaining == 1890
    finally:
        async with AsyncSession(engine, expire_on_commit=False) as cleanup_session:
            await cleanup_session.execute(text("RESET ROLE"))
            await cleanup_session.execute(
                delete(AITaskRoutingPolicy).where(AITaskRoutingPolicy.id == policy_id)
            )
            await cleanup_session.execute(
                update(AIModelCatalog)
                .where(AIModelCatalog.id.in_([primary_model_id, fallback_model_id]))
                .values(enabled=False)
            )
            await cleanup_session.commit()
        await engine.dispose()
