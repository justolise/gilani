"""Import immutable provider invoice summaries and reconcile them to metered usage."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, time, timedelta
from decimal import Decimal
from typing import Literal

from sqlalchemy import case, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from api.core.errors import ConflictError, NotFoundError, request_id_ctx
from api.db.models.ai_billing import AIProviderInvoice, AIProviderInvoiceLine, AIUsageEvent
from api.db.models.audit import AuditLog
from api.db.models.commerce import OutboxEvent
from api.schemas.ai_billing import (
    AIProviderInvoiceImportRequest,
    AIProviderInvoiceReconciliationLine,
    AIProviderInvoiceReconciliationResponse,
    AIProviderInvoiceResponse,
)


class AIProviderInvoiceService:
    """Owns immutable provider invoice ingestion and aggregate cost comparison."""

    _MATCH_TOLERANCE = Decimal("0.01")

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def import_invoice(
        self,
        payload: AIProviderInvoiceImportRequest,
        *,
        admin_actor_id: uuid.UUID,
    ) -> AIProviderInvoice:
        total = sum((line.reported_cost_usd for line in payload.lines), Decimal("0"))
        invoice = AIProviderInvoice(
            id=uuid.uuid4(),
            provider_key=payload.provider_key,
            invoice_reference=payload.invoice_reference,
            period_start=payload.period_start,
            period_end=payload.period_end,
            currency="USD",
            total_reported_cost_usd=total,
            line_count=len(payload.lines),
            source_reference=payload.source_reference,
            imported_by=admin_actor_id,
        )
        self._db.add(invoice)
        try:
            await self._db.flush()
            for line in payload.lines:
                self._db.add(
                    AIProviderInvoiceLine(
                        id=uuid.uuid4(),
                        invoice_id=invoice.id,
                        model_key=line.model_key,
                        line_reference=line.line_reference,
                        reported_cost_usd=line.reported_cost_usd,
                    )
                )
            await self._db.flush()
            reconciliation = await self.reconcile_invoice(invoice.id)
            variance_lines = [
                {
                    "model_key": line.model_key,
                    "reported_cost_usd": str(line.reported_cost_usd),
                    "metered_cost_usd": str(line.metered_cost_usd),
                    "variance_usd": str(line.variance_usd),
                }
                for line in reconciliation.lines
                if line.status == "variance" and line.variance_usd is not None
            ]
            incomplete_lines = [
                {
                    "model_key": line.model_key,
                    "usage_event_count": line.usage_event_count,
                    "unpriced_usage_event_count": line.unpriced_usage_event_count,
                }
                for line in reconciliation.lines
                if line.status == "incomplete" and line.unpriced_usage_event_count > 0
            ]
            if variance_lines or incomplete_lines:
                self._db.add(
                    OutboxEvent(
                        id=uuid.uuid4(),
                        event_type="admin.ai_provider_invoice_variance",
                        payload={
                            "provider_key": invoice.provider_key,
                            "invoice_reference": invoice.invoice_reference,
                            "period_start": invoice.period_start.isoformat(),
                            "period_end": invoice.period_end.isoformat(),
                            "variance_lines": variance_lines,
                            "incomplete_lines": incomplete_lines,
                        },
                        status="pending",
                        attempts=0,
                        next_attempt_at=None,
                        processed_at=None,
                        created_at=datetime.now(UTC),
                    )
                )
            if variance_lines:
                self._db.add(
                    AuditLog(
                        id=uuid.uuid4(),
                        actor_id=admin_actor_id,
                        action="ai_billing.provider_invoice_variance_detected",
                        subject_id=invoice.id,
                        request_id=request_id_ctx.get() or None,
                        metadata_={
                            "provider_key": invoice.provider_key,
                            "invoice_reference": invoice.invoice_reference,
                            "variance_model_count": len(variance_lines),
                        },
                        created_at=datetime.now(UTC),
                    )
                )
            if incomplete_lines:
                self._db.add(
                    AuditLog(
                        id=uuid.uuid4(),
                        actor_id=admin_actor_id,
                        action="ai_billing.provider_invoice_reconciliation_incomplete",
                        subject_id=invoice.id,
                        request_id=request_id_ctx.get() or None,
                        metadata_={
                            "provider_key": invoice.provider_key,
                            "invoice_reference": invoice.invoice_reference,
                            "incomplete_model_count": len(incomplete_lines),
                            "unpriced_usage_event_count": sum(
                                int(line["unpriced_usage_event_count"]) for line in incomplete_lines
                            ),
                        },
                        created_at=datetime.now(UTC),
                    )
                )
            self._db.add(
                AuditLog(
                    id=uuid.uuid4(),
                    actor_id=admin_actor_id,
                    action="ai_billing.provider_invoice_imported",
                    subject_id=invoice.id,
                    request_id=request_id_ctx.get() or None,
                    metadata_={
                        "provider_key": invoice.provider_key,
                        "invoice_reference": invoice.invoice_reference,
                        "period_start": invoice.period_start.isoformat(),
                        "period_end": invoice.period_end.isoformat(),
                        "total_reported_cost_usd": str(total),
                        "line_count": invoice.line_count,
                    },
                    created_at=datetime.now(UTC),
                )
            )
            await self._db.commit()
            await self._db.refresh(invoice)
        except IntegrityError as exc:
            await self._db.rollback()
            raise ConflictError("This provider invoice has already been imported.") from exc
        return invoice

    async def list_invoices(self, *, limit: int = 50) -> list[AIProviderInvoice]:
        result = await self._db.execute(
            select(AIProviderInvoice).order_by(AIProviderInvoice.created_at.desc()).limit(limit)
        )
        return list(result.scalars().all())

    async def reconcile_invoice(
        self, invoice_id: uuid.UUID
    ) -> AIProviderInvoiceReconciliationResponse:
        invoice_result = await self._db.execute(
            select(AIProviderInvoice).where(AIProviderInvoice.id == invoice_id)
        )
        invoice = invoice_result.scalar_one_or_none()
        if invoice is None:
            raise NotFoundError("Provider invoice not found.")

        lines_result = await self._db.execute(
            select(AIProviderInvoiceLine)
            .where(AIProviderInvoiceLine.invoice_id == invoice.id)
            .order_by(AIProviderInvoiceLine.model_key.asc())
        )
        invoice_lines = list(lines_result.scalars().all())

        period_start = datetime.combine(invoice.period_start, time.min, tzinfo=UTC)
        period_end_exclusive = datetime.combine(
            invoice.period_end + timedelta(days=1),
            time.min,
            tzinfo=UTC,
        )
        usage_result = await self._db.execute(
            select(
                AIUsageEvent.model_key,
                func.coalesce(func.sum(AIUsageEvent.provider_cost_usd), 0),
                func.count(AIUsageEvent.id),
                func.sum(case((AIUsageEvent.provider_cost_usd.is_(None), 1), else_=0)),
            )
            .where(
                AIUsageEvent.provider_key == invoice.provider_key,
                AIUsageEvent.created_at >= period_start,
                AIUsageEvent.created_at < period_end_exclusive,
            )
            .group_by(AIUsageEvent.model_key)
        )
        usage_by_model: dict[str, tuple[Decimal, int, int]] = {}
        for model_key, metered_cost, event_count, unpriced_count in usage_result.all():
            usage_by_model[model_key] = (
                Decimal(metered_cost or 0),
                int(event_count or 0),
                int(unpriced_count or 0),
            )

        reported_by_model = {
            line.model_key: Decimal(line.reported_cost_usd) for line in invoice_lines
        }
        reconciliation_lines: list[AIProviderInvoiceReconciliationLine] = []
        overall_status: Literal["matched", "variance", "incomplete"] = "matched"
        for model_key in sorted(set(reported_by_model) | set(usage_by_model)):
            reported_cost = reported_by_model.get(model_key, Decimal("0"))
            metered_cost, event_count, unpriced_count = usage_by_model.get(
                model_key, (Decimal("0"), 0, 0)
            )
            if unpriced_count:
                variance = None
                status: Literal["matched", "variance", "incomplete"] = "incomplete"
                overall_status = "incomplete"
            else:
                variance = reported_cost - metered_cost
                status = "matched" if abs(variance) <= self._MATCH_TOLERANCE else "variance"
                if status == "variance" and overall_status != "incomplete":
                    overall_status = "variance"
            reconciliation_lines.append(
                AIProviderInvoiceReconciliationLine(
                    model_key=model_key,
                    reported_cost_usd=reported_cost,
                    metered_cost_usd=metered_cost,
                    variance_usd=variance,
                    usage_event_count=event_count,
                    unpriced_usage_event_count=unpriced_count,
                    status=status,
                )
            )

        return AIProviderInvoiceReconciliationResponse(
            invoice=AIProviderInvoiceResponse.model_validate(invoice),
            lines=reconciliation_lines,
            metered_total_usd=sum(
                (metered_cost for metered_cost, _, _ in usage_by_model.values()),
                Decimal("0"),
            ),
            unpriced_usage_event_count=sum(
                unpriced_count for _, _, unpriced_count in usage_by_model.values()
            ),
            status=overall_status,
        )
