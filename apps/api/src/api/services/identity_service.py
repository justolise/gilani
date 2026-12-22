import uuid
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.provisioning import AuthenticatedPrincipal
from api.core.errors import NotFoundError, request_id_ctx
from api.db.models.audit import AuditLog
from api.db.repositories.identity_repository import IdentityRepository
from api.db.session import set_rls_user_context
from api.schemas.identity import MeResponse, MeUpdateRequest


class IdentityService:
    """Domain service for authenticated user profile and identity operations."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._repo = IdentityRepository(session)

    async def get_me(self, principal: AuthenticatedPrincipal) -> MeResponse:
        user = await self._repo.get_user_by_id(principal.user_id)
        if user is None:
            raise NotFoundError("User account not found.")

        profile = await self._repo.get_profile(principal.user_id)
        return MeResponse(
            user_id=user.id,
            email=user.email,
            status=user.status,
            roles=list(principal.roles),
            display_name=profile.display_name if profile else None,
            curriculum=profile.curriculum if profile else None,
            grade_level=profile.grade_level if profile else None,
            onboarding_completed=profile.onboarding_completed if profile else False,
            preferences=profile.preferences if profile else {},
            created_at=user.created_at,
        )

    async def update_me(
        self,
        principal: AuthenticatedPrincipal,
        payload: MeUpdateRequest,
    ) -> MeResponse:
        profile = await self._repo.get_profile(principal.user_id)
        if profile is None:
            raise NotFoundError("User profile not found.")

        await self._repo.update_profile(
            profile,
            display_name=payload.display_name,
            curriculum=payload.curriculum,
            grade_level=payload.grade_level,
            onboarding_completed=payload.onboarding_completed,
            preferences=payload.preferences,
        )

        self._session.add(
            AuditLog(
                id=uuid.uuid4(),
                actor_id=principal.user_id,
                action="profile.updated",
                subject_id=principal.user_id,
                request_id=request_id_ctx.get() or None,
                metadata_={"fields": list(payload.model_fields_set)},
                created_at=datetime.now(UTC),
            )
        )

        await self._session.commit()
        await set_rls_user_context(self._session, principal.user_id)
        return await self.get_me(principal)
