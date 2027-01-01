from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from api.auth.provisioning import _parse_uuid_or_new, provision_or_resolve_user
from api.auth.token_verifier import TokenClaims
from api.core.errors import ForbiddenError, UnauthorizedError
from api.services.auth_service import AuthService


@pytest.mark.asyncio
async def test_provisioning_rejects_access_token_issued_before_revocation():
    revoked_at = datetime.now(UTC)
    user = SimpleNamespace(
        id=uuid.uuid4(),
        email="learner@example.test",
        status="active",
        tokens_valid_after=revoked_at,
    )
    result = MagicMock()
    result.scalar_one_or_none.return_value = user
    session = MagicMock()
    session.execute = AsyncMock(return_value=result)
    claims = TokenClaims(
        issuer="https://auth.example.test",
        subject=str(user.id),
        email=user.email,
        email_verified=True,
        issued_at=int((revoked_at - timedelta(minutes=1)).timestamp()),
    )

    with pytest.raises(UnauthorizedError, match="session has been revoked"):
        await provision_or_resolve_user(session, claims)


@pytest.mark.asyncio
async def test_provisioning_rejects_suspended_account_before_loading_roles():
    user = SimpleNamespace(
        id=uuid.uuid4(),
        email="suspended@example.test",
        status="suspended",
        tokens_valid_after=None,
    )
    result = MagicMock()
    result.scalar_one_or_none.return_value = user
    session = MagicMock()
    session.execute = AsyncMock(return_value=result)
    claims = TokenClaims(
        issuer="https://auth.example.test",
        subject=str(user.id),
        email=user.email,
        email_verified=True,
        issued_at=int(datetime.now(UTC).timestamp()),
    )

    with pytest.raises(ForbiddenError, match="Account is not active"):
        await provision_or_resolve_user(session, claims)

    session.execute.assert_awaited_once()


@pytest.mark.asyncio
async def test_provisioning_rejects_account_after_all_roles_are_revoked(monkeypatch):
    user = SimpleNamespace(
        id=uuid.uuid4(),
        email="revoked@example.test",
        status="active",
        tokens_valid_after=None,
    )
    user_result = MagicMock()
    user_result.scalar_one_or_none.return_value = user
    profile_result = MagicMock()
    profile_result.scalar_one_or_none.return_value = None
    active_roles_result = MagicMock()
    active_roles_result.scalars.return_value.all.return_value = []
    role_history_result = MagicMock()
    role_history_result.scalar_one_or_none.return_value = uuid.uuid4()

    session = MagicMock()
    session.execute = AsyncMock(
        side_effect=[
            user_result,
            profile_result,
            active_roles_result,
            role_history_result,
        ]
    )
    session.commit = AsyncMock()
    monkeypatch.setattr(
        "api.auth.provisioning.set_rls_user_context",
        AsyncMock(),
    )
    claims = TokenClaims(
        issuer="https://auth.example.test",
        subject=str(user.id),
        email=user.email,
        email_verified=True,
        issued_at=int(datetime.now(UTC).timestamp()),
    )

    with pytest.raises(ForbiddenError, match="no active role"):
        await provision_or_resolve_user(session, claims)

    assert session.execute.await_count == 4
    session.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_existing_account_must_reconfirm_age_after_legacy_onboarding(monkeypatch):
    user = SimpleNamespace(
        id=uuid.uuid4(),
        email="learner@example.test",
        status="active",
        tokens_valid_after=None,
    )
    profile = SimpleNamespace(
        onboarding_completed=True,
        preferences={"age_confirmed_18_plus": True},
    )
    user_result = MagicMock()
    user_result.scalar_one_or_none.return_value = user
    profile_result = MagicMock()
    profile_result.scalar_one_or_none.return_value = profile
    roles_result = MagicMock()
    roles_result.scalars.return_value.all.return_value = ["student"]

    session = MagicMock()
    session.execute = AsyncMock(side_effect=[user_result, profile_result, roles_result])
    session.commit = AsyncMock()
    monkeypatch.setattr(
        "api.auth.provisioning.set_rls_user_context",
        AsyncMock(),
    )
    claims = TokenClaims(
        issuer="https://auth.example.test",
        subject=str(user.id),
        email=user.email,
        email_verified=True,
        issued_at=int(datetime.now(UTC).timestamp()),
    )

    principal = await provision_or_resolve_user(session, claims)

    assert principal.roles == ("student",)
    assert principal.is_new_user is False
    assert profile.onboarding_completed is False
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_logout_revokes_database_sessions_before_provider_signout():
    db = MagicMock()
    db.commit = AsyncMock()
    auth_client = MagicMock()
    auth_client.sign_out = AsyncMock()
    verifier = MagicMock()
    verifier.verify.return_value = TokenClaims(
        issuer="https://auth.example.test",
        subject="external-user-123",
        email="learner@example.test",
        email_verified=True,
        issued_at=1_800_000_000,
    )
    identity_repo = MagicMock()
    identity_repo.revoke_sessions = AsyncMock(return_value=True)
    service = AuthService(db, auth_client, verifier, identity_repo)

    response = await service.logout("valid.access.token")

    assert response.message == "Successfully logged out."
    identity_repo.revoke_sessions.assert_awaited_once_with(
        issuer="https://auth.example.test",
        subject="external-user-123",
    )
    db.commit.assert_awaited_once()
    auth_client.sign_out.assert_awaited_once_with("valid.access.token")


