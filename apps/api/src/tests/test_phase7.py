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
from api.core.errors import ServiceUnavailableError
from api.main import SensitiveQueryRedactionMiddleware, app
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

    return TestClient(app, raise_server_exceptions=False, client=("127.0.0.1", 12345))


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


@pytest.mark.asyncio
async def test_rate_limiter_fails_closed_in_production_without_redis(monkeypatch):
    from api.core.errors import ServiceUnavailableError

    monkeypatch.setattr("api.services.rate_limiter_service.settings.environment", "production")
    service = RateLimiterService(redis=None)
    with pytest.raises(ServiceUnavailableError):
        await service.check_and_consume(user_id=STUDENT_ID, action="messages", plan_key="free")


@pytest.mark.asyncio
async def test_usage_status_marks_missing_redis_unavailable_in_nonproduction(monkeypatch):
    monkeypatch.setattr("api.services.rate_limiter_service.settings.environment", "test")
    status = await RateLimiterService(redis=None).get_usage_status(user_id=STUDENT_ID)

    assert status["available"] is False
    assert status["daily_messages_limit"] == status["daily_messages_remaining"]


@pytest.mark.asyncio
async def test_usage_status_fails_closed_without_redis_in_production(monkeypatch):
    monkeypatch.setattr("api.services.rate_limiter_service.settings.environment", "production")
    with pytest.raises(ServiceUnavailableError):
        await RateLimiterService(redis=None).get_usage_status(user_id=STUDENT_ID)


@pytest.mark.asyncio
async def test_usage_status_marks_redis_read_failure_unavailable_in_nonproduction(monkeypatch):
    monkeypatch.setattr("api.services.rate_limiter_service.settings.environment", "test")
    mock_redis = MagicMock()
    mock_redis.get = AsyncMock(side_effect=ConnectionError("Redis connection lost"))

    status = await RateLimiterService(redis=mock_redis).get_usage_status(user_id=STUDENT_ID)

    assert status["available"] is False
    assert status["daily_messages_limit"] == status["daily_messages_remaining"]


@pytest.mark.asyncio
async def test_usage_status_fails_closed_on_redis_read_failure_in_production(monkeypatch):
    monkeypatch.setattr("api.services.rate_limiter_service.settings.environment", "production")
    mock_redis = MagicMock()
    mock_redis.get = AsyncMock(side_effect=ConnectionError("Redis connection lost"))

    with pytest.raises(ServiceUnavailableError):
        await RateLimiterService(redis=mock_redis).get_usage_status(user_id=STUDENT_ID)


