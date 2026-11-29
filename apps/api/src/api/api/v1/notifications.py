"""
In-App Notifications REST API Routes (/v1/notifications).

Endpoints:
  GET    /v1/notifications             -> list user's notifications (newest first)
  PATCH  /v1/notifications/mark-read    -> mark all or selected notifications as read
  DELETE /v1/notifications/{id}        -> delete a single notification
  DELETE /v1/notifications             -> delete all notifications for the user
"""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.dependencies import get_current_principal
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.dependencies import get_db
from api.core.errors import NotFoundError
from api.db.models.communications import Notification
from api.schemas.notifications import (
    MarkReadRequest,
    MarkReadResponse,
    NotificationItemResponse,
    NotificationListResponse,
    PushSubscribeRequest,
    PushSubscribeResponse,
)

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("", response_model=NotificationListResponse)
async def list_notifications(
    limit: int = Query(default=20, ge=1, le=100),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> NotificationListResponse:
    """Fetch notifications for the authenticated user, newest first."""
    stmt = (
        select(Notification)
        .where(Notification.user_id == principal.user_id)
        .order_by(Notification.created_at.desc())
        .limit(limit)
    )
    rows = (await db.execute(stmt)).scalars().all()

    unread_stmt = select(func.count(Notification.id)).where(
        Notification.user_id == principal.user_id, Notification.read.is_(False)
    )
    unread_count = (await db.scalar(unread_stmt)) or 0

    items = [
        NotificationItemResponse(
            id=n.id,
            title=n.title,
            message=n.body,
            type=n.type,
            read=n.read,
            link=n.link,
            created_at=n.created_at,
        )
        for n in rows
    ]

    return NotificationListResponse(items=items, unread_count=unread_count)


@router.patch("/mark-read", response_model=MarkReadResponse)
async def mark_notifications_read(
    payload: MarkReadRequest | None = None,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> MarkReadResponse:
    """Mark all or specific notifications as read."""
    stmt = update(Notification).where(
        Notification.user_id == principal.user_id, Notification.read.is_(False)
    )
    if payload and payload.notification_ids:
        stmt = stmt.where(Notification.id.in_(payload.notification_ids))

    stmt = stmt.values(read=True)
    res = await db.execute(stmt)
    await db.commit()

    return MarkReadResponse(marked_count=res.rowcount)  # type: ignore[attr-defined]


@router.delete("/{notification_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_notification(
    notification_id: uuid.UUID,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete a single notification belonging to the authenticated user."""
    stmt = delete(Notification).where(
        Notification.id == notification_id, Notification.user_id == principal.user_id
    )
    res = await db.execute(stmt)
    if res.rowcount == 0:  # type: ignore[attr-defined]
        raise NotFoundError("Notification not found.")
    await db.commit()


@router.delete("", response_model=dict[str, Any])
async def clear_all_notifications(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Delete all notifications for the authenticated user."""
    stmt = delete(Notification).where(Notification.user_id == principal.user_id)
    res = await db.execute(stmt)
    await db.commit()
    return {"cleared": True, "deleted_count": res.rowcount}  # type: ignore[attr-defined]


@router.post("/push/subscribe", response_model=PushSubscribeResponse)
async def subscribe_push_notifications(
    payload: PushSubscribeRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> PushSubscribeResponse:
    """Save the web push notification subscription into the user's permanent settings."""
    from api.db.repositories.identity_repository import IdentityRepository

    repo = IdentityRepository(db)
    settings = await repo.get_or_create_settings(principal.user_id)
    prefs = (
        dict(settings.custom_preferences)
        if isinstance(settings.custom_preferences, dict)
        else {}
    )
    prefs["push_subscription"] = payload.subscription
    settings.custom_preferences = prefs
    await db.commit()
    return PushSubscribeResponse(ok=True)


@router.delete("/push/unsubscribe", response_model=PushSubscribeResponse)
async def unsubscribe_push_notifications(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> PushSubscribeResponse:
    """Remove web push notification subscription from the user's permanent settings."""
    from api.db.repositories.identity_repository import IdentityRepository

    repo = IdentityRepository(db)
    settings = await repo.get_or_create_settings(principal.user_id)
    prefs = (
        dict(settings.custom_preferences)
        if isinstance(settings.custom_preferences, dict)
        else {}
    )
    prefs.pop("push_subscription", None)
    settings.custom_preferences = prefs
    await db.commit()
    return PushSubscribeResponse(ok=True)
