"""
Comprehensive unit and route tests for Phase 7:
- Payments (M-Pesa STK push initiation, callbacks, wallet tokens, subscription activation)
- Distributed Rate Limiting (EAT midnight sliding window, quota consumption, refunding)
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from api.api.v1.payments import get_payment_service
from api.auth.dependencies import get_current_principal
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.dependencies import get_db, get_redis
from api.main import app
from api.schemas.commerce import (
    MpesaInitiateResponse,
    WalletBalanceResponse,
)
from api.services.payment_service import PaymentService
from api.services.rate_limiter_service import (
    EAT_TIMEZONE,
    RateLimiterService,
    get_eat_midnight_seconds,
)

STUDENT_ID = uuid.UUID("11111111-1111-1111-1111-111111111111")
PAYMENT_ID = uuid.UUID("99999999-9999-9999-9999-999999999999")
_NOW = datetime.now(UTC)

_STUDENT_PRINCIPAL = AuthenticatedPrincipal(
    user_id=STUDENT_ID,
    email="student@example.com",
    roles=("student",),
    status="active",
)


def _setup_test_client(
    principal: AuthenticatedPrincipal = _STUDENT_PRINCIPAL,
    payment_service_override: MagicMock | None = None,
    mock_redis: MagicMock | None = None,
) -> TestClient:
    async def _stub_db():
        session = MagicMock(spec=AsyncSession)
        session.commit = AsyncMock()
        session.flush = AsyncMock()
        session.add = MagicMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_result.scalars.return_value.all.return_value = []
        session.execute = AsyncMock(return_value=mock_result)
        yield session

    app.dependency_overrides = {
        get_db: _stub_db,
        get_current_principal: lambda: principal,
        get_redis: lambda: mock_redis,
    }
    if payment_service_override:
        app.dependency_overrides[get_payment_service] = lambda: payment_service_override

    return TestClient(app, raise_server_exceptions=False)


# ==============================================================================
# 1. Rate Limiting Tests (EAT Midnight Boundary & Atomic Consumption)
# ==============================================================================


@pytest.mark.asyncio
async def test_eat_midnight_seconds_calculation():
    date_str, secs = get_eat_midnight_seconds()
    now_eat = datetime.now(EAT_TIMEZONE)
    assert date_str == now_eat.strftime("%Y-%m-%d")
    assert 0 < secs <= 86400


@pytest.mark.asyncio
async def test_rate_limiter_consume_within_limit():
    mock_redis = MagicMock()
    pipe = MagicMock()
    pipe.incrby = MagicMock()
    pipe.expire = MagicMock()
    pipe.execute = AsyncMock(return_value=[5, True])
    mock_redis.pipeline.return_value.__aenter__.return_value = pipe

    service = RateLimiterService(redis=mock_redis)
    allowed, remaining, _resets = await service.check_and_consume(
        user_id=STUDENT_ID,
        action="messages",
        plan_key="free",
        cost=1,
    )
    assert allowed is True
    assert remaining == 5  # 10 - 5 = 5


@pytest.mark.asyncio
async def test_rate_limiter_exceeds_limit_raises_429():
    mock_redis = MagicMock()
    pipe = MagicMock()
    pipe.incrby = MagicMock()
    pipe.expire = MagicMock()
    # Mock current usage = 11 for free plan (limit 10)
    pipe.execute = AsyncMock(return_value=[11, True])
    mock_redis.pipeline.return_value.__aenter__.return_value = pipe

    service = RateLimiterService(redis=mock_redis)
    with pytest.raises(Exception) as exc_info:
        await service.check_and_consume(
            user_id=STUDENT_ID,
            action="messages",
            plan_key="free",
            cost=1,
        )
    assert "limit exceeded" in str(exc_info.value)


@pytest.mark.asyncio
async def test_rate_limiter_refund():
    mock_redis = MagicMock()
    mock_redis.decrby = AsyncMock(return_value=4)

    service = RateLimiterService(redis=mock_redis)
    await service.refund(user_id=STUDENT_ID, action="messages", amount=1)
    mock_redis.decrby.assert_awaited_once()


# ==============================================================================
# 2. Payments Route Tests (Server-owned pricing & M-Pesa STK)
# ==============================================================================


def test_initiate_mpesa_payment_pro_plan():
    mock_service = MagicMock(spec=PaymentService)
    mock_service.initiate_payment = AsyncMock(
        return_value=MpesaInitiateResponse(
            payment_id=PAYMENT_ID,
            checkout_request_id="ws_CO_12345678",
            customer_message="Please enter PIN",
            amount_kes=500,
            plan="pro",
        )
    )
    client = _setup_test_client(payment_service_override=mock_service)
    try:
        resp = client.post(
            "/v1/payments/mpesa/initiate",
            json={"phone": "0712345678", "plan": "pro"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["amount_kes"] == 500
        assert data["plan"] == "pro"
        assert data["checkout_request_id"] == "ws_CO_12345678"
        mock_service.initiate_payment.assert_awaited_once()
    finally:
        app.dependency_overrides.clear()


def test_initiate_mpesa_payment_validates_phone():
    client = _setup_test_client()
    try:
        resp = client.post(
            "/v1/payments/mpesa/initiate",
            json={"phone": "invalid_phone", "plan": "pro"},
        )
        assert resp.status_code == 422  # Pydantic validation rejection
    finally:
        app.dependency_overrides.clear()


def test_mpesa_callback_webhook():
    mock_service = MagicMock(spec=PaymentService)
    mock_service.process_callback = AsyncMock(
        return_value={"ResultCode": 0, "ResultDesc": "Success"}
    )
    client = _setup_test_client(payment_service_override=mock_service)
    try:
        resp = client.post(
            "/v1/payments/mpesa/callback",
            json={
                "Body": {
                    "stkCallback": {
                        "CheckoutRequestID": "ws_CO_12345678",
                        "ResultCode": 0,
                        "ResultDesc": "Success",
                    }
                }
            },
        )
        assert resp.status_code == 200
        assert resp.json()["ResultCode"] == 0
        mock_service.process_callback.assert_awaited_once()
    finally:
        app.dependency_overrides.clear()


def test_get_wallet_balance():
    mock_service = MagicMock(spec=PaymentService)
    mock_service.get_wallet_balance = AsyncMock(
        return_value=WalletBalanceResponse(
            balance_tokens=25000,
            active_plan="pro",
            plan_expires_at=_NOW + timedelta(days=30),
        )
    )
    client = _setup_test_client(payment_service_override=mock_service)
    try:
        resp = client.get("/v1/payments/wallet")
        assert resp.status_code == 200
        data = resp.json()
        assert data["balance_tokens"] == 25000
        assert data["active_plan"] == "pro"
        mock_service.get_wallet_balance.assert_awaited_once()
    finally:
        app.dependency_overrides.clear()


def test_list_plans_public():
    client = _setup_test_client()
    try:
        resp = client.get("/v1/payments/plans")
        assert resp.status_code == 200
        plans = resp.json()
        assert len(plans) >= 2
        plan_ids = [p["id"] for p in plans]
        assert "free" in plan_ids
        assert "pro" in plan_ids
    finally:
        app.dependency_overrides.clear()


def test_get_rate_limit_status_route():
    mock_redis = MagicMock()
    mock_redis.get = AsyncMock(return_value="3")

    client = _setup_test_client(mock_redis=mock_redis)
    try:
        resp = client.get("/v1/rate-limits/status")
        assert resp.status_code == 200
        data = resp.json()
        assert "daily_messages_limit" in data
        assert "daily_messages_remaining" in data
        assert "resets_in_seconds" in data
    finally:
        app.dependency_overrides.clear()
