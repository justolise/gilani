"""Regression tests for guardian-consent token confirmation."""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.dialects import postgresql

from api.core.errors import BadRequestError, NotFoundError
from api.schemas.auth import GuardianConsentConfirmRequest
from api.services.guardian_consent_service import GuardianConsentService


def _result(value: object | None) -> MagicMock:
    result = MagicMock()
    result.scalar_one_or_none.return_value = value
    return result


def _request(token: str, *, accepted: bool = True) -> GuardianConsentConfirmRequest:
    return GuardianConsentConfirmRequest(
        token=token,
        guardian_name="Test Guardian",
        relationship="parent",
        accepted=accepted,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("accepted", "expected_status"),
    [(True, "approved"), (False, "declined")],
)
async def test_confirm_locks_token_and_records_guardian_decision(
    monkeypatch: pytest.MonkeyPatch,
    accepted: bool,
    expected_status: str,
) -> None:
    token = "a" * 40
    child_user_id = uuid.uuid4()
    now = datetime.now(UTC)
    consent = SimpleNamespace(
        token_hash=hashlib.sha256(token.encode()).hexdigest(),
        child_user_id=child_user_id,
        status="pending",
        expires_at=now + timedelta(hours=1),
        policy_version="guardian-consent-test",
        guardian_name=None,
        relationship=None,
        verified_at=None,
    )
    profile = SimpleNamespace(preferences={"age_group": "under_18"})
    db = MagicMock()
    db.execute = AsyncMock(side_effect=[_result(consent), _result(profile)])
    db.commit = AsyncMock()
    set_service_context = AsyncMock()
    set_user_context = AsyncMock()
    monkeypatch.setattr(
        "api.services.guardian_consent_service.set_rls_service_context",
        set_service_context,
    )
    monkeypatch.setattr(
        "api.services.guardian_consent_service.set_rls_user_context",
        set_user_context,
    )

    response = await GuardianConsentService(db).confirm(_request(token, accepted=accepted))

    query = db.execute.await_args_list[0].args[0]
    sql = str(query.compile(dialect=postgresql.dialect()))
    assert "FOR UPDATE" in sql
    assert consent.status == expected_status
    assert consent.guardian_name == "Test Guardian"
    assert consent.relationship == "parent"
    assert consent.verified_at is not None
    assert profile.preferences["guardian_consent_status"] == expected_status
    assert profile.preferences["guardian_consent_policy_version"] == "guardian-consent-test"
    assert response.status == expected_status
    set_service_context.assert_awaited_once_with(db, "guardian_consent")
    set_user_context.assert_awaited_once_with(db, child_user_id)
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_confirm_rejects_unknown_token_without_changing_records(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = MagicMock()
    db.execute = AsyncMock(return_value=_result(None))
    db.commit = AsyncMock()
    set_service_context = AsyncMock()
    monkeypatch.setattr(
        "api.services.guardian_consent_service.set_rls_service_context",
        set_service_context,
    )

    with pytest.raises(NotFoundError, match="invalid or has already been used"):
        await GuardianConsentService(db).confirm(_request("b" * 40))

    set_service_context.assert_awaited_once_with(db, "guardian_consent")
    db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_confirm_expires_pending_record_when_link_has_expired(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    token = "c" * 40
    consent = SimpleNamespace(
        token_hash=hashlib.sha256(token.encode()).hexdigest(),
        status="pending",
        expires_at=datetime.now(UTC) - timedelta(seconds=1),
    )
    db = MagicMock()
    db.execute = AsyncMock(return_value=_result(consent))
    db.commit = AsyncMock()
    monkeypatch.setattr(
        "api.services.guardian_consent_service.set_rls_service_context",
        AsyncMock(),
    )

    with pytest.raises(BadRequestError, match="expired or has already been used"):
        await GuardianConsentService(db).confirm(_request(token))

    assert consent.status == "expired"
    db.commit.assert_awaited_once()
    assert db.execute.await_count == 1
