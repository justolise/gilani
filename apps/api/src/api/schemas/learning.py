"""
Pydantic v2 schemas for the learning domain (threads, messages, feedback, escalations).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

# ─────────────────────────── Threads ───────────────────────────────────────


class ThreadResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    title: str | None = None
    subject: str | None = None
    curriculum: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class ThreadListResponse(BaseModel):
    threads: list[ThreadResponse]
    total: int


class CreateThreadRequest(BaseModel):
    title: str | None = Field(default=None, max_length=255)
    subject: str | None = Field(default=None, max_length=64)
    curriculum: str | None = Field(default=None, max_length=32)


class UpdateThreadRequest(BaseModel):
    title: str = Field(min_length=1, max_length=255)


# ─────────────────────────── Messages ──────────────────────────────────────


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    conversation_id: uuid.UUID
    role: str
    content: str
    parts: list[Any] = Field(default_factory=list)
    status: str = "complete"
    created_at: datetime | None = None


class MessageListResponse(BaseModel):
    messages: list[MessageResponse]
    total: int


# ─────────────────────────── Chat Send ─────────────────────────────────────


class ChatMessageInput(BaseModel):
    role: str = Field(pattern=r"^(user|assistant|system|tool)$")
    content: str = Field(max_length=50_000)


class SendMessageRequest(BaseModel):
    messages: list[ChatMessageInput] = Field(min_length=1, max_length=100)
    model: str | None = Field(default=None, max_length=80)
    is_retry: bool = False
    attachment_url: str | None = Field(default=None, max_length=1000)


# ─────────────────────────── Feedback ──────────────────────────────────────


class FeedbackRequest(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str | None = Field(default=None, max_length=2000)


class FeedbackResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    message_id: uuid.UUID
    rating: int
    comment: str | None = None
    created_at: datetime | None = None


# ─────────────────────────── Escalations ───────────────────────────────────


class EscalationRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=500)
    reviewer_id: uuid.UUID | None = None


class EscalationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    conversation_id: uuid.UUID
    status: str
    reason: str | None = None
    reviewer_id: uuid.UUID | None = None
    created_at: datetime | None = None
    already_open: bool = False
