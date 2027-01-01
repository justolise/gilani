"""Administrator-assisted deletion initiation; the owner must confirm by OTP."""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from redis.asyncio import Redis
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.guards import AuthenticatedPrincipal, get_current_principal, require_admin
from api.core.cache import CacheService
from api.core.dependencies import get_db, get_redis
from api.core.errors import (
    BadRequestError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ServiceUnavailableError,
)
from api.db.models.audit import AuditLog
from api.db.models.commerce import OutboxEvent
from api.db.models.identity import AccountDeletionRequest, User, UserRole
from api.services.email_service import EmailService

router = APIRouter(
    prefix="/admin/account-lifecycle",
    tags=["admin-account-lifecycle"],
    dependencies=[Depends(require_admin)],
)
OTP_TTL_SECONDS = 600


class AdminAssistedDeletionRequest(BaseModel):
    reason: str = Field(min_length=10, max_length=1000)


class AdminDeletionRetryRequest(BaseModel):
    reason: str = Field(min_length=10, max_length=1000)


@router.post("/users/{user_id}/request-deletion", response_model=dict[str, str])
async def request_admin_assisted_deletion(
    user_id: uuid.UUID,
    payload: AdminAssistedDeletionRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
    redis_client: Redis | None = Depends(get_redis),
) -> dict[str, str]:
    """Send an account owner an OTP after an administrator requests deletion."""
    if redis_client is None:
        raise ServiceUnavailableError("Administrator-assisted deletion is temporarily unavailable.")
    await db.execute(select(func.pg_advisory_xact_lock(731204001)))
    actor_role = await db.scalar(
        select(UserRole.id)
        .join(User, User.id == UserRole.user_id)
        .where(
            UserRole.user_id == principal.user_id,
            UserRole.role_key == "admin",
            UserRole.revoked_at.is_(None),
            User.status == "active",
            User.email_verified_at.is_not(None),
        )
        .with_for_update(of=UserRole)
    )
    if actor_role is None:
        raise ForbiddenError("Administrator access is no longer active.")
    if user_id == principal.user_id:
        raise BadRequestError("Administrators cannot initiate deletion of their own account.")
    target = (
        await db.execute(select(User).where(User.id == user_id).with_for_update())
    ).scalar_one_or_none()
    if target is None:
        raise NotFoundError("User not found.")
    if target.status != "active" or not target.email:
        raise BadRequestError("The target account is not eligible for deletion.")
    target_admin = await db.scalar(
        select(UserRole.id).where(
            UserRole.user_id == user_id,
            UserRole.role_key == "admin",
            UserRole.revoked_at.is_(None),
        )
    )
    if target_admin is not None:
        raise ForbiddenError("Administrator accounts require a separate governance process.")

    cache = CacheService(redis_client)
    cooldown_key = f"deletion_otp_cooldown:{user_id}"
    cooldown = await cache.set_json_if_absent(
        cooldown_key,
        {"requested": True, "source": "admin"},
        ttl_seconds=60,
    )
    if cooldown is None:
        raise ServiceUnavailableError("Administrator-assisted deletion is temporarily unavailable.")
    if not cooldown:
        raise BadRequestError("A deletion confirmation is already pending for this account.")
    otp = str(secrets.randbelow(900_000) + 100_000)
    stored = await cache.set_json(
        f"deletion_otp:{user_id}",
        {
            "hash": hashlib.sha256(otp.encode("utf-8")).hexdigest(),
            "source": "admin_assisted",
            "requested_by": str(principal.user_id),
            "reason": payload.reason.strip(),
        },
        ttl_seconds=OTP_TTL_SECONDS,
    )
    if not stored:
        await cache.delete(cooldown_key)
        raise ServiceUnavailableError("Administrator-assisted deletion is temporarily unavailable.")
    sent = await EmailService(db).send_email(
        to=target.email,
        subject="GilaniAI: Confirm account deletion request",
        html_content=(
            "<p>An administrator initiated an account deletion request.</p>"
            "<p>If you agree, enter this one-time code in your account deletion screen:</p>"
            f"<p style='font-size:28px;font-weight:bold'>{otp}</p>"
            "<p>It expires in 10 minutes. If you do not agree, do not share the code.</p>"
        ),
        plain_text=(
            "An administrator initiated an account deletion request. "
            f"Your confirmation code is {otp}. It expires in 10 minutes. Do not share it."
        ),
        user_id=user_id,
    )
    if not sent:
        await cache.delete(f"deletion_otp:{user_id}")
        await cache.delete(cooldown_key)
        raise ServiceUnavailableError(
            "The account owner could not be notified. No deletion was performed."
        )
    db.add(
        AuditLog(
            id=uuid.uuid4(),
            actor_id=principal.user_id,
            action="admin.account_deletion.requested",
            subject_id=user_id,
            request_id=None,
            metadata_={
                "reason": payload.reason.strip(),
                "confirmation_required_from_account_owner": True,
                "status": "awaiting_owner_confirmation",
            },
            created_at=datetime.now(UTC),
        )
    )
    await db.commit()
    return {
        "status": "awaiting_owner_confirmation",
        "message": "The account owner has been sent a confirmation code. No data has been deleted.",
    }


