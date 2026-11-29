"""Pydantic schemas for In-App Notifications."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class NotificationItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: uuid.UUID
    title: str
    message: str = Field(default="", validation_alias="body")
    type: str = "info"
    read: bool = False
    link: str | None = None
    created_at: datetime | None = None


class NotificationListResponse(BaseModel):
    items: list[NotificationItemResponse]
    unread_count: int


class MarkReadRequest(BaseModel):
    notification_ids: list[uuid.UUID] | None = None  # None = mark all read


class MarkReadResponse(BaseModel):
    marked_count: int


class PushSubscribeRequest(BaseModel):
    subscription: dict[str, Any] = Field(
        ...,
        description="W3C PushSubscription JSON object containing endpoint and keys (p256dh, auth)",
    )


class PushSubscribeResponse(BaseModel):
    ok: bool = True


class WeeklyDigestDispatchResponse(BaseModel):
    ok: bool = True
    sent: int
    failed: int
    total_eligible: int


class SendNotificationEmailRequest(BaseModel):
    target_user_id: uuid.UUID
    type: str = Field(..., description="'teacher_reply' or 'study_reminder'")
    payload: dict[str, Any] = Field(default_factory=dict)


class SendNotificationEmailResponse(BaseModel):
    ok: bool = True
    message: str = "Email dispatched successfully."
