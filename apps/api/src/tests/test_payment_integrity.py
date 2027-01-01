"""Regression tests for M-Pesa payment integrity and callback trust boundaries."""

from __future__ import annotations

import uuid
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock

import pytest
from starlette.requests import Request

from api.api.v1.payments import _extract_client_ip
from api.core.config import settings
from api.core.errors import BadRequestError, ConflictError, ServiceUnavailableError
from api.schemas.commerce import MpesaCallbackPayload, MpesaInitiateRequest
from api.services.payment_service import PaymentService


class FakeSession:
    def __init__(self) -> None:
        self.commit = AsyncMock()
        self.rollback = AsyncMock()
        self.execute = AsyncMock()
        self.added: list[Any] = []

    def add(self, obj: Any) -> None:
        self.added.append(obj)


class FakeMpesa:
    consumer_key = ""
    consumer_secret = ""

    def __init__(self, session: FakeSession) -> None:
        self.session = session
        self.calls = 0

    async def initiate_stk_push(self, **_: object) -> dict[str, str]:
        self.calls += 1
        # The intent must be durable before an external payment request is sent.
        assert self.session.commit.await_count == 1
        return {
            "ResponseCode": "0",
            "CheckoutRequestID": "ws_CO_test_123",
            "CustomerMessage": "STK prompt sent",
        }


class FakeRepository:
    def __init__(self) -> None:
        self.payment: SimpleNamespace | None = None
        self.fulfilment_calls = 0
        self.created: list[dict[str, object]] = []
        self.active_prices = {
            "pro": SimpleNamespace(
                id=uuid.uuid4(),
                amount_kes=500,
                tokens_per_kes=None,
                minimum_amount_kes=None,
            ),
            "topup": SimpleNamespace(
                id=uuid.uuid4(),
                amount_kes=None,
                tokens_per_kes=1000,
                minimum_amount_kes=10,
            ),
        }
        self.credited_tokens: list[int] = []

    async def get_active_payment_price(self, plan_key: str):
        return self.active_prices.get(plan_key)

    async def get_payment_by_idempotency_key(self, key: str):
        if self.payment and self.payment.idempotency_key == key:
            return self.payment
        return None

    async def create_payment_intent(self, **kwargs: Any):
        self.created.append(kwargs)
        self.payment = SimpleNamespace(
            id=kwargs["payment_id"],
            user_id=kwargs["user_id"],
            idempotency_key=kwargs["idempotency_key"],
            phone_number=kwargs.get("phone_number"),
            amount_kes=kwargs["amount_kes"],
            plan_key=kwargs["plan_key"],
            payment_price_version_id=kwargs["payment_price_version_id"],
            topup_credits=kwargs["topup_credits"],
            checkout_request_id=kwargs.get("checkout_request_id"),
            status=kwargs.get("status", "pending"),
            provider_receipt=None,
        )
        return self.payment

    async def get_payment_by_checkout_id(self, checkout_id: str):
        if self.payment and self.payment.checkout_request_id == checkout_id:
            return self.payment
        return None

    async def get_payment_by_checkout_id_for_update(self, checkout_id: str):
        return await self.get_payment_by_checkout_id(checkout_id)

    async def record_fulfilment(self, payment_id: uuid.UUID) -> bool:
        self.fulfilment_calls += 1
        return True

    async def credit_wallet_tokens(self, *, tokens_to_add: int, **_: object):
        self.credited_tokens.append(tokens_to_add)

    async def activate_subscription(self, **_: object):
        return None

    async def add_outbox_event(self, **_: object):
        return None


@pytest.mark.asyncio
async def test_intent_is_committed_before_stk_and_retry_does_not_send_second_prompt():
    user_id = uuid.uuid4()
    request_key = uuid.uuid4()
    session = FakeSession()
    repository = FakeRepository()
    mpesa = FakeMpesa(session)
    service = PaymentService(
        cast(Any, session), mpesa_client=cast(Any, mpesa), commerce_repo=cast(Any, repository)
    )
    request = MpesaInitiateRequest(
        phone="0712345678",
        plan="pro",
        idempotency_key=request_key,
    )

    first = await service.initiate_payment(user_id, request)
    second = await service.initiate_payment(user_id, request)

    assert first.payment_id == second.payment_id
    assert first.checkout_request_id == second.checkout_request_id
    assert mpesa.calls == 1
    assert len(repository.created) == 1
    assert repository.payment is not None
    assert repository.payment.status == "pending"


class UncertainMpesa:
    consumer_key = ""
    consumer_secret = ""

    def __init__(self) -> None:
        self.calls = 0

    async def initiate_stk_push(self, **_: object) -> dict[str, str]:
        self.calls += 1
        raise TimeoutError("Daraja request timed out")


