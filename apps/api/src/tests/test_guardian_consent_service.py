"""Regression tests for the scoped guardian-consent confirmation function."""

from __future__ import annotations

import hashlib
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from api.core.errors import BadRequestError, NotFoundError
from api.schemas.auth import GuardianConsentConfirmRequest
from api.services.guardian_consent_service import GuardianConsentService


def _result(value: object | None) -> MagicMock:
    result = MagicMock()
    result.scalar_one_or_none.return_value = value
    return result


def _mapping_result(value: dict[str, object] | None) -> MagicMock:
    result = MagicMock()
    result.mappings.return_value.one_or_none.return_value = value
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
async def test_confirm_uses_scoped_function_and_records_guardian_decision(
    monkeypatch: pytest.MonkeyPatch,
    accepted: bool,
    expected_status: str,
) -> None:
    token = "a" * 40
    child_user_id = uuid.uuid4()
    consent = {
        "out_child_user_id": child_user_id,
        "out_consent_status": expected_status,
        "out_policy_version": "guardian-consent-test",
        "out_decision_recorded": True,
    }
    profile = SimpleNamespace(preferences={"age_group": "under_18"})
    db = MagicMock()
    db.execute = AsyncMock(side_effect=[_mapping_result(consent), _result(profile)])
    db.commit = AsyncMock()
    set_user_context = AsyncMock()
    monkeypatch.setattr(
        "api.services.guardian_consent_service.set_rls_user_context",
        set_user_context,
    )

    response = await GuardianConsentService(db).confirm(_request(token, accepted=accepted))

    statement, parameters = db.execute.await_args_list[0].args
    assert "identity.confirm_guardian_consent" in str(statement)
    assert parameters == {
        "token_hash": hashlib.sha256(token.encode()).hexdigest(),
        "guardian_name": "Test Guardian",
        "relationship": "parent",
        "accepted": accepted,
    }
    assert profile.preferences["guardian_consent_status"] == expected_status
    assert profile.preferences["guardian_consent_policy_version"] == "guardian-consent-test"
    assert response.status == expected_status
    set_user_context.assert_awaited_once_with(db, child_user_id)
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_confirm_rejects_unknown_token_without_changing_records() -> None:
    db = MagicMock()
    db.execute = AsyncMock(return_value=_mapping_result(None))
    db.commit = AsyncMock()

    with pytest.raises(NotFoundError, match="invalid or has already been used"):
        await GuardianConsentService(db).confirm(_request("b" * 40))

    db.commit.assert_not_awaited()
    assert db.execute.await_count == 1


@pytest.mark.asyncio
async def test_confirm_commits_expired_status_before_rejecting_link() -> None:
    db = MagicMock()
    db.execute = AsyncMock(
        return_value=_mapping_result(
            {
                "out_child_user_id": uuid.uuid4(),
                "out_consent_status": "expired",
                "out_policy_version": "guardian-consent-test",
                "out_decision_recorded": False,
            }
        )
    )
    db.commit = AsyncMock()

    with pytest.raises(BadRequestError, match="expired or has already been used"):
        await GuardianConsentService(db).confirm(_request("c" * 40))

    db.commit.assert_awaited_once()
    assert db.execute.await_count == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("used_status", ["approved", "declined", "withdrawn"])
async def test_confirm_rejects_a_previously_used_link(used_status: str) -> None:
    db = MagicMock()
    db.execute = AsyncMock(
        return_value=_mapping_result(
            {
                "out_child_user_id": uuid.uuid4(),
                "out_consent_status": used_status,
                "out_policy_version": "guardian-consent-test",
                "out_decision_recorded": False,
            }
        )
    )
    db.commit = AsyncMock()

    with pytest.raises(BadRequestError, match="expired or has already been used"):
        await GuardianConsentService(db).confirm(_request("d" * 40))

    db.commit.assert_not_awaited()
    assert db.execute.await_count == 1
