"""
Pydantic schemas for the GilaniAI Passwordless Authentication domain.

Supports:
- Passwordless OTP dispatch via email or SMS phone.
- OTP verification returning Bearer session.
- Post-authentication onboarding / complete-profile endpoint
  (display_name, curriculum, and age declaration).
- Session refresh and logout.
- Google OAuth URL.
"""

from __future__ import annotations

import re
import uuid
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class OtpChannel:
    EMAIL = "email"
    SMS = "sms"


class SendOtpRequest(BaseModel):
    """
    Unified signin/signup request: Sends a 6-digit OTP code to email or phone number.
    User chooses the delivery destination (email or phone).
    """

    channel: Literal["email", "sms"] = Field(
        default="email",
        description="Delivery channel: 'email' or 'sms'",
    )
    destination: str = Field(
        ...,
        min_length=3,
        max_length=254,
        description=(
            "Recipient email address (e.g. user@example.com) or phone in E.164 (e.g. +254712345678)"
        ),
    )

    @field_validator("destination")
    @classmethod
    def validate_destination(cls, v: str) -> str:
        clean = v.strip().lower()
        if not clean:
            raise ValueError("Destination cannot be empty.")
        return clean


class VerifyOtpRequest(BaseModel):
    """
    Verifies a 6-digit OTP code against the chosen destination (email or phone).
    """

    channel: Literal["email", "sms"] = Field(
        default="email",
        description="Delivery channel: 'email' or 'sms'",
    )
    destination: str = Field(
        ...,
        description="The email or phone number where the code was sent",
    )
    token: str = Field(
        ...,
        min_length=6,
        max_length=64,
        description="6-digit OTP verification code",
    )

    @field_validator("destination")
    @classmethod
    def validate_destination(cls, v: str) -> str:
        return v.strip().lower()

    @field_validator("token")
    @classmethod
    def validate_token(cls, v: str) -> str:
        clean = v.strip()
        if not clean:
            raise ValueError("Token cannot be empty.")
        return clean


class CompleteProfileRequest(BaseModel):
    """
    First-time onboarding profile setup.
    Specifies the learner's display name, curriculum, and explicit age declaration.
    """

    model_config = ConfigDict(extra="forbid")

    display_name: str = Field(
        ...,
        min_length=2,
        max_length=50,
        description="Display name / username for the profile",
    )
    curriculum: str | None = Field(
        default="General",
        max_length=120,
        description="Curriculum, exam board, or degree program (e.g. KCSE, TVET, BSc CS)",
    )
    grade_level: str | None = Field(
        default=None,
        max_length=120,
        description="Class, grade, year, or academic level (e.g. Form 3, Grade 8, Year 2, Masters)",
    )
    age_confirmed_18_plus: bool = Field(
        ...,
        description="Explicit declaration that the user is at least 18 years old",
    )

    @field_validator("display_name")
    @classmethod
    def validate_display_name(cls, v: str) -> str:
        clean = v.strip()
        if not re.match(r"^[a-zA-Z0-9\s\-'.]+$", clean):
            raise ValueError(
                "Display name can only contain letters, numbers, spaces, hyphens, and apostrophes."
            )
        return clean


class GuardianConsentRequest(BaseModel):
    guardian_email: str = Field(..., min_length=5, max_length=320)

    @field_validator("guardian_email")
    @classmethod
    def validate_guardian_email(cls, value: str) -> str:
        normalized = value.strip().lower()
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", normalized):
            raise ValueError("Enter a valid parent or guardian email address.")
        return normalized


class GuardianConsentConfirmRequest(BaseModel):
    token: str = Field(..., min_length=32, max_length=128)
    guardian_name: str = Field(..., min_length=2, max_length=120)
    relationship: Literal["parent", "legal_guardian"]
    accepted: bool

    @field_validator("guardian_name")
    @classmethod
    def clean_guardian_name(cls, value: str) -> str:
        return value.strip()


class GuardianConsentResponse(BaseModel):
    status: Literal["pending", "approved", "declined", "withdrawn", "expired"]
    message: str


class RefreshSessionRequest(BaseModel):
    """Session refresh request."""

    refresh_token: str = Field(..., description="Valid refresh token")


class UserSessionProfile(BaseModel):
    """Authoritative user profile data returned with an authenticated session."""

    id: uuid.UUID
    email: str | None = None
    phone: str | None = None
    display_name: str | None = None
    roles: list[str] = Field(default_factory=list)
    curriculum: str | None = None
    onboarding_completed: bool = False

    model_config = ConfigDict(from_attributes=True)


class AuthSessionResponse(BaseModel):
    """Standard Bearer token session response."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int = 3600
    user: UserSessionProfile
    is_new_user: bool = False


class AuthMessageResponse(BaseModel):
    """Simple confirmation response."""

    message: str
    success: bool = True
    data: dict[str, Any] | None = None


class OAuthCodeExchangeRequest(BaseModel):
    """Authorization code and PKCE verifier returned by the OAuth callback."""

    code: str = Field(..., min_length=1, max_length=4096)
    code_verifier: str = Field(..., min_length=43, max_length=128)


class OAuthUrlResponse(BaseModel):
    """OAuth URL and one-time PKCE verifier for the web or mobile client."""

    url: str
    provider: str
    code_verifier: str
