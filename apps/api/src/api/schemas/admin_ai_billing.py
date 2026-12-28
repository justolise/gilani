"""Administrator-controlled AI model, price and entitlement schemas."""
from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

AIProviderKey = Literal["gemini", "openai", "anthropic", "groq"]
AIPlanKey = Literal["free", "pro"]
AI_TASKS = frozenset(
    {
        "chat",
        "quiz_generation",
        "study_plan_generation",
        "thread_title",
        "note_embedding",
        "quiz_rag_embedding",
        "study_plan_rag_embedding",
        "global_resource_embedding",
        "audio_transcription",
        "marking",
    }
)


class AIModelCreateRequest(BaseModel):
    provider_key: AIProviderKey
    model_key: str = Field(min_length=1, max_length=160)
    display_name: str = Field(min_length=1, max_length=160)
    supported_tasks: list[str] = Field(min_length=1, max_length=20)
    capabilities: dict[str, bool] = Field(default_factory=dict)
    context_window_tokens: int | None = Field(default=None, ge=1)
    max_output_tokens: int | None = Field(default=None, ge=1)
    routing_priority: int = Field(default=100, ge=0, le=10000)
    enabled: bool = False

    @field_validator("model_key", "display_name")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("This field cannot be blank.")
        return normalized

    @field_validator("supported_tasks")
    @classmethod
    def validate_supported_tasks(cls, tasks: list[str]) -> list[str]:
        normalized = list(dict.fromkeys(task.strip() for task in tasks))
        invalid = sorted(set(normalized) - AI_TASKS)
        if invalid:
            raise ValueError(f"Unsupported AI task types: {', '.join(invalid)}")
        if not normalized:
            raise ValueError("At least one supported task is required.")
        return normalized


class AIModelUpdateRequest(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=160)
    supported_tasks: list[str] | None = Field(default=None, min_length=1, max_length=20)
    capabilities: dict[str, bool] | None = None
    context_window_tokens: int | None = Field(default=None, ge=1)
    max_output_tokens: int | None = Field(default=None, ge=1)
    routing_priority: int | None = Field(default=None, ge=0, le=10000)
    enabled: bool | None = None

    @field_validator("supported_tasks")
    @classmethod
    def validate_supported_tasks(cls, tasks: list[str] | None) -> list[str] | None:
        if tasks is None:
            return None
        normalized = list(dict.fromkeys(task.strip() for task in tasks))
        invalid = sorted(set(normalized) - AI_TASKS)
        if invalid:
            raise ValueError(f"Unsupported AI task types: {', '.join(invalid)}")
        if not normalized:
            raise ValueError("At least one supported task is required.")
        return normalized


class AIModelResponse(BaseModel):
    id: uuid.UUID
    provider_key: str
    model_key: str
    display_name: str
    supported_tasks: list[str]
    capabilities: dict[str, bool]
    context_window_tokens: int | None
    max_output_tokens: int | None
    enabled: bool
    routing_priority: int
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AIPriceVersionCreateRequest(BaseModel):
    input_usd_per_million: Decimal = Field(ge=0, max_digits=20, decimal_places=10)
    output_usd_per_million: Decimal = Field(ge=0, max_digits=20, decimal_places=10)
    cached_input_usd_per_million: Decimal = Field(
        default=Decimal("0"), ge=0, max_digits=20, decimal_places=10
    )
    reasoning_usd_per_million: Decimal = Field(
        default=Decimal("0"), ge=0, max_digits=20, decimal_places=10
    )
    cache_write_usd_per_million: Decimal = Field(
        default=Decimal("0"), ge=0, max_digits=20, decimal_places=10
    )
    input_credits_per_million: Decimal | None = Field(
        default=None, ge=0, max_digits=20, decimal_places=10
    )
    output_credits_per_million: Decimal | None = Field(
        default=None, ge=0, max_digits=20, decimal_places=10
    )
    cached_input_credits_per_million: Decimal | None = Field(
        default=None, ge=0, max_digits=20, decimal_places=10
    )
    reasoning_credits_per_million: Decimal | None = Field(
        default=None, ge=0, max_digits=20, decimal_places=10
    )
    cache_write_credits_per_million: Decimal | None = Field(
        default=None, ge=0, max_digits=20, decimal_places=10
    )
    effective_from: datetime | None = None
    source_reference: str = Field(min_length=3, max_length=500)

    @field_validator("source_reference")
    @classmethod
    def strip_source_reference(cls, value: str) -> str:
        normalized = value.strip()
        if len(normalized) < 3:
            raise ValueError("A verifiable pricing source is required.")
        return normalized


class AIPriceVersionResponse(BaseModel):
    id: uuid.UUID
    model_id: uuid.UUID
    version: int
    currency: str
    input_usd_per_million: Decimal
    output_usd_per_million: Decimal
    cached_input_usd_per_million: Decimal
    reasoning_usd_per_million: Decimal
    cache_write_usd_per_million: Decimal
    input_credits_per_million: Decimal | None
    output_credits_per_million: Decimal | None
    cached_input_credits_per_million: Decimal | None
    reasoning_credits_per_million: Decimal | None
    cache_write_credits_per_million: Decimal | None
    effective_from: datetime
    effective_to: datetime | None
    source_reference: str | None
    created_by: uuid.UUID | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AIPlanEntitlementUpdateRequest(BaseModel):
    monthly_included_credits: int = Field(ge=0, le=10_000_000_000)
    max_operation_credits: int = Field(ge=0, le=1_000_000_000)
    enabled: bool = True


class AIPlanEntitlementResponse(BaseModel):
    plan_key: str
    monthly_included_credits: int
    max_operation_credits: int
    enabled: bool
    updated_by: uuid.UUID | None

    model_config = ConfigDict(from_attributes=True)


class AIUsageCostGroup(BaseModel):
    billing_scope: str
    provider_key: str
    model_key: str
    request_count: int
    input_tokens: int
    output_tokens: int
    cached_input_tokens: int
    reasoning_tokens: int
    provider_cost_usd: Decimal | None
    quoted_customer_credits: Decimal | None


class AIUsageCostReportResponse(BaseModel):
    start_at: datetime
    end_at: datetime
    groups: list[AIUsageCostGroup]
    settled_customer_credits: int
    operations_needing_review: int
    unpriced_provider_calls: int
