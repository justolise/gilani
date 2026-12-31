"""Provider invoice import and aggregate reconciliation tests."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import UTC, date, datetime
from decimal import Decimal
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from pydantic import ValidationError

from api.db.models.audit import AuditLog
from api.db.models.commerce import OutboxEvent
from api.schemas.ai_billing import AIProviderInvoiceImportRequest
from api.services.ai_provider_invoice_service import AIProviderInvoiceService

pytestmark = pytest.mark.usefixtures("allow_mock_outbox_worker_role")


def _result(*, scalar: object | None = None, rows: Sequence[Any] | None = None) -> MagicMock:
    result = MagicMock()
    result.scalar_one_or_none.return_value = scalar
    result.scalars.return_value.all.return_value = rows or []
    result.all.return_value = rows or []
    return result


def _invoice_payload() -> AIProviderInvoiceImportRequest:
    payload: dict[str, Any] = {
        "provider_key": "gemini",
        "invoice_reference": "INV-2026-12",
        "period_start": date(2026, 12, 1),
        "period_end": date(2026, 12, 31),
        "source_reference": "https://provider.example/invoices/INV-2026-12",
        "lines": [
            {"model_key": "gemini-2.5-flash", "reported_cost_usd": "1.01"},
            {"model_key": "gemini-2.5-pro", "reported_cost_usd": "0.60"},
        ],
    }
    return AIProviderInvoiceImportRequest.model_validate(payload)


def test_provider_invoice_import_rejects_duplicate_model_lines() -> None:
    payload = _invoice_payload().model_dump()
    payload["lines"] = [
        {"model_key": "gemini-2.5-flash", "reported_cost_usd": "1.00"},
        {"model_key": "gemini-2.5-flash", "reported_cost_usd": "2.00"},
    ]

    with pytest.raises(ValidationError, match="one aggregate line per model"):
        AIProviderInvoiceImportRequest.model_validate(payload)


@pytest.mark.asyncio
async def test_provider_invoice_import_sums_lines_and_writes_audit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = MagicMock()
    db.flush = AsyncMock()
    db.commit = AsyncMock()
    db.refresh = AsyncMock()
    db.add = MagicMock()
    monkeypatch.setattr(
        AIProviderInvoiceService,
        "reconcile_invoice",
        AsyncMock(return_value=SimpleNamespace(status="matched", lines=[])),
    )

    invoice = await AIProviderInvoiceService(db).import_invoice(
        _invoice_payload(),
        admin_actor_id=uuid.uuid4(),
    )

    assert invoice.total_reported_cost_usd == Decimal("1.61")
    assert invoice.line_count == 2
    assert db.add.call_count == 4
    assert db.flush.await_count == 2
    db.commit.assert_awaited_once()
    db.refresh.assert_awaited_once_with(invoice)


@pytest.mark.asyncio
async def test_provider_invoice_reconciliation_reports_variances_and_unpriced_usage() -> None:
    invoice_id = uuid.uuid4()
    invoice = SimpleNamespace(
        id=invoice_id,
        provider_key="gemini",
        invoice_reference="INV-2026-12",
        period_start=date(2026, 12, 1),
        period_end=date(2026, 12, 31),
        currency="USD",
        total_reported_cost_usd=Decimal("1.61"),
        line_count=2,
        source_reference=None,
        created_at=datetime.now(UTC),
    )
    lines = [
        SimpleNamespace(
            model_key="gemini-2.5-flash",
            reported_cost_usd=Decimal("1.01"),
        ),
        SimpleNamespace(
            model_key="gemini-2.5-pro",
            reported_cost_usd=Decimal("0.60"),
        ),
    ]
    usage_rows = [
        ("gemini-2.5-flash", Decimal("1.00"), 3, 0),
        ("gemini-2.5-pro", Decimal("0.50"), 2, 1),
        ("gemini-embedding-001", Decimal("0.25"), 1, 0),
    ]
    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            _result(scalar=invoice),
            _result(rows=lines),
            _result(rows=usage_rows),
        ]
    )

    report = await AIProviderInvoiceService(db).reconcile_invoice(invoice_id)

    assert report.status == "incomplete"
    assert report.metered_total_usd == Decimal("1.75")
    assert report.unpriced_usage_event_count == 1
    by_model = {line.model_key: line for line in report.lines}
    assert by_model["gemini-2.5-flash"].status == "matched"
    assert by_model["gemini-2.5-flash"].variance_usd == Decimal("0.01")
    assert by_model["gemini-2.5-pro"].status == "incomplete"
    assert by_model["gemini-2.5-pro"].variance_usd is None
    assert by_model["gemini-embedding-001"].status == "variance"
    assert by_model["gemini-embedding-001"].reported_cost_usd == Decimal("0")


@pytest.mark.asyncio
async def test_provider_invoice_import_queues_audited_variance_alert(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = MagicMock()
    db.flush = AsyncMock()
    db.commit = AsyncMock()
    db.refresh = AsyncMock()
    db.add = MagicMock()
    variance_line = SimpleNamespace(
        model_key="gemini-2.5-flash",
        reported_cost_usd=Decimal("1.25"),
        metered_cost_usd=Decimal("1.00"),
        variance_usd=Decimal("0.25"),
        status="variance",
    )
    incomplete_line = SimpleNamespace(
        model_key="gemini-embedding-001",
        reported_cost_usd=Decimal("0"),
        metered_cost_usd=Decimal("0.25"),
        variance_usd=None,
        usage_event_count=2,
        unpriced_usage_event_count=1,
        status="incomplete",
    )
    matched_line = SimpleNamespace(
        model_key="gemini-2.5-pro",
        reported_cost_usd=Decimal("0.60"),
        metered_cost_usd=Decimal("0.60"),
        variance_usd=Decimal("0.00"),
        usage_event_count=2,
        unpriced_usage_event_count=0,
        status="matched",
    )
    monkeypatch.setattr(
        AIProviderInvoiceService,
        "reconcile_invoice",
        AsyncMock(
            return_value=SimpleNamespace(
                status="variance",
                lines=[variance_line, matched_line, incomplete_line],
            )
        ),
    )

    await AIProviderInvoiceService(db).import_invoice(
        _invoice_payload(),
        admin_actor_id=uuid.uuid4(),
    )

    queued = [
        call.args[0]
        for call in db.add.call_args_list
        if call.args and isinstance(call.args[0], OutboxEvent)
    ]
    audits = [
        call.args[0]
        for call in db.add.call_args_list
        if call.args and isinstance(call.args[0], AuditLog)
    ]
    assert len(queued) == 1
    assert queued[0].event_type == "admin.ai_provider_invoice_variance"
    assert queued[0].payload["variance_lines"] == [
        {
            "model_key": "gemini-2.5-flash",
            "reported_cost_usd": "1.25",
            "metered_cost_usd": "1.00",
            "variance_usd": "0.25",
        }
    ]
    assert queued[0].payload["incomplete_lines"] == [
        {
            "model_key": "gemini-embedding-001",
            "usage_event_count": 2,
            "unpriced_usage_event_count": 1,
        }
    ]
    assert len(audits) == 3
    assert any(audit.action == "ai_billing.provider_invoice_variance_detected" for audit in audits)
    assert any(
        audit.action == "ai_billing.provider_invoice_reconciliation_incomplete" for audit in audits
    )
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_provider_invoice_variance_outbox_event_delivers_admin_email() -> None:
    from api.db.models.commerce import OutboxEvent
    from api.jobs.tasks import outbox_worker

    event = OutboxEvent(
        id=uuid.uuid4(),
        event_type="admin.ai_provider_invoice_variance",
        payload={
            "provider_key": "gemini",
            "invoice_reference": "INV-TEST",
            "period_start": "2026-12-01",
            "period_end": "2026-12-31",
            "variance_lines": [
                {
                    "model_key": "gemini-2.5-flash",
                    "reported_cost_usd": "1.25",
                    "metered_cost_usd": "1.00",
                    "variance_usd": "0.25",
                }
            ],
            "incomplete_lines": [
                {
                    "model_key": "gemini-embedding-001",
                    "usage_event_count": 2,
                    "unpriced_usage_event_count": 1,
                }
            ],
        },
        status="pending",
        attempts=0,
        next_attempt_at=None,
        processed_at=None,
        created_at=datetime.now(UTC),
    )
    result = MagicMock()
    result.scalars.return_value.all.return_value = [event]
    db = MagicMock()
    db.execute = AsyncMock(return_value=result)
    db.commit = AsyncMock()
    email = MagicMock()
    email.send_email = AsyncMock(return_value=True)
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(outbox_worker, "EmailService", lambda session: email)
    try:
        processed = await outbox_worker.process_outbox_events(db)
    finally:
        monkeypatch.undo()

    assert processed == 1
    assert event.status == "processed"
    email.send_email.assert_awaited_once()
    kwargs = email.send_email.await_args.kwargs
    assert kwargs["to"]
    assert "INV-TEST" in kwargs["plain_text"]
    assert "gemini-2.5-flash" in kwargs["plain_text"]
    assert "1 of 2 usage events are unpriced" in kwargs["plain_text"]
