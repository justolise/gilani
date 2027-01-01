"""PostgreSQL end-to-end coverage for AI credit reservation, settlement and invoicing."""

from __future__ import annotations

import os
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import delete, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from api.core.errors import AppError
from api.db.models.ai_billing import (
    AICreditReservation,
    AIModelCatalog,
    AIModelPriceVersion,
    AIProviderInvoice,
    AIProviderSpendLimit,
    AITaskRoutingPolicy,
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
    monkeypatch.setattr(
        "api.core.config.settings.embedding_api_key",
        "synthetic-embedding-key",
    )
    engine = create_async_engine(database_url, pool_pre_ping=True)
    admin_id = uuid.uuid4()
    learner_id = uuid.uuid4()
    operation_id = uuid.uuid4()
    model_id = uuid.uuid4()
    price_id = uuid.uuid4()
    embedding_model_id = uuid.uuid4()
    embedding_price_id = uuid.uuid4()
    embedding_model_key = f"billing-embedding-e2e-{uuid.uuid4().hex[:12]}"
    embedding_operation_id = uuid.uuid4()
    embedding_policy_id = uuid.uuid4()
    chat_policy_id = uuid.uuid4()
    other_learner_id = uuid.uuid4()
    other_operation_id = uuid.uuid4()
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
                    AIModelCatalog(
                        id=embedding_model_id,
                        provider_key="gemini",
                        model_key=embedding_model_key,
                        display_name="Billing E2E embedding model",
                        supported_tasks=["note_embedding"],
                        capabilities={"embedding_dimensions": 768},
                        context_window_tokens=2048,
                        max_output_tokens=None,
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
                    AIModelPriceVersion(
                        id=embedding_price_id,
                        model_id=embedding_model_id,
                        version=1,
                        currency="USD",
                        input_usd_per_million=Decimal("1000.00"),
                        output_usd_per_million=Decimal("0"),
                        cached_input_usd_per_million=Decimal("0"),
                        reasoning_usd_per_million=Decimal("0"),
                        cache_write_usd_per_million=Decimal("0"),
                        input_credits_per_million=Decimal("1000000"),
                        output_credits_per_million=Decimal("0"),
                        cached_input_credits_per_million=Decimal("0"),
                        reasoning_credits_per_million=Decimal("0"),
                        cache_write_credits_per_million=Decimal("0"),
                        effective_from=now - timedelta(days=1),
                        effective_to=None,
                        source_reference="https://provider.example/embedding-pricing",
                        created_by=admin_id,
                        created_at=now,
                    ),
                ]
            )
            await setup_session.commit()
            setup_session.add(
                AITaskRoutingPolicy(
                    id=embedding_policy_id,
                    task_type="note_embedding",
                    plan_key=plan_key,
                    primary_model_id=embedding_model_id,
                    fallback_model_ids=[],
                    allow_fallback=False,
                    max_input_tokens=2048,
                    max_output_tokens=None,
                    max_operation_cost_usd=Decimal("0.05"),
                    max_operation_credits=200,
                    version=1,
                    enabled=True,
                    created_by=admin_id,
                    updated_by=admin_id,
                )
            )
            await setup_session.commit()
            setup_session.add(
                User(
                    id=other_learner_id,
                    email=f"{other_learner_id}@billing-e2e.test",
                    status="active",
                )
            )
            await setup_session.commit()

            await set_rls_user_context(setup_session, other_learner_id)
            setup_session.add(
                AIUsageEvent(
                    id=uuid.uuid4(),
                    operation_id=other_operation_id,
                    provider_call_index=0,
                    user_id=other_learner_id,
                    billing_scope="user",
                    request_id=f"billing-e2e-spend-{uuid.uuid4().hex}",
                    task_type="chat",
                    provider_key="openai",
                    model_key=model_key,
                    status="completed",
                    usage_source="provider",
                    input_tokens=100,
                    output_tokens=100,
                    total_tokens=200,
                    modality_usage={},
                    provider_usage={"integration_test": True},
                    provider_cost_usd=Decimal("0.20"),
                    quoted_customer_charge_credits=None,
                    quoted_customer_charge_exact=None,
                    price_version_id=price_id,
                    routing_policy_version=None,
                    created_at=now,
                )
            )
            await setup_session.commit()
        async with AsyncSession(engine, expire_on_commit=False) as budget_setup_session:
            await budget_setup_session.execute(text("SET ROLE gilani_runtime"))
            await set_rls_user_context(budget_setup_session, admin_id)
            current_user_result = await budget_setup_session.execute(
                text("SELECT app.current_user_id()")
            )
            assert current_user_result.scalar_one() == admin_id
            admin_role_result = await budget_setup_session.execute(
                text(
                    "SELECT EXISTS (SELECT 1 FROM identity.user_roles "
                    "WHERE user_id = app.current_user_id() "
                    "AND role_key = 'admin' AND revoked_at IS NULL)"
                )
            )
            assert admin_role_result.scalar_one()
            global_limit = await budget_setup_session.get(AIProviderSpendLimit, "*")
            assert global_limit is not None
            global_limit.monthly_limit_usd = Decimal("0.50")
            global_limit.enabled = False
            global_limit.updated_by = admin_id
            budget_setup_session.add_all(
                [
                    AIProviderSpendLimit(
                        provider_key="openai",
                        monthly_limit_usd=Decimal("0.50"),
                        enabled=False,
                        updated_by=admin_id,
                    ),
                    AITaskRoutingPolicy(
                        id=chat_policy_id,
                        task_type="chat",
                        plan_key=plan_key,
                        primary_model_id=model_id,
                        fallback_model_ids=[],
                        allow_fallback=False,
                        max_input_tokens=32768,
                        max_output_tokens=64,
                        max_operation_cost_usd=Decimal("0.10"),
                        max_operation_credits=500,
                        version=1,
                        enabled=True,
                        created_by=admin_id,
                        updated_by=admin_id,
                    ),
                ]
            )
            await budget_setup_session.commit()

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

            # Verify the same learner's note embeddings use the configured 768-D route.
            monkeypatch.setattr(
                "api.services.ai_credit_billing_service.settings.ai_model_routing_enabled",
                True,
            )
            from api.services.knowledge_service import KnowledgeService

            (
                embedding_targets,
                embedding_policy_version,
            ) = await KnowledgeService._resolve_embedding_targets(
                learner_session,
                user_id=learner_id,
                billing_task_type="note_embedding",
            )
            assert embedding_targets == [("gemini", embedding_model_key)]
            assert embedding_policy_version == "1"

            embedding_reservation = await billing.reserve(
                user_id=learner_id,
                operation_id=embedding_operation_id,
                task_type="note_embedding",
                provider_models=embedding_targets,
                prompt_text="Synthetic learner note embedding input for preflight.",
            )
            if embedding_reservation is None:
                pytest.fail("The billing-enabled embedding operation did not reserve credits.")
            assert embedding_reservation.status == "reserved"
            assert 0 < embedding_reservation.reserved_credits < 200
            assert embedding_reservation.routing_policy_version == "1"
            assert embedding_reservation.max_input_tokens == 2048
            assert embedding_reservation.max_output_tokens is None
            assert embedding_reservation.monthly_credit_spend_cap == 600

            await set_rls_user_context(learner_session, learner_id)
            learner_session.add(
                AIUsageEvent(
                    id=uuid.uuid4(),
                    operation_id=embedding_operation_id,
                    provider_call_index=0,
                    user_id=learner_id,
                    billing_scope="user",
                    request_id=f"billing-embedding-e2e-{uuid.uuid4().hex}",
                    task_type="note_embedding",
                    provider_key="gemini",
                    model_key=embedding_model_key,
                    status="completed",
                    usage_source="provider",
                    input_tokens=50,
                    output_tokens=0,
                    total_tokens=50,
                    modality_usage={},
                    provider_usage={"integration_test": True},
                    provider_cost_usd=Decimal("0.05"),
                    quoted_customer_charge_credits=50,
                    quoted_customer_charge_exact=Decimal("50"),
                    price_version_id=embedding_price_id,
                    routing_policy_version="1",
                    created_at=now - timedelta(days=3650),
                )
            )
            await learner_session.commit()
            embedding_settled = await billing.settle_from_usage(
                user_id=learner_id,
                operation_id=embedding_operation_id,
            )
            assert embedding_settled.status == "settled"
            assert embedding_settled.settled_credits == 50

            async with AsyncSession(engine, expire_on_commit=False) as budget_admin_session:
                await budget_admin_session.execute(text("SET ROLE gilani_runtime"))
                await set_rls_user_context(budget_admin_session, admin_id)
                global_limit = await budget_admin_session.get(AIProviderSpendLimit, "*")
                provider_limit = await budget_admin_session.get(AIProviderSpendLimit, "openai")
                assert global_limit is not None
                assert provider_limit is not None
                global_limit.enabled = True
                provider_limit.enabled = True
                await budget_admin_session.commit()

            # Spend-limit functions must see provider usage from another learner
            # despite this request running under the current learner's RLS context.
            monkeypatch.setattr(
                "api.services.ai_credit_billing_service.settings.ai_model_routing_enabled",
                True,
            )
            with pytest.raises(AppError, match="global monthly AI provider budget"):
                await billing.reserve(
                    user_id=learner_id,
                    operation_id=uuid.uuid4(),
                    task_type="chat",
                    provider_models=[("openai", model_key)],
                )

            # Raise the global ceiling while leaving the OpenAI ceiling below combined
            # actual + reserved spend; the provider-specific guard must now reject.
            async with AsyncSession(engine, expire_on_commit=False) as budget_admin_session:
                await budget_admin_session.execute(text("SET ROLE gilani_runtime"))
                await set_rls_user_context(budget_admin_session, admin_id)
                global_limit = await budget_admin_session.get(AIProviderSpendLimit, "*")
                assert global_limit is not None
                global_limit.monthly_limit_usd = Decimal("0.75")
                await budget_admin_session.commit()

            with pytest.raises(AppError, match="monthly AI provider budget for openai"):
                await billing.reserve(
                    user_id=learner_id,
                    operation_id=uuid.uuid4(),
                    task_type="chat",
                    provider_models=[("openai", model_key)],
                )

            async with AsyncSession(engine, expire_on_commit=False) as budget_admin_session:
                await budget_admin_session.execute(text("SET ROLE gilani_runtime"))
                await set_rls_user_context(budget_admin_session, admin_id)
                limits = (
                    (
                        await budget_admin_session.execute(
                            select(AIProviderSpendLimit).where(
                                AIProviderSpendLimit.provider_key.in_(["*", "openai"])
                            )
                        )
                    )
                    .scalars()
                    .all()
                )
                for limit in limits:
                    limit.enabled = False
                await budget_admin_session.commit()

            monkeypatch.setattr(
                "api.services.ai_credit_billing_service.settings.ai_model_routing_enabled",
                False,
            )

            # Both settled operations now count against the 600-credit monthly cap.
            # Disable routing for this cap-only assertion; no chat policy is configured here.
            monkeypatch.setattr(
                "api.services.ai_credit_billing_service.settings.ai_model_routing_enabled",
                False,
            )
            # A further 426-credit reservation would exceed that cap and must be rejected.
            with pytest.raises(AppError, match="monthly AI credit spending limit"):
                await billing.reserve(
                    user_id=learner_id,
                    operation_id=uuid.uuid4(),
                    requested_credits=426,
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
                # Invoice totals include usage from both synthetic learners.
                "lines": [{"model_key": model_key, "reported_cost_usd": "0.45"}],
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
            assert report.metered_total_usd == Decimal("0.45")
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
            # Reset the session-level runtime role left by earlier pooled sessions.
            # Cleanup runs with the migration/owner role; routing policy rows are admin-only.
            await cleanup_session.execute(text("RESET ROLE"))
            await cleanup_session.execute(
                delete(AITaskRoutingPolicy).where(
                    AITaskRoutingPolicy.id.in_([embedding_policy_id, chat_policy_id])
                )
            )
            await cleanup_session.execute(
                delete(AIProviderSpendLimit).where(AIProviderSpendLimit.provider_key == "openai")
            )
            global_limit = await cleanup_session.get(AIProviderSpendLimit, "*")
            if global_limit is not None:
                global_limit.monthly_limit_usd = Decimal("0")
                global_limit.enabled = False
                global_limit.updated_by = None
            await cleanup_session.execute(
                update(AIModelCatalog)
                .where(AIModelCatalog.id.in_([model_id, embedding_model_id]))
                .values(enabled=False)
            )
            await cleanup_session.commit()
        await engine.dispose()
