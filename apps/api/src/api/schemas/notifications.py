"""Pydantic schemas for In-App Notifications."""

from __future__ import annotations

import uuid
from datetime import datetime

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
