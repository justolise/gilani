from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.token_verifier import TokenClaims
from api.core.errors import ForbiddenError, UnauthorizedError
from api.db.models.identity import Role, User, UserIdentity, UserProfile, UserRole
from api.db.session import set_rls_user_context

DEFAULT_ONBOARDING_ROLE = "student"
_PRINCIPAL_CACHE_TTL_SECONDS = 60.0
_PRINCIPAL_CACHE_MAX_SIZE = 2048


@dataclass(frozen=True, slots=True)
class AuthenticatedPrincipal:
    """Authoritative application principal resolved from PostgreSQL."""

    user_id: uuid.UUID
    email: str | None
    roles: tuple[str, ...]
    status: str
    is_new_user: bool = False


_principal_cache: dict[tuple[str, str], tuple[float, AuthenticatedPrincipal]] = {}


def invalidate_principal_cache(user_id: uuid.UUID | None = None) -> None:
    """Clear cached principals (for a specific user_id or all entries)."""
    if user_id is None:
        _principal_cache.clear()
        return
    keys_to_delete = [k for k, (_, p) in _principal_cache.items() if p.user_id == user_id]
    for k in keys_to_delete:
        _principal_cache.pop(k, None)


def _parse_uuid_or_new(subject: str, issuer: str) -> uuid.UUID:
    """Use a stable UUID for external subjects that are not UUID-shaped."""
    try:
        return uuid.UUID(subject)
    except ValueError:
        return uuid.uuid5(uuid.NAMESPACE_URL, f"gilaniai:{issuer}:{subject}")


