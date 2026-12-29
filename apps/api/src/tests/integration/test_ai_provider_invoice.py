"""PostgreSQL RLS integration coverage for provider invoice reconciliation."""

from __future__ import annotations

import os
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from api.db.models.ai_billing import AIProviderInvoice, AIProviderInvoiceLine, AIUsageEvent
from api.db.models.identity import User, UserRole
from api.db.session import set_rls_service_context, set_rls_user_context
from api.schemas.ai_billing import AIProviderInvoiceImportRequest
from api.services.ai_provider_invoice_service import AIProviderInvoiceService


def _integration_database_url() -> str | None:
    if os.getenv("RUN_AI_PROVIDER_INVOICE_INTEGRATION") != "1":
        return None
    return os.getenv("INTEGRATION_DATABASE_URL")


@pytest.mark.asyncio
async def test_provider_invoice_import_reconciliation_and_admin_rls() -> None:
    database_url = _integration_database_url()
    if not database_url:
        pytest.skip("INTEGRATION_DATABASE_URL is not configured.")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    admin_id = uuid.uuid4()
    learner_id = uuid.uuid4()
    invoice_reference = f"INV-{uuid.uuid4().hex}"
    priced_model = f"invoice-priced-{uuid.uuid4().hex[:10]}"
    platform_model = f"invoice-platform-{uuid.uuid4().hex[:10]}"
    missing_model = f"invoice-missing-{uuid.uuid4().hex[:10]}"
    invoice_provider = f"invoice-{uuid.uuid4().hex[:8]}"
    now = datetime.now(UTC)
    period_day = now.date()
    invoice_id: uuid.UUID | None = None

    try:
        async with AsyncSession(engine, expire_on_commit=False) as setup_session:
            setup_session.add_all(
                [
                    User(id=admin_id, email=f"{admin_id}@invoice.test", status="active"),
                    User(id=learner_id, email=f"{learner_id}@invoice.test", status="active"),
                    UserRole(id=uuid.uuid4(), user_id=admin_id, role_key="admin"),
                ]
            )
            await setup_session.commit()

        async with AsyncSession(engine, expire_on_commit=False) as learner_event_session:
            await learner_event_session.execute(text("SET ROLE gilani_runtime"))
            await set_rls_user_context(learner_event_session, learner_id)
            learner_event_session.add_all(
                [
                    AIUsageEvent(
                        id=uuid.uuid4(),
                        operation_id=uuid.uuid4(),
                        provider_call_index=0,
                        user_id=learner_id,
                        billing_scope="user",
                        request_id=f"invoice-test-{uuid.uuid4().hex}",
                        task_type="chat",
                        provider_key=invoice_provider,
                        model_key=priced_model,
                        status="completed",
                        usage_source="provider",
                        input_tokens=100,
                        output_tokens=50,
                        total_tokens=150,
                        modality_usage={},
                        provider_usage={"integration_test": True},
                        provider_cost_usd=Decimal("1.25"),
                        quoted_customer_charge_credits=100,
                        quoted_customer_charge_exact=Decimal("0.10"),
                        created_at=now,
                    ),
                    AIUsageEvent(
                        id=uuid.uuid4(),
                        operation_id=uuid.uuid4(),
                        provider_call_index=0,
                        user_id=learner_id,
                        billing_scope="user",
                        request_id=f"invoice-test-{uuid.uuid4().hex}",
                        task_type="chat",
                        provider_key=invoice_provider,
                        model_key=priced_model,
                        status="failed",
                        usage_source="unknown",
                        input_tokens=0,
                        output_tokens=0,
                        total_tokens=0,
                        modality_usage={},
                        provider_usage={"integration_test": True},
                        provider_cost_usd=None,
                        created_at=now,
                    ),
                ]
            )
            await learner_event_session.commit()

        async with AsyncSession(engine, expire_on_commit=False) as platform_event_session:
            await platform_event_session.execute(text("SET ROLE gilani_runtime"))
            await set_rls_service_context(platform_event_session, "curriculum_ingestion")
            platform_event_session.add(
                AIUsageEvent(
                    id=uuid.uuid4(),
                    operation_id=uuid.uuid4(),
                    provider_call_index=0,
                    user_id=None,
                    billing_scope="platform",
                    request_id=f"invoice-test-{uuid.uuid4().hex}",
                    task_type="global_resource_embedding",
                    provider_key=invoice_provider,
                    model_key=platform_model,
                    status="completed",
                    usage_source="provider",
                    input_tokens=200,
                    output_tokens=0,
                    total_tokens=200,
                    modality_usage={},
                    provider_usage={"integration_test": True},
                    provider_cost_usd=Decimal("0.25"),
                    created_at=now,
                )
            )
            await platform_event_session.commit()

        payload_data: dict[str, Any] = {
            "provider_key": invoice_provider,
            "invoice_reference": invoice_reference,
            "period_start": period_day,
            "period_end": period_day,
            "lines": [
                {"model_key": priced_model, "reported_cost_usd": Decimal("1.25")},
                {"model_key": missing_model, "reported_cost_usd": Decimal("0.50")},
            ],
        }
        payload = AIProviderInvoiceImportRequest.model_validate(payload_data)

        async with AsyncSession(engine, expire_on_commit=False) as admin_session:
            await admin_session.execute(text("SET ROLE gilani_runtime"))
            await set_rls_user_context(admin_session, admin_id)
            service = AIProviderInvoiceService(admin_session)
            invoice = await service.import_invoice(payload, admin_actor_id=admin_id)
            invoice_id = invoice.id
            report = await service.reconcile_invoice(invoice.id)

            assert report.status == "incomplete"
            assert report.metered_total_usd == Decimal("1.50")
            assert report.unpriced_usage_event_count == 1
            by_model = {line.model_key: line for line in report.lines}
            assert by_model[priced_model].status == "incomplete"
            assert by_model[priced_model].usage_event_count == 2
            assert by_model[platform_model].status == "variance"
            assert by_model[platform_model].reported_cost_usd == Decimal("0")
            assert by_model[missing_model].status == "variance"
            assert by_model[missing_model].metered_cost_usd == Decimal("0")

            visible_invoices = (
                (await admin_session.execute(select(AIProviderInvoice))).scalars().all()
            )
            visible_lines = (
                (
                    await admin_session.execute(
                        select(AIProviderInvoiceLine).where(
                            AIProviderInvoiceLine.invoice_id == invoice.id
                        )
                    )
                )
                .scalars()
                .all()
            )
            assert any(item.id == invoice.id for item in visible_invoices)
            assert len(visible_lines) == 2

        assert invoice_id is not None
        async with AsyncSession(engine, expire_on_commit=False) as learner_session:
            await learner_session.execute(text("SET ROLE gilani_runtime"))
            await set_rls_user_context(learner_session, learner_id)
            hidden_invoices = (
                (await learner_session.execute(select(AIProviderInvoice))).scalars().all()
            )
            hidden_lines = (
                (
                    await learner_session.execute(
                        select(AIProviderInvoiceLine).where(
                            AIProviderInvoiceLine.invoice_id == invoice_id
                        )
                    )
                )
                .scalars()
                .all()
            )
            assert hidden_invoices == []
            assert hidden_lines == []
    finally:
        await engine.dispose()