@pytest.mark.asyncio
async def test_rate_limiter_fails_closed_on_redis_error():
    from api.core.errors import ServiceUnavailableError

    mock_redis = MagicMock()
    pipe = MagicMock()
    pipe.incrby = MagicMock()
    pipe.expire = MagicMock()
    pipe.execute = AsyncMock(side_effect=ConnectionError("Redis connection lost"))
    mock_redis.pipeline.return_value.__aenter__.return_value = pipe

    service = RateLimiterService(redis=mock_redis)
    with pytest.raises(ServiceUnavailableError):
        await service.check_and_consume(user_id=STUDENT_ID, action="messages", plan_key="free")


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
            json={
                "phone": "0712345678",
                "plan": "pro",
                "idempotency_key": "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
            },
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
            json={
                "phone": "invalid_phone",
                "plan": "pro",
                "idempotency_key": "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
            },
        )
        assert resp.status_code == 422  # Pydantic validation rejection
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_mpesa_callback_secret_is_removed_from_asgi_query_before_route():
    scope = {
        "type": "http",
        "http_version": "1.1",
        "method": "POST",
        "scheme": "https",
        "path": "/v1/payments/mpesa/callback",
        "raw_path": b"/v1/payments/mpesa/callback",
        "query_string": b"token=callback-secret&source=daraja",
        "headers": [],
        "server": ("testserver", 443),
        "client": ("127.0.0.1", 12345),
        "root_path": "",
        "app": app,
    }
    received_state = {}
    received_query = b""

    async def inner_app(inner_scope, receive, send):
        nonlocal received_state, received_query
        received_state = dict(inner_scope.get("state", {}))
        received_query = inner_scope.get("query_string", b"")
        await send({"type": "http.response.start", "status": 204, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    sent_messages = []

    async def send(message):
        sent_messages.append(message)

    middleware = SensitiveQueryRedactionMiddleware(inner_app)
    await middleware(scope, receive, send)

    assert received_state.get("mpesa_callback_token") == "callback-secret"
    assert received_query == b"source=daraja"
    assert b"callback-secret" not in received_query
    assert sent_messages[0]["status"] == 204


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


def test_mpesa_callback_rejects_missing_secret_in_staging(monkeypatch):
    monkeypatch.setattr("api.api.v1.payments.settings.environment", "staging")
    monkeypatch.setattr("api.api.v1.payments.settings.mpesa_callback_secret", "")
    mock_service = MagicMock(spec=PaymentService)
    mock_service.process_callback = AsyncMock(
        return_value={"ResultCode": 0, "ResultDesc": "Success"}
    )
    client = _setup_test_client(payment_service_override=mock_service)
    try:
        resp = client.post(
            "/v1/payments/mpesa/callback",
            json={"Body": {"stkCallback": {"CheckoutRequestID": "ws_CO_1", "ResultCode": 0}}},
        )
        assert resp.status_code == 403
        mock_service.process_callback.assert_not_awaited()
    finally:
        app.dependency_overrides.clear()


def test_get_wallet_balance():
    mock_service = MagicMock(spec=PaymentService)
    mock_service.get_wallet_balance = AsyncMock(
        return_value=WalletBalanceResponse(
            balance_tokens=25000,
            purchased_credits=25000,
            included_credits_remaining=0,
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
    mock_service = MagicMock(spec=PaymentService)
    mock_service.get_public_pricing = AsyncMock(
        return_value={
            "pro_price_kes": 500,
            "topup_tokens_per_kes": 1000,
            "topup_min_kes": 10,
        }
    )
    client = _setup_test_client(payment_service_override=mock_service)
    try:
        resp = client.get("/v1/payments/plans")
        assert resp.status_code == 200
        plans = resp.json()
        assert len(plans) >= 2
        plan_ids = [p["id"] for p in plans]
        assert "free" in plan_ids
        assert "pro" in plan_ids
        mock_service.get_public_pricing.assert_awaited_once()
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
        assert data["available"] is True
    finally:
        app.dependency_overrides.clear()


def test_mpesa_callback_rejects_missing_token_when_secret_set(monkeypatch):
    monkeypatch.setattr("api.api.v1.payments.settings.mpesa_callback_secret", "super-secret")
    mock_service = MagicMock(spec=PaymentService)
    mock_service.process_callback = AsyncMock(
        return_value={"ResultCode": 0, "ResultDesc": "Success"}
    )
    client = _setup_test_client(payment_service_override=mock_service)
    try:
        resp = client.post(
            "/v1/payments/mpesa/callback",
            json={"Body": {"stkCallback": {"CheckoutRequestID": "ws_CO_1", "ResultCode": 0}}},
        )
        assert resp.status_code == 403
        mock_service.process_callback.assert_not_awaited()
    finally:
        app.dependency_overrides.clear()


def test_mpesa_callback_rejects_disallowed_ip(monkeypatch):
    monkeypatch.setattr("api.api.v1.payments.settings.mpesa_callback_secret", "super-secret")
    monkeypatch.setattr("api.api.v1.payments.settings.mpesa_allowed_ips", "196.201.214.200")
    monkeypatch.setattr("api.api.v1.payments.settings.mpesa_trusted_proxy_ips", "127.0.0.1")
    mock_service = MagicMock(spec=PaymentService)
    mock_service.process_callback = AsyncMock(
        return_value={"ResultCode": 0, "ResultDesc": "Success"}
    )
    client = _setup_test_client(payment_service_override=mock_service)
    try:
        resp = client.post(
            "/v1/payments/mpesa/callback?token=super-secret",
            headers={"X-Forwarded-For": "203.0.113.5"},
            json={"Body": {"stkCallback": {"CheckoutRequestID": "ws_CO_1", "ResultCode": 0}}},
        )
        assert resp.status_code == 403
        mock_service.process_callback.assert_not_awaited()
    finally:
        app.dependency_overrides.clear()


def test_mpesa_callback_allows_allowlisted_ip_and_valid_token(monkeypatch):
    monkeypatch.setattr("api.api.v1.payments.settings.mpesa_callback_secret", "super-secret")
    monkeypatch.setattr("api.api.v1.payments.settings.mpesa_allowed_ips", "196.201.214.200")
    monkeypatch.setattr("api.api.v1.payments.settings.mpesa_trusted_proxy_ips", "127.0.0.1")
    mock_service = MagicMock(spec=PaymentService)
    mock_service.process_callback = AsyncMock(
        return_value={"ResultCode": 0, "ResultDesc": "Success"}
    )
    client = _setup_test_client(payment_service_override=mock_service)
    try:
        resp = client.post(
            "/v1/payments/mpesa/callback?token=super-secret",
            headers={"X-Forwarded-For": "196.201.214.200"},
            json={"Body": {"stkCallback": {"CheckoutRequestID": "ws_CO_1", "ResultCode": 0}}},
        )
        assert resp.status_code == 200
        mock_service.process_callback.assert_awaited_once()
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_process_callback_verifies_daraja_stk_status_before_settlement():
    from api.schemas.commerce import MpesaCallbackPayload

    mock_db = AsyncMock()
    mock_db.commit = AsyncMock()
    mock_db.add = MagicMock()
    mock_repo = MagicMock()
    payment = MagicMock(
        id=PAYMENT_ID,
        user_id=STUDENT_ID,
        plan_key="pro",
        amount_kes=500,
        phone_number=None,
        status="pending",
    )
    mock_repo.get_payment_by_checkout_id = AsyncMock(return_value=payment)
    mock_repo.get_payment_by_checkout_id_for_update = AsyncMock(return_value=payment)
    mock_repo.record_fulfilment = AsyncMock(return_value=True)
    mock_repo.activate_subscription = AsyncMock()

    mock_mpesa = MagicMock()
    mock_mpesa.consumer_key = "key"
    mock_mpesa.consumer_secret = "secret"
    mock_mpesa.query_stk_status = AsyncMock(return_value={"ResultCode": "1032"})

    svc = PaymentService(db=mock_db, mpesa_client=mock_mpesa, commerce_repo=mock_repo)
    payload = MpesaCallbackPayload(
        Body={
            "stkCallback": {
                "CheckoutRequestID": "ws_CO_1",
                "ResultCode": 0,
                "ResultDesc": "OK",
                "CallbackMetadata": {
                    "Item": [
                        {"Name": "Amount", "Value": 500},
                        {"Name": "MpesaReceiptNumber", "Value": "QWE123"},
                    ]
                },
            }
        }
    )
    with pytest.raises(ServiceUnavailableError, match="not independently confirmed"):
        await svc.process_callback(payload)
    assert payment.status == "pending"
    mock_repo.record_fulfilment.assert_not_awaited()
    mock_repo.activate_subscription.assert_not_awaited()


def test_mpesa_callback_requires_matching_redacted_query_token(monkeypatch):
    mock_service = MagicMock(spec=PaymentService)
    mock_service.process_callback = AsyncMock(
        return_value={"ResultCode": 0, "ResultDesc": "Success"}
    )
    client = _setup_test_client(payment_service_override=mock_service)
    monkeypatch.setattr("api.api.v1.payments.settings.mpesa_callback_secret", "callback-secret")
    payload = {
        "Body": {
            "stkCallback": {
                "CheckoutRequestID": "ws_CO_12345678",
                "ResultCode": 0,
                "ResultDesc": "Success",
            }
        }
    }
    try:
        rejected = client.post(
            "/v1/payments/mpesa/callback?token=wrong-secret",
            json=payload,
        )
        assert rejected.status_code == 403
        mock_service.process_callback.assert_not_awaited()

        accepted = client.post(
            "/v1/payments/mpesa/callback?token=callback-secret",
            json=payload,
        )
        assert accepted.status_code == 200
        mock_service.process_callback.assert_awaited_once()
    finally:
        app.dependency_overrides.clear()
