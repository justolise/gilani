"""Tests for user payment history, student escalation list, and admin school creation."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from api.auth.dependencies import get_current_principal
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.dependencies import get_db
from api.main import app
from api.schemas.admin_teachers import AdminSchoolCreateRequest
from api.services.payment_service import PaymentService
from api.services.teacher_admin_service import TeacherAdminService


class _FakeSession:
    def __init__(self) -> None:
        self.added: list[Any] = []
        self.commit = AsyncMock()
        self.refresh = AsyncMock()
        self.execute = AsyncMock()

    def add(self, obj: Any) -> None:
        self.added.append(obj)


@pytest.mark.asyncio
async def test_list_user_payments_returns_scoped_paginated_history() -> None:
    user_id = uuid.uuid4()
    now = datetime.now(UTC)
    payment_row = SimpleNamespace(
        id=uuid.uuid4(),
        status="completed",
        amount_kes=20,
        plan_key="topup",
        topup_credits=20_000,
        checkout_request_id="ws_CO_hist_1",
        provider_receipt="RCPT999",
        created_at=now,
        updated_at=now,
    )
    mock_repo = SimpleNamespace(
        list_payments_for_user=AsyncMock(return_value=([payment_row], 1)),
    )
    svc = PaymentService(
        cast(Any, _FakeSession()),
        mpesa_client=cast(Any, SimpleNamespace(consumer_key="", consumer_secret="")),
        commerce_repo=cast(Any, mock_repo),
    )

    resp = await svc.list_user_payments(user_id, limit=20, offset=0)

    mock_repo.list_payments_for_user.assert_awaited_once_with(user_id, limit=20, offset=0)
    assert resp.total == 1
    assert len(resp.items) == 1
    assert resp.items[0].currency == "KES"
    assert resp.items[0].provider_receipt == "RCPT999"
    assert resp.items[0].topup_credits == 20_000


def test_student_escalations_endpoint_requires_student_and_returns_own_items(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    student_id = uuid.uuid4()
    reviewer_id = uuid.uuid4()
    now = datetime.now(UTC)
    esc = SimpleNamespace(
        id=uuid.uuid4(),
        conversation_id=uuid.uuid4(),
        reason="Need help with calculus chain rule",
        status="resolved",
        reviewer_id=reviewer_id,
        resolved_at=now,
        created_at=now,
    )
    fake_learning_repo = SimpleNamespace(
        list_escalations_for_student=AsyncMock(return_value=([esc], 1)),
    )
    fake_identity_repo = SimpleNamespace(
        get_profile=AsyncMock(return_value=SimpleNamespace(display_name="Mwalimu Jane")),
    )
    monkeypatch.setattr(
        "api.api.v1.teacher_escalations.LearningRepository",
        lambda _db: fake_learning_repo,
    )
    monkeypatch.setattr(
        "api.api.v1.teacher_escalations.IdentityRepository",
        lambda _db: fake_identity_repo,
    )

    student_principal = AuthenticatedPrincipal(
        user_id=student_id,
        email="student@example.com",
        roles=("student",),
        status="active",
    )

    async def _fake_db():
        yield _FakeSession()

    app.dependency_overrides[get_current_principal] = lambda: student_principal
    app.dependency_overrides[get_db] = _fake_db
    try:
        client = TestClient(app)
        resp = client.get("/v1/student/escalations")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 1
        assert data["items"][0]["reviewer_display_name"] == "Mwalimu Jane"
        assert data["items"][0]["status"] == "resolved"
    finally:
        app.dependency_overrides.clear()


def test_create_school_endpoint_blocks_non_admin() -> None:
    teacher_principal = AuthenticatedPrincipal(
        user_id=uuid.uuid4(),
        email="teacher@example.com",
        roles=("teacher",),
        status="active",
    )

    async def _fake_db():
        yield _FakeSession()

    app.dependency_overrides[get_current_principal] = lambda: teacher_principal
    app.dependency_overrides[get_db] = _fake_db
    try:
        client = TestClient(app)
        resp = client.post(
            "/v1/admin/teachers/schools",
            json={"name": "Nairobi High School", "country": "KE"},
        )
        assert resp.status_code == 403
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_admin_create_school_persists_school_and_audit_log() -> None:
    admin_id = uuid.uuid4()
    session = _FakeSession()
    svc = TeacherAdminService(cast(Any, session))
    svc._lock_and_verify_admin = AsyncMock()  # type: ignore[method-assign]

    admin_principal = AuthenticatedPrincipal(
        user_id=admin_id,
        email="admin@example.com",
        roles=("admin",),
        status="active",
    )
    payload = AdminSchoolCreateRequest(
        name="Alliance High School",
        contact_email="info@alliance.ac.ke",
        country="KE",
        status="verified",
    )

    item = await svc.create_school(admin_principal, payload)

    assert item.name == "Alliance High School"
    assert item.status == "verified"
    assert item.slug.startswith("alliance-high-school-")
    assert len(session.added) == 2
    assert session.added[1].action == "admin.school.created"
    assert session.commit.await_count == 1