@pytest.mark.asyncio
async def test_logout_keeps_local_revocation_when_provider_signout_fails():
    db = MagicMock()
    db.commit = AsyncMock()
    auth_client = MagicMock()
    auth_client.sign_out = AsyncMock(side_effect=RuntimeError("provider unavailable"))
    verifier = MagicMock()
    verifier.verify.return_value = TokenClaims(
        issuer="https://auth.example.test",
        subject="external-user-123",
        email="learner@example.test",
        email_verified=True,
        issued_at=1_800_000_000,
    )
    identity_repo = MagicMock()
    identity_repo.revoke_sessions = AsyncMock(return_value=True)
    service = AuthService(db, auth_client, verifier, identity_repo)

    response = await service.logout("valid.access.token")

    assert response.message == "Successfully logged out."
    identity_repo.revoke_sessions.assert_awaited_once()
    db.commit.assert_awaited_once()


def test_external_subject_uuid_is_stable_and_namespaced_by_issuer():
    first = _parse_uuid_or_new("provider-subject-123", "https://issuer-a.example.test")
    second = _parse_uuid_or_new("provider-subject-123", "https://issuer-a.example.test")
    other_issuer = _parse_uuid_or_new("provider-subject-123", "https://issuer-b.example.test")

    assert first == second
    assert first != other_issuer


def test_uuid_shaped_external_subject_is_preserved():
    subject = "11111111-1111-1111-1111-111111111111"

    assert _parse_uuid_or_new(subject, "https://issuer.example.test") == uuid.UUID(subject)


@pytest.mark.asyncio
async def test_uuid_subject_collision_does_not_attach_identity_to_another_user(monkeypatch):
    issuer = "https://auth.example.test"
    subject = "11111111-1111-1111-1111-111111111111"
    existing_user_id = uuid.UUID(subject)
    expected_fallback_id = uuid.uuid5(
        uuid.NAMESPACE_URL,
        f"gilaniai:{issuer}:{subject}:collision:0",
    )
    unrelated_user = SimpleNamespace(id=existing_user_id)
    created_user = SimpleNamespace(
        id=expected_fallback_id,
        email="new-learner@example.test",
        status="active",
        tokens_valid_after=None,
    )
    profile = SimpleNamespace(onboarding_completed=False, preferences={})

    def result(value=None, *, roles=None):
        item = MagicMock()
        item.scalar_one_or_none.return_value = value
        item.scalar_one.return_value = value
        item.scalars.return_value.all.return_value = roles or []
        return item

    session = MagicMock()
    session.execute = AsyncMock(
        side_effect=[
            result(),  # Initial identity lookup.
            result(),  # Advisory lock.
            result(),  # Re-check after acquiring the identity lock.
            result(unrelated_user.id),  # Provider UUID is already another account's ID.
            result(),  # Deterministic fallback UUID is available.
            result(),  # Insert new user.
            result(),  # Insert external identity.
            result(created_user),  # Resolve the newly-created identity.
            result(),  # Insert profile.
            result(profile),  # Read profile.
            result(roles=[]),  # Active roles.
            result(),  # Role history.
            result(),  # Ensure default role.
            result(),  # Assign default role.
        ]
    )
    session.commit = AsyncMock()
    monkeypatch.setattr(
        "api.auth.provisioning.set_rls_user_context",
        AsyncMock(),
    )
    claims = TokenClaims(
        issuer=issuer,
        subject=subject,
        email="new-learner@example.test",
        email_verified=True,
        issued_at=int(datetime.now(UTC).timestamp()),
    )

    principal = await provision_or_resolve_user(session, claims)

    assert principal.user_id == expected_fallback_id
    assert principal.user_id != existing_user_id
    assert principal.is_new_user is True
    session.commit.assert_awaited_once()
    assert session.execute.await_count == 14
