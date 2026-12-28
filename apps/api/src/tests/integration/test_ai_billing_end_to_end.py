"""PostgreSQL end-to-end coverage for AI credit reservation, settlement and invoicing."""

from __future__ import annotations

import os
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from api.core.errors import AppError
from api.db.models.ai_billing import (
    AICreditReservation,
    AIModelCatalog,
    AIModelPriceVersion,
    AIProviderInvoice,
    AIUsageEvent,
    PlanEntitlement,
)
from api.db.models.commerce import Subscription, WalletAccount, WalletLedgerEntry
from api.db.models.identity import User, UserRole
from api.db.session import set_rls_user_context
from api.schemas.ai_billing import AIProviderInvoiceImportRequest
from api.services.ai_credit_billing_service import AICreditBillingService
from api.services.ai_provider_invoice_service import AIProviderInvoiceService


def _integration_database_url() -> str | None:
    if os.getenv("RUN_AI_BILLING_E2E_INTEGRATION") != "1":
        return None
    return os.getenv("INTEGRATION_DATABASE_URL")


@pytest.mark.asyncio
async def test_learner_ai_operation_reserves_settles_and_reconciles_invoice(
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
    admin_id = uuid.uuid4()
    learner_id = uuid.uuid4()
    operation_id = uuid.uuid4()
    model_id = uuid.uuid4()
    price_id = uuid.uuid4()
    model_key = f"billing-e2e-{uuid.uuid4().hex[:12]}"
    invoice_reference = f"INV-E2E-{uuid.uuid4().hex}"
    plan_key = f"billing-e2e-{uuid.uuid4().hex[:10]}"
    now = datetime.now(UTC)
    period_day = now.date()

    try:
        async with AsyncSession(engine, expire_on_commit=False) as setup_session:
            setup_session.add_all(
                [
                    User(id=admin_id, email=f"{admin_id}@billing-e2e.test", status="active"),
                    User(id=learner_id, email=f"{learner_id}@billing-e2e.test", status="active"),
                    UserRole(id=uuid.uuid4(), user_id=admin_id, role_key="admin"),
                ]
            )
            await setup_session.commit()
            setup_session.add_all(
                [
                    PlanEntitlement(
                        plan_key=plan_key,
                        monthly_included_credits=500,
                        max_operation_credits=500,
                        monthly_credit_spend_cap=600,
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
                        id=model_id,
                        provider_key="openai",
                        model_key=model_key,
                        display_name="Billing E2E model",
                        supported_tasks=["chat"],
                        capabilities={},
                        context_window_tokens=32768,
                        max_output_tokens=64,
                        enabled=True,
                        routing_priority=10,
                        metadata_={"integration_test": True},
                    ),
                ]
            )
            await setup_session.commit()
            setup_session.add_all(
                [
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
                        created_by=admin_id,
                        created_at=now,
                    ),
                ]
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
                provider_key="openai",
                model_key=model_key,
                provider_models=[("openai", model_key)],
                prompt_text="Synthetic integration prompt for bounded reservation.",
                max_tool_steps=1,
            )
            if reservation is None:
                pytest.fail("The billing-enabled learner plan did not create a reservation.")
            assert reservation.status == "reserved"
            assert 0 < reservation.reserved_credits < 500
            assert reservation.max_operation_credits == 500
            assert reservation.monthly_credit_spend_cap == 600
            assert reservation.included_credits == reservation.reserved_credits
            assert reservation.purchased_credits == 0

            # Reservation commits its own transaction; restore transaction-local RLS context.
            await set_rls_user_context(learner_session, learner_id)
            learner_session.add(
                AIUsageEvent(
                    id=uuid.uuid4(),
                    operation_id=operation_id,
                    provider_call_index=0,
                    user_id=learner_id,
                    billing_scope="user",
                    request_id=f"billing-e2e-{uuid.uuid4().hex}",
                    task_type="chat",
                    provider_key="openai",
                    model_key=model_key,
                    status="completed",
                    usage_source="provider",
                    input_tokens=100,
                    output_tokens=50,
                    total_tokens=150,
                    modality_usage={},
                    provider_usage={"integration_test": True},
                    provider_cost_usd=Decimal("0.25"),
                    quoted_customer_charge_credits=125,
                    quoted_customer_charge_exact=Decimal("125"),
                    price_version_id=price_id,
                    routing_policy_version=None,
                    created_at=now,
                )
            )
            await learner_session.commit()

            settled = await billing.settle_from_usage(
                user_id=learner_id,
                operation_id=operation_id,
            )
            assert settled.status == "settled"
            assert settled.settled_credits == 125

            # Settlement commits its own transaction; restore RLS context for verification reads.
            await set_rls_user_context(learner_session, learner_id)
            wallet_result = await learner_session.execute(
                select(WalletAccount).where(WalletAccount.user_id == learner_id)
            )
            wallet = wallet_result.scalar_one()
            ledger_result = await learner_session.execute(
                select(WalletLedgerEntry).where(
                    WalletLedgerEntry.user_id == learner_id,
                    WalletLedgerEntry.ai_credit_reservation_id == reservation.id,
                )
            )
            ledger_entries = list(ledger_result.scalars().all())
            assert wallet.included_credits_remaining == 375
            assert wallet.balance_tokens == 0
            assert wallet.billing_hold is False
            assert sum(entry.delta_tokens for entry in ledger_entries) == -125

            reservation_result = await learner_session.execute(
                select(AICreditReservation).where(AICreditReservation.operation_id == operation_id)
            )
            assert reservation_result.scalar_one().status == "settled"

            # The 125-credit settlement is now counted against the 600-credit monthly cap.
            # A further 476-credit reservation would exceed that cap and must be rejected.
            with pytest.raises(AppError, match="monthly AI credit spending limit"):
                await billing.reserve(
                    user_id=learner_id,
                    operation_id=uuid.uuid4(),
                    requested_credits=476,
                    task_type="chat",
                    provider_key="openai",
                    model_key=model_key,
                    provider_models=[("openai", model_key)],
                )

        payload = AIProviderInvoiceImportRequest.model_validate(
            {
                "provider_key": "openai",
                "invoice_reference": invoice_reference,
                "period_start": period_day,
                "period_end": period_day,
                "lines": [{"model_key": model_key, "reported_cost_usd": "0.25"}],
            }
        )
        async with AsyncSession(engine, expire_on_commit=False) as admin_session:
            await admin_session.execute(text("SET ROLE gilani_runtime"))
            await set_rls_user_context(admin_session, admin_id)
            invoice = await AIProviderInvoiceService(admin_session).import_invoice(
                payload,
                admin_actor_id=admin_id,
            )
            report = await AIProviderInvoiceService(admin_session).reconcile_invoice(invoice.id)
            assert report.status == "matched"
            assert report.metered_total_usd == Decimal("0.25")
            assert report.lines[0].variance_usd == Decimal("0")

        async with AsyncSession(engine, expire_on_commit=False) as learner_session:
            await learner_session.execute(text("SET ROLE gilani_runtime"))
            await set_rls_user_context(learner_session, learner_id)
            visible_invoices = (
                (await learner_session.execute(select(AIProviderInvoice))).scalars().all()
            )
            assert visible_invoices == []
    finally:
        async with AsyncSession(engine, expire_on_commit=False) as cleanup_session:
            await cleanup_session.execute(
                update(AIModelCatalog).where(AIModelCatalog.id == model_id).values(enabled=False)
            )
            await cleanup_session.commit()
        await engine.dispose()