async def provision_or_resolve_user(
    session: AsyncSession,
    claims: TokenClaims,
    *,
    use_cache: bool = False,
) -> AuthenticatedPrincipal:
    """
    Idempotently resolve (issuer, subject) -> identity.users.
    - Preserves existing UUIDs where possible.
    - Assigns default 'student' role ONLY on first onboarding (no role exists).
    - NEVER downgrades or overwrites an existing role on login/refresh.
    - Blocks suspended/disabled accounts.
    """
    cache_key = (claims.issuer, claims.subject)
    if use_cache:
        cached = _principal_cache.get(cache_key)
        if cached is not None:
            expires_at, principal = cached
            if time.monotonic() < expires_at:
                await set_rls_user_context(session, principal.user_id)
                return principal
            _principal_cache.pop(cache_key, None)

    mutated = False
    created_user = False
    dialect_name = getattr(getattr(session.bind, "dialect", None), "name", None)
    if dialect_name == "postgresql":
        candidate_user_id = _parse_uuid_or_new(claims.subject, claims.issuer)
        provisioned = (
            await session.execute(
                text(
                    """
                    SELECT out_user_id, out_created
                    FROM identity.resolve_or_provision_identity(
                        :issuer,
                        :subject,
                        :email,
                        :email_verified,
                        :candidate_user_id
                    )
                    """
                ),
                {
                    "issuer": claims.issuer,
                    "subject": claims.subject,
                    "email": claims.email,
                    "email_verified": bool(claims.email_verified),
                    "candidate_user_id": candidate_user_id,
                },
            )
        ).one()
        resolved_user_id = provisioned[0]
        created_user = bool(provisioned[1])
        await set_rls_user_context(session, resolved_user_id)
        user = (await session.execute(select(User).where(User.id == resolved_user_id))).scalar_one()
        if created_user:
            mutated = True
            await session.execute(
                pg_insert(UserProfile)
                .values(user_id=user.id)
                .on_conflict_do_nothing(index_elements=[UserProfile.user_id])
            )
    else:
        user_stmt = (
            select(User)
            .join(UserIdentity, UserIdentity.user_id == User.id)
            .where(
                UserIdentity.issuer == claims.issuer,
                UserIdentity.subject == claims.subject,
            )
        )
        user = (await session.execute(user_stmt)).scalar_one_or_none()

        if user is None:
            # Serialize first-login provisioning for this external identity. This
            # prevents concurrent requests from creating orphan user rows.
            identity_lock_key = f"{claims.issuer}:{claims.subject}"
            await session.execute(
                text("SELECT pg_advisory_xact_lock(hashtextextended(:identity_key, 0))"),
                {"identity_key": identity_lock_key},
            )
            user = (await session.execute(user_stmt)).scalar_one_or_none()

        if user is None:
            candidate_user_id = _parse_uuid_or_new(claims.subject, claims.issuer)
            candidate_owner = (
                await session.execute(select(User.id).where(User.id == candidate_user_id))
            ).scalar_one_or_none()

            if candidate_owner is not None:
                # A provider subject that happens to look like another account's
                # UUID must never attach a new external identity to that account.
                attempt = 0
                while True:
                    fallback_id = uuid.uuid5(
                        uuid.NAMESPACE_URL,
                        f"gilaniai:{claims.issuer}:{claims.subject}:collision:{attempt}",
                    )
                    fallback_owner = (
                        await session.execute(select(User.id).where(User.id == fallback_id))
                    ).scalar_one_or_none()
                    if fallback_owner is None:
                        candidate_user_id = fallback_id
                        break
                    attempt += 1

            mutated = True
            created_user = True
            now = datetime.now(UTC)

            user_insert = (
                pg_insert(User)
                .values(
                    id=candidate_user_id,
                    email=claims.email,
                    email_verified_at=now if claims.email_verified else None,
                    status="active",
                )
                .on_conflict_do_nothing(index_elements=[User.id])
            )
            await session.execute(user_insert)

            ident_insert = (
                pg_insert(UserIdentity)
                .values(
                    id=uuid.uuid4(),
                    user_id=candidate_user_id,
                    issuer=claims.issuer,
                    subject=claims.subject,
                    email=claims.email,
                )
                .on_conflict_do_nothing(constraint="uq_user_identities_issuer_subject")
            )
            await session.execute(ident_insert)

            user = (await session.execute(user_stmt)).scalar_one()

            # The profile table is RLS-protected; bind the new user's identity
            # before inserting the first profile row.
            await set_rls_user_context(session, user.id)

            profile_insert = (
                pg_insert(UserProfile)
                .values(user_id=user.id)
                .on_conflict_do_nothing(index_elements=[UserProfile.user_id])
            )
            await session.execute(profile_insert)

    if user.status != "active":
        raise ForbiddenError("Account is not active.")

    # Profile reads below are protected by the user-owned RLS policy.
    await set_rls_user_context(session, user.id)

    if user.tokens_valid_after is not None:
        token_issued_at = datetime.fromtimestamp(claims.issued_at, UTC)
        if token_issued_at <= user.tokens_valid_after:
            raise UnauthorizedError("This session has been revoked. Please sign in again.")

    # Force existing accounts to make the new explicit age declaration once.
    # Earlier app versions could submit age_confirmed_18_plus=True automatically.
    profile_stmt = select(UserProfile).where(UserProfile.user_id == user.id)
    profile = (await session.execute(profile_stmt)).scalar_one_or_none()
    if profile and profile.onboarding_completed:
        preferences = dict(profile.preferences or {})
        age_declaration_complete = (
            preferences.get("age_group") == "under_18"
            and preferences.get("guardian_consent_status") == "approved"
        ) or (
            preferences.get("age_confirmed_18_plus") is True
            and bool(preferences.get("age_declaration_recorded_at"))
        )
        if not age_declaration_complete:
            profile.onboarding_completed = False
            mutated = True
    # Load active roles; only assign default student role if NO role exists at all.
    roles_stmt = select(UserRole.role_key).where(
        UserRole.user_id == user.id,
        UserRole.revoked_at.is_(None),
    )
    existing_roles = list((await session.execute(roles_stmt)).scalars().all())

    if not existing_roles:
        any_role_stmt = select(UserRole.id).where(UserRole.user_id == user.id).limit(1)
        has_any_role_history = (await session.execute(any_role_stmt)).scalar_one_or_none()
        if has_any_role_history is None:
            mutated = True
            # Ensure default role definition exists before assignment
            await session.execute(
                pg_insert(Role)
                .values(key=DEFAULT_ONBOARDING_ROLE, description="Learner account")
                .on_conflict_do_nothing(index_elements=[Role.key])
            )
            await session.execute(
                pg_insert(UserRole)
                .values(
                    id=uuid.uuid4(),
                    user_id=user.id,
                    role_key=DEFAULT_ONBOARDING_ROLE,
                )
                .on_conflict_do_nothing(constraint="uq_user_roles_user_role")
            )
            existing_roles = [DEFAULT_ONBOARDING_ROLE]

    # Never turn a deliberately revoked account into an authenticated, roleless
    # principal. Fresh accounts with no role history receive the learner role
    # above; existing accounts whose grants were all revoked must be denied.
    if not existing_roles:
        raise ForbiddenError("This account has no active role. Contact an administrator.")

    if mutated:
        await session.commit()

    # Bind transaction-local RLS context for downstream queries in the request
    await set_rls_user_context(session, user.id)

    principal = AuthenticatedPrincipal(
        user_id=user.id,
        email=user.email,
        roles=tuple(existing_roles),
        status=user.status,
        is_new_user=created_user,
    )
    if use_cache:
        if len(_principal_cache) >= _PRINCIPAL_CACHE_MAX_SIZE:
            _principal_cache.clear()
        _principal_cache[cache_key] = (
            time.monotonic() + _PRINCIPAL_CACHE_TTL_SECONDS,
            principal,
        )
    return principal
