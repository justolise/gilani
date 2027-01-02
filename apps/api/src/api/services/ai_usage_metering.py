"""Provider-neutral token usage normalization and deterministic cost calculation."""

# isort: skip_file
from __future__ import annotations

from dataclasses import dataclass
from decimal import InvalidOperation, ROUND_CEILING, Decimal
from typing import Any


MILLION = Decimal(1_000_000)


@dataclass(frozen=True, slots=True)
class NormalizedUsage:
    """Normalized text-token usage while retaining provider-specific raw details."""

    input_tokens: int = 0
    output_tokens: int = 0
    cached_input_tokens: int = 0
    cache_write_input_tokens: int = 0
    reasoning_tokens: int = 0
    total_tokens: int = 0
    usage_source: str = "unknown"
    provider_usage: dict[str, Any] | None = None
    modality_usage: dict[str, Any] | None = None


@dataclass(frozen=True, slots=True)
class UsageCost:
    """Provider spend and exact/rounded customer credit charge."""

    provider_cost_usd: Decimal | None
    customer_charge_credits: int | None
    customer_charge_exact: Decimal | None


def _nonnegative_int(value: object) -> int:
    if isinstance(value, bool) or value is None:
        return 0
    if isinstance(value, (int, float, Decimal)):
        try:
            parsed = int(value)
        except (ValueError, OverflowError):
            return 0
    elif isinstance(value, str):
        try:
            parsed = int(value.strip())
        except ValueError:
            return 0
    else:
        return 0
    if parsed < 0:
        raise ValueError("Provider token usage cannot be negative.")
    return parsed


def normalize_provider_usage(
    provider_key: str,
    raw_usage: dict[str, Any] | None,
    *,
    fallback_total_tokens: int = 0,
) -> NormalizedUsage:
    """Normalize known Gemini, OpenAI-compatible and Anthropic usage schemas.

    OpenAI reasoning is a subset of completion tokens; Gemini thoughts are
    reported separately from candidate output. Provider-specific fields remain
    available for reconciliation and modality-specific pricing.
    """
    if not isinstance(raw_usage, dict) or not raw_usage:
        total = _nonnegative_int(fallback_total_tokens)
        return NormalizedUsage(
            total_tokens=total,
            usage_source="provider_total_only" if total else "unknown",
        )

    provider = provider_key.strip().lower()
    modality: dict[str, Any] = {}

    if provider in {"openai", "groq"}:
        input_tokens = _nonnegative_int(raw_usage.get("prompt_tokens"))
        raw_output_tokens = _nonnegative_int(raw_usage.get("completion_tokens"))
        total_tokens = _nonnegative_int(raw_usage.get("total_tokens"))
        prompt_details = raw_usage.get("prompt_tokens_details") or {}
        completion_details = raw_usage.get("completion_tokens_details") or {}
        cached_tokens = _nonnegative_int(
            prompt_details.get("cached_tokens") if isinstance(prompt_details, dict) else 0
        )
        reasoning_tokens = min(
            _nonnegative_int(
                completion_details.get("reasoning_tokens")
                if isinstance(completion_details, dict)
                else 0
            ),
            raw_output_tokens,
        )
        output_tokens = max(0, raw_output_tokens - reasoning_tokens)
        if isinstance(prompt_details, dict) and prompt_details:
            modality["prompt_tokens_details"] = prompt_details
        if isinstance(completion_details, dict) and completion_details:
            modality["completion_tokens_details"] = completion_details
    elif provider == "gemini":
        input_tokens = _nonnegative_int(raw_usage.get("prompt_token_count"))
        output_tokens = _nonnegative_int(raw_usage.get("candidates_token_count"))
        total_tokens = _nonnegative_int(raw_usage.get("total_token_count"))
        cached_tokens = _nonnegative_int(raw_usage.get("cached_content_token_count"))
        reasoning_tokens = _nonnegative_int(raw_usage.get("thoughts_token_count"))
        modality.update(
            {
                key: _nonnegative_int(raw_usage.get(key))
                for key in ("tool_use_prompt_token_count", "traffic_type")
                if raw_usage.get(key) is not None
            }
        )
    elif provider == "anthropic":
        input_tokens = _nonnegative_int(raw_usage.get("input_tokens"))
        output_tokens = _nonnegative_int(raw_usage.get("output_tokens"))
        cached_tokens = _nonnegative_int(raw_usage.get("cache_read_input_tokens"))
        cache_write_tokens = _nonnegative_int(raw_usage.get("cache_creation_input_tokens"))
        input_tokens += cached_tokens + cache_write_tokens
        reasoning_tokens = _nonnegative_int(raw_usage.get("reasoning_tokens"))
        total_tokens = _nonnegative_int(raw_usage.get("total_tokens")) or (
            input_tokens + output_tokens
        )
        if cache_write_tokens:
            modality["cache_creation_input_tokens"] = cache_write_tokens
        if raw_usage.get("server_tool_use") is not None:
            modality["server_tool_use"] = raw_usage["server_tool_use"]
    else:
        input_tokens = _nonnegative_int(raw_usage.get("input_tokens"))
        output_tokens = _nonnegative_int(raw_usage.get("output_tokens"))
        cached_tokens = _nonnegative_int(raw_usage.get("cached_input_tokens"))
        reasoning_tokens = _nonnegative_int(raw_usage.get("reasoning_tokens"))
        total_tokens = _nonnegative_int(raw_usage.get("total_tokens")) or (
            input_tokens + output_tokens
        )

    # Preserve non-token modality details for later unit-based pricing.
    token_fields = {
        "prompt_tokens",
        "completion_tokens",
        "total_tokens",
        "prompt_tokens_details",
        "completion_tokens_details",
        "prompt_token_count",
        "candidates_token_count",
        "total_token_count",
        "cached_content_token_count",
        "thoughts_token_count",
        "input_tokens",
        "output_tokens",
        "cache_read_input_tokens",
        "cache_creation_input_tokens",
        "reasoning_tokens",
    }
    modality.update(
        {
            key: value
            for key, value in raw_usage.items()
            if key not in token_fields and value is not None
        }
    )
    has_directional_usage = any((input_tokens, output_tokens, cached_tokens, reasoning_tokens))
    # Some provider usage formats omit total_tokens but report input/output.
    total_tokens = total_tokens or input_tokens + output_tokens
    if not has_directional_usage and total_tokens:
        usage_source = "provider_total_only"
    elif has_directional_usage:
        usage_source = "provider"
    else:
        usage_source = "unknown"
    return NormalizedUsage(
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cached_input_tokens=min(cached_tokens, input_tokens),
        cache_write_input_tokens=min(
            _nonnegative_int(raw_usage.get("cache_creation_input_tokens"))
            if provider == "anthropic"
            else 0,
            input_tokens,
        ),
        reasoning_tokens=reasoning_tokens,
        total_tokens=max(total_tokens, input_tokens + output_tokens + reasoning_tokens),
        usage_source=usage_source,
        provider_usage=dict(raw_usage),
        modality_usage=modality,
    )


