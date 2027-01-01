"""Settings API Router for GilaniAI; mounted at /v1/settings."""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, Header, Request, Response
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.dependencies import get_current_principal
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.cache import CacheService
from api.core.dependencies import get_db, get_redis
from api.core.errors import BadRequestError, NotFoundError, RateLimitError, ServiceUnavailableError
from api.db.models.audit import AuditLog
from api.db.repositories.identity_repository import IdentityRepository
from api.db.session import set_rls_user_context
from api.schemas.settings import (
    AccountDeletionResponse,
    AccountExportResponse,
    DeleteAccountRequest,
    SettingsEventRequest,
    SettingsEventResponse,
    SettingsResponse,
    SettingsUpdateRequest,
)
from api.services.account_export_archive import build_account_export_archive
from api.services.settings_service import SettingsService

router = APIRouter(prefix="/settings", tags=["settings"])


async def _record_export_audit(
    db: AsyncSession,
    principal: AuthenticatedPrincipal,
    export_format: str,
) -> None:
    db.add(
        AuditLog(
            id=uuid.uuid4(),
            actor_id=principal.user_id,
            action="account.data_exported",
            subject_id=principal.user_id,
            request_id=None,
            metadata_={"format": export_format},
            created_at=datetime.now(UTC),
        )
    )
    await db.commit()


async def _get_settings_service(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
    redis_client: Redis | None = Depends(get_redis),
) -> SettingsService:
    # Every authenticated settings operation must establish its transaction-local
    # owner context before repositories read or create RLS-protected rows.
    await set_rls_user_context(db, principal.user_id)
    cache = CacheService(redis_client) if redis_client is not None else None
    return SettingsService(db, cache=cache)


@router.get("", response_model=SettingsResponse)
async def get_settings(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    service: SettingsService = Depends(_get_settings_service),
) -> SettingsResponse:
    return await service.get_settings(principal)


@router.patch("", response_model=SettingsResponse)
async def update_settings(
    payload: SettingsUpdateRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    service: SettingsService = Depends(_get_settings_service),
) -> SettingsResponse:
    return await service.update_settings(principal, payload)


@router.post("/clear-chat", response_model=dict[str, Any])
async def clear_chat_history(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    service: SettingsService = Depends(_get_settings_service),
) -> dict[str, Any]:
    return await service.clear_chat_history(principal)


@router.get("/export", response_model=AccountExportResponse)
async def export_user_data(
    response: Response,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    service: SettingsService = Depends(_get_settings_service),
    db: AsyncSession = Depends(get_db),
) -> AccountExportResponse:
    response.headers["Cache-Control"] = "no-store, private"
    response.headers["Pragma"] = "no-cache"
    export = await service.export_data(principal)
    await _record_export_audit(db, principal, "json")
    return export


@router.get("/export/archive")
async def export_user_data_archive(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    service: SettingsService = Depends(_get_settings_service),
    db: AsyncSession = Depends(get_db),
) -> Response:
    export = await service.export_data(principal)
    archive = await build_account_export_archive(db, principal, export)
    await _record_export_audit(db, principal, "zip")
    return Response(
        content=archive,
        media_type="application/zip",
        headers={
            "Cache-Control": "no-store, private",
            "Pragma": "no-cache",
            "Content-Disposition": (
                f'attachment; filename="gilaniai-account-export-{principal.user_id}.zip"'
            ),
        },
    )


@router.post("/export/archive-link", response_model=dict[str, Any])
async def create_account_export_archive_link(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    redis_client: Redis | None = Depends(get_redis),
) -> dict[str, Any]:
    """Create a short-lived, single-use URL for downloading the user's ZIP export."""
    if redis_client is None:
        raise ServiceUnavailableError("Account export is temporarily unavailable.")
    cooldown_key = f"account_export_link_cooldown:{principal.user_id}"
    allowed = await redis_client.set(cooldown_key, "1", ex=30, nx=True)
    if not allowed:
        raise RateLimitError("Please wait before requesting another account export.")
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    cache = CacheService(redis_client)
    stored = await cache.set_json(
        f"account_export_link:{token_hash}",
        {"user_id": str(principal.user_id)},
        ttl_seconds=60,
    )
    if not stored:
        raise ServiceUnavailableError("Account export is temporarily unavailable.")
    return {
        "download_path": f"/v1/settings/export/archive-download?token={token}",
        "expires_in_seconds": 60,
    }


