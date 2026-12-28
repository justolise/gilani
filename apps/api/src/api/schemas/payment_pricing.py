"""Admin contracts for effective-dated M-Pesa payment pricing."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class PaymentPriceVersionCreateRequest(BaseModel):
    plan_key: Literal["pro", "topup"]
    amount_kes: int | None = Field(default=None, gt=0, le=10_000_000)
    tokens_per_kes: int | None = Field(default=None, gt=0, le=1_000_000_000)
    minimum_amount_kes: int | None = Field(default=None, gt=0, le=1_000_000)
    effective_from: datetime | None = None
    source_reference: str | None = Field(default=None, max_length=500)
    change_reason: str = Field(min_length=10, max_length=500)

    @field_validator("effective_from")
    @classmethod
    def require_timezone(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is None:
            raise ValueError("effective_from must include a timezone.")
        return value

    @field_validator("source_reference")
    @classmethod
    def validate_source_reference(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized.startswith("https://"):
            raise ValueError("source_reference must be an HTTPS pricing reference.")
        return normalized

    @field_validator("change_reason")
    @classmethod
    def validate_change_reason(cls, value: str) -> str:
        normalized = value.strip()
        if len(normalized) < 10:
            raise ValueError("change_reason must contain at least 10 non-whitespace characters.")
        return normalized

    @model_validator(mode="after")
    def validate_plan_price_shape(self) -> PaymentPriceVersionCreateRequest:
        if self.plan_key == "pro":
            if (
                self.amount_kes is None
                or self.tokens_per_kes is not None
                or self.minimum_amount_kes is not None
            ):
                raise ValueError(
                    "Pro pricing requires amount_kes and forbids top-up conversion fields."
                )
        elif (
            self.amount_kes is not None
            or self.tokens_per_kes is None
            or self.minimum_amount_kes is None
        ):
            raise ValueError(
                "Top-up pricing requires tokens_per_kes and minimum_amount_kes only."
            )
        return self


class PaymentPriceVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    plan_key: str
    version: int
    currency: str
    amount_kes: int | None
    tokens_per_kes: int | None
    minimum_amount_kes: int | None
    effective_from: datetime
    effective_to: datetime | None
    source_reference: str | None
    created_by: uuid.UUID | None
    created_at: datetime


class PaymentPriceVersionListResponse(BaseModel):
    items: list[PaymentPriceVersionResponse]
    total: int
