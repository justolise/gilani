"""
M-Pesa payment client and service.

Coordinates:
- STK Push initiation to Safaricom Daraja API
- Idempotent callback processing
- Plan activation / Wallet token crediting
- Outbox event persistence for transactional reliability
"""

from __future__ import annotations

import base64
import logging
import re
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.core.config import settings
from api.core.errors import BadRequestError, ConflictError, NotFoundError, ServiceUnavailableError
from api.core.http_client import get_http_client
from api.core.logging import request_id_ctx
from api.db.models.audit import AuditLog
from api.db.models.identity import User, UserProfile
from api.db.repositories.commerce_repository import CommerceRepository
from api.db.session import set_rls_service_context
from api.schemas.commerce import (
    AdminPaymentReconcileResponse,
    MpesaCallbackPayload,
    MpesaInitiateRequest,
    MpesaInitiateResponse,
    PaymentHistoryItem,
    PaymentHistoryResponse,
    PaymentStatusResponse,
    WalletBalanceResponse,
)
from api.services.invoice_service import format_invoice_number, generate_payment_invoice_pdf

logger = logging.getLogger(__name__)

# Safaricom Daraja STK Push Query terminal customer/transaction failure codes.
# Query errors (errorCode) or unknown codes are treated as inconclusive.
_DARAJA_TERMINAL_FAILURE_CODES = frozenset({"1", "1019", "1025", "1032", "1036", "1037", "2001"})


class MpesaConfigurationError(ServiceUnavailableError):
    """Raised when local M-Pesa Daraja configuration is missing or invalid."""


class MpesaRejectedError(BadRequestError):
    """Raised when Safaricom Daraja explicitly rejects an STK Push request."""


class MpesaClient:
    """Client for Safaricom Daraja STK Push API."""

    def __init__(self) -> None:
        self.env = getattr(settings, "mpesa_env", "sandbox")
        self.consumer_key = getattr(settings, "mpesa_consumer_key", "")
        self.consumer_secret = getattr(settings, "mpesa_consumer_secret", "")
        self.shortcode = getattr(settings, "mpesa_shortcode", "174379")
        self.passkey = getattr(settings, "mpesa_passkey", "")
        self.callback_url = getattr(settings, "mpesa_callback_url", "")

    def validate_initiation_config(self) -> None:
        """Validate local M-Pesa configuration before creating a payment or calling Daraja."""
        if self.env not in {"sandbox", "production"}:
            raise MpesaConfigurationError("Invalid M-Pesa environment configuration.")

        is_production = (
            self.env == "production" or getattr(settings, "environment", "").lower() == "production"
        )
        has_any_credentials = bool(self.consumer_key or self.consumer_secret or self.passkey)
        if not is_production and not has_any_credentials:
            # Non-production environments without credentials use local sandbox simulation.
            return

        if not self.consumer_key or not self.consumer_secret:
            raise MpesaConfigurationError("M-Pesa Daraja credentials are not configured.")
        if not self.passkey or not self.shortcode:
            raise MpesaConfigurationError("M-Pesa Daraja shortcode and passkey must be configured.")
        if not self.callback_url:
            raise MpesaConfigurationError("M-Pesa callback URL is not configured.")
        if is_production and not self.callback_url.startswith("https://"):
            raise MpesaConfigurationError("Production M-Pesa callback URL must use HTTPS.")
        if not self.callback_url.startswith(("https://", "http://")):
            raise MpesaConfigurationError("M-Pesa callback URL must be a valid HTTP(S) URL.")

    async def initiate_stk_push(
        self,
        *,
        phone: str,
        amount: int,
        account_reference: str,
        transaction_desc: str,
    ) -> dict[str, Any]:
        """
        Sends STK push to Safaricom Daraja.
        In non-production mock mode (when credentials not set), returns simulated checkout.
        """
        self.validate_initiation_config()
        if not self.consumer_key or not self.consumer_secret:
            logger.info("Daraja credentials not configured; using sandbox simulation.")
            mock_checkout_id = (
                f"ws_CO_{datetime.now().strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:6]}"
            )
            return {
                "MerchantRequestID": str(uuid.uuid4()),
                "CheckoutRequestID": mock_checkout_id,
                "ResponseCode": "0",
                "ResponseDescription": "Success. Request accepted for processing",
                "CustomerMessage": "Success. Request accepted for processing",
            }

        # Real Daraja implementation
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        password_str = f"{self.shortcode}{self.passkey}{timestamp}"
        password = base64.b64encode(password_str.encode()).decode("utf-8")

        base_url = getattr(settings, "mpesa_api_url", "") or (
            "https://api.safaricom.co.ke"
            if self.env == "production"
            else "https://sandbox.safaricom.co.ke"
        )
        auth_url = f"{base_url}/oauth/v1/generate?grant_type=client_credentials"

        client = get_http_client()
        auth_resp = await client.get(
            auth_url,
            auth=(self.consumer_key, self.consumer_secret),
            timeout=10.0,
        )
        if auth_resp.status_code in {401, 403}:
            raise MpesaConfigurationError("M-Pesa Daraja credentials were rejected by OAuth.")
        if auth_resp.status_code >= 400:
            raise ServiceUnavailableError("Unable to authenticate with M-Pesa Daraja.")
        auth_data = auth_resp.json()
        access_token = auth_data.get("access_token")
        if not access_token:
            raise MpesaConfigurationError("M-Pesa Daraja OAuth did not return an access token.")

        stk_url = f"{base_url}/mpesa/stkpush/v1/processrequest"
        payload = {
            "BusinessShortCode": self.shortcode,
            "Password": password,
            "Timestamp": timestamp,
            "TransactionType": "CustomerPayBillOnline",
            "Amount": amount,
            "PartyA": phone,
            "PartyB": self.shortcode,
            "PhoneNumber": phone,
            "CallBackURL": self.callback_url,
            "AccountReference": account_reference[:12],
            "TransactionDesc": transaction_desc[:12],
        }
        resp = await client.post(
            stk_url,
            json=payload,
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=10.0,
        )
        data = resp.json()
        if 400 <= resp.status_code < 500:
            msg = (
                data.get("errorMessage")
                or data.get("ResponseDescription")
                or "Safaricom rejected the STK Push request."
            )
            raise MpesaRejectedError(msg)
        if resp.status_code >= 500:
            raise ServiceUnavailableError("Safaricom Daraja returned an upstream server error.")
        return data

    async def query_stk_status(self, *, checkout_request_id: str) -> dict[str, Any]:
        """
        Query Safaricom Daraja STK Push Query API to independently verify
        transaction completion before settlement.
        """
        if not self.consumer_key or not self.consumer_secret:
            is_production = (
                self.env == "production"
                or getattr(settings, "environment", "").lower() == "production"
            )
            if is_production:
                raise ServiceUnavailableError("M-Pesa Daraja credentials are not configured.")
            return {"ResultCode": "0", "mocked": True}

        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        password_str = f"{self.shortcode}{self.passkey}{timestamp}"
        password = base64.b64encode(password_str.encode()).decode("utf-8")

        base_url = getattr(settings, "mpesa_api_url", "") or (
            "https://api.safaricom.co.ke"
            if self.env == "production"
            else "https://sandbox.safaricom.co.ke"
        )
        auth_url = f"{base_url}/oauth/v1/generate?grant_type=client_credentials"

        client = get_http_client()
        auth_resp = await client.get(
            auth_url,
            auth=(self.consumer_key, self.consumer_secret),
            timeout=10.0,
        )
        auth_data = auth_resp.json()
        access_token = auth_data.get("access_token")

        query_url = f"{base_url}/mpesa/stkpushquery/v1/query"
        payload = {
            "BusinessShortCode": self.shortcode,
            "Password": password,
            "Timestamp": timestamp,
            "CheckoutRequestID": checkout_request_id,
        }
        resp = await client.post(
            query_url,
            json=payload,
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=10.0,
        )
        return resp.json()


