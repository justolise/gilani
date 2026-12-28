"""Schema and append-only service tests for payment pricing versions."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from pydantic import ValidationError

from api.core.errors import BadRequestError
from api.schemas.payment_pricing import PaymentPriceVersionCreateRequest
from api.services.payment_pricing_service import PaymentPricingService


def test_pro_price_requires_fixed_kes_amount_only() -> None:
    payload = PaymentPriceVersionCreateRequest(
        plan_key="pro",
        amount_kes=650,
        change_reason="Update monthly Pro subscription price",
    )
    assert payload.amount_kes == 650
    assert payload.tokens_per_kes is None


def test_topup_price_requires_conversion_and_minimum_amount() -> None:
    payload = PaymentPriceVersionCreateRequest(
        plan_key="topup",
        tokens_per_kes=900,
        minimum_amount_kes=20,
        change_reason="Adjust wallet top-up credit conversion",
    )
    assert payload.tokens_per_kes == 900
    assert payload.minimum_amount_kes == 20


def test_price_schema_rejects_whitespace_only_audit_reason() -> None:
    with pytest.raises(ValidationError, match="non-whitespace characters"):
        PaymentPriceVersionCreateRequest(
            plan_key="pro",
            amount_kes=650,
            change_reason="          ",
        )


def test_price_schema_rejects_mixed_plan_price_shapes() -> None:
    with pytest.raises(ValidationError):
        PaymentPriceVersionCreateRequest(
            plan_key="pro",
            amount_kes=650,
            tokens_per_kes=900,
            minimum_amount_kes=20,
            change_reason="Invalid mixed price configuration",
        )


def test_price_schema_requires_https_source_reference() -> None:
    with pytest.raises(ValidationError, match="HTTPS pricing reference"):
        PaymentPriceVersionCreateRequest(
            plan_key="pro",
            amount_kes=650,
            source_reference="legacy spreadsheet",
            change_reason="Update monthly Pro subscription price",
        )


@pytest.mark.asyncio
async def test_new_price_closes_current_version_and_appends_next_version() -> None:
    current = SimpleNamespace(
        effective_from=datetime(2026, 1, 1, tzinfo=UTC),
        effective_to=None,
    )
    result = MagicMock()
    result.scalar_one_or_none.return_value = current
    db = MagicMock()
    db.execute = AsyncMock(return_value=result)
    db.scalar = AsyncMock(return_value=3)
    db.add = MagicMock()
    db.commit = AsyncMock()
    db.rollback = AsyncMock()
    db.refresh = AsyncMock()
    effective_from = datetime(2027, 1, 1, tzinfo=UTC)
    payload = PaymentPriceVersionCreateRequest(
        plan_key="topup",
        tokens_per_kes=900,
        minimum_amount_kes=20,
        effective_from=effective_from,
        change_reason="Adjust wallet top-up credit conversion",
        source_reference="https://example.com/pricing-policy",
    )

    created = await PaymentPricingService(db).create_version(payload, uuid.uuid4())

    price = db.add.call_args_list[0].args[0]
    assert current.effective_to == effective_from
    assert created.version == 4
    assert price.tokens_per_kes == 900
    assert price.minimum_amount_kes == 20
    assert price.effective_from == effective_from
    assert db.commit.await_count == 1
    db.refresh.assert_awaited_once_with(price)


@pytest.mark.asyncio
async def test_new_price_cannot_close_current_version_before_its_start() -> None:
    current = SimpleNamespace(
        effective_from=datetime(2027, 1, 1, tzinfo=UTC),
        effective_to=None,
    )
    result = MagicMock()
    result.scalar_one_or_none.return_value = current
    db = MagicMock()
    db.execute = AsyncMock(return_value=result)

    payload = PaymentPriceVersionCreateRequest(
        plan_key="pro",
        amount_kes=650,
        effective_from=datetime(2026, 12, 1, tzinfo=UTC),
        change_reason="Update monthly Pro subscription price",
    )

    with pytest.raises(BadRequestError, match="effective after the current version starts"):
        await PaymentPricingService(db).create_version(payload, uuid.uuid4())

    db.commit.assert_not_awaited()
