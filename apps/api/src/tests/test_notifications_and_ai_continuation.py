"""Unit tests for notification/email dispatch and AI max_tokens continuation."""

from __future__ import annotations

import json
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from api.ai.base import ChatMessage, StreamChunk
from api.auth.dependencies import get_current_principal
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.dependencies import get_db, get_redis
from api.db.models.commerce import OutboxEvent
from api.db.models.communications import Notification
from api.email.templates import escalation_created_email, escalation_resolved_email
from api.jobs.tasks.outbox_worker import process_outbox_events
from api.main import app
from api.schemas.learning import EscalationRequest
from api.services.learning_service import LearningService

pytestmark = pytest.mark.usefixtures("allow_mock_outbox_worker_role")

STUDENT_ID = uuid.UUID("11111111-1111-1111-1111-111111111111")
TEACHER_ID = uuid.UUID("22222222-2222-2222-2222-222222222222")
ADMIN_ID = uuid.UUID("33333333-3333-3333-3333-333333333333")
THREAD_ID = uuid.UUID("44444444-4444-4444-4444-444444444444")

STUDENT_PRINCIPAL = AuthenticatedPrincipal(
    user_id=STUDENT_ID,
    email="student@example.com",
    roles=("student",),
    status="active",
)


def test_escalation_email_templates():
    sub, html, text = escalation_created_email(
        recipient_name="Mr. Kamau",
        student_name="Amina",
        conversation_title="Quadratic Equations",
        reason="Stuck on discriminant",
        app_url="https://gilanieducation.com",
    )
    assert "Amina" in sub
    assert "Mr. Kamau" in html
    assert "Quadratic Equations" in html
    assert "https://gilanieducation.com/teacher/escalations" in html
    assert "Quadratic Equations" in text

    res_sub, res_html, _ = escalation_resolved_email(
        user_name="Amina",
        conversation_title="Quadratic Equations",
        teacher_name="Mr. Kamau",
        resolution_notes="Check the sign under the square root.",
        app_url="https://gilanieducation.com",
        conversation_id=str(THREAD_ID),
    )
    assert "Mr. Kamau" in res_sub
    assert f"https://gilanieducation.com/app/chat/{THREAD_ID}" in res_html


@pytest.mark.asyncio
async def test_outbox_worker_processes_escalation_created():
    event = OutboxEvent(
        id=uuid.uuid4(),
        event_type="learning.escalation_created",
        payload={
            "email": "teacher@example.com",
            "teacher_id": str(TEACHER_ID),
            "student_id": str(STUDENT_ID),
            "recipient_name": "Mr. Kamau",
            "student_name": "Amina",
            "conversation_title": "Calculus",
            "reason": "Need help with chain rule",
        },
        status="pending",
    )
    result_mock = MagicMock()
    result_mock.scalars.return_value.all.return_value = [event]

    session = AsyncMock(spec=AsyncSession)
    session.execute = AsyncMock(return_value=result_mock)
    session.scalar = AsyncMock(return_value=True)
    session.commit = AsyncMock()

    with patch("api.jobs.tasks.outbox_worker.EmailService") as mock_email_cls:
        mock_email_instance = mock_email_cls.return_value
        mock_email_instance.send_email = AsyncMock(return_value=True)

        processed = await process_outbox_events(session)

    assert processed == 1
    assert event.status == "processed"
    mock_email_instance.send_email.assert_awaited_once()
    assert mock_email_instance.send_email.await_args is not None
    call_kwargs = mock_email_instance.send_email.await_args.kwargs
    assert call_kwargs["to"] == "teacher@example.com"
    assert "A student" in call_kwargs["subject"]
    assert "Amina" not in call_kwargs["subject"]
    assert "Calculus" not in call_kwargs["subject"]


