"""API contracts for administrator-controlled AI billing configuration."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class AIModelCreateRequest(BaseModel):
    provider_key: str = Field(min_length=2, max_length=40)
    model_key: str = Field(min_length=2, max_length=160)
    display_name: str = Field(min_length=2, max_length=160)
    supported_tasks: list[str] = Field(min_length=1, max_length=32)
    capabilities: dict[str, Any] = Field(default_factory=dict)
    context_window_tokens: int | None = Field(default=None, ge=1)
    max_output_tokens: int | None = Field(default=None, ge=1)
    enabled: bool = False
    routing_priority: int = Field(default=100, ge=0, le=10000)
    metadata: dict[str, Any] = Field(default_factory=dict)


class AIModelUpdateRequest(BaseModel):
    display_name: str | None = Field(default=None, min_length=2, max_length=160)
    supported_tasks: list[str] | None = Field(default=None, min_length=1, max_length=32)
    capabilities: dict[str, Any] | None = None
    context_window_tokens: int | None = Field(default=None, ge=1)
    max_output_tokens: int | None = Field(default=None, ge=1)
    enabled: bool | None = None
    routing_priority: int | None = Field(default=None, ge=0, le=10000)
    metadata: dict[str, Any] | None = None


class AIModelResponse(BaseModel):
    id: uuid.UUID
    provider_key: str
    model_key: str
    display_name: str
    supported_tasks: list[str]
    capabilities: dict[str, Any]
    context_window_tokens: int | None
    max_output_tokens: int | None
    enabled: bool
    routing_priority: int
    metadata: dict[str, Any] = Field(validation_alias="metadata_")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class AIModelPriceCreateRequest(BaseModel):
    currency: str = Field(default="USD", min_length=3, max_length=3)
    input_usd_per_million: Decimal = Field(ge=0)
    output_usd_per_million: Decimal = Field(ge=0)
    cached_input_usd_per_million: Decimal | None = Field(default=None, ge=0)
    reasoning_usd_per_million: Decimal | None = Field(default=None, ge=0)
    cache_write_usd_per_million: Decimal | None = Field(default=None, ge=0)
    audio_input_usd_per_million: Decimal | None = Field(default=None, ge=0)
    audio_input_credits_per_million: Decimal | None = Field(default=None, ge=0)
    audio_usd_per_minute: Decimal | None = Field(default=None, ge=0)
    audio_credits_per_minute: Decimal | None = Field(default=None, ge=0)
    input_credits_per_million: Decimal = Field(ge=0)
    output_credits_per_million: Decimal = Field(ge=0)
    cached_input_credits_per_million: Decimal | None = Field(default=None, ge=0)
    reasoning_credits_per_million: Decimal | None = Field(default=None, ge=0)
    cache_write_credits_per_million: Decimal | None = Field(default=None, ge=0)
    effective_from: datetime = Field(default_factory=lambda: datetime.now(UTC))
    source_reference: str | None = Field(default=None, max_length=500)


class AIModelPriceResponse(BaseModel):
    id: uuid.UUID
    model_id: uuid.UUID
    version: int
    currency: str
    input_usd_per_million: Decimal
    output_usd_per_million: Decimal
    cached_input_usd_per_million: Decimal | None
    reasoning_usd_per_million: Decimal | None
    cache_write_usd_per_million: Decimal | None
    audio_input_usd_per_million: Decimal | None
    audio_input_credits_per_million: Decimal | None
    audio_usd_per_minute: Decimal | None
    audio_credits_per_minute: Decimal | None
    input_credits_per_million: Decimal | None
    output_credits_per_million: Decimal | None
    cached_input_credits_per_million: Decimal | None
    reasoning_credits_per_million: Decimal | None
    cache_write_credits_per_million: Decimal | None
    effective_from: datetime
    effective_to: datetime | None
    source_reference: str | None

    model_config = ConfigDict(from_attributes=True)


class PlanEntitlementUpdateRequest(BaseModel):
    monthly_included_credits: int = Field(ge=0, le=10_000_000_000)
    max_operation_credits: int = Field(ge=0, le=10_000_000_000)
    enabled: bool = True
    billing_enabled: bool = False


class PlanEntitlementResponse(BaseModel):
    plan_key: str
    monthly_included_credits: int
    max_operation_credits: int
    enabled: bool
    billing_enabled: bool

    model_config = ConfigDict(from_attributes=True)


class AIUsageReportRow(BaseModel):
    provider_key: str
    model_key: str
    task_type: str
    call_count: int
    input_tokens: int
    output_tokens: int
    total_tokens: int
    provider_cost_usd: Decimal | None
    customer_charge_credits: int | None


class AIReservationReviewItem(BaseModel):
    id: uuid.UUID
    operation_id: uuid.UUID
    user_id: uuid.UUID
    plan_key: str
    reserved_credits: int
    settled_credits: int
    unpaid_credits: int
    status: str
    expires_at: datetime
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AIReservationWriteOffRequest(BaseModel):
    reason: str = Field(min_length=10, max_length=500)


class AIUsageHistoryItem(BaseModel):
    operation_id: uuid.UUID
    created_at: datetime
    task_type: str
    provider_key: str
    model_key: str
    status: str
    usage_source: str
    input_tokens: int
    output_tokens: int
    cached_input_tokens: int
    reasoning_tokens: int
    total_tokens: int
    quoted_customer_charge_credits: int | None
    quoted_customer_charge_exact: Decimal | None
