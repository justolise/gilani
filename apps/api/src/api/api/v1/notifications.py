"""
In-App & Scheduled Notifications REST API (/v1/notifications).

Endpoints:
  GET    /v1/notifications             -> list user's notifications (newest first)
  PATCH  /v1/notifications/mark-read   -> mark all or selected notifications as read
  DELETE /v1/notifications/{id}        -> delete a single notification
  DELETE /v1/notifications             -> delete all notifications for the user
  POST   /v1/notifications/push/subscribe    -> register Web Push subscription
  DELETE /v1/notifications/push/unsubscribe  -> revoke Web Push subscription
  POST   /v1/notifications/digest            -> weekly study digest trigger (Cron)
  POST   /v1/notifications/email             -> teacher reply / study reminder email (Teacher/Admin)
"""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.dependencies import get_current_principal, verify_cron_secret
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.config import settings
from api.core.dependencies import get_db
from api.schemas.notifications import (
    MarkReadRequest,
    MarkReadResponse,
    NotificationListResponse,
    PushSubscribeRequest,
    PushSubscribeResponse,
    SendNotificationEmailRequest,
    SendNotificationEmailResponse,
    WeeklyDigestDispatchResponse,
)
from api.services.notification_service import NotificationService

router = APIRouter(prefix="/notifications", tags=["notifications"])


# ─────────────────────────────────────────────────────────────────────────────
# 1. In-App Notification Feed & Status
# ─────────────────────────────────────────────────────────────────────────────


@router.get(
    "",
    response_model=NotificationListResponse,
    status_code=status.HTTP_200_OK,
    summary="List in-app notifications",
    description="Fetch notifications for the authenticated user, ordered newest first.",
)
async def list_notifications(
    limit: int = Query(default=20, ge=1, le=100),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> NotificationListResponse:
    """List in-app notifications for the user."""
    return await NotificationService(db).list_user_notifications(principal, limit=limit)


@router.patch(
    "/mark-read",
    response_model=MarkReadResponse,
    status_code=status.HTTP_200_OK,
    summary="Mark notifications as read",
    description="Mark all or selected notification IDs as read for the authenticated user.",
)
async def mark_notifications_read(
    payload: MarkReadRequest | None = None,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> MarkReadResponse:
    """Mark notifications read."""
    return await NotificationService(db).mark_notifications_read(principal, payload=payload)


@router.delete(
    "/{notification_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a single notification",
    description="Permanently delete a notification belonging to the authenticated user.",
)
async def delete_notification(
    notification_id: uuid.UUID,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete a single notification."""
    await NotificationService(db).delete_notification(principal, notification_id)


@router.delete(
    "",
    response_model=dict[str, Any],
    status_code=status.HTTP_200_OK,
    summary="Clear all notifications",
    description="Delete all notifications in the user's inbox.",
)
async def clear_all_notifications(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Clear all notifications."""
    return await NotificationService(db).clear_all_notifications(principal)


# ─────────────────────────────────────────────────────────────────────────────
# 2. Web Push Notification Subscriptions
# ─────────────────────────────────────────────────────────────────────────────


@router.get(
    "/push/public-key",
    response_model=dict[str, str],
    status_code=status.HTTP_200_OK,
    summary="Get the public VAPID key",
    description="Returns the public VAPID key required by browsers to subscribe to Web Push.",
)
async def get_push_public_key() -> dict[str, str]:
    """Expose only the public VAPID key; fail clearly when runtime config is absent."""
    public_key = settings.vapid_public_key.strip()
    if not public_key or not settings.vapid_private_key.strip():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Web Push is not configured on this API instance. Check "
                "VAPID_PUBLIC_KEY and VAPID_PRIVATE_KEY on the backend service, "
                "then restart or redeploy it."
            ),
        )
    return {"public_key": public_key}


@router.post(
    "/push/subscribe",
    response_model=PushSubscribeResponse,
    status_code=status.HTTP_200_OK,
    summary="Subscribe to Web Push",
    description="Save the W3C PushSubscription into the user's permanent settings.",
)
async def subscribe_push_notifications(
    payload: PushSubscribeRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> PushSubscribeResponse:
    """Register Web Push subscription."""
    return await NotificationService(db).subscribe_push(principal, payload)


@router.delete(
    "/push/unsubscribe",
    response_model=PushSubscribeResponse,
    status_code=status.HTTP_200_OK,
    summary="Unsubscribe from Web Push",
    description="Remove the W3C PushSubscription from the user's permanent settings.",
)
async def unsubscribe_push_notifications(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> PushSubscribeResponse:
    """Remove Web Push subscription."""
    return await NotificationService(db).unsubscribe_push(principal)


# ─────────────────────────────────────────────────────────────────────────────
# 3. Scheduled & Targeted Notifications
# ─────────────────────────────────────────────────────────────────────────────


@router.post(
    "/digest",
    response_model=WeeklyDigestDispatchResponse,
    status_code=status.HTTP_200_OK,
    summary="Dispatch weekly study digest",
    description=(
        "Dispatches weekly progress digest emails to subscribed learners. "
        "Requires valid Cron authentication."
    ),
)
async def dispatch_weekly_digest(
    _authorized: bool = Depends(verify_cron_secret),
    db: AsyncSession = Depends(get_db),
) -> WeeklyDigestDispatchResponse:
    """Trigger the weekly study digest for all subscribers (Cron or scheduler only)."""
    return await NotificationService(db).dispatch_weekly_digest()


@router.post(
    "/email",
    response_model=SendNotificationEmailResponse,
    status_code=status.HTTP_200_OK,
    summary="Send targeted notification email",
    description=(
        "Send a teacher reply or study reminder email. Restricted to Teacher and Admin roles."
    ),
)
async def send_notification_email_endpoint(
    payload: SendNotificationEmailRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> SendNotificationEmailResponse:
    """Send targeted notification email."""
    return await NotificationService(db).send_notification_email(principal, payload)
