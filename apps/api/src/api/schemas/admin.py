import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class AdminUserProfile(BaseModel):
    user_id: uuid.UUID
    display_name: str | None = None
    email: str | None = None
    curriculum: str | None = None
    grade_level: str | None = None
    role: str
    conversation_count: int = 0
    created_at: datetime


class AdminUserListResponse(BaseModel):
    users: list[AdminUserProfile]
    total: int


class UpdateUserRoleRequest(BaseModel):
    role: str = Field(..., pattern="^(student|teacher|admin)$")
    reason: str | None = Field(default=None, max_length=500)


class UpdateUserRoleResponse(BaseModel):
    user_id: uuid.UUID
    previous_role: str
    new_role: str
    updated_at: datetime


class AdminPlatformStats(BaseModel):
    total_conversations: int
    total_messages: int
    total_notes: int
    total_escalations: int
    open_escalations: int


class AdminEscalationItem(BaseModel):
    id: uuid.UUID
    conversation_id: uuid.UUID
    user_id: uuid.UUID
    user_display_name: str | None = None
    reason: str | None = None
    status: str
    reviewer_id: uuid.UUID | None = None
    created_at: datetime


class AdminPaymentItem(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    user_display_name: str | None = None
    amount_kes: int
    plan_key: str | None = None
    status: str
    provider_receipt: str | None = None
    created_at: datetime


class AdminRateLimitItem(BaseModel):
    action: str
    limit: int
    used: int
    remaining: int
    resets_in_seconds: int


class AdminUserRateLimitsResponse(BaseModel):
    user_id: uuid.UUID
    plan: str
    quotas: list[AdminRateLimitItem]


class AdminContactMessageItem(BaseModel):
    id: uuid.UUID
    name: str
    email: str
    message: str
    created_at: datetime


class AdminNewsletterSubscriberItem(BaseModel):
    id: uuid.UUID
    email: str
    subscribed: bool
    created_at: datetime


class StuckPaymentItem(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    user_display_name: str | None = None
    user_email: str | None = None
    amount_kes: int
    plan_key: str | None = None
    checkout_request_id: str | None = None
    created_at: datetime


class StuckPaymentsResponse(BaseModel):
    ok: bool = True
    stuck_count: int
    payments: list[StuckPaymentItem]


class AdminFeedbackItem(BaseModel):
    id: uuid.UUID
    message_id: uuid.UUID
    user_id: uuid.UUID
    user_display_name: str | None = None
    user_email: str | None = None
    rating: int
    comment: str | None = None
    created_at: datetime
