from decimal import Decimal
from types import SimpleNamespace

import pytest

from api.services.ai_usage_metering import (
    NormalizedUsage,
    calculate_usage_cost,
    normalize_provider_usage,
)


@pytest.mark.parametrize(
    ("provider", "raw", "expected"),
    [
        (
            "gemini",
            {
                "prompt_token_count": 100,
                "candidates_token_count": 40,
                "cached_content_token_count": 20,
                "thoughts_token_count": 5,
                "total_token_count": 145,
            },
            (100, 40, 20, 0, 5, 145),
        ),
        (
            "anthropic",
            {
                "input_tokens": 120,
                "output_tokens": 30,
                "cache_read_input_tokens": 40,
                "cache_creation_input_tokens": 10,
            },
            (170, 30, 40, 10, 0, 200),
        ),
        (
            "openai",
            {
                "prompt_tokens": 200,
                "completion_tokens": 80,
                "total_tokens": 280,
                "prompt_tokens_details": {"cached_tokens": 30},
                "completion_tokens_details": {"reasoning_tokens": 12},
            },
            (200, 68, 30, 0, 12, 280),
        ),
        (
            "groq",
            {
                "prompt_tokens": 50,
                "completion_tokens": 25,
                "total_tokens": 75,
            },
            (50, 25, 0, 0, 0, 75),
        ),
    ],
)
def test_normalize_provider_usage(provider: str, raw: dict, expected: tuple) -> None:
    normalized = normalize_provider_usage(provider, raw)
    assert (
        normalized.input_tokens,
        normalized.output_tokens,
        normalized.cached_input_tokens,
        normalized.cache_write_input_tokens,
        normalized.reasoning_tokens,
        normalized.total_tokens,
    ) == expected
    assert normalized.usage_source == "provider"
    assert normalized.provider_usage == raw


def test_normalize_usage_clamps_cached_and_reasoning_subsets() -> None:
    normalized = normalize_provider_usage(
        "openai",
        {
            "prompt_tokens": 10,
            "completion_tokens": 5,
            "total_tokens": 15,
            "prompt_tokens_details": {"cached_tokens": 15},
            "completion_tokens_details": {"reasoning_tokens": 8},
        },
    )
    assert normalized.cached_input_tokens == 10
    assert normalized.reasoning_tokens == 5


def test_normalize_usage_rejects_negative_provider_counts() -> None:
    with pytest.raises(ValueError, match="cannot be negative"):
        normalize_provider_usage("openai", {"prompt_tokens": -1})


def test_missing_usage_is_not_fabricated_from_text_length() -> None:
    normalized = normalize_provider_usage("openai", None)
    assert normalized == NormalizedUsage()
    fallback = normalize_provider_usage("openai", None, fallback_total_tokens=123)
    assert fallback.total_tokens == 123
    assert fallback.usage_source == "provider_total_only"
    assert fallback.input_tokens == 0
    assert fallback.output_tokens == 0


def test_provider_cost_prices_cached_and_reasoning_tokens_separately() -> None:
    usage = NormalizedUsage(
        input_tokens=100,
        output_tokens=40,
        cached_input_tokens=40,
        reasoning_tokens=10,
        total_tokens=150,
        usage_source="provider",
    )
    price = SimpleNamespace(
        input_usd_per_million=Decimal("2"),
        output_usd_per_million=Decimal("8"),
        cached_input_usd_per_million=Decimal("0.5"),
        reasoning_usd_per_million=Decimal("12"),
        cache_write_usd_per_million=Decimal("0"),
        input_credits_per_million=Decimal("10000"),
        output_credits_per_million=Decimal("20000"),
        cached_input_credits_per_million=Decimal("5000"),
        reasoning_credits_per_million=Decimal("25000"),
        cache_write_credits_per_million=None,
    )
    cost = calculate_usage_cost(usage, price)
    assert cost.provider_cost_usd == Decimal("0.0005800000")
    assert cost.customer_charge_credits == 2


def test_cache_creation_tokens_use_a_separate_price() -> None:
    usage = NormalizedUsage(
        input_tokens=100,
        output_tokens=0,
        cache_write_input_tokens=40,
        total_tokens=100,
        usage_source="provider",
    )
    price = SimpleNamespace(
        input_usd_per_million=Decimal("1"),
        output_usd_per_million=Decimal("1"),
        cached_input_usd_per_million=Decimal("0.5"),
        reasoning_usd_per_million=Decimal("0"),
        cache_write_usd_per_million=Decimal("3"),
        input_credits_per_million=None,
        output_credits_per_million=None,
        cached_input_credits_per_million=None,
        reasoning_credits_per_million=None,
        cache_write_credits_per_million=None,
    )
    cost = calculate_usage_cost(usage, price)
    assert cost.provider_cost_usd == Decimal("0.0001800000")
    assert cost.customer_charge_credits is None


def test_unpriced_model_does_not_invent_provider_cost_or_customer_charge() -> None:
    usage = NormalizedUsage(input_tokens=10, output_tokens=5, total_tokens=15)
    cost = calculate_usage_cost(usage, None)
    assert cost.provider_cost_usd is None
    assert cost.customer_charge_credits is None


