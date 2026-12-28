import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, cast

import pytest
from pydantic import ValidationError

from api.schemas.ai_billing import (
    AIModelCreateRequest,
    AIModelPriceCreateRequest,
    AITaskRoutingPolicyUpsertRequest,
)


def test_model_catalog_schema_accepts_allowlisted_provider_and_task() -> None:
    payload = AIModelCreateRequest(
        provider_key="gemini",
        model_key="gemini-2.5-flash",
        display_name="Gemini Flash",
        supported_tasks=["chat", "quiz_generation"],
    )
    assert payload.provider_key == "gemini"
    assert payload.enabled is False
    assert payload.routing_priority == 100


def test_model_catalog_rejects_arbitrary_provider_and_endpoint() -> None:
    with pytest.raises(ValidationError):
        AIModelCreateRequest(
            provider_key=cast(Any, "custom"),
            model_key="https://provider.invalid/model",
            display_name="Untrusted model",
            supported_tasks=["chat"],
        )


def test_price_schema_requires_timezone_aware_effective_date() -> None:
    with pytest.raises(ValidationError, match="effective_from must include a timezone"):
        AIModelPriceCreateRequest(
            input_usd_per_million=Decimal("1"),
            output_usd_per_million=Decimal("2"),
            effective_from=datetime(2026, 12, 28),
            source_reference="https://provider.example/pricing",
        )


def test_price_schema_rejects_negative_rates() -> None:
    with pytest.raises(ValidationError):
        AIModelPriceCreateRequest(
            input_usd_per_million=Decimal("-1"),
            output_usd_per_million=Decimal("2"),
            source_reference="https://provider.example/pricing",
        )


def test_routing_policy_rejects_duplicate_fallback_models() -> None:
    model_id = uuid.uuid4()
    with pytest.raises(ValidationError, match="Fallback model IDs must be unique"):
        AITaskRoutingPolicyUpsertRequest(
            task_type="chat",
            primary_model_id=uuid.uuid4(),
            fallback_model_ids=[model_id, model_id],
        )


def test_routing_policy_rejects_unknown_task() -> None:
    with pytest.raises(ValidationError):
        AITaskRoutingPolicyUpsertRequest(
            task_type=cast(Any, "arbitrary_task"),
            primary_model_id=uuid.uuid4(),
        )


def test_price_schema_requires_https_source_reference() -> None:
    with pytest.raises(ValidationError, match="HTTPS provider pricing reference"):
        AIModelPriceCreateRequest(
            input_usd_per_million=Decimal("1"),
            output_usd_per_million=Decimal("2"),
            source_reference="unverified spreadsheet",
        )


def test_enabled_routing_policy_requires_token_and_cost_budgets() -> None:
    with pytest.raises(ValidationError, match="require input, output and provider-cost budgets"):
        AITaskRoutingPolicyUpsertRequest(
            task_type="chat",
            plan_key="free",
            primary_model_id=uuid.uuid4(),
            enabled=True,
        )


def test_model_catalog_and_policy_schema_accept_embedding_tasks() -> None:
    model = AIModelCreateRequest(
        provider_key="gemini",
        model_key="gemini-embedding-001",
        display_name="Gemini Embedding",
        supported_tasks=["rag_query_embedding"],
        capabilities={"embedding_dimensions": 768},
        context_window_tokens=2048,
    )
    assert model.supported_tasks == ["rag_query_embedding"]

    policy = AITaskRoutingPolicyUpsertRequest(
        task_type="rag_query_embedding",
        primary_model_id=uuid.uuid4(),
        max_input_tokens=2048,
        max_output_tokens=None,
        max_operation_cost_usd=Decimal("0.01"),
        enabled=True,
    )
    assert policy.max_output_tokens is None