@pytest.mark.asyncio
async def test_outbox_worker_suppresses_escalation_email_after_relationship_revocation():
    event = OutboxEvent(
        id=uuid.uuid4(),
        event_type="learning.escalation_created",
        payload={
            "email": "former-teacher@example.com",
            "teacher_id": str(TEACHER_ID),
            "student_id": str(STUDENT_ID),
            "recipient_name": "Former Teacher",
            "student_name": "Amina",
            "conversation_title": "Private study session",
            "reason": "Private learner question",
        },
        status="pending",
    )
    result_mock = MagicMock()
    result_mock.scalars.return_value.all.return_value = [event]

    session = AsyncMock(spec=AsyncSession)
    session.execute = AsyncMock(return_value=result_mock)
    session.scalar = AsyncMock(return_value=False)
    session.commit = AsyncMock()

    with patch("api.jobs.tasks.outbox_worker.EmailService") as mock_email_cls:
        mock_email_instance = mock_email_cls.return_value
        mock_email_instance.send_email = AsyncMock(return_value=True)

        processed = await process_outbox_events(session)

    assert processed == 1
    assert event.status == "processed"
    assert event.payload == {
        "suppressed": True,
        "reason": "teacher_student_relationship_revoked",
    }
    mock_email_instance.send_email.assert_not_awaited()


@pytest.mark.asyncio
async def test_outbox_worker_suppresses_account_email_after_account_deletion():
    event = OutboxEvent(
        id=uuid.uuid4(),
        event_type="commerce.subscription_activated",
        payload={
            "user_id": str(uuid.uuid4()),
            "email": "deleted-user@example.com",
            "user_name": "Deleted User",
            "amount_kes": 500,
        },
        status="pending",
    )
    result_mock = MagicMock()
    result_mock.scalars.return_value.all.return_value = [event]

    session = AsyncMock(spec=AsyncSession)
    session.execute = AsyncMock(return_value=result_mock)
    session.scalar = AsyncMock(return_value=False)
    session.commit = AsyncMock()

    with patch("api.jobs.tasks.outbox_worker.EmailService") as mock_email_cls:
        mock_email_instance = mock_email_cls.return_value
        mock_email_instance.send_email = AsyncMock(return_value=True)

        processed = await process_outbox_events(session)

    assert processed == 1
    assert event.status == "processed"
    assert event.payload == {
        "suppressed": True,
        "reason": "account_inactive_or_deleted",
    }
    mock_email_instance.send_email.assert_not_awaited()


def test_contact_and_newsletter_schedule_background_outbox_dispatch():
    added_objects: list[object] = []

    admin_result = MagicMock()
    admin_result.scalars.return_value.all.return_value = [ADMIN_ID]

    nl_result = MagicMock()
    nl_result.first.return_value = (uuid.uuid4(), "reader@example.com", True)

    mock_db = AsyncMock(spec=AsyncSession)
    mock_db.add = MagicMock(side_effect=lambda obj: added_objects.append(obj))
    mock_db.execute = AsyncMock(side_effect=[admin_result, MagicMock(), nl_result])
    mock_db.commit = AsyncMock()

    async def override_db():
        yield mock_db

    app.dependency_overrides[get_db] = override_db
    try:
        with patch(
            "api.api.v1.communications.dispatch_outbox_in_background",
            new=AsyncMock(),
        ) as mock_dispatch:
            client = TestClient(app)

            r_contact = client.post(
                "/v1/contact",
                json={
                    "name": "Brian",
                    "email": "brian@example.com",
                    "subject": "Billing",
                    "category": "billing",
                    "message": "Need help with M-Pesa receipt.",
                },
            )
            assert r_contact.status_code == 201

            r_nl = client.post(
                "/v1/newsletter/subscribe",
                json={"email": "reader@example.com"},
            )
            assert r_nl.status_code == 200
            assert mock_dispatch.await_count == 2
    finally:
        app.dependency_overrides.clear()

    notifications = [obj for obj in added_objects if isinstance(obj, Notification)]
    outboxes = [obj for obj in added_objects if isinstance(obj, OutboxEvent)]
    assert len(notifications) == 1
    assert notifications[0].user_id == ADMIN_ID
    assert notifications[0].type == "contact"
    assert [o.event_type for o in outboxes] == [
        "notification.contact_form_submitted",
        "notification.newsletter_subscribed",
    ]


