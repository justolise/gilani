"""Regression tests for notification delivery transaction handling."""

from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from api.services.notification_service import NotificationService


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("delivery_result", "expected_sent", "expected_failed"),
    [(True, 1, 0), (False, 0, 1)],
)
async def test_weekly_digest_commits_delivery_log_and_counts_result(
    delivery_result: bool,
    expected_sent: int,
    expected_failed: int,
) -> None:
    user = MagicMock(id=uuid.uuid4(), email="learner@example.com")
    profile = MagicMock(display_name="Learner")
    user_settings = MagicMock(custom_preferences={"notificationsDigest": True})

    db = MagicMock()
    db.execute = AsyncMock(
        return_value=MagicMock(
            all=MagicMock(return_value=[(user, profile, user_settings)]),
        )
    )
    db.scalar = AsyncMock(side_effect=[3, 2])
    db.commit = AsyncMock()
    db.rollback = AsyncMock()

    service = NotificationService(db)
    service.email_service.send_email = AsyncMock(return_value=delivery_result)

    result = await service.dispatch_weekly_digest()

    assert result.sent == expected_sent
    assert result.failed == expected_failed
    assert result.total_eligible == 1
    db.commit.assert_awaited_once()
    db.rollback.assert_not_awaited()


@pytest.mark.asyncio
async def test_teacher_cannot_send_targeted_email_without_an_escalation():
    from api.auth.provisioning import AuthenticatedPrincipal
    from api.core.errors import ForbiddenError
    from api.schemas.notifications import SendNotificationEmailRequest

    db = MagicMock()
    db.scalar = AsyncMock(return_value=None)
    db.execute = AsyncMock()
    service = NotificationService(db)
    service.email_service.send_email = AsyncMock()
    teacher = AuthenticatedPrincipal(
        user_id=uuid.uuid4(),
        email="teacher@example.test",
        roles=("teacher",),
        status="active",
    )
    payload = SendNotificationEmailRequest(
        target_user_id=uuid.uuid4(),
        type="teacher_reply",
    )

    with pytest.raises(ForbiddenError, match="assigned escalations"):
        await service.send_notification_email(teacher, payload)

    db.execute.assert_not_awaited()
    service.email_service.send_email.assert_not_awaited()


@pytest.mark.asyncio
async def test_teacher_cannot_email_a_student_outside_their_escalation():
    from api.auth.provisioning import AuthenticatedPrincipal
    from api.core.errors import ForbiddenError
    from api.schemas.notifications import SendNotificationEmailRequest

    db = MagicMock()
    db.scalar = AsyncMock(return_value=None)
    db.execute = AsyncMock()
    service = NotificationService(db)
    teacher = AuthenticatedPrincipal(
        user_id=uuid.uuid4(),
        email="teacher@example.test",
        roles=("teacher",),
        status="active",
    )
    payload = SendNotificationEmailRequest(
        target_user_id=uuid.uuid4(),
        type="study_reminder",
        escalation_id=uuid.uuid4(),
    )

    with pytest.raises(ForbiddenError, match="not assigned"):
        await service.send_notification_email(teacher, payload)

    db.execute.assert_not_awaited()


@pytest.mark.asyncio
async def test_teacher_reply_email_rejects_html_injection_in_thread_url():
    from types import SimpleNamespace

    from api.auth.provisioning import AuthenticatedPrincipal
    from api.schemas.notifications import SendNotificationEmailRequest

    target_id = uuid.uuid4()
    escalation_id = uuid.uuid4()
    user_result = MagicMock()
    user_result.scalar_one_or_none.return_value = SimpleNamespace(
        id=target_id,
        email="learner@example.test",
    )
    profile_result = MagicMock()
    profile_result.scalar_one_or_none.return_value = SimpleNamespace(display_name="Learner")

    db = MagicMock()
    db.scalar = AsyncMock(return_value=escalation_id)
    db.execute = AsyncMock(side_effect=[user_result, profile_result])
    db.commit = AsyncMock()
    service = NotificationService(db)
    service.email_service.send_email = AsyncMock(return_value=True)
    teacher = AuthenticatedPrincipal(
        user_id=uuid.uuid4(),
        email="teacher@example.test",
        roles=("teacher",),
        status="active",
    )
    payload = SendNotificationEmailRequest(
        target_user_id=target_id,
        type="teacher_reply",
        escalation_id=escalation_id,
        payload={"thread_url": '"/><img src=x onerror=alert(1)>'},
    )

    await service.send_notification_email(teacher, payload)

    send_args = service.email_service.send_email.await_args
    assert send_args is not None
    html_content = send_args.kwargs["html_content"]
    assert 'href="/tutor"' in html_content
    assert "onerror=alert(1)" not in html_content
