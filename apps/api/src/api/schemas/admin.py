import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class AdminUserProfile(BaseModel):
    user_id: uuid.UUID
    display_name: str | None = None
    email: str | None = None
    curriculum: str | None = None
    grade_level: str | None = None
    role: str
    status: str = "active"
    plan_key: str = "free"
    conversation_count: int = 0
    created_at: datetime


class AdminUserListResponse(BaseModel):
    users: list[AdminUserProfile]
    total: int


class UpdateUserStatusRequest(BaseModel):
    status: Literal["active", "suspended"]
    reason: str = Field(..., min_length=5, max_length=500)


class UpdateUserStatusResponse(BaseModel):
    user_id: uuid.UUID
    previous_status: str
    new_status: str
    revoked_assignments: int = 0
    revoked_memberships: int = 0
    updated_at: datetime


class AdminAuditLogItem(BaseModel):
    id: uuid.UUID
    actor_id: uuid.UUID | None = None
    action: str
    subject_id: uuid.UUID | None = None
    request_id: str | None = None
    metadata: dict[str, str | int | float | bool | None] = Field(default_factory=dict)
    created_at: datetime


class AdminAuditLogListResponse(BaseModel):
    items: list[AdminAuditLogItem]
    total: int


class AdminNotificationHealthResponse(BaseModel):
    pending_outbox_events: int
    due_outbox_events: int
    failed_outbox_events: int
    oldest_pending_at: datetime | None = None
    processed_outbox_events_24h: int
    failed_email_deliveries_24h: int
    last_email_failure_at: datetime | None = None


class AdminDailyActivityItem(BaseModel):
    date: str
    new_users: int = 0
    conversations: int = 0
    messages: int = 0
    quiz_attempts: int = 0
    completed_study_items: int = 0


class AdminPlatformReportResponse(BaseModel):
    period_days: int
    totals: AdminDailyActivityItem
    daily: list[AdminDailyActivityItem]
    pending_teacher_applications: int
    pending_school_memberships: int


class UpdateUserRoleRequest(BaseModel):
    role: str = Field(..., pattern="^(student|teacher|admin)$")
    reason: str = Field(..., min_length=1, max_length=500)

    @field_validator("reason")
    @classmethod
    def require_nonempty_reason(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("A reason is required for every role change.")
        return normalized


class UpdateUserRoleResponse(BaseModel):
    user_id: uuid.UUID
    previous_role: str
    new_role: str
    updated_at: datetime


class UpdateUserPlanRequest(BaseModel):
    plan_key: Literal["free", "pro"]
    duration_days: int = Field(default=30, ge=1, le=3650)


class UpdateUserPlanResponse(BaseModel):
    user_id: uuid.UUID
    plan_key: str
    expires_at: datetime | None = None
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


class AdminBroadcastRequest(BaseModel):
    audience: Literal["notifications", "weekly_digest", "all_subscribed"] = "all_subscribed"
    title: str = Field(..., min_length=1, max_length=200)
    body: str = Field(..., min_length=1, max_length=4000)
    link: str | None = Field(default=None, max_length=512)
    send_email: bool = False
    send_newsletter_email: bool = False
    send_push: bool = False
    send_in_app: bool = True


class AdminBroadcastResponse(BaseModel):
    ok: bool = True
    audience: str
    recipients_count: int
    emails_sent: int = 0
    newsletter_emails_sent: int = 0
    newsletter_emails_failed: int = 0
    newsletter_failure_reasons: dict[str, int] = Field(default_factory=dict)
    push_sent: int = 0
    push_failed: int = 0
    push_failure_reasons: dict[str, int] = Field(default_factory=dict)
    in_app_created: int = 0
