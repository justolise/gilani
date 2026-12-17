from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from api.auth.provisioning import provision_or_resolve_user
from api.auth.token_verifier import TokenClaims
from api.core.errors import UnauthorizedError
from api.services.auth_service import AuthService


def test_provisioning_rejects_access_token_issued_before_revocation():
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
        import asyncio

        asyncio.run(provision_or_resolve_user(session, claims))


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