@router.get("/export/archive-download")
async def download_account_export_archive(
    request: Request,
    db: AsyncSession = Depends(get_db),
    redis_client: Redis | None = Depends(get_redis),
) -> Response:
    """Consume a one-time export token and stream the ZIP without browser auth headers."""
    if redis_client is None:
        raise ServiceUnavailableError("Account export is temporarily unavailable.")
    token = getattr(request.state, "account_export_download_token", None)
    if not isinstance(token, str) or not 32 <= len(token) <= 128:
        raise BadRequestError("The account export link is invalid or expired.")
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    cache = CacheService(redis_client)
    cache_key = f"account_export_link:{token_hash}"
    token_data = await cache.get_json(cache_key)
    if not isinstance(token_data, dict) or not isinstance(token_data.get("user_id"), str):
        raise BadRequestError("The account export link is invalid or expired.")
    try:
        user_id = uuid.UUID(token_data["user_id"])
    except ValueError as exc:
        raise BadRequestError("The account export link is invalid or expired.") from exc
    consumed = await cache.compare_and_delete_json_field(
        cache_key,
        "user_id",
        str(user_id),
    )
    if consumed is None:
        raise ServiceUnavailableError("Account export is temporarily unavailable.")
    if not consumed:
        raise BadRequestError("The account export link is invalid or expired.")

    await set_rls_user_context(db, user_id)
    identity_repo = IdentityRepository(db)
    user = await identity_repo.get_user_by_id(user_id)
    if user is None or user.status != "active":
        raise NotFoundError("The account is no longer available for export.")
    principal = AuthenticatedPrincipal(
        user_id=user_id,
        email=user.email,
        roles=tuple(await identity_repo.get_active_roles(user_id)),
        status=user.status,
    )
    service = SettingsService(db)
    export = await service.export_data(principal)
    archive = await build_account_export_archive(db, principal, export)
    await _record_export_audit(db, principal, "zip")
    return Response(
        content=archive,
        media_type="application/zip",
        headers={
            "Cache-Control": "no-store, private",
            "Pragma": "no-cache",
            "Referrer-Policy": "no-referrer",
            "Content-Disposition": (
                f'attachment; filename="gilaniai-account-export-{principal.user_id}.zip"'
            ),
        },
    )


@router.post("/request-deletion", response_model=dict[str, str])
async def request_account_deletion(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    service: SettingsService = Depends(_get_settings_service),
) -> dict[str, str]:
    return await service.request_account_deletion_otp(principal)


@router.get("/deletion-status", response_model=dict[str, Any])
async def get_account_deletion_status(
    status_token: str = Header(..., alias="X-Deletion-Status-Token", min_length=32),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Return deletion progress using the one-time secret issued at OTP confirmation."""
    from sqlalchemy import text

    token_hash = hashlib.sha256(status_token.encode("utf-8")).hexdigest()
    row = (
        (
            await db.execute(
                text(
                    "SELECT status, stage, attempts, requested_at, "
                    "next_attempt_at, completed_at, last_error_category "
                    "FROM identity.get_account_deletion_status_by_token_hash(:token_hash)"
                ),
                {"token_hash": token_hash},
            )
        )
        .mappings()
        .first()
    )
    if row is not None:
        return {
            "status": row["status"],
            "stage": row["stage"],
            "attempts": row["attempts"],
            "requested_at": row["requested_at"],
            "next_attempt_at": row["next_attempt_at"],
            "completed_at": row["completed_at"],
            "last_error_category": row["last_error_category"],
        }
    raise BadRequestError("The deletion status token is invalid or expired.")


@router.post("/confirm-deletion", response_model=AccountDeletionResponse)
async def confirm_account_deletion(
    payload: DeleteAccountRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    service: SettingsService = Depends(_get_settings_service),
) -> AccountDeletionResponse:
    return await service.confirm_delete_account(principal, payload.otp)


@router.post("/events", response_model=SettingsEventResponse)
async def record_settings_event(
    payload: SettingsEventRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> SettingsEventResponse:
    if not payload.action.startswith("settings."):
        raise BadRequestError("Invalid action namespace. Expected 'settings.*'")
    await set_rls_user_context(db, principal.user_id)
    repo = IdentityRepository(db)
    user_settings = await repo.get_or_create_settings(principal.user_id)
    if not user_settings.analytics_consent:
        return SettingsEventResponse(ok=True, ignored="consent_revoked")
    db.add(
        AuditLog(
            id=uuid.uuid4(),
            actor_id=principal.user_id,
            action=payload.action,
            subject_id=principal.user_id,
            request_id=None,
            metadata_=payload.payload,
            created_at=datetime.now(UTC),
        )
    )
    await db.commit()
    return SettingsEventResponse(ok=True)