@pytest.mark.asyncio
async def test_learning_service_create_escalation_notifies_assigned_reviewer():
    added_objects: list[object] = []
    mock_db = AsyncMock(spec=AsyncSession)
    mock_db.add = MagicMock(side_effect=lambda obj: added_objects.append(obj))
    mock_db.commit = AsyncMock()

    student_name_res = MagicMock()
    student_name_res.scalar_one_or_none.return_value = "Amina"
    reviewer_res = MagicMock()
    reviewer_res.scalars.return_value.all.return_value = [
        SimpleNamespace(id=TEACHER_ID, email="teacher@example.com", status="active")
    ]
    reviewer_name_res = MagicMock()
    reviewer_name_res.scalar_one_or_none.return_value = "Mr. Kamau"

    scope_res = MagicMock()
    scope_res.scalar_one.return_value = True
    mock_db.execute = AsyncMock(
        side_effect=[scope_res, student_name_res, reviewer_res, reviewer_name_res]
    )

    svc = LearningService(mock_db)
    svc._repo = MagicMock()
    svc._repo.get_thread = AsyncMock(
        return_value=SimpleNamespace(id=THREAD_ID, title="Organic Chemistry")
    )
    svc._repo.get_open_escalation = AsyncMock(return_value=None)
    svc._repo.create_escalation = AsyncMock(
        return_value=SimpleNamespace(
            id=uuid.uuid4(),
            conversation_id=THREAD_ID,
            status="open",
            reason="Need mechanism check",
            reviewer_id=TEACHER_ID,
            created_at=datetime.now(UTC),
        )
    )

    res = await svc.create_escalation(
        STUDENT_PRINCIPAL,
        THREAD_ID,
        EscalationRequest(reason="Need mechanism check", reviewer_id=TEACHER_ID),
    )
    assert res.already_open is False

    notifications = [obj for obj in added_objects if isinstance(obj, Notification)]
    outboxes = [obj for obj in added_objects if isinstance(obj, OutboxEvent)]
    assert len(notifications) == 1
    assert notifications[0].user_id == TEACHER_ID
    assert notifications[0].link == "/teacher/escalations"
    assert len(outboxes) == 1
    assert outboxes[0].event_type == "learning.escalation_created"
    assert outboxes[0].payload["email"] == "teacher@example.com"