def _has_explicit_zero_token_usage(usage: NormalizedUsage) -> bool:
    """Return true only when a recognized provider schema explicitly reports zero."""
    raw_usage = usage.provider_usage or {}
    field_groups = (
        ("prompt_tokens", "completion_tokens", "total_tokens"),
        ("prompt_token_count", "candidates_token_count", "total_token_count"),
        ("input_tokens", "output_tokens"),
    )
    for fields in field_groups:
        if all(field in raw_usage for field in fields):
            token_fields = (*fields, "total_tokens") if "total_tokens" not in fields else fields
            return all(
                _nonnegative_int(raw_usage[field]) == 0
                for field in token_fields
                if field in raw_usage
            )
    return False


def calculate_usage_cost(
    usage: NormalizedUsage,
    price: Any,
    *,
    task_type: str | None = None,
) -> UsageCost:
    """Calculate provider USD cost and customer credits using immutable price data.

    A missing customer rate means customer billing is not configured for this model.
    Cached/reasoning rates inherit their normal token rate only when omitted (NULL).
    An explicit zero rate remains free, which supports provider-specific price schedules.
    """
    if price is None:
        return UsageCost(
            provider_cost_usd=None,
            customer_charge_credits=None,
            customer_charge_exact=None,
        )

    if task_type == "audio_transcription":
        try:
            audio_seconds = Decimal(str((usage.modality_usage or {}).get("audio_seconds")))
        except (InvalidOperation, TypeError, ValueError):
            return UsageCost(
                provider_cost_usd=None,
                customer_charge_credits=None,
                customer_charge_exact=None,
            )
        if not audio_seconds.is_finite() or audio_seconds <= 0:
            return UsageCost(
                provider_cost_usd=None,
                customer_charge_credits=None,
                customer_charge_exact=None,
            )

        minutes = audio_seconds / Decimal(60)
        provider_rate = getattr(price, "audio_input_usd_per_minute", None)
        if provider_rate is None:
            provider_rate = getattr(price, "audio_usd_per_minute", None)
        customer_rate = getattr(price, "audio_input_credits_per_minute", None)
        if customer_rate is None:
            customer_rate = getattr(price, "audio_credits_per_minute", None)
        provider_cost = (
            (minutes * Decimal(provider_rate)).quantize(Decimal("0.0000000001"))
            if provider_rate is not None
            else None
        )
        customer_charge_exact = (
            (minutes * Decimal(customer_rate)).quantize(Decimal("0.0000000001"))
            if customer_rate is not None
            else None
        )
        customer_charge = (
            int(customer_charge_exact.to_integral_value(rounding=ROUND_CEILING))
            if customer_charge_exact is not None
            else None
        )
        return UsageCost(
            provider_cost_usd=provider_cost,
            customer_charge_credits=customer_charge,
            customer_charge_exact=customer_charge_exact,
        )

    is_embedding_task = task_type in {
        "rag_query_embedding",
        "quiz_rag_embedding",
        "note_embedding",
        "global_resource_embedding",
    }
    if (
        usage.usage_source != "provider"
        and not (is_embedding_task and usage.usage_source == "provider_total_only")
    ) or usage.total_tokens <= 0:
        if usage.total_tokens == 0 and _has_explicit_zero_token_usage(usage):
            return UsageCost(
                provider_cost_usd=Decimal("0"),
                customer_charge_credits=0,
                customer_charge_exact=Decimal("0"),
            )
        return UsageCost(
            provider_cost_usd=None,
            customer_charge_credits=None,
            customer_charge_exact=None,
        )

    if is_embedding_task and usage.usage_source == "provider_total_only":
        regular_input = usage.total_tokens
        regular_output = 0
    else:
        regular_input = max(
            usage.input_tokens - usage.cached_input_tokens - usage.cache_write_input_tokens,
            0,
        )
        # Normalization has already removed OpenAI's reasoning subset from output. Gemini
        # reports thoughts separately, so its candidate output must remain untouched.
        regular_output = usage.output_tokens

    input_rate = Decimal(price.input_usd_per_million)
    output_rate = Decimal(price.output_usd_per_million)
    cached_rate = (
        Decimal(price.cached_input_usd_per_million)
        if price.cached_input_usd_per_million is not None
        else input_rate
    )
    reasoning_rate = (
        Decimal(price.reasoning_usd_per_million)
        if price.reasoning_usd_per_million is not None
        else output_rate
    )
    cache_write_rate = (
        Decimal(price.cache_write_usd_per_million)
        if price.cache_write_usd_per_million is not None
        else input_rate
    )

    provider_cost = (
        Decimal(regular_input) * input_rate
        + Decimal(usage.cached_input_tokens) * cached_rate
        + Decimal(usage.cache_write_input_tokens) * cache_write_rate
        + Decimal(regular_output) * output_rate
        + Decimal(usage.reasoning_tokens) * reasoning_rate
    ) / MILLION

    customer_rates = (
        price.input_credits_per_million,
        price.output_credits_per_million,
    )
    if any(rate is None for rate in customer_rates):
        customer_charge = None
        customer_charge_exact = None
    else:
        input_credit_rate = Decimal(price.input_credits_per_million)
        output_credit_rate = Decimal(price.output_credits_per_million)
        cached_credit_rate = (
            Decimal(price.cached_input_credits_per_million)
            if price.cached_input_credits_per_million is not None
            else input_credit_rate
        )
        reasoning_credit_rate = (
            Decimal(price.reasoning_credits_per_million)
            if price.reasoning_credits_per_million is not None
            else output_credit_rate
        )
        cache_write_credit_rate = (
            Decimal(price.cache_write_credits_per_million)
            if price.cache_write_credits_per_million is not None
            else input_credit_rate
        )
        credit_cost = (
            Decimal(regular_input) * input_credit_rate
            + Decimal(usage.cached_input_tokens) * cached_credit_rate
            + Decimal(usage.cache_write_input_tokens) * cache_write_credit_rate
            + Decimal(regular_output) * output_credit_rate
            + Decimal(usage.reasoning_tokens) * reasoning_credit_rate
        ) / MILLION
        customer_charge_exact = credit_cost.quantize(Decimal("0.0000000001"))
        customer_charge = int(customer_charge_exact.to_integral_value(rounding=ROUND_CEILING))

    return UsageCost(
        provider_cost_usd=provider_cost.quantize(Decimal("0.0000000001")),
        customer_charge_credits=customer_charge,
        customer_charge_exact=customer_charge_exact,
    )