class PaymentService:
    """Business service orchestrating payments and wallet balance."""

    def __init__(
        self,
        db: AsyncSession,
        mpesa_client: MpesaClient | None = None,
        commerce_repo: CommerceRepository | None = None,
    ) -> None:
        self._db = db
        self._mpesa = mpesa_client or MpesaClient()
        self._repo = commerce_repo or CommerceRepository(db)

    async def initiate_payment(
        self,
        user_id: uuid.UUID,
        req: MpesaInitiateRequest,
    ) -> MpesaInitiateResponse:
        """
        Create and commit a payment intent before calling Daraja.

        The client idempotency key is scoped to the authenticated user. A retry
        returns the existing payment and never sends a second STK Push.
        """
        idempotency_key = f"{user_id}:{req.idempotency_key}"
        existing = await self._repo.get_payment_by_idempotency_key(idempotency_key)
        if existing is not None:
            if (
                existing.plan_key != req.plan
                or existing.phone_number != req.phone
                or (
                    req.plan == "topup"
                    and (req.amount is None or existing.amount_kes != req.amount)
                )
            ):
                raise ConflictError(
                    "This idempotency key was already used for a different payment."
                )
            if not existing.checkout_request_id:
                if existing.status in {"initiating", "initiation_unknown"}:
                    return MpesaInitiateResponse(
                        payment_id=existing.id,
                        checkout_request_id=None,
                        customer_message=(
                            "This payment request is still being reconciled. "
                            "Do not start another payment; check its status or contact support."
                        ),
                        amount_kes=existing.amount_kes,
                        plan=existing.plan_key or req.plan,
                    )
                raise BadRequestError(
                    "The previous payment attempt was not accepted. "
                    "A new checkout attempt can now be started."
                )
            return MpesaInitiateResponse(
                payment_id=existing.id,
                checkout_request_id=existing.checkout_request_id,
                customer_message="This payment request was already submitted. "
                "Complete the M-Pesa prompt or check its status.",
                amount_kes=existing.amount_kes,
                plan=existing.plan_key or req.plan,
            )

        validate_cfg = getattr(self._mpesa, "validate_initiation_config", None)
        if callable(validate_cfg):
            validate_cfg()

        price = await self._repo.get_active_payment_price(req.plan)
        if price is None:
            raise ServiceUnavailableError(
                f"Payment pricing is not configured for the {req.plan} plan."
            )
        if req.plan == "pro":
            if price.amount_kes is None:
                raise ServiceUnavailableError("The Pro subscription price is not configured.")
            amount_kes = price.amount_kes
            topup_credits = 0
        elif req.plan == "topup":
            minimum_amount = price.minimum_amount_kes
            tokens_per_kes = price.tokens_per_kes
            if minimum_amount is None or tokens_per_kes is None or tokens_per_kes <= 0:
                raise ServiceUnavailableError("Wallet top-up pricing is not configured.")
            if req.amount is None or req.amount < minimum_amount:
                raise BadRequestError(f"Minimum top-up amount is KES {minimum_amount}.")
            amount_kes = req.amount
            topup_credits = amount_kes * tokens_per_kes
        else:
            raise BadRequestError(f"Unsupported plan key: {req.plan}")

        payment_id = uuid.uuid4()
        try:
            payment = await self._repo.create_payment_intent(
                payment_id=payment_id,
                user_id=user_id,
                idempotency_key=idempotency_key,
                amount_kes=amount_kes,
                plan_key=req.plan,
                payment_price_version_id=price.id,
                topup_credits=topup_credits,
                phone_number=req.phone,
                status="initiating",
            )
            # This commit is deliberately before the external side effect.
            await self._db.commit()
        except Exception as exc:
            await self._db.rollback()
            # A concurrent request may have won the unique idempotency-key race.
            existing = await self._repo.get_payment_by_idempotency_key(idempotency_key)
            if existing is not None:
                if (
                    existing.plan_key != req.plan
                    or existing.phone_number != req.phone
                    or (
                        req.plan == "topup"
                        and (req.amount is None or existing.amount_kes != req.amount)
                    )
                ):
                    raise ConflictError(
                        "This idempotency key was already used for a different payment."
                    ) from exc
                if existing.checkout_request_id:
                    return MpesaInitiateResponse(
                        payment_id=existing.id,
                        checkout_request_id=existing.checkout_request_id,
                        customer_message="This payment request was already submitted.",
                        amount_kes=existing.amount_kes,
                        plan=existing.plan_key or req.plan,
                    )
                if existing.status in {"initiating", "initiation_unknown"}:
                    return MpesaInitiateResponse(
                        payment_id=existing.id,
                        checkout_request_id=None,
                        customer_message=(
                            "This payment request is still being reconciled. "
                            "Do not start another payment; check its status or contact support."
                        ),
                        amount_kes=existing.amount_kes,
                        plan=existing.plan_key or req.plan,
                    )
                raise BadRequestError(
                    "The previous payment attempt was not accepted. "
                    "A new checkout attempt can now be started."
                ) from exc
            raise

        try:
            stk_result = await self._mpesa.initiate_stk_push(
                phone=req.phone,
                amount=amount_kes,
                account_reference=f"Gilani-{str(payment_id)[:8]}",
                transaction_desc=f"Gilani {req.plan.upper()}",
            )
        except MpesaConfigurationError as exc:
            payment.status = "failed"
            self._db.add(
                AuditLog(
                    id=uuid.uuid4(),
                    actor_id=user_id,
                    action="payment.initiation.config_rejected",
                    subject_id=payment.id,
                    request_id=request_id_ctx.get() or None,
                    metadata_={"payment_id": str(payment.id), "error": str(exc)},
                    created_at=datetime.now(UTC),
                )
            )
            await self._db.commit()
            logger.error("M-Pesa local configuration invalid for payment %s", payment_id)
            raise
        except MpesaRejectedError as exc:
            payment.status = "failed"
            self._db.add(
                AuditLog(
                    id=uuid.uuid4(),
                    actor_id=user_id,
                    action="payment.initiation.rejected_pre_dispatch",
                    subject_id=payment.id,
                    request_id=request_id_ctx.get() or None,
                    metadata_={"payment_id": str(payment.id), "error": str(exc)},
                    created_at=datetime.now(UTC),
                )
            )
            await self._db.commit()
            logger.warning("Daraja explicitly rejected payment initiation %s", payment_id)
            raise
        except Exception as exc:
            # A timeout or network error is ambiguous: Safaricom may have accepted
            # the request. Keep the durable intent and block automatic re-submission.
            payment.status = "initiation_unknown"
            await self._db.commit()
            logger.exception("M-Pesa initiation outcome is unknown for payment %s", payment_id)
            raise ServiceUnavailableError(
                "M-Pesa could not confirm the request. The payment was not retried "
                "to avoid charging you twice. Contact support before trying again."
            ) from exc

        if str(stk_result.get("ResponseCode")) != "0":
            payment.status = "failed"
            await self._db.commit()
            logger.warning("Daraja rejected payment initiation: %s", stk_result)
            raise BadRequestError(
                stk_result.get("ResponseDescription", "Safaricom rejected the STK Push request.")
            )

        checkout_id = stk_result.get("CheckoutRequestID")
        if not checkout_id:
            payment.status = "initiation_unknown"
            await self._db.commit()
            raise ServiceUnavailableError(
                "Safaricom accepted the request but returned no checkout reference. "
                "Do not retry this payment; contact support."
            )

        payment.checkout_request_id = checkout_id
        payment.status = "pending"
        await self._db.commit()

        customer_msg = stk_result.get(
            "CustomerMessage",
            f"An STK push has been sent to {req.phone}. Enter your M-Pesa PIN to complete.",
        )
        return MpesaInitiateResponse(
            payment_id=payment.id,
            checkout_request_id=checkout_id,
            customer_message=customer_msg,
            amount_kes=amount_kes,
            plan=req.plan,
        )

    async def process_callback(self, payload: MpesaCallbackPayload) -> dict[str, Any]:
        """
        Persist authenticated settlement evidence, then fulfil atomically.

        The normalized callback evidence is committed first so it survives
        provider-query outages and failed fulfilment transactions. The payment
        row is then re-locked; the fulfilment marker, payment state,
        wallet/subscription update and outbox event commit atomically.
        """
        stk_callback = payload.Body.get("stkCallback") or {}
        checkout_id = stk_callback.get("CheckoutRequestID")
        result_code = stk_callback.get("ResultCode", -1)
        result_desc = stk_callback.get("ResultDesc", "Unknown")

        if not checkout_id:
            raise BadRequestError("Missing CheckoutRequestID in callback payload.")

        payment = await self._repo.get_payment_by_checkout_id_for_update(checkout_id)
        if not payment:
            logger.warning("Payment with checkout_id %s not found in DB.", checkout_id)
            # The intent is committed before the STK request is sent, so an
            # unknown checkout reference is not allowed to mutate any account.
            return {"ResultCode": 0, "ResultDesc": "Accepted"}

        if payment.status == "completed":
            return {"ResultCode": 0, "ResultDesc": "Already processed"}
        if payment.status not in {"pending", "initiation_unknown"}:
            logger.warning(
                "Callback ignored for payment %s in terminal status %s",
                payment.id,
                payment.status,
            )
            return {"ResultCode": 0, "ResultDesc": f"Payment already {payment.status}"}

        try:
            result_code_value = int(result_code)
        except (TypeError, ValueError) as exc:
            raise BadRequestError("Invalid M-Pesa callback ResultCode.") from exc
        if result_code_value != 0:
            payment.status = "failed"
            await self._db.commit()
            logger.warning(
                "M-Pesa payment %s failed with code %s: %s",
                payment.id,
                result_code,
                result_desc,
            )
            return {"ResultCode": 0, "ResultDesc": "Payment failed"}

        callback_metadata = stk_callback.get("CallbackMetadata") or {}
        metadata = callback_metadata.get("Item", [])
        callback_amount = next(
            (item.get("Value") for item in metadata if item.get("Name") == "Amount"),
            None,
        )
        receipt_no = next(
            (item.get("Value") for item in metadata if item.get("Name") == "MpesaReceiptNumber"),
            None,
        )
        callback_phone = next(
            (item.get("Value") for item in metadata if item.get("Name") == "PhoneNumber"),
            None,
        )
        try:
            received_amount = Decimal(str(callback_amount))
        except (InvalidOperation, TypeError, ValueError):
            received_amount = Decimal("-1")
        if not received_amount.is_finite() or received_amount != Decimal(payment.amount_kes):
            logger.error(
                "M-Pesa amount mismatch for payment %s (expected=%s, received=%s)",
                payment.id,
                payment.amount_kes,
                callback_amount,
            )
            raise BadRequestError("M-Pesa callback amount does not match the payment.")
        if not receipt_no:
            raise BadRequestError("M-Pesa success callback is missing its receipt number.")
        if payment.phone_number:
            if callback_phone is None:
                raise BadRequestError("M-Pesa success callback is missing its phone number.")
            normalized_callback_phone = re.sub(r"\D", "", str(callback_phone))
            if normalized_callback_phone.startswith("0"):
                normalized_callback_phone = f"254{normalized_callback_phone[1:]}"
            if normalized_callback_phone != payment.phone_number:
                raise BadRequestError("M-Pesa callback phone number does not match the payment.")

        # Persist only the normalized settlement fields from this callback.
        # The route has already authenticated the callback token (and optional
        # source-IP allow-list). Commit this evidence before fulfilment so it
        # survives a later Daraja query outage or a failed fulfilment transaction.
        normalized_callback_phone = re.sub(r"\D", "", str(callback_phone or ""))
        if normalized_callback_phone.startswith("0"):
            normalized_callback_phone = f"254{normalized_callback_phone[1:]}"
        callback_evidence = {
            "checkout_request_id": str(checkout_id),
            "result_code": 0,
            "amount_kes": str(received_amount),
            "provider_receipt": str(receipt_no).strip(),
            "phone_number": normalized_callback_phone,
            "evidence_source": "authenticated_daraja_stk_callback",
        }
        self._db.add(
            AuditLog(
                id=uuid.uuid4(),
                actor_id=None,
                action="payment.provider_callback.verified",
                subject_id=payment.id,
                request_id=request_id_ctx.get() or None,
                metadata_=callback_evidence,
                created_at=datetime.now(UTC),
            )
        )
        await self._db.commit()

        # Transaction-local service context is cleared by commit. Restore the
        # narrowly-scoped callback context before re-locking and fulfilling.
        await set_rls_service_context(self._db, "payments_callback")

        # The commit above releases the original row lock. Re-acquire it and
        # re-check state before any fulfilment side effects.
        payment = await self._repo.get_payment_by_checkout_id_for_update(str(checkout_id))
        if payment is None:
            return {"ResultCode": 0, "ResultDesc": "Accepted"}
        if payment.status == "completed":
            return {"ResultCode": 0, "ResultDesc": "Already processed"}
        if payment.status not in {"pending", "initiation_unknown"}:
            return {"ResultCode": 0, "ResultDesc": f"Payment already {payment.status}"}

        # Production callbacks must never fulfil a payment without live
        # Daraja credentials and an independent status query.
        has_daraja_credentials = bool(self._mpesa.consumer_key and self._mpesa.consumer_secret)
        is_production = (
            getattr(settings, "environment", "").lower() == "production"
            or getattr(self._mpesa, "env", "") == "production"
        )
        if is_production and not has_daraja_credentials:
            raise ServiceUnavailableError(
                "M-Pesa Daraja credentials are required to verify production callbacks."
            )

        # Never claim fulfilment before provider verification. A failed query
        # must remain safely retryable by a later callback/reconciliation run.
        if has_daraja_credentials:
            try:
                verify_resp = await self._mpesa.query_stk_status(checkout_request_id=checkout_id)
            except Exception as exc:
                logger.exception("Daraja verification failed for checkout %s", checkout_id)
                raise ServiceUnavailableError(
                    "Unable to verify the M-Pesa transaction. Please retry later."
                ) from exc
            if str(verify_resp.get("ResultCode")) != "0":
                logger.warning(
                    "Daraja STK status verification did not confirm %s: %s",
                    checkout_id,
                    verify_resp,
                )
                raise ServiceUnavailableError(
                    "M-Pesa has not independently confirmed this transaction yet."
                )

        can_fulfill = await self._repo.record_fulfilment(payment.id)
        if not can_fulfill:
            logger.info("Payment %s already fulfilled, skipping duplicate.", payment.id)
            return {"ResultCode": 0, "ResultDesc": "Already processed"}

        payment.status = "completed"
        payment.provider_receipt = str(receipt_no)

        if payment.plan_key == "pro":
            expires_at = datetime.now(UTC) + timedelta(days=30)
            await self._repo.activate_subscription(
                user_id=payment.user_id,
                payment_id=payment.id,
                plan_key="pro",
                expires_at=expires_at,
            )
            await self._repo.add_outbox_event(
                event_type="subscription.activated",
                payload={
                    "user_id": str(payment.user_id),
                    "payment_id": str(payment.id),
                    "plan": "pro",
                    "amount_kes": payment.amount_kes,
                    "currency": getattr(payment, "currency", None) or "KES",
                    "mpesa_receipt": payment.provider_receipt,
                    "phone": payment.phone_number,
                    "paid_at": datetime.now(UTC).isoformat(),
                    "expiry_date": expires_at.isoformat(),
                },
            )
        elif payment.plan_key == "topup":
            tokens_to_credit = payment.topup_credits
            if tokens_to_credit <= 0:
                raise ServiceUnavailableError(
                    "The payment intent has no valid top-up credit snapshot."
                )
            await self._repo.credit_wallet_tokens(
                user_id=payment.user_id,
                payment_id=payment.id,
                tokens_to_add=tokens_to_credit,
            )
            await self._repo.add_outbox_event(
                event_type="wallet.tokens_credited",
                payload={
                    "user_id": str(payment.user_id),
                    "payment_id": str(payment.id),
                    "tokens": tokens_to_credit,
                    "amount_kes": payment.amount_kes,
                    "currency": getattr(payment, "currency", None) or "KES",
                    "mpesa_receipt": payment.provider_receipt,
                    "phone": payment.phone_number,
                    "paid_at": datetime.now(UTC).isoformat(),
                },
            )

        await self._db.commit()
        return {"ResultCode": 0, "ResultDesc": "Success"}

    async def get_payment_status(
        self,
        payment_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> PaymentStatusResponse:
        """Retrieve status of an initiated payment."""
        payment = await self._repo.get_payment_by_id(payment_id)
        if not payment or payment.user_id != user_id:
            raise NotFoundError("Payment not found.")
        return PaymentStatusResponse.model_validate(payment)

    async def get_payment_invoice_pdf(
        self,
        payment_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> tuple[bytes, str]:
        """Generate a GilaniAI-branded PDF invoice for a completed payment."""
        payment = await self._repo.get_payment_by_id(payment_id)
        if not payment or payment.user_id != user_id:
            raise NotFoundError("Payment not found.")
        if payment.status != "completed":
            raise ConflictError("Invoices are available for completed payments only.")

        user_row = (
            await self._db.execute(
                select(User.email, UserProfile.display_name)
                .outerjoin(UserProfile, UserProfile.user_id == User.id)
                .where(User.id == user_id)
            )
        ).first()
        user_email = (user_row[0] if user_row and user_row[0] else "") or "Learner"
        user_name = (user_row[1] if user_row and user_row[1] else None) or (
            user_email.split("@")[0] if "@" in user_email else "GilaniAI Learner"
        )
        invoice_no = format_invoice_number(payment.id, payment.created_at)
        paid_at = payment.updated_at or payment.created_at
        expires_at = (paid_at + timedelta(days=30)) if payment.plan_key == "pro" else None
        pdf_bytes = generate_payment_invoice_pdf(
            invoice_number=invoice_no,
            payment_id=payment.id,
            user_name=user_name,
            user_email=user_email,
            phone=payment.phone_number,
            plan_key=payment.plan_key or "topup",
            amount_kes=payment.amount_kes,
            currency=getattr(payment, "currency", None) or "KES",
            mpesa_receipt=payment.provider_receipt or "CONFIRMED",
            paid_at=paid_at,
            topup_credits=payment.topup_credits,
            expires_at=expires_at,
        )
        return pdf_bytes, f"GilaniAI-Invoice-{invoice_no}.pdf"

    async def list_user_payments(
        self,
        user_id: uuid.UUID,
        *,
        limit: int = 20,
        offset: int = 0,
    ) -> PaymentHistoryResponse:
        """Return paginated payment history scoped to the authenticated user."""
        rows, total = await self._repo.list_payments_for_user(
            user_id,
            limit=limit,
            offset=offset,
        )
        return PaymentHistoryResponse(
            items=[PaymentHistoryItem.model_validate(row) for row in rows],
            total=total,
            limit=limit,
            offset=offset,
        )

    async def get_public_pricing(self) -> dict[str, int]:
        """Return active public prices without exposing internal price-version IDs."""
        pro_price = await self._repo.get_active_payment_price("pro")
        topup_price = await self._repo.get_active_payment_price("topup")
        if (
            pro_price is None
            or pro_price.amount_kes is None
            or topup_price is None
            or topup_price.tokens_per_kes is None
            or topup_price.minimum_amount_kes is None
        ):
            raise ServiceUnavailableError("Public payment pricing is not fully configured.")
        return {
            "pro_price_kes": pro_price.amount_kes,
            "topup_tokens_per_kes": topup_price.tokens_per_kes,
            "topup_min_kes": topup_price.minimum_amount_kes,
        }

    async def get_wallet_balance(self, user_id: uuid.UUID) -> WalletBalanceResponse:
        """Get current user wallet tokens and active subscription."""
        wallet = await self._repo.get_or_create_wallet(user_id)
        sub = await self._repo.get_active_subscription(user_id)

        active_plan = sub.plan_key if sub else "free"
        plan_expires = sub.expires_at if sub else None

        return WalletBalanceResponse(
            balance_tokens=wallet.balance_tokens,
            purchased_credits=wallet.balance_tokens,
            included_credits_remaining=wallet.included_credits_remaining,
            billing_hold=wallet.billing_hold,
            included_period_end=wallet.included_period_end,
            active_plan=active_plan,
            plan_expires_at=plan_expires,
        )

    async def reconcile_payment(
        self,
        *,
        admin_user_id: uuid.UUID,
        payment_id: uuid.UUID,
        action: str,
        reason: str,
        evidence: dict[str, Any],
        checkout_request_id: str | None = None,
        provider_receipt: str | None = None,
    ) -> AdminPaymentReconcileResponse:
        """
        Safely reconcile an unresolved payment under row lock with audit logging.

        Guards:
        - Locks the payment row (FOR UPDATE) before inspecting or mutating state.
        - Never reverses a completed or already-fulfilled payment.
        - Requires a non-empty reason and supporting evidence.
        - Records an append-only AuditLog entry.
        - Prevents duplicate financial credits/subscriptions across retries.
        """
        if action not in {"mark_failed", "mark_completed"}:
            raise BadRequestError(f"Unsupported reconciliation action: {action}")
        cleaned_reason = reason.strip()
        if len(cleaned_reason) < 10:
            raise BadRequestError("Reconciliation reason must be at least 10 characters.")
        if not evidence:
            raise BadRequestError("Supporting evidence is required to reconcile a payment.")

        payment = await self._repo.get_payment_for_update(payment_id)
        if payment is None:
            raise NotFoundError("Payment not found.")

        previous_status = payment.status
        has_fulfilment = await self._repo.has_fulfilment(payment.id)
        has_wallet_credit = await self._repo.has_wallet_credit(payment.id)
        has_subscription = await self._repo.has_subscription_for_payment(payment.id)
        already_fulfilled = has_fulfilment or has_wallet_credit or has_subscription
        now = datetime.now(UTC)

        if payment.status == "completed" or already_fulfilled:
            if action == "mark_failed":
                raise ConflictError(
                    "Cannot mark a completed or already-fulfilled payment as failed."
                )
            if payment.status != "completed":
                payment.status = "completed"
                payment.updated_at = now
                if provider_receipt and not payment.provider_receipt:
                    payment.provider_receipt = provider_receipt
                if checkout_request_id and not payment.checkout_request_id:
                    payment.checkout_request_id = checkout_request_id
                self._db.add(
                    AuditLog(
                        id=uuid.uuid4(),
                        actor_id=admin_user_id,
                        action="admin.payment.reconcile.completed_status_synced",
                        subject_id=payment.id,
                        request_id=request_id_ctx.get() or None,
                        metadata_={
                            "payment_id": str(payment.id),
                            "previous_status": previous_status,
                            "new_status": payment.status,
                            "reason": cleaned_reason,
                            "evidence": evidence,
                        },
                        created_at=now,
                    )
                )
                await self._db.commit()
            return AdminPaymentReconcileResponse(
                payment_id=payment.id,
                previous_status=previous_status,
                status=payment.status,
                already_reconciled=True,
                checkout_request_id=payment.checkout_request_id,
                provider_receipt=payment.provider_receipt,
                reconciled_at=now,
            )

        if action == "mark_failed":
            if payment.checkout_request_id:
                success_callback_evidence = await self._repo.get_verified_callback_evidence(
                    payment_id=payment.id,
                    checkout_request_id=payment.checkout_request_id,
                )
                if success_callback_evidence is not None:
                    raise ConflictError(
                        "An authenticated successful Daraja callback is recorded; "
                        "this payment cannot be marked failed."
                    )
            if payment.status == "failed":
                return AdminPaymentReconcileResponse(
                    payment_id=payment.id,
                    previous_status=previous_status,
                    status="failed",
                    already_reconciled=True,
                    checkout_request_id=payment.checkout_request_id,
                    provider_receipt=payment.provider_receipt,
                    reconciled_at=now,
                )
            if payment.status == "initiating":
                raise ConflictError("Cannot mark an actively initiating payment as failed.")
            if payment.status not in {"initiation_unknown", "pending"}:
                raise ConflictError(
                    f"Payment in status '{payment.status}' cannot be marked failed."
                )

            verified_provider_response: dict[str, Any] | None = None
            has_daraja_credentials = bool(self._mpesa.consumer_key and self._mpesa.consumer_secret)
            if payment.checkout_request_id:
                if not has_daraja_credentials:
                    raise ServiceUnavailableError(
                        "M-Pesa Daraja credentials are required to verify failure "
                        "for a payment with a checkout reference."
                    )
                verify_resp = await self._mpesa.query_stk_status(
                    checkout_request_id=payment.checkout_request_id
                )
                if verify_resp.get("errorCode"):
                    raise ConflictError(
                        "Daraja status query returned a provider error; cannot mark failed."
                    )
                result_code = verify_resp.get("ResultCode")
                if result_code is None or str(result_code) not in _DARAJA_TERMINAL_FAILURE_CODES:
                    raise ConflictError(
                        "Daraja has not confirmed a terminal failure for this checkout request."
                    )
                verified_provider_response = verify_resp
            else:
                has_pre_dispatch_audit = await self._repo.has_pre_dispatch_failure_audit(payment.id)
                if not has_pre_dispatch_audit:
                    raise ConflictError(
                        "Cannot mark an uncertain initiation without a checkout reference "
                        "as failed without server-recorded pre-dispatch failure evidence."
                    )

            payment.status = "failed"
            payment.updated_at = now
            audit_metadata: dict[str, Any] = {
                "payment_id": str(payment.id),
                "previous_status": previous_status,
                "new_status": "failed",
                "checkout_request_id": payment.checkout_request_id,
                "reason": cleaned_reason,
                "evidence": evidence,
            }
            if verified_provider_response is not None:
                audit_metadata["provider_verification"] = verified_provider_response
            self._db.add(
                AuditLog(
                    id=uuid.uuid4(),
                    actor_id=admin_user_id,
                    action="admin.payment.reconcile.mark_failed",
                    subject_id=payment.id,
                    request_id=request_id_ctx.get() or None,
                    metadata_=audit_metadata,
                    created_at=now,
                )
            )
            await self._db.commit()
            return AdminPaymentReconcileResponse(
                payment_id=payment.id,
                previous_status=previous_status,
                status=payment.status,
                already_reconciled=False,
                checkout_request_id=payment.checkout_request_id,
                provider_receipt=payment.provider_receipt,
                reconciled_at=now,
            )

        # action == "mark_completed"
        if payment.status not in {"pending", "initiation_unknown"}:
            raise ConflictError(f"Payment in status '{payment.status}' cannot be marked completed.")
        if (
            checkout_request_id
            and payment.checkout_request_id
            and checkout_request_id != payment.checkout_request_id
        ):
            raise ConflictError(
                "Supplied checkout_request_id does not match the recorded checkout reference."
            )
        effective_checkout_id = checkout_request_id or payment.checkout_request_id
        if not effective_checkout_id:
            raise BadRequestError("A checkout_request_id is required to mark a payment completed.")
        if not provider_receipt or not provider_receipt.strip():
            raise BadRequestError(
                "A verified provider_receipt is required to mark a payment completed."
            )
        normalized_receipt = provider_receipt.strip()

        # An authenticated success callback is durable provider evidence and
        # is preferred because STK Push Query commonly omits receipt/amount/phone.
        # If no callback evidence exists, require complete matching fields from
        # the live provider query; admin-entered values never fill missing fields.
        callback_evidence = await self._repo.get_verified_callback_evidence(
            payment_id=payment.id,
            checkout_request_id=effective_checkout_id,
        )
        if callback_evidence is not None:
            verify_resp: dict[str, Any] = {
                "ResultCode": str(callback_evidence.get("result_code")),
                "CheckoutRequestID": callback_evidence.get("checkout_request_id"),
                "Amount": callback_evidence.get("amount_kes"),
                "MpesaReceiptNumber": callback_evidence.get("provider_receipt"),
                "PhoneNumber": callback_evidence.get("phone_number"),
            }
        else:
            has_daraja_credentials = bool(self._mpesa.consumer_key and self._mpesa.consumer_secret)
            if not has_daraja_credentials:
                raise ServiceUnavailableError(
                    "M-Pesa Daraja credentials or authenticated callback evidence are required."
                )
            verify_resp = await self._mpesa.query_stk_status(
                checkout_request_id=effective_checkout_id
            )
            if verify_resp.get("errorCode"):
                raise ConflictError(
                    "Daraja status query returned a provider error; cannot mark payment completed."
                )
            if str(verify_resp.get("ResultCode")) != "0":
                raise BadRequestError("Daraja STK status query has not confirmed this transaction.")
        # A successful STK status code alone is not sufficient settlement
        # evidence. Require the provider response itself to bind the checkout,
        # amount, receipt and payer phone to this payment, even when the checkout
        # ID was already stored. Never let admin-supplied values fill missing
        # fields in the provider response.
        resp_checkout = verify_resp.get("CheckoutRequestID")
        if not resp_checkout:
            raise ConflictError(
                "Authoritative provider verification must return CheckoutRequestID."
            )
        if str(resp_checkout) != effective_checkout_id:
            raise ConflictError("Daraja checkout reference does not match this payment.")

        resp_amount = verify_resp.get("Amount")
        if resp_amount is None:
            raise ConflictError("Authoritative provider verification must return Amount.")
        try:
            verified_amount = Decimal(str(resp_amount))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise ConflictError("Daraja returned an invalid amount.") from exc
        if not verified_amount.is_finite() or verified_amount != Decimal(payment.amount_kes):
            raise ConflictError("Daraja verified amount does not match this payment.")

        resp_receipt = verify_resp.get("MpesaReceiptNumber") or verify_resp.get("ReceiptNumber")
        if not resp_receipt:
            raise ConflictError(
                "Authoritative provider verification must return MpesaReceiptNumber."
            )
        if str(resp_receipt).strip() != normalized_receipt:
            raise ConflictError("Daraja receipt number does not match the supplied receipt.")

        resp_phone = verify_resp.get("PhoneNumber")
        if not resp_phone or not payment.phone_number:
            raise ConflictError("Authoritative provider verification must return PhoneNumber.")
        normalized_resp_phone = re.sub(r"\D", "", str(resp_phone))
        if normalized_resp_phone.startswith("0"):
            normalized_resp_phone = f"254{normalized_resp_phone[1:]}"
        if normalized_resp_phone != payment.phone_number:
            raise ConflictError("Daraja phone number does not match this payment.")

        can_fulfill = await self._repo.record_fulfilment(payment.id)
        if not can_fulfill:
            return AdminPaymentReconcileResponse(
                payment_id=payment.id,
                previous_status=previous_status,
                status=payment.status,
                already_reconciled=True,
                checkout_request_id=payment.checkout_request_id,
                provider_receipt=payment.provider_receipt,
                reconciled_at=now,
            )

        payment.checkout_request_id = effective_checkout_id
        payment.provider_receipt = normalized_receipt
        payment.status = "completed"
        payment.updated_at = now

        if payment.plan_key == "pro":
            expires_at = now + timedelta(days=30)
            await self._repo.activate_subscription(
                user_id=payment.user_id,
                payment_id=payment.id,
                plan_key="pro",
                expires_at=expires_at,
            )
            await self._repo.add_outbox_event(
                event_type="subscription.activated",
                payload={
                    "user_id": str(payment.user_id),
                    "payment_id": str(payment.id),
                    "plan": "pro",
                    "amount_kes": payment.amount_kes,
                    "currency": getattr(payment, "currency", None) or "KES",
                    "mpesa_receipt": payment.provider_receipt,
                    "phone": payment.phone_number,
                    "paid_at": now.isoformat(),
                    "expiry_date": expires_at.isoformat(),
                },
            )
        elif payment.plan_key == "topup":
            if payment.topup_credits <= 0:
                raise ServiceUnavailableError(
                    "The payment intent has no valid top-up credit snapshot."
                )
            await self._repo.credit_wallet_tokens(
                user_id=payment.user_id,
                payment_id=payment.id,
                tokens_to_add=payment.topup_credits,
            )
            await self._repo.add_outbox_event(
                event_type="wallet.tokens_credited",
                payload={
                    "user_id": str(payment.user_id),
                    "payment_id": str(payment.id),
                    "tokens": payment.topup_credits,
                    "amount_kes": payment.amount_kes,
                    "currency": getattr(payment, "currency", None) or "KES",
                    "mpesa_receipt": payment.provider_receipt,
                    "phone": payment.phone_number,
                    "paid_at": now.isoformat(),
                },
            )

        self._db.add(
            AuditLog(
                id=uuid.uuid4(),
                actor_id=admin_user_id,
                action="admin.payment.reconcile.mark_completed",
                subject_id=payment.id,
                request_id=request_id_ctx.get() or None,
                metadata_={
                    "payment_id": str(payment.id),
                    "previous_status": previous_status,
                    "new_status": "completed",
                    "checkout_request_id": payment.checkout_request_id,
                    "provider_receipt": payment.provider_receipt,
                    "reason": cleaned_reason,
                    "evidence": evidence,
                    "provider_verification": verify_resp,
                },
                created_at=now,
            )
        )
        await self._db.commit()
        return AdminPaymentReconcileResponse(
            payment_id=payment.id,
            previous_status=previous_status,
            status=payment.status,
            already_reconciled=False,
            checkout_request_id=payment.checkout_request_id,
            provider_receipt=payment.provider_receipt,
            reconciled_at=now,
        )
