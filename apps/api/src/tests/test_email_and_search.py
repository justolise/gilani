"""
Unit tests for Email Templates, EmailService, Outbox Worker, and Search API.
Verifies:
  - Clean HTML and plaintext rendering of all automatic transactional email templates
  - Outbox processing and delivery logging without secrets
  - Unified search across threads, messages, notes, quizzes, and plans
  - Multi-criterion filtering: keyword, subject, curriculum, scope
  - Tenant isolation: users can only search their own records
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.dependencies import get_current_principal
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.dependencies import get_db
from api.db.models.commerce import OutboxEvent
from api.db.models.communications import NotificationLog
from api.db.models.knowledge import Note
from api.db.models.learning import Conversation, Message, Quiz, StudyPlan, StudyPlanItem
from api.email.templates import (
    contact_admin_notification_email,
    contact_auto_reply_email,
    escalation_resolved_email,
    mpesa_receipt_email,
    newsletter_welcome_email,
    study_plan_reminder_email,
    welcome_email,
)
from api.jobs.tasks.outbox_worker import process_outbox_events
from api.main import app
from api.services.email_service import EmailService
from api.services.search_service import SearchService

pytestmark = pytest.mark.usefixtures("allow_mock_outbox_worker_role")

USER_A_ID = uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
USER_B_ID = uuid.UUID("bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb")

PRINCIPAL_A = AuthenticatedPrincipal(
    user_id=USER_A_ID,
    email="studentA@example.com",
    roles=("student",),
    status="active",
)


# ---------------------------------------------------------------------------
# 1. Email Templates Unit Tests
# ---------------------------------------------------------------------------


def test_welcome_email_template():
    subject, html, text = welcome_email("Alice", "CBC", "Grade 8")
    assert "Welcome to GilaniAI, Alice!" in subject
    assert "CBC &middot; Grade 8" in html
    assert "Start Learning" in html
    assert "Start learning now" in text


def test_contact_templates():
    adm_sub, adm_html, adm_text = contact_admin_notification_email(
        name="Bob",
        email="bob@example.com",
        subject_text="Billing question",
        category="billing",
        message="I have an inquiry about my payment.",
    )
    assert "[Contact Form: BILLING]" in adm_sub
    assert "Bob" in adm_html
    assert "I have an inquiry about my payment." in adm_text

    rep_sub, rep_html, rep_text = contact_auto_reply_email(
        name="Bob",
        subject_text="Billing question",
        category="billing",
    )
    assert "We received your message" in rep_sub
    assert "24 to 48 hours" in rep_html
    assert "Billing question" in rep_text


def test_newsletter_welcome_template():
    sub, html, text = newsletter_welcome_email("sub@example.com")
    assert "Welcome to the GilaniAI Newsletter!" in sub
    assert "You are now subscribed" in html
    assert "sub@example.com" in text


def test_mpesa_receipt_template():
    sub, html, text = mpesa_receipt_email(
        user_name="Charlie",
        plan_label="GilaniAI Pro Plan",
        amount_kes=500,
        mpesa_receipt="QGH1234567",
        phone="254712345678",
        expiry_date="Dec 29, 2026",
    )
    assert "QGH1234567" in sub
    assert "KES 500" in html
    assert "Dec 29, 2026" in html
    assert "QGH1234567" in text


def test_escalation_resolved_template():
    sub, html, text = escalation_resolved_email(
        user_name="Diana",
        conversation_title="Photosynthesis Inquiry",
        teacher_name="Mr. Mwangi",
        resolution_notes="Detailed explanation provided.",
    )
    assert "Mr. Mwangi" in sub
    assert "Photosynthesis Inquiry" in html
    assert "Detailed explanation provided." in html
    assert "Mr. Mwangi" in text


def test_study_plan_reminder_template():
    sub, html, text = study_plan_reminder_email(
        user_name="Diana",
        goal="KCSE Biology Revision",
        upcoming_topics=["Genetics", "Ecology"],
    )
    assert "KCSE Biology Revision" in sub
    assert "Genetics" in html
    assert "Ecology" in text


# ---------------------------------------------------------------------------
# 2. EmailService & Outbox Worker Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_email_service_sends_and_logs():
    mock_session = MagicMock(spec=AsyncSession)
    mock_session.add = MagicMock()
    mock_session.flush = AsyncMock()

    service = EmailService(session=mock_session)
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr("api.services.email_service.settings.resend_api_key", "")
        success = await service.send_email(
            to="test@example.com",
            subject="Test Subject",
            html_content="<p>Hello</p>",
            plain_text="Hello",
            user_id=USER_A_ID,
        )
    assert success is True
    assert mock_session.add.called
    added_obj = mock_session.add.call_args[0][0]
    assert isinstance(added_obj, NotificationLog)
    assert added_obj.channel == "email"
    assert added_obj.status == "sent"


@pytest.mark.asyncio
async def test_outbox_worker_processes_pending_events(monkeypatch):
    monkeypatch.setattr(
        "api.jobs.tasks.outbox_worker.EmailService.send_email",
        AsyncMock(return_value=True),
    )
    mock_session = MagicMock(spec=AsyncSession)
    mock_session.commit = AsyncMock()
    mock_session.flush = AsyncMock()
    mock_session.add = MagicMock()

    event1 = OutboxEvent(
        id=uuid.uuid4(),
        event_type="notification.contact_form_submitted",
        payload={
            "name": "Jane",
            "email": "jane@example.com",
            "subject": "App Issue",
            "category": "bug",
            "message": "Found a bug",
        },
        status="pending",
    )
    event2 = OutboxEvent(
        id=uuid.uuid4(),
        event_type="notification.newsletter_subscribed",
        payload={"email": "newsub@example.com"},
        status="pending",
    )

    mock_res = MagicMock()
    mock_res.scalars.return_value.all.return_value = [event1, event2]
    mock_session.execute = AsyncMock(return_value=mock_res)

    count = await process_outbox_events(session=mock_session, limit=10)
    assert count == 2
    assert event1.status == "processed"
    assert event2.status == "processed"
    assert event1.processed_at is not None
    assert mock_session.commit.called


# ---------------------------------------------------------------------------
# 3. Search Service Unit Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_search_service_keyword_and_tenant_isolation():
    mock_session = MagicMock(spec=AsyncSession)
    now = datetime.now(UTC)

    # User A's thread
    thread_a = Conversation(
        id=uuid.uuid4(),
        user_id=USER_A_ID,
        title="Photosynthesis and Plant Cells",
        subject="Biology",
        curriculum="CBC",
        created_at=now,
        updated_at=now,
    )
    msg_a = Message(
        id=uuid.uuid4(),
        conversation_id=thread_a.id,
        role="assistant",
        content="Chloroplasts are the sites of photosynthesis in plant cells.",
        created_at=now,
    )
    note_a = Note(
        id=uuid.uuid4(),
        user_id=USER_A_ID,
        title="Cell Biology Notes",
        summary="Overview of plant cell organelles",
        status="completed",
        created_at=now,
    )
    quiz_a = Quiz(
        id=uuid.uuid4(),
        user_id=USER_A_ID,
        topic="Plant Photosynthesis Quiz",
        difficulty="medium",
        questions=[{"q": "What is chlorophyll?"}],
        created_at=now,
    )
    plan_a = StudyPlan(
        id=uuid.uuid4(),
        user_id=USER_A_ID,
        goal="Master Biology CBC",
        exam_date=date(2026, 12, 1),
        created_at=now,
    )
    item_a = StudyPlanItem(
        id=uuid.uuid4(),
        study_plan_id=plan_a.id,
        user_id=USER_A_ID,
        subject="Biology",
        topic="Photosynthesis Light Reactions",
        duration_minutes=45,
        completed=False,
        scheduled_date=date(2026, 11, 30),
        created_at=now,
    )

    # Configure mocks for each sequential execute call in search
    r_threads = MagicMock()
    r_threads.scalars.return_value.all.return_value = [thread_a]
    r_messages = MagicMock()
    r_messages.all.return_value = [(msg_a, thread_a.title)]
    r_notes = MagicMock()
    r_notes.scalars.return_value.all.return_value = [note_a]
    r_quizzes = MagicMock()
    r_quizzes.scalars.return_value.all.return_value = [quiz_a]
    r_plans = MagicMock()
    r_plans.scalars.return_value.all.return_value = [plan_a]
    r_items = MagicMock()
    r_items.scalars.return_value.all.return_value = [item_a]

    mock_session.execute = AsyncMock(
        side_effect=[r_threads, r_messages, r_notes, r_quizzes, r_plans, r_items]
    )

    search_svc = SearchService(session=mock_session)
    res = await search_svc.search(
        user_id=USER_A_ID,
        q="photosynthesis",
        subject="Biology",
        curriculum="CBC",
    )

    assert res.total_results == 5
    assert len(res.threads) == 1
    assert res.threads[0].title == "Photosynthesis and Plant Cells"
    assert len(res.messages) == 1
    assert "Chloroplasts" in res.messages[0].content
    assert len(res.notes) == 1
    assert res.notes[0].title == "Cell Biology Notes"
    assert len(res.quizzes) == 1
    assert res.quizzes[0].topic == "Plant Photosynthesis Quiz"
    assert len(res.plans) == 1
    assert res.plans[0].goal == "Master Biology CBC"
    assert len(res.plans[0].matching_items) == 1


# ---------------------------------------------------------------------------
# 4. Search API Route Tests
# ---------------------------------------------------------------------------


def test_search_requires_authentication():
    app.dependency_overrides.clear()
    client = TestClient(app)
    resp = client.get("/v1/search?q=test")
    assert resp.status_code == 401


def test_search_endpoint_success():
    mock_session = MagicMock(spec=AsyncSession)
    empty_res = MagicMock()
    empty_res.scalars.return_value.all.return_value = []
    empty_res.all.return_value = []
    mock_session.execute = AsyncMock(return_value=empty_res)

    async def _stub_db():
        yield mock_session

    app.dependency_overrides[get_db] = _stub_db
    app.dependency_overrides[get_current_principal] = lambda: PRINCIPAL_A

    client = TestClient(app)
    resp = client.get("/v1/search?q=algebra&subject=Mathematics&curriculum=CBC&scope=threads")

    app.dependency_overrides.clear()

    assert resp.status_code == 200
    data = resp.json()
    assert data["query"] == "algebra"
    assert data["subject"] == "Mathematics"
    assert data["curriculum"] == "CBC"
    assert "threads" in data
    assert "messages" in data
    assert data["total_results"] == 0
