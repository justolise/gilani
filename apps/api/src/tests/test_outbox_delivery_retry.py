"""Transactional outbox retries provider-reported email delivery failures."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from api.db.models.commerce import OutboxEvent
from api.db.models.communications import Notification
from api.jobs.tasks import outbox_worker

pytestmark = pytest.mark.usefixtures("allow_mock_outbox_worker_role")


def _session_with_event(event: OutboxEvent) -> MagicMock:
    result = MagicMock()
    result.scalars.return_value.all.return_value = [event]
    session = MagicMock()
    session.execute = AsyncMock(return_value=result)
    session.scalar = AsyncMock(return_value=uuid.uuid4())
    session.commit = AsyncMock()
    return session


def _subscription_event(attempts: int = 0) -> OutboxEvent:
    return OutboxEvent(
        id=uuid.uuid4(),
        event_type="commerce.subscription_activated",
        payload={
            "email": "learner@example.test",
            "user_id": str(uuid.uuid4()),
            "user_name": "Learner",
            "plan_label": "GilaniAI Pro",
            "amount_kes": 500,
            "mpesa_receipt": "RCP123",
            "phone": "254700000000",
        },
        status="pending",
        attempts=attempts,
        next_attempt_at=None,
        processed_at=None,
    )


@pytest.mark.asyncio
async def test_outbox_retries_when_email_provider_returns_failure(monkeypatch):
    event = _subscription_event()
    session = _session_with_event(event)
    email_service = MagicMock()
    email_service.send_email = AsyncMock(return_value=False)
    email_service.last_error_category = "PROVIDER_UNREACHABLE"
    monkeypatch.setattr(outbox_worker, "EmailService", lambda session: email_service)

    processed = await outbox_worker.process_outbox_events(session)

    assert processed == 0
    assert event.attempts == 1
    assert event.status == "pending"
    assert event.next_attempt_at is not None
    assert event.next_attempt_at > datetime.now(UTC)
    assert event.processed_at is None
    email_service.send_email.assert_awaited_once()
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_outbox_marks_event_processed_after_successful_delivery(monkeypatch):
    event = _subscription_event()
    session = _session_with_event(event)
    email_service = MagicMock()
    email_service.send_email = AsyncMock(return_value=True)
    email_service.last_error_category = None
    monkeypatch.setattr(outbox_worker, "EmailService", lambda session: email_service)

    processed = await outbox_worker.process_outbox_events(session)

    assert processed == 1
    assert event.attempts == 1
    assert event.status == "processed"
    assert event.next_attempt_at is None
    assert event.processed_at is not None
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_outbox_stops_retrying_after_eighth_failed_attempt(monkeypatch):
    event = _subscription_event(attempts=7)
    session = _session_with_event(event)
    email_service = MagicMock()
    email_service.send_email = AsyncMock(return_value=False)
    email_service.last_error_category = "RESEND_HTTP_503"
    monkeypatch.setattr(outbox_worker, "EmailService", lambda session: email_service)

    processed = await outbox_worker.process_outbox_events(session)

    assert processed == 0
    assert event.attempts == 8
    assert event.status == "failed"
    assert event.next_attempt_at is None
    assert event.processed_at is None
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("event_type", "payload", "expected_title", "body_fragment"),
    [
        (
            "subscription.activated",
            {"user_id": str(uuid.uuid4()), "plan": "pro"},
            "Subscription activated",
            "subscription is now active",
        ),
        (
            "wallet.tokens_credited",
            {"user_id": str(uuid.uuid4()), "tokens": 15000},
            "Wallet credited",
            "15,000 tokens",
        ),
    ],
)
async def test_payment_outbox_events_create_in_app_notifications(
    monkeypatch,
    event_type,
    payload,
    expected_title,
    body_fragment,
):
    event = OutboxEvent(
        id=uuid.uuid4(),
        event_type=event_type,
        payload=payload,
        status="pending",
        attempts=0,
        next_attempt_at=None,
        processed_at=None,
    )
    session = _session_with_event(event)
    email_service = MagicMock()
    email_service.send_email = AsyncMock(return_value=True)
    monkeypatch.setattr(outbox_worker, "EmailService", lambda session: email_service)

    processed = await outbox_worker.process_outbox_events(session)

    assert processed == 1
    assert event.status == "processed"
    added = [call.args[0] for call in session.add.call_args_list]
    notification = next(item for item in added if isinstance(item, Notification))
    assert notification.user_id == uuid.UUID(payload["user_id"])
    assert notification.title == expected_title
    assert body_fragment in notification.body
    email_service.send_email.assert_not_awaited()


@pytest.mark.asyncio
async def test_ai_model_price_change_alert_emails_admin_with_escaped_source(monkeypatch):
    event = OutboxEvent(
        id=uuid.uuid4(),
        event_type="admin.ai_model_price_version_created",
        payload={
            "provider_key": "openai",
            "model_key": "gpt-test",
            "display_name": "Test <model>",
            "version": 2,
            "currency": "USD",
            "input_usd_per_million": "1.25",
            "output_usd_per_million": "5.00",
            "effective_from": "2026-12-30T00:00:00+00:00",
            "source_reference": "https://provider.example/pricing?plan=<script>",
        },
        status="pending",
        attempts=0,
        next_attempt_at=None,
        processed_at=None,
    )
    session = _session_with_event(event)
    email_service = MagicMock()
    email_service.send_email = AsyncMock(return_value=True)
    monkeypatch.setattr(outbox_worker, "EmailService", lambda session: email_service)
    monkeypatch.setattr(outbox_worker.settings, "email_admin_address", "admin@example.test")

    processed = await outbox_worker.process_outbox_events(session)

    assert processed == 1
    assert event.status == "processed"
    email_service.send_email.assert_awaited_once()
    kwargs = email_service.send_email.await_args.kwargs
    assert kwargs["to"] == "admin@example.test"
    assert "pricing schedule updated" in kwargs["subject"]
    assert "Test &lt;model&gt;" in kwargs["html_content"]
    assert "&lt;script&gt;" in kwargs["html_content"]
    assert "does not change existing learner balances" in kwargs["plain_text"]
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_unknown_outbox_event_type_is_retried_instead_of_discarded(monkeypatch):
    event = OutboxEvent(
        id=uuid.uuid4(),
        event_type="notification.unsupported",
        payload={},
        status="pending",
        attempts=0,
        next_attempt_at=None,
        processed_at=None,
    )
    session = _session_with_event(event)
    email_service = MagicMock()
    email_service.send_email = AsyncMock(return_value=True)
    monkeypatch.setattr(outbox_worker, "EmailService", lambda session: email_service)

    processed = await outbox_worker.process_outbox_events(session)

    assert processed == 0
    assert event.attempts == 1
    assert event.status == "pending"
    assert event.next_attempt_at is not None
    assert event.processed_at is None
    email_service.send_email.assert_not_awaited()


@pytest.mark.asyncio
async def test_account_deletion_outbox_removes_owned_files_and_auth_identity(monkeypatch):
    user_id = uuid.uuid4()
    event = OutboxEvent(
        id=uuid.uuid4(),
        event_type="identity.delete_auth_user",
        payload={
            "user_id": str(user_id),
            "identities": [
                {"issuer": "https://auth.example.test/", "subject": "provider-user-123"}
            ],
            "storage_keys": ["private-notes/user-123/note-1.pdf"],
        },
        status="pending",
        attempts=0,
        next_attempt_at=None,
        processed_at=None,
    )
    session = _session_with_event(event)
    email_service = MagicMock()
    email_service.send_email = AsyncMock(return_value=True)
    storage = MagicMock()
    storage.delete_object = AsyncMock()
    auth_client = MagicMock()
    auth_client.delete_user = AsyncMock()

    monkeypatch.setattr(outbox_worker, "EmailService", lambda session: email_service)
    monkeypatch.setattr(outbox_worker.settings, "auth_issuer", "https://auth.example.test")
    monkeypatch.setattr(outbox_worker, "get_storage_adapter", lambda: storage)
    monkeypatch.setattr(outbox_worker, "SupabaseAuthClient", lambda: auth_client)

    processed = await outbox_worker.process_outbox_events(session)

    assert processed == 1
    assert event.status == "processed"
    storage.delete_object.assert_awaited_once_with(key="private-notes/user-123/note-1.pdf")
    auth_client.delete_user.assert_awaited_once_with("provider-user-123")
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_account_deletion_outbox_retries_when_auth_issuer_does_not_match(monkeypatch):
    event = OutboxEvent(
        id=uuid.uuid4(),
        event_type="identity.delete_auth_user",
        payload={
            "identities": [
                {"issuer": "https://unexpected.example.test", "subject": "provider-user-123"}
            ],
            "storage_keys": [],
        },
        status="pending",
        attempts=0,
        next_attempt_at=None,
        processed_at=None,
    )
    session = _session_with_event(event)
    email_service = MagicMock()
    email_service.send_email = AsyncMock(return_value=True)
    auth_client = MagicMock()
    auth_client.delete_user = AsyncMock()

    monkeypatch.setattr(outbox_worker, "EmailService", lambda session: email_service)
    monkeypatch.setattr(outbox_worker.settings, "auth_issuer", "https://auth.example.test")
    monkeypatch.setattr(outbox_worker, "SupabaseAuthClient", lambda: auth_client)

    processed = await outbox_worker.process_outbox_events(session)

    assert processed == 0
    assert event.status == "pending"
    assert event.next_attempt_at is not None
    auth_client.delete_user.assert_not_awaited()
    session.commit.assert_awaited_once()
