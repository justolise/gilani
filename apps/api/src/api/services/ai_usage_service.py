"""Durable AI provider usage metering and versioned cost calculation.

This service records measured provider consumption separately from customer
billing. It deliberately does not debit wallets; reservations and settlement
are performed by the billing service after the pricing and entitlement policy
has been explicitly configured.
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.db.models.ai_billing import AIModelCatalog, AIModelPriceVersion, AIUsageEvent


def normalize_provider_usage(
    provider_key: str,
    usage: dict[str, int | float | str],
    *,
    fallback_total_tokens: int = 0,
) -> dict[str, int]:
    """Normalize Gemini, Anthropic and OpenAI-compatible usage to common fields."""
    provider = provider_key.strip().lower()
    if provider == "gemini":
        prompt = int(usage.get("prompt_token_count") or 0)
        output = int(usage.get("candidates_token_count") or 0)
        cached = int(usage.get("cached_content_token_count") or 0)
        reasoning = int(usage.get("thoughts_token_count") or 0)
        total = int(usage.get("total_token_count") or prompt + output + reasoning)
    elif provider == "anthropic":
        prompt = int(usage.get("prompt_token_count") or usage.get("input_tokens") or 0)
        output = int(usage.get("candidates_token_count") or usage.get("output_tokens") or 0)
        cached = int(
            usage.get("cached_content_token_count")
            or usage.get("cache_read_input_tokens")
            or 0
        )
        reasoning = int(usage.get("thoughts_token_count") or 0)
        total = int(usage.get("total_token_count") or prompt + output)
    else:
        prompt = int(usage.get("prompt_token_count") or usage.get("prompt_tokens") or 0)
        output = int(
            usage.get("candidates_token_count")
            or usage.get("completion_tokens")
            or 0
        )
        cached = int(usage.get("cached_content_token_count") or 0)
        reasoning = int(usage.get("thoughts_token_count") or 0)
        total = int(usage.get("total_token_count") or prompt + output)

    values = (prompt, output, cached, reasoning, total)
    if any(value < 0 for value in values):
        raise ValueError("Provider token usage cannot be negative.")
    cached = min(cached, prompt)
    total = max(total, prompt + output)
    if not any((prompt, output, cached, reasoning, total)) and fallback_total_tokens > 0:
        total = fallback_total_tokens
    return {
        "input_tokens": prompt,
        "output_tokens": output,
        "cached_input_tokens": cached,
        "reasoning_tokens": reasoning,
        "total_tokens": total,
    }


def calculate_provider_cost_usd(
    *,
    input_tokens: int,
    output_tokens: int,
    cached_input_tokens: int,
    input_price: Decimal,
    output_price: Decimal,
    cached_input_price: Decimal,
) -> Decimal:
    """Calculate USD cost per million tokens without double-pricing cached input."""
    cached = min(cached_input_tokens, input_tokens)
    regular_input = input_tokens - cached
    total = (
        Decimal(regular_input) * input_price
        + Decimal(cached) * cached_input_price
        + Decimal(output_tokens) * output_price
    ) / Decimal(1_000_000)
    return total.quantize(Decimal("0.0000000001"))


def calculate_customer_credits(
    *,
    input_tokens: int,
    output_tokens: int,
    cached_input_tokens: int,
    input_rate: Decimal | None,
    output_rate: Decimal | None,
    cached_input_rate: Decimal | None,
) -> int | None:
    """Calculate integer customer credits; None means the model is not billable yet."""
    if input_rate is None or output_rate is None or cached_input_rate is None:
        return None
    cached = min(cached_input_tokens, input_tokens)
    regular_input = input_tokens - cached
    raw = (
        Decimal(regular_input) * input_rate
        + Decimal(cached) * cached_input_rate
        + Decimal(output_tokens) * output_rate
    ) / Decimal(1_000_000)
    return int(raw.to_integral_value(rounding="ROUND_CEILING"))


class AIUsageService:
    """Persist immutable usage events and attach the effective provider price."""

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def record_provider_call(
        self,
        *,
        operation_id: uuid.UUID,
        provider_call_index: int,
        user_id: uuid.UUID,
        task_type: str,
        provider_key: str,
        model_key: str,
        usage: dict[str, int | float | str],
        assistant_message_id: uuid.UUID | None = None,
        request_id: str | None = None,
        status: str = "completed",
        fallback_total_tokens: int = 0,
        latency_ms: int | None = None,
        error_code: str | None = None,
        routing_policy_version: str | None = None,
    ) -> AIUsageEvent:
        now = datetime.now(UTC)
        normalized = normalize_provider_usage(
            provider_key,
            usage,
            fallback_total_tokens=fallback_total_tokens,
        )
        has_provider_usage = any(
            int(usage.get(key) or 0) > 0
            for key in (
                "prompt_token_count",
                "candidates_token_count",
                "total_token_count",
                "input_tokens",
                "output_tokens",
                "prompt_tokens",
                "completion_tokens",
            )
        )
        price_result = await self._db.execute(
            select(AIModelCatalog, AIModelPriceVersion)
            .join(AIModelPriceVersion, AIModelPriceVersion.model_id == AIModelCatalog.id)
            .where(
                AIModelCatalog.provider_key == provider_key.lower(),
                AIModelCatalog.model_key == model_key,
                AIModelCatalog.enabled.is_(True),
                AIModelPriceVersion.effective_from <= now,
                (AIModelPriceVersion.effective_to.is_(None))
                | (AIModelPriceVersion.effective_to > now),
            )
            .order_by(AIModelPriceVersion.effective_from.desc())
            .limit(1)
        )
        priced = price_result.first()
        provider_cost: Decimal | None = None
        price_version_id: uuid.UUID | None = None
        if priced is not None and has_provider_usage:
            _, price = priced
            provider_cost = calculate_provider_cost_usd(
                input_tokens=normalized["input_tokens"],
                output_tokens=normalized["output_tokens"],
                cached_input_tokens=normalized["cached_input_tokens"],
                input_price=price.input_usd_per_million,
                output_price=price.output_usd_per_million,
                cached_input_price=price.cached_input_usd_per_million,
            )
            price_version_id = price.id

        event = AIUsageEvent(
            id=uuid.uuid4(),
            operation_id=operation_id,
            provider_call_index=provider_call_index,
            user_id=user_id,
            assistant_message_id=assistant_message_id,
            request_id=request_id,
            task_type=task_type,
            provider_key=provider_key.lower(),
            model_key=model_key,
            status=status,
            usage_source="provider" if has_provider_usage else (
                "estimated" if normalized["total_tokens"] else "missing"
            ),
            input_tokens=normalized["input_tokens"],
            output_tokens=normalized["output_tokens"],
            cached_input_tokens=normalized["cached_input_tokens"],
            reasoning_tokens=normalized["reasoning_tokens"],
            total_tokens=normalized["total_tokens"],
            modality_usage={},
            provider_cost_usd=provider_cost,
            customer_charge_credits=0,
            price_version_id=price_version_id,
            routing_policy_version=routing_policy_version,
            latency_ms=latency_ms,
            error_code=error_code,
            metadata_={"pricing_status": "priced" if price_version_id else "unpriced"},
            created_at=now,
        )
        self._db.add(event)
        await self._db.flush()
        return event