@pytest.mark.asyncio
async def test_ambiguous_stk_timeout_is_not_retried_and_can_be_status_checked():
    user_id = uuid.uuid4()
    request_key = uuid.uuid4()
    session = FakeSession()
    repository = FakeRepository()
    mpesa = UncertainMpesa()
    service = PaymentService(
        cast(Any, session), mpesa_client=cast(Any, mpesa), commerce_repo=cast(Any, repository)
    )
    request = MpesaInitiateRequest(
        phone="0712345678",
        plan="pro",
        idempotency_key=request_key,
    )

    with pytest.raises(ServiceUnavailableError, match="not retried"):
        await service.initiate_payment(user_id, request)

    retry = await service.initiate_payment(user_id, request)

    assert mpesa.calls == 1
    assert retry.checkout_request_id is None
    assert repository.payment is not None
    assert retry.payment_id == repository.payment.id
    assert repository.payment.status == "initiation_unknown"


@pytest.mark.asyncio
async def test_reusing_idempotency_key_for_different_amount_is_rejected():
    user_id = uuid.uuid4()
    request_key = uuid.uuid4()
    session = FakeSession()
    repository = FakeRepository()
    mpesa = FakeMpesa(session)
    service = PaymentService(
        cast(Any, session), mpesa_client=cast(Any, mpesa), commerce_repo=cast(Any, repository)
    )

    original = MpesaInitiateRequest(
        phone="0712345678",
        plan="topup",
        amount=100,
        idempotency_key=request_key,
    )
    await service.initiate_payment(user_id, original)

    changed = MpesaInitiateRequest(
        phone="0712345678",
        plan="topup",
        amount=200,
        idempotency_key=request_key,
    )
    with pytest.raises(ConflictError, match="already used for a different payment"):
        await service.initiate_payment(user_id, changed)

    assert mpesa.calls == 1


@pytest.mark.asyncio
async def test_callback_amount_mismatch_never_claims_fulfilment():
    user_id = uuid.uuid4()
    session = FakeSession()
    repository = FakeRepository()
    repository.payment = SimpleNamespace(
        id=uuid.uuid4(),
        user_id=user_id,
        idempotency_key="test-key",
        amount_kes=500,
        plan_key="pro",
        checkout_request_id="ws_CO_test_123",
        status="pending",
        provider_receipt=None,
    )
    service = PaymentService(cast(Any, session), commerce_repo=cast(Any, repository))
    payload = MpesaCallbackPayload(
        Body={
            "stkCallback": {
                "CheckoutRequestID": "ws_CO_test_123",
                "ResultCode": 0,
                "ResultDesc": "Success",
                "CallbackMetadata": {
                    "Item": [
                        {"Name": "Amount", "Value": 1},
                        {"Name": "MpesaReceiptNumber", "Value": "QWE123"},
                    ]
                },
            }
        }
    )

    with pytest.raises(BadRequestError, match="amount does not match"):
        await service.process_callback(payload)

    assert repository.fulfilment_calls == 0
    session.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_duplicate_success_callback_credits_wallet_only_once():
    user_id = uuid.uuid4()
    session = FakeSession()
    repository = FakeRepository()
    repository.payment = SimpleNamespace(
        id=uuid.uuid4(),
        user_id=user_id,
        idempotency_key="duplicate-callback-test",
        amount_kes=10,
        plan_key="topup",
        phone_number="254712345678",
        topup_credits=10_000,
        checkout_request_id="ws_CO_duplicate_callback",
        status="pending",
        provider_receipt=None,
    )
    service = PaymentService(
        cast(Any, session),
        mpesa_client=cast(Any, FakeMpesa(session)),
        commerce_repo=cast(Any, repository),
    )
    payload = MpesaCallbackPayload(
        Body={
            "stkCallback": {
                "CheckoutRequestID": "ws_CO_duplicate_callback",
                "ResultCode": 0,
                "ResultDesc": "Success",
                "CallbackMetadata": {
                    "Item": [
                        {"Name": "Amount", "Value": 10},
                        {"Name": "MpesaReceiptNumber", "Value": "DUPLICATE123"},
                        {"Name": "PhoneNumber", "Value": 254712345678},
                    ]
                },
            }
        }
    )

    first = await service.process_callback(payload)
    second = await service.process_callback(payload)

    assert first["ResultDesc"] == "Success"
    assert second["ResultDesc"] == "Already processed"
    assert repository.fulfilment_calls == 1
    assert repository.credited_tokens == [10_000]
    assert session.commit.await_count == 2  # evidence commit + fulfilment commit