def test_zero_cached_rate_is_respected_as_free() -> None:
    usage = NormalizedUsage(
        input_tokens=100,
        cached_input_tokens=40,
        total_tokens=100,
        usage_source="provider",
    )
    price = SimpleNamespace(
        input_usd_per_million=Decimal("2"),
        output_usd_per_million=Decimal("4"),
        cached_input_usd_per_million=Decimal("0"),
        reasoning_usd_per_million=Decimal("0"),
        cache_write_usd_per_million=Decimal("0"),
        input_credits_per_million=Decimal("10000"),
        output_credits_per_million=Decimal("20000"),
        cached_input_credits_per_million=None,
        reasoning_credits_per_million=None,
        cache_write_credits_per_million=None,
    )
    cost = calculate_usage_cost(usage, price)
    assert cost.provider_cost_usd == Decimal("0.0001200000")
    assert cost.customer_charge_credits == 1


def test_null_cached_rate_falls_back_to_regular_input_rate() -> None:
    usage = NormalizedUsage(
        input_tokens=100,
        cached_input_tokens=40,
        total_tokens=100,
        usage_source="provider",
    )
    price = SimpleNamespace(
        input_usd_per_million=Decimal("2"),
        output_usd_per_million=Decimal("4"),
        cached_input_usd_per_million=None,
        reasoning_usd_per_million=None,
        cache_write_usd_per_million=None,
        input_credits_per_million=Decimal("10000"),
        output_credits_per_million=Decimal("20000"),
        cached_input_credits_per_million=None,
        reasoning_credits_per_million=None,
        cache_write_credits_per_million=None,
    )
    cost = calculate_usage_cost(usage, price)
    assert cost.provider_cost_usd == Decimal("0.0002000000")
    assert cost.customer_charge_credits == 1


def test_modality_only_usage_is_retained_but_not_mispriced_as_text_tokens() -> None:
    normalized = normalize_provider_usage(
        "openai",
        {"audio_bytes": 4096, "audio_mime_type": "audio/mpeg"},
    )
    assert normalized.usage_source == "unknown"
    assert normalized.modality_usage == {
        "audio_bytes": 4096,
        "audio_mime_type": "audio/mpeg",
    }
    price = SimpleNamespace(
        input_usd_per_million=Decimal("2"),
        output_usd_per_million=Decimal("8"),
        cached_input_usd_per_million=Decimal("1"),
        reasoning_usd_per_million=Decimal("1"),
        cache_write_usd_per_million=Decimal("1"),
        input_credits_per_million=Decimal("10000"),
        output_credits_per_million=Decimal("20000"),
        cached_input_credits_per_million=Decimal("5000"),
        reasoning_credits_per_million=Decimal("5000"),
        cache_write_credits_per_million=Decimal("5000"),
    )
    cost = calculate_usage_cost(normalized, price)
    assert cost.provider_cost_usd is None
    assert cost.customer_charge_credits is None


def test_total_only_usage_is_not_priced_as_zero_cost() -> None:
    normalized = normalize_provider_usage(
        "openai",
        {"total_tokens": 123},
    )
    assert normalized.usage_source == "provider_total_only"
    cost = calculate_usage_cost(
        normalized,
        SimpleNamespace(
            input_usd_per_million=Decimal("2"),
            output_usd_per_million=Decimal("8"),
            cached_input_usd_per_million=Decimal("1"),
            reasoning_usd_per_million=Decimal("1"),
            cache_write_usd_per_million=Decimal("1"),
            input_credits_per_million=Decimal("10000"),
            output_credits_per_million=Decimal("20000"),
            cached_input_credits_per_million=Decimal("5000"),
            reasoning_credits_per_million=Decimal("5000"),
            cache_write_credits_per_million=Decimal("5000"),
        ),
    )
    assert cost.provider_cost_usd is None
    assert cost.customer_charge_credits is None


def test_audio_transcription_cost_uses_duration_tariff_not_text_token_rates() -> None:
    usage = NormalizedUsage(
        modality_usage={"audio_seconds": 90.0},
        usage_source="unknown",
    )
    price = SimpleNamespace(
        audio_input_usd_per_minute=Decimal("0.006"),
        audio_input_credits_per_minute=Decimal("1000"),
    )
    cost = calculate_usage_cost(usage, price, task_type="audio_transcription")
    assert cost.provider_cost_usd == Decimal("0.0090000000")
    assert cost.customer_charge_credits == 1500


def test_audio_transcription_without_duration_or_audio_tariff_is_unpriced() -> None:
    usage = NormalizedUsage(modality_usage={"audio_bytes": 4096})
    no_duration = calculate_usage_cost(
        usage,
        SimpleNamespace(
            audio_input_usd_per_minute=Decimal("0.006"),
            audio_input_credits_per_minute=Decimal("1000"),
        ),
        task_type="audio_transcription",
    )
    no_tariff = calculate_usage_cost(
        NormalizedUsage(modality_usage={"audio_seconds": 90.0}),
        SimpleNamespace(
            audio_input_usd_per_minute=None,
            audio_input_credits_per_minute=None,
        ),
        task_type="audio_transcription",
    )
    assert no_duration.provider_cost_usd is None
    assert no_duration.customer_charge_credits is None
    assert no_tariff.provider_cost_usd is None
    assert no_tariff.customer_charge_credits is None
