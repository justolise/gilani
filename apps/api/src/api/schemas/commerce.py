"""
Pydantic schemas for the GilaniAI Commerce, Payments, and Rate Limits domain.
"""

from __future__ import annotations

import re
import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class MpesaInitiateRequest(BaseModel):
    """M-Pesa STK push payment initiation request."""

    phone: str = Field(
        ...,
        description="Kenyan phone number (07xx, 01xx, +2547xx, 2547xx)",
    )
    idempotency_key: uuid.UUID = Field(
        ...,
        description="Client-generated UUID reused for retries of this exact checkout attempt.",
    )
    plan: Literal["pro", "topup"] = Field(
        ...,
        description="Plan key or 'topup' for pay-as-you-go tokens",
    )
    amount: int | None = Field(
        default=None,
        ge=1,
        le=2_147_483_647,
        description=(
            "Amount in KES; the active server-owned top-up minimum is enforced at checkout."
        ),
    )

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v: str) -> str:
        clean = v.strip().replace(" ", "").replace("-", "")
        # Validates Kenyan phone numbers: 07xx, 01xx, +2547xx, +2541xx, 2547xx
        if not re.match(r"^(?:\+?254|0)[17]\d{8}$", clean):
            raise ValueError(
                "Invalid Kenyan phone number. Must be format 07xx, 01xx, or +2547xx/1xx."
            )
        # Normalize to 2547XXXXXXXX
        if clean.startswith("+"):
            clean = clean[1:]
        elif clean.startswith("0"):
            clean = f"254{clean[1:]}"
        return clean


class MpesaInitiateResponse(BaseModel):
    """Response returned upon successful STK push initiation."""

    payment_id: uuid.UUID
    checkout_request_id: str | None
    customer_message: str
    amount_kes: int
    plan: str


class MpesaCallbackItem(BaseModel):
    Name: str
    Value: Any = None


class MpesaCallbackMetadata(BaseModel):
    Item: list[MpesaCallbackItem] = Field(default_factory=list)


class MpesaStkCallbackBody(BaseModel):
    MerchantRequestID: str | None = None
    CheckoutRequestID: str
    ResultCode: int
    ResultDesc: str
    CallbackMetadata: MpesaCallbackMetadata | None = None


class MpesaCallbackPayload(BaseModel):
    Body: dict[str, Any]


class PaymentStatusResponse(BaseModel):
    """Detailed status of a payment intent."""

    id: uuid.UUID
    status: str
    amount_kes: int
    plan_key: str | None
    checkout_request_id: str | None
    provider_receipt: str | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class WalletBalanceResponse(BaseModel):
    """User wallet credit balances and subscription status."""

    balance_tokens: int
    purchased_credits: int
    included_credits_remaining: int
    billing_hold: bool = False
    included_period_end: date | None = None
    active_plan: str
    plan_expires_at: datetime | None = None


class PlanDetailsResponse(BaseModel):
    """Public pricing and feature metadata for plans."""

    id: str
    label: str
    description: str
    price_kes: int
    daily_messages: int
    daily_quizzes: int
    daily_planners: int
    daily_notes: int
    features: list[str]
    topup_tokens_per_kes: int
    topup_min_kes: int
    topup_non_expiring: bool = True
    topup_non_refundable: bool = True


class RateLimitStatusResponse(BaseModel):
    """Live rate limit quota and remaining usage for the current UTC+3 day."""

    plan: str
    available: bool = True
    daily_messages_limit: int
    daily_messages_remaining: int
    daily_quizzes_limit: int
    daily_quizzes_remaining: int
    daily_planners_limit: int
    daily_planners_remaining: int
    daily_notes_limit: int
    daily_notes_remaining: int
    resets_in_seconds: int
