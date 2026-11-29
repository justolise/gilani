from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.dependencies import get_current_principal
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.dependencies import get_db
from api.schemas.identity import MeResponse, MeUpdateRequest
from api.services.identity_service import IdentityService

router = APIRouter(tags=["identity"])


@router.get("/me", response_model=MeResponse)
async def get_me(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> MeResponse:
    """Return the authenticated user's profile, roles, and preferences."""
    return await IdentityService(db).get_me(principal)


@router.patch("/me", response_model=MeResponse)
async def update_me(
    payload: MeUpdateRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> MeResponse:
    """Update the authenticated user's own profile and learning preferences."""
    return await IdentityService(db).update_me(principal, payload)
