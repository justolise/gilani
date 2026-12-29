"""
Settings API Router for GilaniAI.
Mounted at /v1/settings.
Enforces role-aware settings reading, updates, chat clearance, user data export,
and OTP-confirmed account deletion.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Response
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.dependencies import get_current_principal
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.cache import CacheService
from api.core.dependencies import get_db, get_redis
from api.schemas.settings import (
    AccountDeletionResponse,
    AccountExportResponse,
    DeleteAccountRequest,
    SettingsEventRequest,
    SettingsEventResponse,
    SettingsResponse,
    SettingsUpdateRequest,
)
from api.services.settings_service import SettingsService

router = APIRouter(prefix="/settings", tags=["settings"])


def _get_settings_service(
    db: AsyncSession = Depends(get_db),
    redis_client: Redis | None = Depends(get_redis),
) -> SettingsService:
    cache = CacheService(redis_client) if redis_client is not None else None
    return SettingsService(db, cache=cache)


@router.get("", response_model=SettingsResponse)
async def get_settings(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    service: SettingsService = Depends(_get_settings_service),
) -> SettingsResponse:
    """
    Get current user settings tailored to active roles.
    Teachers receive teacher_settings; Admins receive admin_settings.
    """
    return await service.get_settings(principal)


@router.patch("", response_model=SettingsResponse)
async def update_settings(
    payload: SettingsUpdateRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    service: SettingsService = Depends(_get_settings_service),
) -> SettingsResponse:
    """
    Update user settings, locale, pedagogy, consent, and profile attributes.
    Role-specific configurations are validated and rejected if permissions are insufficient.
    """
    return await service.update_settings(principal, payload)


@router.post("/clear-chat", response_model=dict[str, Any])
async def clear_chat_history(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    service: SettingsService = Depends(_get_settings_service),
) -> dict[str, Any]:
    """
    Clear all conversations and messages belonging strictly to the authenticated user.
    """
    return await service.clear_chat_history(principal)


@router.get("/export", response_model=AccountExportResponse)
async def export_user_data(
    response: Response,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    service: SettingsService = Depends(_get_settings_service),
) -> AccountExportResponse:
    """
    Export all user account data, learning history, notes, and study plans.
    """
    response.headers["Cache-Control"] = "no-store, private"
    response.headers["Pragma"] = "no-cache"
    return await service.export_data(principal)


@router.post("/request-deletion", response_model=dict[str, str])
async def request_account_deletion(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    service: SettingsService = Depends(_get_settings_service),
) -> dict[str, str]:
    """
    Dispatch a 6-digit confirmation code to the user's registered email address
    to authorize account deletion.
    """
    return await service.request_account_deletion_otp(principal)


@router.post("/confirm-deletion", response_model=AccountDeletionResponse)
async def confirm_account_deletion(
    payload: DeleteAccountRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    service: SettingsService = Depends(_get_settings_service),
) -> AccountDeletionResponse:
    """
    Verify the 6-digit OTP, revoke access, erase profile and learning data, and
    retain pseudonymous financial and audit records needed for reconciliation.
    """
    return await service.confirm_delete_account(principal, payload.otp)


@router.post("/events", response_model=SettingsEventResponse)
async def record_settings_event(
    payload: SettingsEventRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> SettingsEventResponse:
    """Record settings-scoped audit events honoring user privacy and consent."""
    import uuid
    from datetime import UTC, datetime

    from api.core.errors import BadRequestError
    from api.db.models.audit import AuditLog
    from api.db.repositories.identity_repository import IdentityRepository

    # Only allow settings-scoped events
    if not payload.action.startswith("settings."):
        raise BadRequestError("Invalid action namespace. Expected 'settings.*'")

    # Check user consent in UserSettings
    repo = IdentityRepository(db)
    user_settings = await repo.get_or_create_settings(principal.user_id)
    if not user_settings.analytics_consent:
        return SettingsEventResponse(ok=True, ignored="consent_revoked")

    audit = AuditLog(
        id=uuid.uuid4(),
        actor_id=principal.user_id,
        action=payload.action,
        subject_id=principal.user_id,
        request_id=None,
        metadata_=payload.payload,
        created_at=datetime.now(UTC),
    )
    db.add(audit)
    await db.commit()

    return SettingsEventResponse(ok=True)