def test_chat_stream_auto_continues_on_max_tokens():
    class _StubProvider:
        def __init__(self) -> None:
            self.calls = 0

        async def stream(
            self,
            messages: list[ChatMessage],
            *,
            model: str,
            system_prompt: str = "",
            temperature: float = 0.2,
            max_steps: int = 8,
            tools: dict | None = None,
            response_schema=None,
        ) -> AsyncIterator[StreamChunk]:
            self.calls += 1
            if self.calls == 1:
                yield StreamChunk(
                    text="The quadratic formula is $x = \\frac{-b ",
                    is_final=False,
                    step=1,
                )
                yield StreamChunk(
                    text="",
                    is_final=True,
                    finish_reason="max_tokens",
                    total_tokens=120,
                    step=1,
                )
            else:
                assert messages[-1].role == "user"
                assert "Continue seamlessly" in messages[-1].content
                yield StreamChunk(
                    text="\\pm \\sqrt{b^2 - 4ac}}{2a}$.",
                    is_final=False,
                    step=1,
                )
                yield StreamChunk(
                    text="",
                    is_final=True,
                    finish_reason="stop",
                    total_tokens=45,
                    step=1,
                )

    provider = _StubProvider()
    persisted_messages: list[str] = []

    async def fake_insert_message(**kwargs):
        return SimpleNamespace(id=uuid.uuid4())

    async def fake_update_message_state(_message_id, **kwargs):
        if kwargs.get("status") == "complete":
            persisted_messages.append(kwargs["content"])
        return SimpleNamespace(id=uuid.uuid4())

    mock_repo = MagicMock()
    mock_repo.get_thread = AsyncMock(
        return_value=SimpleNamespace(
            id=THREAD_ID,
            user_id=STUDENT_ID,
            title="Quadratic Formula",
            curriculum="CBC",
            subject="Mathematics",
        )
    )
    mock_repo.insert_message = AsyncMock(side_effect=fake_insert_message)
    mock_repo.update_message_state = AsyncMock(side_effect=fake_update_message_state)
    mock_repo.list_recent_messages = AsyncMock(return_value=[])
    mock_repo.update_thread_title = AsyncMock()

    mock_identity_repo = MagicMock()
    mock_identity_repo.get_profile = AsyncMock(return_value=None)
    mock_identity_repo.get_or_create_settings = AsyncMock(
        return_value=SimpleNamespace(
            tutor_tone="encouraging",
            tutor_style="socratic",
            tutor_depth="standard",
        )
    )

    mock_db = AsyncMock(spec=AsyncSession)
    mock_db.add = MagicMock()
    mock_db.commit = AsyncMock()

    mock_pipe = MagicMock()
    mock_pipe.__aenter__.return_value = mock_pipe
    mock_pipe.__aexit__.return_value = False
    mock_pipe.incrby = MagicMock()
    mock_pipe.expire = MagicMock()
    mock_pipe.execute = AsyncMock(return_value=[1, True])
    mock_redis = MagicMock()
    mock_lock = MagicMock()
    mock_lock.acquire = AsyncMock(return_value=True)
    mock_lock.owned = MagicMock(return_value=True)
    mock_lock.release = AsyncMock()
    mock_lock.extend = AsyncMock()
    mock_redis.lock = MagicMock(return_value=mock_lock)
    mock_redis.get = AsyncMock(return_value=None)
    mock_redis.pipeline = MagicMock(return_value=mock_pipe)

    async def override_principal():
        return STUDENT_PRINCIPAL

    async def override_db():
        yield mock_db

    async def override_redis():
        return mock_redis

    app.dependency_overrides[get_current_principal] = override_principal
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_redis] = override_redis

    mock_knowledge = MagicMock()
    mock_knowledge.has_user_notes = AsyncMock(return_value=False)
    mock_knowledge.retrieve_context = AsyncMock(
        return_value=SimpleNamespace(formatted="", citations=[])
    )

    try:
        with (
            patch("api.api.v1.chat.LearningRepository", return_value=mock_repo),
            patch("api.api.v1.chat.IdentityRepository", return_value=mock_identity_repo),
            patch(
                "api.api.v1.chat.resolve_user_plan_key",
                new=AsyncMock(return_value="pro"),
            ),
            patch(
                "api.ai.tools.grounding.run_pre_stream_grounding",
                new=AsyncMock(
                    return_value=SimpleNamespace(formatted_context=lambda: "", sources=[])
                ),
            ),
            patch(
                "api.api.v1.chat.get_task_llm_provider",
                new=AsyncMock(return_value=provider),
            ),
            patch("api.api.v1.chat.KnowledgeService", return_value=mock_knowledge),
            patch(
                "api.services.ai_credit_billing_service.AICreditBillingService.reserve",
                new=AsyncMock(return_value=None),
            ),
        ):
            client = TestClient(app)
            resp = client.post(
                f"/v1/chat/{THREAD_ID}/message",
                json={"messages": [{"role": "user", "content": "Derive the quadratic formula"}]},
            )
            assert resp.status_code == 200
            body = resp.text
    finally:
        app.dependency_overrides.clear()

    assert provider.calls == 2
    assert persisted_messages == [
        "The quadratic formula is $x = \\frac{-b \\pm \\sqrt{b^2 - 4ac}}{2a}$."
    ]
    events = [
        json.loads(line[6:].strip())
        for line in body.splitlines()
        if line.startswith("data: ") and line[6:].strip() not in {"", "[DONE]"}
    ]
    step_finishes = [e for e in events if e.get("type") == "step-finish"]
    assert len(step_finishes) == 1
    assert step_finishes[0]["finishReason"] == "stop"