@pytest.mark.asyncio
async def test_production_callback_cannot_settle_without_daraja_credentials(monkeypatch):
    monkeypatch.setattr(settings, "environment", "production")
    session = FakeSession()
    repository = FakeRepository()
    repository.payment = SimpleNamespace(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        idempotency_key="test-key",
        amount_kes=500,
        plan_key="pro",
        phone_number=None,
        checkout_request_id="ws_CO_test_123",
        status="pending",
        provider_receipt=None,
    )
    service = PaymentService(
        cast(Any, session),
        mpesa_client=cast(Any, FakeMpesa(session)),
        commerce_repo=cast(Any, repository),
    )
    payload = MpesaCallbackPayload(
        Body={
            "stkCallback": {
                "CheckoutRequestID": "ws_CO_test_123",
                "ResultCode": 0,
                "ResultDesc": "Success",
                "CallbackMetadata": {
                    "Item": [
                        {"Name": "Amount", "Value": 500},
                        {"Name": "MpesaReceiptNumber", "Value": "QWE123"},
                    ]
                },
            }
        }
    )

    with pytest.raises(ServiceUnavailableError, match="required to verify production callbacks"):
        await service.process_callback(payload)

    assert repository.fulfilment_calls == 0
    # The authenticated callback is durably retained for later admin recovery,
    # but no account fulfilment occurs without live production verification.
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_callback_phone_mismatch_never_claims_fulfilment():
    session = FakeSession()
    repository = FakeRepository()
    repository.payment = SimpleNamespace(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        idempotency_key="test-key",
        amount_kes=500,
        plan_key="pro",
        phone_number="254712345678",
        checkout_request_id="ws_CO_test_123",
        status="pending",
        provider_receipt=None,
    )
    service = PaymentService(cast(Any, session), commerce_repo=cast(Any, repository))
    payload = MpesaCallbackPayload(
        Body={
            "stkCallback": {
                "CheckoutRequestID": "ws_CO_test_123",
                "ResultCode": 0,
                "ResultDesc": "Success",
                "CallbackMetadata": {
                    "Item": [
                        {"Name": "Amount", "Value": 500},
                        {"Name": "MpesaReceiptNumber", "Value": "QWE123"},
                        {"Name": "PhoneNumber", "Value": 254700000000},
                    ]
                },
            }
        }
    )

    with pytest.raises(BadRequestError, match="phone number does not match"):
        await service.process_callback(payload)

    assert repository.fulfilment_calls == 0
    session.commit.assert_not_awaited()


def _request(peer: str, forwarded: str) -> Request:
    return Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/v1/payments/mpesa/callback",
            "headers": [(b"x-forwarded-for", forwarded.encode())],
            "client": (peer, 12345),
            "server": ("testserver", 80),
            "scheme": "https",
            "query_string": b"",
        }
    )


def test_untrusted_peer_cannot_spoof_forwarded_client_ip():
    request = _request("198.51.100.20", "196.201.214.200")
    assert _extract_client_ip(request, []) == "198.51.100.20"


def test_forwarded_chain_is_used_only_behind_configured_trusted_proxy():
    request = _request("10.0.0.5", "203.0.113.25, 10.0.0.4")
    assert _extract_client_ip(request, ["10.0.0.0/8"]) == "203.0.113.25"


@pytest.mark.asyncio
async def test_topup_credit_amount_is_snapshotted_at_checkout_and_not_repriced():
    user_id = uuid.uuid4()
    session = FakeSession()
    repository = FakeRepository()
    mpesa = FakeMpesa(session)
    service = PaymentService(
        cast(Any, session), mpesa_client=cast(Any, mpesa), commerce_repo=cast(Any, repository)
    )
    request = MpesaInitiateRequest(
        phone="0712345678",
        plan="topup",
        amount=25,
        idempotency_key=uuid.uuid4(),
    )

    initiated = await service.initiate_payment(user_id, request)
    assert repository.payment is not None
    assert repository.payment.topup_credits == 25_000
    assert repository.payment.payment_price_version_id == repository.active_prices["topup"].id

    # A price change after checkout must not change the amount owed to the customer.
    repository.active_prices["topup"].tokens_per_kes = 500
    payload = MpesaCallbackPayload(
        Body={
            "stkCallback": {
                "CheckoutRequestID": initiated.checkout_request_id,
                "ResultCode": 0,
                "ResultDesc": "Success",
                "CallbackMetadata": {
                    "Item": [
                        {"Name": "Amount", "Value": 25},
                        {"Name": "MpesaReceiptNumber", "Value": "TOPUP123"},
                        {"Name": "PhoneNumber", "Value": 254712345678},
                    ]
                },
            }
        }
    )

    await service.process_callback(payload)

    assert repository.credited_tokens == [25_000]


@pytest.mark.asyncio
async def test_public_plan_pricing_uses_active_database_price_versions():
    repository = FakeRepository()
    repository.active_prices["pro"].amount_kes = 650
    repository.active_prices["topup"].tokens_per_kes = 900
    repository.active_prices["topup"].minimum_amount_kes = 20
    service = PaymentService(
        cast(Any, FakeSession()),
        commerce_repo=cast(Any, repository),
    )

    pricing = await service.get_public_pricing()

    assert pricing == {
        "pro_price_kes": 650,
        "topup_tokens_per_kes": 900,
        "topup_min_kes": 20,
    }


@pytest.mark.asyncio
async def test_topup_checkout_enforces_active_database_minimum():
    session = FakeSession()
    repository = FakeRepository()
    repository.active_prices["topup"].minimum_amount_kes = 20
    mpesa = FakeMpesa(session)
    service = PaymentService(
        cast(Any, session), mpesa_client=cast(Any, mpesa), commerce_repo=cast(Any, repository)
    )
    request = MpesaInitiateRequest(
        phone="0712345678",
        plan="topup",
        amount=10,
        idempotency_key=uuid.uuid4(),
    )

    with pytest.raises(BadRequestError, match="Minimum top-up amount is KES 20"):
        await service.initiate_payment(uuid.uuid4(), request)

    assert mpesa.calls == 0
    assert repository.created == []
