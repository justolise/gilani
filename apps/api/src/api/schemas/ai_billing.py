"""Admin API schemas for AI model catalogue, prices and routing policies."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

AITaskType = Literal[
    "chat",
    "quiz_generation",
    "study_plan_generation",
    "thread_title",
    "rag_query_embedding",
    "quiz_rag_embedding",
    "note_embedding",
    "global_resource_embedding",
    "audio_transcription",
]
AIRoutingTaskType = Literal[
    "chat",
    "quiz_generation",
    "study_plan_generation",
    "thread_title",
    "audio_transcription",
]
AIProviderKey = Literal["gemini", "openai", "anthropic", "groq"]


class AIModelCreateRequest(BaseModel):
    provider_key: AIProviderKey
    model_key: str = Field(min_length=1, max_length=160, pattern=r"^[A-Za-z0-9._:/-]+$")
    display_name: str = Field(min_length=1, max_length=160)
    supported_tasks: list[AITaskType] = Field(min_length=1, max_length=20)
    capabilities: dict[str, Any] = Field(default_factory=dict)
    context_window_tokens: int | None = Field(default=None, gt=0)
    max_output_tokens: int | None = Field(default=None, gt=0)
    enabled: bool = False
    routing_priority: int = Field(default=100, ge=0)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("model_key")
    @classmethod
    def reject_provider_endpoints(cls, value: str) -> str:
        if "://" in value or value.startswith("//"):
            raise ValueError("Model IDs cannot contain provider endpoints.")
        return value


class AIModelUpdateRequest(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=160)
    supported_tasks: list[AITaskType] | None = Field(default=None, min_length=1, max_length=20)
    capabilities: dict[str, Any] | None = None
    context_window_tokens: int | None = Field(default=None, gt=0)
    max_output_tokens: int | None = Field(default=None, gt=0)
    enabled: bool | None = None
    routing_priority: int | None = Field(default=None, ge=0)
    metadata: dict[str, Any] | None = None


class AIModelResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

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
    metadata: dict[str, Any] = Field(default_factory=dict)
    active_price_version: AIModelPriceResponse | None = None
    created_at: datetime
    updated_at: datetime


class AIModelListResponse(BaseModel):
    items: list[AIModelResponse]
    total: int


class AIModelPriceCreateRequest(BaseModel):
    currency: Literal["USD"] = "USD"
    input_usd_per_million: Decimal = Field(ge=0)
    output_usd_per_million: Decimal = Field(ge=0)
    cached_input_usd_per_million: Decimal | None = Field(default=None, ge=0)
    reasoning_usd_per_million: Decimal | None = Field(default=None, ge=0)
    cache_write_usd_per_million: Decimal | None = Field(default=None, ge=0)
    input_credits_per_million: Decimal | None = Field(default=None, ge=0)
    output_credits_per_million: Decimal | None = Field(default=None, ge=0)
    cached_input_credits_per_million: Decimal | None = Field(default=None, ge=0)
    reasoning_credits_per_million: Decimal | None = Field(default=None, ge=0)
    cache_write_credits_per_million: Decimal | None = Field(default=None, ge=0)
    audio_input_usd_per_minute: Decimal | None = Field(default=None, ge=0)
    audio_input_usd_per_million: Decimal | None = Field(default=None, ge=0)
    audio_input_credits_per_million: Decimal | None = Field(default=None, ge=0)
    audio_usd_per_minute: Decimal | None = Field(default=None, ge=0)
    audio_credits_per_minute: Decimal | None = Field(default=None, ge=0)
    audio_output_usd_per_minute: Decimal | None = Field(default=None, ge=0)
    audio_input_credits_per_minute: Decimal | None = Field(default=None, ge=0)
    audio_output_credits_per_minute: Decimal | None = Field(default=None, ge=0)
    effective_from: datetime | None = None
    source_reference: str = Field(min_length=1, max_length=500)

    @field_validator("source_reference")
    @classmethod
    def require_https_source_reference(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized.startswith("https://"):
            raise ValueError("source_reference must be an HTTPS provider pricing reference.")
        return normalized

    @field_validator("effective_from")
    @classmethod
    def validate_effective_from_timezone(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is None:
            raise ValueError("effective_from must include a timezone.")
        return value


class AIModelPriceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    model_id: uuid.UUID
    version: int
    currency: str
    input_usd_per_million: Decimal
    output_usd_per_million: Decimal
    cached_input_usd_per_million: Decimal | None
    reasoning_usd_per_million: Decimal | None
    cache_write_usd_per_million: Decimal | None
    input_credits_per_million: Decimal | None
    output_credits_per_million: Decimal | None
    cached_input_credits_per_million: Decimal | None
    reasoning_credits_per_million: Decimal | None
    cache_write_credits_per_million: Decimal | None
    audio_input_usd_per_minute: Decimal | None
    audio_input_usd_per_million: Decimal | None
    audio_input_credits_per_million: Decimal | None
    audio_usd_per_minute: Decimal | None
    audio_credits_per_minute: Decimal | None
    audio_output_usd_per_minute: Decimal | None
    audio_input_credits_per_minute: Decimal | None
    audio_output_credits_per_minute: Decimal | None
    effective_from: datetime
    effective_to: datetime | None
    source_reference: str | None
    created_by: uuid.UUID | None
    created_at: datetime


class AIModelPriceListResponse(BaseModel):
    items: list[AIModelPriceResponse]
    total: int


class AITaskRoutingPolicyUpsertRequest(BaseModel):
    task_type: AIRoutingTaskType
    plan_key: str = Field(default="*", min_length=1, max_length=64)
    primary_model_id: uuid.UUID
    fallback_model_ids: list[uuid.UUID] = Field(default_factory=list, max_length=10)
    allow_fallback: bool = True
    max_input_tokens: int | None = Field(default=None, gt=0)
    max_output_tokens: int | None = Field(default=None, gt=0)
    max_operation_cost_usd: Decimal | None = Field(default=None, ge=0)
    max_operation_credits: int | None = Field(default=None, ge=0)
    enabled: bool = False

    @field_validator("fallback_model_ids")
    @classmethod
    def validate_unique_fallbacks(cls, value: list[uuid.UUID]) -> list[uuid.UUID]:
        if len(value) != len(set(value)):
            raise ValueError("Fallback model IDs must be unique.")
        return value

    @model_validator(mode="after")
    def require_budgets_when_enabled(self) -> AITaskRoutingPolicyUpsertRequest:
        if self.enabled and (
            self.max_input_tokens is None
            or self.max_output_tokens is None
            or self.max_operation_cost_usd is None
        ):
            raise ValueError(
                "Enabled routing policies require input, output and provider-cost budgets."
            )
        return self


class AITaskRoutingPolicyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    task_type: str
    plan_key: str
    primary_model_id: uuid.UUID
    fallback_model_ids: list[str]
    allow_fallback: bool
    max_input_tokens: int | None
    max_output_tokens: int | None
    max_operation_cost_usd: Decimal | None
    max_operation_credits: int | None
    version: int
    enabled: bool
    created_by: uuid.UUID | None
    updated_by: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class AITaskRoutingPolicyListResponse(BaseModel):
    items: list[AITaskRoutingPolicyResponse]
    total: int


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
    usage_event_count: int = 0
    status: str
    expires_at: datetime
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AIReservationWriteOffRequest(BaseModel):
    reason: str = Field(min_length=10, max_length=500)


class AIReservationReleaseRequest(BaseModel):
    reason: str = Field(min_length=10, max_length=500)

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, value: str) -> str:
        normalized = value.strip()
        if len(normalized) < 10:
            raise ValueError("reason must contain at least 10 non-whitespace characters.")
        return normalized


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


AIModelResponse.model_rebuild()
