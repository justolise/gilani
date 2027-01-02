"""Phase 4 tests for M-Pesa initiation, configuration guards, and admin reconciliation."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi.testclient import TestClient

from api.auth.guards import AuthenticatedPrincipal, get_current_principal
from api.core.config import settings
from api.core.dependencies import get_db
from api.core.errors import BadRequestError, ConflictError, ServiceUnavailableError
from api.main import app
from api.schemas.commerce import MpesaCallbackPayload, MpesaInitiateRequest
from api.services.payment_service import (
    MpesaClient,
    MpesaConfigurationError,
    MpesaRejectedError,
    PaymentService,
)


class FakeSession:
    def __init__(self) -> None:
        self.commit = AsyncMock()
        self.rollback = AsyncMock()
        self.execute = AsyncMock()
        self.added: list[Any] = []

    def add(self, obj: Any) -> None:
        self.added.append(obj)


class FakeCommerceRepo:
    def __init__(self) -> None:
        self.payment: SimpleNamespace | None = None
        self.created: list[dict[str, Any]] = []
        self.fulfilled = False
        self.wallet_credited = False
        self.subscription_activated = False
        self.pre_dispatch_audit = False
        self.credited_tokens: list[int] = []
        self.activated_plans: list[str] = []
        self.outbox_events: list[tuple[str, dict[str, Any]]] = []
        self.callback_evidence: dict[str, Any] | None = None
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

    async def get_active_payment_price(self, plan_key: str):
        return self.active_prices.get(plan_key)

    async def get_payment_by_idempotency_key(self, key: str):
        if self.payment and self.payment.idempotency_key == key:
            return self.payment
        return None

    async def get_payment_by_id(self, payment_id: uuid.UUID):
        if self.payment and self.payment.id == payment_id:
            return self.payment
        return None

    async def get_payment_for_update(self, payment_id: uuid.UUID):
        return await self.get_payment_by_id(payment_id)

    async def get_payment_by_checkout_id(self, checkout_id: str):
        if self.payment and self.payment.checkout_request_id == checkout_id:
            return self.payment
        return None

    async def get_payment_by_checkout_id_for_update(self, checkout_id: str):
        return await self.get_payment_by_checkout_id(checkout_id)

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
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
        return self.payment

    async def get_verified_callback_evidence(
        self, *, payment_id: uuid.UUID, checkout_request_id: str
    ) -> dict[str, Any] | None:
        if (
            self.callback_evidence
            and self.callback_evidence.get("checkout_request_id") == checkout_request_id
        ):
            return self.callback_evidence
        return None

    async def has_fulfilment(self, payment_id: uuid.UUID) -> bool:
        return self.fulfilled

    async def has_wallet_credit(self, payment_id: uuid.UUID) -> bool:
        return self.wallet_credited

    async def has_subscription_for_payment(self, payment_id: uuid.UUID) -> bool:
        return self.subscription_activated

    async def has_pre_dispatch_failure_audit(self, payment_id: uuid.UUID) -> bool:
        return self.pre_dispatch_audit

    async def record_fulfilment(self, payment_id: uuid.UUID) -> bool:
        if self.fulfilled:
            return False
        self.fulfilled = True
        return True

    async def credit_wallet_tokens(self, *, tokens_to_add: int, **_: object):
        self.wallet_credited = True
        self.credited_tokens.append(tokens_to_add)

    async def activate_subscription(self, *, plan_key: str, **_: object):
        self.subscription_activated = True
        self.activated_plans.append(plan_key)

    async def add_outbox_event(self, event_type: str, payload: dict[str, Any]):
        self.outbox_events.append((event_type, payload))


@pytest.mark.asyncio
async def test_missing_daraja_credentials_rejected_before_intent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "mpesa_env", "production")
    monkeypatch.setattr(settings, "mpesa_consumer_key", "")
    monkeypatch.setattr(settings, "mpesa_consumer_secret", "")
    monkeypatch.setattr(settings, "mpesa_passkey", "")
    monkeypatch.setattr(settings, "mpesa_callback_url", "")

    session = FakeSession()
    repo = FakeCommerceRepo()
    service = PaymentService(
        cast(Any, session), mpesa_client=MpesaClient(), commerce_repo=cast(Any, repo)
    )

    with pytest.raises(MpesaConfigurationError, match="credentials are not configured"):
        await service.initiate_payment(
            uuid.uuid4(),
            MpesaInitiateRequest(
                phone="0712345678",
                idempotency_key=uuid.uuid4(),
                plan="topup",
                amount=10,
            ),
        )

    assert repo.created == []
    assert session.commit.await_count == 0


@pytest.mark.asyncio
async def test_invalid_daraja_configuration_rejected_before_stk(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "environment", "staging")
    monkeypatch.setattr(settings, "mpesa_env", "sandbox")
    monkeypatch.setattr(settings, "mpesa_consumer_key", "key")
    monkeypatch.setattr(settings, "mpesa_consumer_secret", "secret")
    monkeypatch.setattr(settings, "mpesa_passkey", "")
    monkeypatch.setattr(settings, "mpesa_callback_url", "https://api.example.com/cb")

    session = FakeSession()
    repo = FakeCommerceRepo()
    service = PaymentService(
        cast(Any, session), mpesa_client=MpesaClient(), commerce_repo=cast(Any, repo)
    )

    with pytest.raises(MpesaConfigurationError, match="passkey"):
        await service.initiate_payment(
            uuid.uuid4(),
            MpesaInitiateRequest(
                phone="0712345678",
                idempotency_key=uuid.uuid4(),
                plan="topup",
                amount=10,
            ),
        )

    assert repo.created == []


@pytest.mark.asyncio
async def test_explicit_safaricom_rejection_marks_payment_failed() -> None:
    class RejectedMpesa:
        consumer_key = "k"
        consumer_secret = "s"

        def validate_initiation_config(self) -> None:
            return None

        async def initiate_stk_push(self, **_: object) -> dict[str, str]:
            raise MpesaRejectedError("Invalid phone number")

    session = FakeSession()
    repo = FakeCommerceRepo()
    service = PaymentService(
        cast(Any, session), mpesa_client=cast(Any, RejectedMpesa()), commerce_repo=cast(Any, repo)
    )

    with pytest.raises(BadRequestError, match="Invalid phone number"):
        await service.initiate_payment(
            uuid.uuid4(),
            MpesaInitiateRequest(
                phone="0712345678",
                idempotency_key=uuid.uuid4(),
                plan="topup",
                amount=10,
            ),
        )

    assert repo.payment is not None
    assert repo.payment.status == "failed"


@pytest.mark.asyncio
async def test_network_timeout_marks_initiation_unknown_and_blocks_retry() -> None:
    class TimeoutMpesa:
        consumer_key = "k"
        consumer_secret = "s"

        def __init__(self) -> None:
            self.calls = 0

        def validate_initiation_config(self) -> None:
            return None

        async def initiate_stk_push(self, **_: object) -> dict[str, str]:
            self.calls += 1
            raise httpx.ReadTimeout("timed out")

    mpesa = TimeoutMpesa()
    session = FakeSession()
    repo = FakeCommerceRepo()
    service = PaymentService(
        cast(Any, session), mpesa_client=cast(Any, mpesa), commerce_repo=cast(Any, repo)
    )
    user_id = uuid.uuid4()
    idem_key = uuid.uuid4()
    req = MpesaInitiateRequest(
        phone="0712345678",
        idempotency_key=idem_key,
        plan="topup",
        amount=10,
    )

    with pytest.raises(ServiceUnavailableError, match="not retried"):
        await service.initiate_payment(user_id, req)

    assert repo.payment is not None
    assert repo.payment.status == "initiation_unknown"
    assert mpesa.calls == 1

    # Retrying with same idempotency key does not send another STK Push.
    retry_resp = await service.initiate_payment(user_id, req)
    assert retry_resp.payment_id == repo.payment.id
    assert retry_resp.checkout_request_id is None
    assert mpesa.calls == 1


def test_unauthorized_reconciliation_attempt_returns_403() -> None:
    student_principal = AuthenticatedPrincipal(
        user_id=uuid.uuid4(),
        email="student@example.com",
        roles=("student",),
        status="active",
    )

    async def _fake_db():
        yield FakeSession()

    app.dependency_overrides[get_current_principal] = lambda: student_principal
    app.dependency_overrides[get_db] = _fake_db
    try:
        client = TestClient(app)
        resp = client.post(
            f"/v1/admin/payments/{uuid.uuid4()}/reconcile",
            json={
                "action": "mark_failed",
                "reason": "No STK request was ever dispatched",
                "evidence": {"source": "test"},
            },
        )
        assert resp.status_code == 403
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_reconcile_completed_payment_blocks_reversal_and_prevents_duplicates() -> None:
    session = FakeSession()
    repo = FakeCommerceRepo()
    admin_id = uuid.uuid4()
    payment_id = uuid.uuid4()
    repo.payment = SimpleNamespace(
        id=payment_id,
        user_id=uuid.uuid4(),
        idempotency_key="idem",
        phone_number="254712345678",
        amount_kes=10,
        plan_key="topup",
        topup_credits=10_000,
        checkout_request_id="ws_CO_123",
        provider_receipt="ABC123XYZ",
        status="completed",
        updated_at=datetime.now(UTC),
    )
    repo.fulfilled = True
    repo.wallet_credited = True

    service = PaymentService(
        cast(Any, session),
        mpesa_client=cast(Any, SimpleNamespace(consumer_key="", consumer_secret="")),
        commerce_repo=cast(Any, repo),
    )

    with pytest.raises(ConflictError, match="Cannot mark a completed"):
        await service.reconcile_payment(
            admin_user_id=admin_id,
            payment_id=payment_id,
            action="mark_failed",
            reason="Attempting invalid reversal",
            evidence={"source": "test"},
        )

    idempotent_resp = await service.reconcile_payment(
        admin_user_id=admin_id,
        payment_id=payment_id,
        action="mark_completed",
        reason="Replaying completed reconciliation",
        evidence={"source": "test"},
        checkout_request_id="ws_CO_123",
        provider_receipt="ABC123XYZ",
    )
    assert idempotent_resp.already_reconciled is True
    assert repo.credited_tokens == []


@pytest.mark.asyncio
async def test_reconcile_initiation_unknown_to_failed_writes_audit_log() -> None:
    session = FakeSession()
    repo = FakeCommerceRepo()
    admin_id = uuid.uuid4()
    payment_id = uuid.uuid4()
    repo.payment = SimpleNamespace(
        id=payment_id,
        user_id=uuid.uuid4(),
        idempotency_key="idem",
        phone_number="254712345678",
        amount_kes=10,
        plan_key="topup",
        topup_credits=10_000,
        checkout_request_id=None,
        provider_receipt=None,
        status="initiation_unknown",
        updated_at=datetime.now(UTC),
    )

    repo.pre_dispatch_audit = True
    service = PaymentService(
        cast(Any, session),
        mpesa_client=cast(Any, SimpleNamespace(consumer_key="", consumer_secret="")),
        commerce_repo=cast(Any, repo),
    )
    resp = await service.reconcile_payment(
        admin_user_id=admin_id,
        payment_id=payment_id,
        action="mark_failed",
        reason="Confirmed no STK request dispatched due to missing Daraja credentials",
        evidence={
            "checkout_request_id": None,
            "fulfilments": 0,
            "ledger_entries": 0,
        },
    )

    assert resp.previous_status == "initiation_unknown"
    assert resp.status == "failed"
    assert resp.already_reconciled is False
    assert repo.payment.status == "failed"
    assert len(session.added) == 1
    assert session.added[0].action == "admin.payment.reconcile.mark_failed"
    assert session.added[0].actor_id == admin_id
    assert session.commit.await_count == 1


@pytest.mark.asyncio
async def test_reconcile_mark_failed_blocks_initiating_and_unverified_checkout() -> None:
    session = FakeSession()
    repo = FakeCommerceRepo()
    admin_id = uuid.uuid4()
    payment_id = uuid.uuid4()

    # 1. Actively initiating payment cannot be marked failed.
    repo.payment = SimpleNamespace(
        id=payment_id,
        user_id=uuid.uuid4(),
        idempotency_key="idem",
        phone_number="254712345678",
        amount_kes=10,
        plan_key="topup",
        topup_credits=10_000,
        checkout_request_id=None,
        provider_receipt=None,
        status="initiating",
        updated_at=datetime.now(UTC),
    )
    service = PaymentService(
        cast(Any, session),
        mpesa_client=cast(Any, SimpleNamespace(consumer_key="", consumer_secret="")),
        commerce_repo=cast(Any, repo),
    )
    with pytest.raises(ConflictError, match="actively initiating"):
        await service.reconcile_payment(
            admin_user_id=admin_id,
            payment_id=payment_id,
            action="mark_failed",
            reason="Attempting to fail in-flight initiation",
            evidence={"no_stk_dispatched": True},
        )

    # 2. Uncertain initiation without server-recorded pre-dispatch audit stays blocked
    # even when Daraja credentials are absent (never trust request JSON alone).
    repo.payment.status = "initiation_unknown"
    repo.pre_dispatch_audit = False
    with pytest.raises(ConflictError, match="server-recorded pre-dispatch"):
        await service.reconcile_payment(
            admin_user_id=admin_id,
            payment_id=payment_id,
            action="mark_failed",
            reason="Uncertain initiation without dispatch proof",
            evidence={"no_stk_dispatched": True},
        )

    # 3. Pending payment with checkout_request_id cannot fail on ResultCode 0 or query errorCode.
    repo.payment.status = "pending"
    repo.payment.checkout_request_id = "ws_CO_pending_1"

    class ConfirmingMpesa:
        consumer_key = "k"
        consumer_secret = "s"

        async def query_stk_status(self, *, checkout_request_id: str) -> dict[str, str]:
            return {"ResultCode": "0"}

    service_with_daraja = PaymentService(
        cast(Any, session),
        mpesa_client=cast(Any, ConfirmingMpesa()),
        commerce_repo=cast(Any, repo),
    )

    repo.callback_evidence = {
        "checkout_request_id": "ws_CO_pending_1",
        "result_code": 0,
        "amount_kes": "10",
        "provider_receipt": "CALLBACKSUCCESS",
        "phone_number": "254712345678",
        "evidence_source": "authenticated_daraja_stk_callback",
    }
    with pytest.raises(ConflictError, match="authenticated successful Daraja callback"):
        await service_with_daraja.reconcile_payment(
            admin_user_id=admin_id,
            payment_id=payment_id,
            action="mark_failed",
            reason="Attempting to fail after authenticated success callback",
            evidence={"source": "manual"},
        )
    repo.callback_evidence = None
    with pytest.raises(ConflictError, match="terminal failure"):
        await service_with_daraja.reconcile_payment(
            admin_user_id=admin_id,
            payment_id=payment_id,
            action="mark_failed",
            reason="Admin wants to fail pending checkout",
            evidence={"source": "manual"},
        )

    class QueryErrorMpesa:
        consumer_key = "k"
        consumer_secret = "s"

        async def query_stk_status(self, *, checkout_request_id: str) -> dict[str, str]:
            return {"errorCode": "500.001.1001", "errorMessage": "Invalid CheckoutRequestID"}

    service_query_err = PaymentService(
        cast(Any, session),
        mpesa_client=cast(Any, QueryErrorMpesa()),
        commerce_repo=cast(Any, repo),
    )
    with pytest.raises(ConflictError, match="provider error"):
        await service_query_err.reconcile_payment(
            admin_user_id=admin_id,
            payment_id=payment_id,
            action="mark_failed",
            reason="Admin wants to fail on query error",
            evidence={"source": "manual"},
        )

    # 4. Pending payment with verified non-zero Daraja ResultCode CAN be marked failed.
    class CancelledMpesa:
        consumer_key = "k"
        consumer_secret = "s"

        async def query_stk_status(self, *, checkout_request_id: str) -> dict[str, str]:
            return {"ResultCode": "1032", "ResultDesc": "Request cancelled by user"}

    service_cancelled = PaymentService(
        cast(Any, session),
        mpesa_client=cast(Any, CancelledMpesa()),
        commerce_repo=cast(Any, repo),
    )
    ok_resp = await service_cancelled.reconcile_payment(
        admin_user_id=admin_id,
        payment_id=payment_id,
        action="mark_failed",
        reason="Daraja STK query confirmed user cancelled prompt",
        evidence={"source": "daraja_stk_query"},
    )
    assert ok_resp.status == "failed"


@pytest.mark.asyncio
async def test_reconcile_mark_completed_requires_daraja_and_matching_details() -> None:
    session = FakeSession()
    repo = FakeCommerceRepo()
    admin_id = uuid.uuid4()
    payment_id = uuid.uuid4()
    repo.payment = SimpleNamespace(
        id=payment_id,
        user_id=uuid.uuid4(),
        idempotency_key="idem",
        phone_number="254712345678",
        amount_kes=500,
        plan_key="pro",
        topup_credits=0,
        checkout_request_id="ws_CO_verify_1",
        provider_receipt=None,
        status="pending",
        updated_at=datetime.now(UTC),
    )

    # 1. Missing Daraja credentials must block completion even outside production.
    no_creds_service = PaymentService(
        cast(Any, session),
        mpesa_client=cast(Any, SimpleNamespace(consumer_key="", consumer_secret="")),
        commerce_repo=cast(Any, repo),
    )
    with pytest.raises(ServiceUnavailableError, match="authenticated callback evidence"):
        await no_creds_service.reconcile_payment(
            admin_user_id=admin_id,
            payment_id=payment_id,
            action="mark_completed",
            reason="Admin trying to complete without Daraja credentials",
            evidence={"source": "manual"},
            provider_receipt="RCPT123",
        )

    # 2. Mismatched provider amount must be rejected before fulfilment.
    class MismatchedAmountMpesa:
        consumer_key = "k"
        consumer_secret = "s"

        async def query_stk_status(self, *, checkout_request_id: str) -> dict[str, Any]:
            return {
                "ResultCode": "0",
                "CheckoutRequestID": checkout_request_id,
                "Amount": 100,
                "MpesaReceiptNumber": "RCPT123",
            }

    mismatch_service = PaymentService(
        cast(Any, session),
        mpesa_client=cast(Any, MismatchedAmountMpesa()),
        commerce_repo=cast(Any, repo),
    )
    with pytest.raises(ConflictError, match="amount does not match"):
        await mismatch_service.reconcile_payment(
            admin_user_id=admin_id,
            payment_id=payment_id,
            action="mark_completed",
            reason="Completing with verified Daraja status",
            evidence={"source": "daraja_stk_query"},
            provider_receipt="RCPT123",
        )
    assert repo.fulfilled is False
    assert repo.subscription_activated is False


@pytest.mark.asyncio
async def test_reconcile_recorded_checkout_rejects_status_only_and_admin_receipt() -> None:
    session = FakeSession()
    repo = FakeCommerceRepo()
    admin_id = uuid.uuid4()
    payment_id = uuid.uuid4()
    repo.payment = SimpleNamespace(
        id=payment_id,
        user_id=uuid.uuid4(),
        idempotency_key="idem-recorded",
        phone_number="254712345678",
        amount_kes=500,
        plan_key="pro",
        topup_credits=0,
        checkout_request_id="ws_CO_recorded_1",
        provider_receipt=None,
        status="pending",
        updated_at=datetime.now(UTC),
    )

    class StatusOnlyMpesa:
        consumer_key = "k"
        consumer_secret = "s"

        async def query_stk_status(self, *, checkout_request_id: str) -> dict[str, Any]:
            return {"ResultCode": "0"}

    status_only = PaymentService(
        cast(Any, session),
        mpesa_client=cast(Any, StatusOnlyMpesa()),
        commerce_repo=cast(Any, repo),
    )
    with pytest.raises(ConflictError, match="must return CheckoutRequestID"):
        await status_only.reconcile_payment(
            admin_user_id=admin_id,
            payment_id=payment_id,
            action="mark_completed",
            reason="Status-only response cannot settle payment",
            evidence={"source": "daraja_stk_query"},
            provider_receipt="ADMIN_TYPED_RECEIPT",
        )
    assert repo.fulfilled is False

    class ProviderReceiptMismatchMpesa:
        consumer_key = "k"
        consumer_secret = "s"

        async def query_stk_status(self, *, checkout_request_id: str) -> dict[str, Any]:
            return {
                "ResultCode": "0",
                "CheckoutRequestID": checkout_request_id,
                "Amount": 500,
                "MpesaReceiptNumber": "PROVIDER_RECEIPT",
                "PhoneNumber": "254712345678",
            }

    mismatch = PaymentService(
        cast(Any, session),
        mpesa_client=cast(Any, ProviderReceiptMismatchMpesa()),
        commerce_repo=cast(Any, repo),
    )
    with pytest.raises(ConflictError, match="receipt number does not match"):
        await mismatch.reconcile_payment(
            admin_user_id=admin_id,
            payment_id=payment_id,
            action="mark_completed",
            reason="Admin receipt cannot override provider receipt",
            evidence={"source": "daraja_stk_query"},
            provider_receipt="ADMIN_TYPED_RECEIPT",
        )
    # pyrefly: ignore[unnecessary-comparison]
    assert repo.fulfilled is False


@pytest.mark.asyncio
async def test_reconcile_recorded_checkout_requires_all_provider_fields() -> None:
    session = FakeSession()
    repo = FakeCommerceRepo()
    admin_id = uuid.uuid4()
    payment_id = uuid.uuid4()
    repo.payment = SimpleNamespace(
        id=payment_id,
        user_id=uuid.uuid4(),
        idempotency_key="idem-recorded-full",
        phone_number="254712345678",
        amount_kes=500,
        plan_key="pro",
        topup_credits=0,
        checkout_request_id="ws_CO_recorded_full",
        provider_receipt=None,
        status="pending",
        updated_at=datetime.now(UTC),
    )

    class FullEvidenceMpesa:
        consumer_key = "k"
        consumer_secret = "s"

        async def query_stk_status(self, *, checkout_request_id: str) -> dict[str, Any]:
            return {
                "ResultCode": "0",
                "CheckoutRequestID": checkout_request_id,
                "Amount": 500,
                "MpesaReceiptNumber": "RCPTFULL123",
                "PhoneNumber": "254712345678",
            }

    service = PaymentService(
        cast(Any, session),
        mpesa_client=cast(Any, FullEvidenceMpesa()),
        commerce_repo=cast(Any, repo),
    )
    result = await service.reconcile_payment(
        admin_user_id=admin_id,
        payment_id=payment_id,
        action="mark_completed",
        reason="All settlement details match provider evidence",
        evidence={"source": "authoritative_provider_transaction_status"},
        provider_receipt="RCPTFULL123",
    )
    assert result.status == "completed"
    assert repo.fulfilled is True
    assert repo.subscription_activated is True


@pytest.mark.asyncio
async def test_reconcile_unrecorded_checkout_requires_full_provider_evidence() -> None:
    session = FakeSession()
    repo = FakeCommerceRepo()
    admin_id = uuid.uuid4()
    payment_id = uuid.uuid4()
    repo.payment = SimpleNamespace(
        id=payment_id,
        user_id=uuid.uuid4(),
        idempotency_key="idem",
        phone_number="254712345678",
        amount_kes=500,
        plan_key="pro",
        topup_credits=0,
        checkout_request_id=None,
        provider_receipt=None,
        status="initiation_unknown",
        updated_at=datetime.now(UTC),
    )

    # 1. Status query returning only ResultCode=0 without amount/receipt/phone must be rejected.
    class PartialQueryMpesa:
        consumer_key = "k"
        consumer_secret = "s"

        async def query_stk_status(self, *, checkout_request_id: str) -> dict[str, Any]:
            return {"ResultCode": "0", "CheckoutRequestID": checkout_request_id}

    partial_service = PaymentService(
        cast(Any, session),
        mpesa_client=cast(Any, PartialQueryMpesa()),
        commerce_repo=cast(Any, repo),
    )
    with pytest.raises(ConflictError, match="must return Amount"):
        await partial_service.reconcile_payment(
            admin_user_id=admin_id,
            payment_id=payment_id,
            action="mark_completed",
            reason="Linking unrecorded checkout with partial query",
            evidence={"source": "daraja_stk_query"},
            checkout_request_id="ws_CO_unrecorded_1",
            provider_receipt="RCPT999",
        )
    assert repo.fulfilled is False

    # 2. Full authoritative match (checkout, amount, receipt, phone) succeeds.
    class FullEvidenceMpesa:
        consumer_key = "k"
        consumer_secret = "s"

        async def query_stk_status(self, *, checkout_request_id: str) -> dict[str, Any]:
            return {
                "ResultCode": "0",
                "CheckoutRequestID": checkout_request_id,
                "Amount": 500,
                "MpesaReceiptNumber": "RCPT999",
                "PhoneNumber": "254712345678",
            }

    full_service = PaymentService(
        cast(Any, session),
        mpesa_client=cast(Any, FullEvidenceMpesa()),
        commerce_repo=cast(Any, repo),
    )
    ok_resp = await full_service.reconcile_payment(
        admin_user_id=admin_id,
        payment_id=payment_id,
        action="mark_completed",
        reason="Linking unrecorded checkout with full verified evidence",
        evidence={"source": "daraja_transaction_status"},
        checkout_request_id="ws_CO_unrecorded_1",
        provider_receipt="RCPT999",
    )
    assert ok_resp.status == "completed"
    # pyrefly: ignore[unnecessary-comparison]
    assert repo.fulfilled is True
    assert repo.subscription_activated is True


@pytest.mark.asyncio
async def test_reconciliation_uses_durable_authenticated_callback_evidence_without_query() -> None:
    session = FakeSession()
    repo = FakeCommerceRepo()
    admin_id = uuid.uuid4()
    payment_id = uuid.uuid4()
    repo.payment = SimpleNamespace(
        id=payment_id,
        user_id=uuid.uuid4(),
        idempotency_key="idem-callback-evidence",
        phone_number="254712345678",
        amount_kes=500,
        plan_key="pro",
        topup_credits=0,
        checkout_request_id="ws_CO_callback_evidence",
        provider_receipt=None,
        status="pending",
        updated_at=datetime.now(UTC),
    )
    repo.callback_evidence = {
        "checkout_request_id": "ws_CO_callback_evidence",
        "result_code": 0,
        "amount_kes": "500",
        "provider_receipt": "CALLBACK123",
        "phone_number": "254712345678",
        "evidence_source": "authenticated_daraja_stk_callback",
    }

    class NoCredentialsMpesa:
        consumer_key = ""
        consumer_secret = ""

        async def query_stk_status(self, **_: Any) -> dict[str, Any]:
            raise AssertionError("Stored authenticated callback evidence should be sufficient.")

    service = PaymentService(
        cast(Any, session),
        mpesa_client=cast(Any, NoCredentialsMpesa()),
        commerce_repo=cast(Any, repo),
    )
    result = await service.reconcile_payment(
        admin_user_id=admin_id,
        payment_id=payment_id,
        action="mark_completed",
        reason="Recover from durable authenticated Daraja callback evidence",
        evidence={"source": "stored_authenticated_callback"},
        provider_receipt="CALLBACK123",
    )
    assert result.status == "completed"
    assert repo.fulfilled is True
    assert repo.subscription_activated is True


@pytest.mark.asyncio
async def test_duplicate_callbacks_and_atomic_pro_subscription_activation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "environment", "staging")
    monkeypatch.setattr(settings, "mpesa_env", "sandbox")

    class VerifiedMpesa:
        env = "sandbox"
        consumer_key = "k"
        consumer_secret = "s"

        async def query_stk_status(self, *, checkout_request_id: str) -> dict[str, str]:
            assert checkout_request_id == "ws_CO_pro_1"
            return {"ResultCode": "0"}

    session = FakeSession()
    repo = FakeCommerceRepo()
    payment_id = uuid.uuid4()
    user_id = uuid.uuid4()
    repo.payment = SimpleNamespace(
        id=payment_id,
        user_id=user_id,
        idempotency_key="idem",
        phone_number="254712345678",
        amount_kes=500,
        plan_key="pro",
        topup_credits=0,
        checkout_request_id="ws_CO_pro_1",
        provider_receipt=None,
        status="pending",
        updated_at=datetime.now(UTC),
    )

    service = PaymentService(
        cast(Any, session),
        mpesa_client=cast(Any, VerifiedMpesa()),
        commerce_repo=cast(Any, repo),
    )
    payload = MpesaCallbackPayload(
        Body={
            "stkCallback": {
                "CheckoutRequestID": "ws_CO_pro_1",
                "ResultCode": 0,
                "ResultDesc": "The service request is processed successfully.",
                "CallbackMetadata": {
                    "Item": [
                        {"Name": "Amount", "Value": 500},
                        {"Name": "MpesaReceiptNumber", "Value": "QWE123RTY"},
                        {"Name": "PhoneNumber", "Value": "254712345678"},
                    ]
                },
            }
        }
    )

    first = await service.process_callback(payload)
    assert first["ResultDesc"] == "Success"
    assert repo.payment.status == "completed"
    assert repo.payment.provider_receipt == "QWE123RTY"
    assert repo.activated_plans == ["pro"]
    assert len(repo.outbox_events) == 1
    outbox_type, outbox_payload = repo.outbox_events[0]
    assert outbox_type == "subscription.activated"
    assert outbox_payload["user_id"] == str(user_id)
    assert outbox_payload["plan"] == "pro"
    assert outbox_payload["payment_id"] == str(payment_id)
    assert outbox_payload["amount_kes"] == 500
    assert outbox_payload["mpesa_receipt"] == "QWE123RTY"
    persisted_evidence = [
        item
        for item in session.added
        if getattr(item, "action", None) == "payment.provider_callback.verified"
    ]
    assert len(persisted_evidence) == 1
    assert persisted_evidence[0].metadata_["checkout_request_id"] == "ws_CO_pro_1"
    assert persisted_evidence[0].metadata_["provider_receipt"] == "QWE123RTY"

    # Duplicate callback must not re-activate or emit duplicate outbox events.
    second = await service.process_callback(payload)
    assert second["ResultDesc"] == "Already processed"
    assert repo.activated_plans == ["pro"]
    assert len(repo.outbox_events) == 1
