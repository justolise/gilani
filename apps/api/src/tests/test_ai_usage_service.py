from decimal import Decimal

import pytest

from api.services.ai_usage_service import (
    calculate_customer_credits,
    calculate_provider_cost_usd,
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
            {
                "input_tokens": 100,
                "output_tokens": 40,
                "cached_input_tokens": 20,
                "reasoning_tokens": 5,
                "total_tokens": 145,
            },
        ),
        (
            "anthropic",
            {
                "input_tokens": 120,
                "output_tokens": 30,
                "cache_read_input_tokens": 40,
            },
            {
                "input_tokens": 120,
                "output_tokens": 30,
                "cached_input_tokens": 40,
                "reasoning_tokens": 0,
                "total_tokens": 150,
            },
        ),
        (
            "openai",
            {
                "prompt_tokens": 200,
                "completion_tokens": 80,
                "total_tokens": 280,
            },
            {
                "input_tokens": 200,
                "output_tokens": 80,
                "cached_input_tokens": 0,
                "reasoning_tokens": 0,
                "total_tokens": 280,
            },
        ),
    ],
)
def test_normalize_provider_usage(provider: str, raw: dict, expected: dict) -> None:
    assert normalize_provider_usage(provider, raw) == expected


def test_normalize_usage_clamps_cached_tokens_to_input() -> None:
    normalized = normalize_provider_usage(
        "openai",
        {"prompt_tokens": 10, "completion_tokens": 5, "prompt_token_count": 10,
         "cached_content_token_count": 15},
    )
    assert normalized["cached_input_tokens"] == 10


def test_normalize_usage_rejects_negative_provider_counts() -> None:
    with pytest.raises(ValueError, match="cannot be negative"):
        normalize_provider_usage("openai", {"prompt_tokens": -1})


def test_provider_cost_prices_cached_input_separately() -> None:
    cost = calculate_provider_cost_usd(
        input_tokens=100,
        output_tokens=50,
        cached_input_tokens=40,
        input_price=Decimal("2"),
        output_price=Decimal("8"),
        cached_input_price=Decimal("0.5"),
    )
    assert cost == Decimal("0.0000007000")


def test_customer_credits_round_up_to_whole_credit() -> None:
    credits = calculate_customer_credits(
        input_tokens=100,
        output_tokens=50,
        cached_input_tokens=0,
        input_rate=Decimal("10000"),
        output_rate=Decimal("20000"),
        cached_input_rate=Decimal("1000"),
    )
    assert credits == 2


def test_customer_credit_calculation_requires_complete_rates() -> None:
    assert calculate_customer_credits(
        input_tokens=100,
        output_tokens=50,
        cached_input_tokens=0,
        input_rate=Decimal("10000"),
        output_rate=None,
        cached_input_rate=Decimal("1000"),
    ) is None