@router.get("/users/{user_id}/deletion-status", response_model=dict[str, object])
async def get_admin_account_deletion_status(
    user_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    """Allow active administrators to inspect one account's deletion job state."""
    req = await db.scalar(
        select(AccountDeletionRequest)
        .where(AccountDeletionRequest.user_id == user_id)
        .order_by(AccountDeletionRequest.created_at.desc())
        .limit(1)
    )
    if req is not None:
        return {
            "event_id": str(req.outbox_event_id or req.id),
            "status": req.status,
            "stage": req.processing_stage,
            "attempts": req.attempts or 0,
            "requested_at": req.created_at,
            "next_attempt_at": req.next_attempt_at,
            "completed_at": req.completed_at,
            "last_error_category": req.last_error_category,
        }
    return {
        "event_id": None,
        "status": "not_requested",
        "stage": None,
        "attempts": 0,
        "requested_at": None,
        "next_attempt_at": None,
        "completed_at": None,
        "last_error_category": None,
    }


@router.post("/jobs/{event_id}/retry", response_model=dict[str, str])
async def retry_account_deletion_job(
    event_id: uuid.UUID,
    payload: AdminDeletionRetryRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Allow an active administrator to expedite a retryable deletion job."""
    reason = payload.reason.strip()
    if len(reason) < 10:
        raise BadRequestError("Provide an audit reason of at least 10 characters.")

    active_admin = await db.scalar(
        select(UserRole.id)
        .join(User, User.id == UserRole.user_id)
        .where(
            UserRole.user_id == principal.user_id,
            UserRole.role_key == "admin",
            UserRole.revoked_at.is_(None),
            User.status == "active",
            User.email_verified_at.is_not(None),
        )
        .with_for_update(of=UserRole)
    )
    if active_admin is None:
        raise ForbiddenError("Administrator access is no longer active.")

    event = await db.scalar(
        select(OutboxEvent)
        .where(
            OutboxEvent.id == event_id,
            OutboxEvent.event_type == "account.deletion.execute",
        )
        .with_for_update()
    )
    if event is None:
        raise NotFoundError("Account deletion job not found.")
    if event.status == "processed":
        raise ConflictError("This account deletion job has already completed.")
    if event.status not in {"pending", "failed"}:
        raise ConflictError("This account deletion job cannot be retried in its current state.")
    if (event.attempts or 0) < 1 and event.status != "failed":
        raise ConflictError("This deletion job has not failed and does not need a manual retry.")

    try:
        subject_id = uuid.UUID(str((event.payload or {}).get("user_id")))
    except (ValueError, TypeError, AttributeError) as exc:
        raise BadRequestError("The deletion job does not contain a valid account ID.") from exc

    previous_stage = event.processing_stage
    previous_error = event.last_error_category
    event.status = "pending"
    event.next_attempt_at = datetime.now(UTC)
    event.processing_stage = "admin_retry_requested"
    deletion_request = await db.scalar(
        select(AccountDeletionRequest).where(AccountDeletionRequest.outbox_event_id == event.id)
    )
    if isinstance(deletion_request, AccountDeletionRequest):
        deletion_request.status = "queued"
        deletion_request.processing_stage = "admin_retry_requested"
        deletion_request.next_attempt_at = event.next_attempt_at
    db.add(
        AuditLog(
            id=uuid.uuid4(),
            actor_id=principal.user_id,
            action="admin.account_deletion.retry_requested",
            subject_id=subject_id,
            request_id=None,
            metadata_={
                "reason": reason,
                "outbox_event_id": str(event.id),
                "attempts": event.attempts,
                "previous_stage": previous_stage,
                "previous_error_category": previous_error,
            },
            created_at=datetime.now(UTC),
        )
    )
    await db.commit()
    return {
        "status": "pending",
        "message": "The deletion job has been queued for immediate retry.",
    }


@router.get("/queue-health", response_model=dict[str, object])
async def get_account_deletion_queue_health(
    db: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    """Return aggregate queue health without exposing account identifiers."""
    pending_count = await db.scalar(
        select(func.count(OutboxEvent.id)).where(
            OutboxEvent.event_type == "account.deletion.execute",
            OutboxEvent.status == "pending",
        )
    )
    retrying_count = await db.scalar(
        select(func.count(OutboxEvent.id)).where(
            OutboxEvent.event_type == "account.deletion.execute",
            OutboxEvent.status == "pending",
            OutboxEvent.attempts >= 5,
        )
    )
    oldest_pending = await db.scalar(
        select(func.min(OutboxEvent.created_at)).where(
            OutboxEvent.event_type == "account.deletion.execute",
            OutboxEvent.status == "pending",
        )
    )
    return {
        "pending_count": (pending_count or 0),
        "retrying_over_five_attempts": (retrying_count or 0),
        "oldest_pending_at": oldest_pending,
    }
