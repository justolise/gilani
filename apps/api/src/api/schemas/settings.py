"""
Pydantic schemas for User & Application Settings.
Role-aware configuration supporting Students, Teachers, and Administrators.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class LocaleSettings(BaseModel):
    """Language and regional formatting preferences."""

    language: str = Field(
        default="en",
        description="UI and tutor language (e.g., 'en', 'sw' for Swahili, 'fr').",
        max_length=10,
    )
    date_format: str = Field(
        default="YYYY-MM-DD",
        description="Display date formatting pattern.",
        max_length=20,
    )
    time_zone: str = Field(
        default="Africa/Nairobi",
        description="IANA time zone (defaults to EAT / Africa/Nairobi).",
        max_length=64,
    )


class PedagogicalSettings(BaseModel):
    """Pedagogical and AI tutor preferences."""

    tutor_tone: str = Field(
        default="encouraging",
        description="Tone of the AI tutor (e.g., 'encouraging', 'rigorous', 'socratic', 'direct').",
        max_length=50,
    )
    tutor_style: str = Field(
        default="socratic",
        description="Teaching style (e.g., 'socratic', 'explanatory', 'inquiry-based').",
        max_length=50,
    )
    tutor_depth: str = Field(
        default="standard",
        description="Depth of explanations ('foundational', 'standard', 'advanced', 'exam_prep').",
        max_length=50,
    )
    latex_auto_render: bool = Field(
        default=True,
        description="Render math and chemistry in client-side KaTeX automatically.",
    )
    code_execution_enabled: bool = Field(
        default=True,
        description="Allow AI to generate and evaluate executable code blocks.",
    )


class ConsentSettings(BaseModel):
    """Privacy, cookie storage, and compliance consents."""

    disclaimer_accepted: bool = Field(default=False)
    cookie_consent: bool = Field(
        default=False,
        description="Consent to store cookies/session preferences locally in the browser.",
    )
    cookie_categories: list[str] = Field(
        default_factory=lambda: ["necessary"],
        description="Allowed cookie categories (e.g., 'necessary', 'functional', 'analytics').",
    )
    analytics_consent: bool = Field(default=False)


class TeacherRoleSettings(BaseModel):
    """Specific settings applicable to teachers."""

    notification_email_on_escalation: bool = Field(default=True)
    auto_claim_subject_escalations: bool = Field(default=False)
    assigned_curricula: list[str] = Field(default_factory=list)
    specializations: list[str] = Field(default_factory=list)


class AdminRoleSettings(BaseModel):
    """System-wide administration toggles visible strictly to admins."""

    maintenance_mode: bool = Field(default=False)
    default_ai_model: str = Field(default="gemini-2.5-flash")
    ai_circuit_breaker_active: bool = Field(default=False)
    signups_enabled: bool = Field(default=True)


class SettingsResponse(BaseModel):
    """
    Complete Role-Aware Settings response.
    Returns tailored configurations according to user's assigned roles.
    """

    model_config = ConfigDict(from_attributes=True)

    user_id: uuid.UUID
    email: str | None
    roles: list[str]

    # Core profile settings
    display_name: str | None = None
    avatar_url: str | None = None
    curriculum: str | None = None
    grade_level: str | None = None
    onboarding_completed: bool = False

    # Preferences, locale & consent
    locale: LocaleSettings = Field(default_factory=LocaleSettings)
    pedagogy: PedagogicalSettings = Field(default_factory=PedagogicalSettings)
    consent: ConsentSettings = Field(default_factory=ConsentSettings)
    custom_preferences: dict[str, Any] = Field(default_factory=dict)

    # Role-gated settings (None if user lacks role)
    teacher_settings: TeacherRoleSettings | None = None
    admin_settings: AdminRoleSettings | None = None

    updated_at: datetime | None = None


class SettingsUpdateRequest(BaseModel):
    """
    Partial update payload for Settings.
    Protected fields are strictly filtered and role-guarded by the backend.
    """

    display_name: str | None = Field(default=None, max_length=120)
    avatar_url: str | None = Field(default=None, max_length=1024)
    curriculum: str | None = Field(default=None, max_length=120)
    grade_level: str | None = Field(default=None, max_length=120)
    onboarding_completed: bool | None = None

    locale: LocaleSettings | None = None
    pedagogy: PedagogicalSettings | None = None
    consent: ConsentSettings | None = None
    custom_preferences: dict[str, Any] | None = None

    # Role-specific updates (rejected if principal lacks required role)
    teacher_settings: TeacherRoleSettings | None = None
    admin_settings: AdminRoleSettings | None = None


class DeleteAccountRequest(BaseModel):
    """Payload to confirm account deletion with an email OTP code."""

    otp: str = Field(
        ...,
        min_length=6,
        max_length=8,
        description="6-digit verification code dispatched to the user's email address.",
    )


class AccountDeletionResponse(BaseModel):
    """Confirmation response after account deactivation and personal-data erasure."""

    deleted: bool
    user_id: uuid.UUID
    message: str
    status_token: str | None = None


class AccountExportResponse(BaseModel):
    """User data export containing owned records and account metadata."""

    exported_at: datetime
    user_id: uuid.UUID
    email: str | None
    roles: list[str]
    profile: dict[str, Any]
    threads_count: int
    notes_count: int
    quizzes_count: int
    plans_count: int
    data: dict[str, list[dict[str, Any]]] = Field(default_factory=dict)
    records: dict[str, list[dict[str, Any]]] = Field(default_factory=dict)


class SettingsEventRequest(BaseModel):
    action: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Event action, e.g. settings.consent_updated",
    )
    payload: dict[str, Any] = Field(default_factory=dict)


class SettingsEventResponse(BaseModel):
    ok: bool = True
    ignored: str | None = None
