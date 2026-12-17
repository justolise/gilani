import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from api.db.models.identity import User, UserIdentity, UserProfile, UserRole, UserSettings


class IdentityRepository:
    """
    Repository for identity.users, identity.user_profiles, and identity.user_roles.
    Repositories never commit independently; services own transaction boundaries.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_user_by_id(self, user_id: uuid.UUID) -> User | None:
        stmt = select(User).where(User.id == user_id)
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def get_user_by_email(self, email: str) -> User | None:
        stmt = select(User).where(User.email == email.strip().lower())
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def revoke_sessions(self, *, issuer: str, subject: str) -> bool:
        """Invalidate every previously issued access token for one external identity."""
        user_id_stmt = select(UserIdentity.user_id).where(
            UserIdentity.issuer == issuer,
            UserIdentity.subject == subject,
        )
        result = await self._session.execute(
            update(User)
            .where(User.id == user_id_stmt.scalar_subquery())
            .values(tokens_valid_after=datetime.now(UTC))
            .returning(User.id)
        )
        return result.scalar_one_or_none() is not None

    async def get_profile(self, user_id: uuid.UUID) -> UserProfile | None:
        stmt = select(UserProfile).where(UserProfile.user_id == user_id)
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def get_active_roles(self, user_id: uuid.UUID) -> list[str]:
        stmt = select(UserRole.role_key).where(
            UserRole.user_id == user_id,
            UserRole.revoked_at.is_(None),
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def assign_role(self, user_id: uuid.UUID, role_key: str) -> None:
        """Assign a role to a user if not already assigned."""
        from sqlalchemy.dialects.postgresql import insert as pg_insert

        from api.db.models.identity import Role

        # Ensure role exists in identity.roles
        await self._session.execute(
            pg_insert(Role)
            .values(key=role_key, description=f"{role_key.capitalize()} account")
            .on_conflict_do_nothing(index_elements=[Role.key])
        )
        # Assign role to user
        await self._session.execute(
            pg_insert(UserRole)
            .values(
                id=uuid.uuid4(),
                user_id=user_id,
                role_key=role_key,
            )
            .on_conflict_do_nothing(constraint="uq_user_roles_user_role")
        )
        await self._session.flush()

    async def update_profile(
        self,
        profile: UserProfile,
        *,
        display_name: str | None = None,
        curriculum: str | None = None,
        grade_level: str | None = None,
        onboarding_completed: bool | None = None,
        preferences: dict[str, Any] | None = None,
    ) -> UserProfile:
        if display_name is not None:
            profile.display_name = display_name
        if curriculum is not None:
            profile.curriculum = curriculum
        if grade_level is not None:
            profile.grade_level = grade_level
        if onboarding_completed is not None:
            profile.onboarding_completed = onboarding_completed
        if preferences is not None:
            profile.preferences = preferences
        await self._session.flush()
        return profile

    async def get_or_create_settings(self, user_id: uuid.UUID) -> UserSettings:
        stmt = select(UserSettings).where(UserSettings.user_id == user_id)
        settings_obj = (await self._session.execute(stmt)).scalar_one_or_none()
        if settings_obj is None:
            settings_obj = UserSettings(user_id=user_id)
            self._session.add(settings_obj)
            await self._session.flush()
        return settings_obj
