"""Public learner-facing billing and usage response schemas."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict


class AICreditSummaryResponse(BaseModel):
    active_plan: str
    purchased_credits: int
    included_credits_remaining: int
    included_period_start: date | None
    included_period_end: date | None
    monthly_included_credits: int
    max_operation_credits: int


class AIUsageItemResponse(BaseModel):
    id: uuid.UUID
    task_type: str
    provider_key: str
    model_key: str
    status: str
    input_tokens: int
    output_tokens: int
    cached_input_tokens: int
    reasoning_tokens: int
    total_tokens: int
    customer_charge_credits: int | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AIUsageHistoryResponse(BaseModel):
    items: list[AIUsageItemResponse]
    limit: int
