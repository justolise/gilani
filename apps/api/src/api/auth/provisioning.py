import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.token_verifier import TokenClaims
from api.core.errors import ForbiddenError
from api.db.models.identity import Role, User, UserIdentity, UserProfile, UserRole
from api.db.session import set_rls_user_context

DEFAULT_ONBOARDING_ROLE = "student"


@dataclass(frozen=True, slots=True)
class AuthenticatedPrincipal:
    """Authoritative application principal resolved from PostgreSQL."""

    user_id: uuid.UUID
    email: str | None
    roles: tuple[str, ...]
    status: str


def _parse_uuid_or_new(subject: str) -> uuid.UUID:
    """Preserve existing external UUIDs (e.g. Supabase Auth UUID) when valid."""
    try:
        return uuid.UUID(subject)
    except ValueError:
        return uuid.uuid4()


async def provision_or_resolve_user(
    session: AsyncSession, claims: TokenClaims
) -> AuthenticatedPrincipal:
    """
    Idempotently resolve (issuer, subject) -> identity.users.
    - Preserves existing UUIDs where possible.
    - Assigns default 'student' role ONLY on first onboarding (no role exists).
    - NEVER downgrades or overwrites an existing role on login/refresh.
    - Blocks suspended/disabled accounts.
    """
    stmt = select(UserIdentity).where(
        UserIdentity.issuer == claims.issuer,
        UserIdentity.subject == claims.subject,
    )
    identity = (await session.execute(stmt)).scalar_one_or_none()

    if identity is None:
        candidate_user_id = _parse_uuid_or_new(claims.subject)
        now = datetime.now(UTC)

        # Upsert user idempotently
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

        # Link external identity idempotently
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

        # Re-read in case of concurrent first login
        identity = (await session.execute(stmt)).scalar_one()

        # Ensure profile exists
        profile_insert = (
            pg_insert(UserProfile)
            .values(user_id=identity.user_id)
            .on_conflict_do_nothing(index_elements=[UserProfile.user_id])
        )
        await session.execute(profile_insert)

    user = (await session.execute(select(User).where(User.id == identity.user_id))).scalar_one()

    if user.status != "active":
        raise ForbiddenError("Account is not active.")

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

    await session.commit()

    # Bind transaction-local RLS context for downstream queries in the request
    await set_rls_user_context(session, user.id)

    return AuthenticatedPrincipal(
        user_id=user.id,
        email=user.email,
        roles=tuple(existing_roles),
        status=user.status,
    )
