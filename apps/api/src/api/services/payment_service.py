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
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from api.core.config import settings
from api.core.errors import BadRequestError, NotFoundError
from api.db.repositories.commerce_repository import CommerceRepository
from api.schemas.commerce import (
    MpesaCallbackPayload,
    MpesaInitiateRequest,
    MpesaInitiateResponse,
    PaymentStatusResponse,
    WalletBalanceResponse,
)

logger = logging.getLogger(__name__)

# Plan Pricing (Server-owned, never trusted from client)
PLAN_PRICES: dict[str, int] = {
    "free": 0,
    "pro": 500,  # KES 500
}
TOPUP_TOKENS_PER_KES = 1000  # 1 KES = 1,000 tokens
TOPUP_MIN_KES = 10


class MpesaClient:
    """Client for Safaricom Daraja STK Push API."""

    def __init__(self) -> None:
        self.env = getattr(settings, "mpesa_env", "sandbox")
        self.consumer_key = getattr(settings, "mpesa_consumer_key", "")
        self.consumer_secret = getattr(settings, "mpesa_consumer_secret", "")
        self.shortcode = getattr(settings, "mpesa_shortcode", "174379")
        self.passkey = getattr(settings, "mpesa_passkey", "")
        self.callback_url = getattr(settings, "mpesa_callback_url", "")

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
        In sandbox or mock mode (when credentials not set), returns simulated checkout.
        """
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

        async with httpx.AsyncClient(timeout=10.0) as client:
            auth_resp = await client.get(
                auth_url,
                auth=(self.consumer_key, self.consumer_secret),
            )
            auth_data = auth_resp.json()
            access_token = auth_data.get("access_token")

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
            )
            return resp.json()

    async def query_stk_status(self, *, checkout_request_id: str) -> dict[str, Any]:
        """
        Query Safaricom Daraja STK Push Query API to independently verify
        transaction completion before settlement.
        """
        if not self.consumer_key or not self.consumer_secret:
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

        async with httpx.AsyncClient(timeout=10.0) as client:
            auth_resp = await client.get(
                auth_url,
                auth=(self.consumer_key, self.consumer_secret),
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
        Initiates a payment for plan upgrade or wallet top-up:
        - Validates server-side pricing
        - Atomically creates pending Payment intent with idempotency key
        - Triggers STK push via M-Pesa client
        - Saves Safaricom checkout_request_id
        """
        # Determine authoritative price
        if req.plan == "pro":
            amount_kes = PLAN_PRICES["pro"]
        elif req.plan == "topup":
            if not req.amount or req.amount < TOPUP_MIN_KES:
                raise BadRequestError(f"Minimum top-up amount is KES {TOPUP_MIN_KES}.")
            amount_kes = req.amount
        else:
            raise BadRequestError(f"Unsupported plan key: {req.plan}")

        payment_id = uuid.uuid4()
        idempotency_key = f"stk_{user_id}_{payment_id}"

        # Trigger STK Push
        stk_result = await self._mpesa.initiate_stk_push(
            phone=req.phone,
            amount=amount_kes,
            account_reference="GilaniAI",
            transaction_desc=f"Gilani {req.plan.upper()}",
        )
        checkout_id = stk_result.get("CheckoutRequestID") or f"chk_{uuid.uuid4().hex}"

        # Persist pending payment in DB
        payment = await self._repo.create_payment_intent(
            payment_id=payment_id,
            user_id=user_id,
            idempotency_key=idempotency_key,
            amount_kes=amount_kes,
            plan_key=req.plan,
            checkout_request_id=checkout_id,
        )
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
        Atomically processes an M-Pesa callback:
        - Exactly-once processing with database locks and fulfilment marker
        - Unpacks ResultCode (0 = Success)
        - Upgrades subscription or adds wallet tokens
        - Appends immutable wallet ledger entry
        - Writes outbox notification event
        """
        stk_callback = payload.Body.get("stkCallback", {})
        checkout_id = stk_callback.get("CheckoutRequestID")
        result_code = stk_callback.get("ResultCode", -1)
        result_desc = stk_callback.get("ResultDesc", "Unknown")

        if not checkout_id:
            raise BadRequestError("Missing CheckoutRequestID in callback payload.")

        payment = await self._repo.get_payment_by_checkout_id(checkout_id)
        if not payment:
            logger.warning("Payment with checkout_id %s not found in DB.", checkout_id)
            return {"ResultCode": 0, "ResultDesc": "Accepted"}

        # Idempotency check: if already fulfilled, return success immediately
        can_fulfill = await self._repo.record_fulfilment(payment.id)
        if not can_fulfill:
            logger.info("Payment %s already fulfilled, skipping duplicate.", payment.id)
            return {"ResultCode": 0, "ResultDesc": "Already processed"}

        if result_code == 0:
            # Independent Daraja status verification when Daraja credentials are configured
            if self._mpesa.consumer_key and self._mpesa.consumer_secret:
                try:
                    verify_resp = await self._mpesa.query_stk_status(
                        checkout_request_id=checkout_id
                    )
                    if str(verify_resp.get("ResultCode")) != "0":
                        logger.warning(
                            "Daraja STK status verification failed for %s: %s",
                            checkout_id,
                            verify_resp,
                        )
                        payment.status = "failed"
                        await self._db.commit()
                        return {"ResultCode": 0, "ResultDesc": "Verification failed"}
                except Exception as exc:
                    logger.error(
                        "Daraja STK status verification error for %s: %s",
                        checkout_id,
                        exc,
                    )
                    raise BadRequestError("Unable to verify M-Pesa transaction status.") from exc

            # Payment successful
            payment.status = "completed"

            # Extract receipt number if present
            receipt_no = None
            metadata = stk_callback.get("CallbackMetadata", {}).get("Item", [])
            for item in metadata:
                if item.get("Name") == "MpesaReceiptNumber":
                    receipt_no = str(item.get("Value"))
                    break
            payment.provider_receipt = receipt_no

            # Fulfil business outcome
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
                    payload={"user_id": str(payment.user_id), "plan": "pro"},
                )
            elif payment.plan_key == "topup":
                tokens_to_credit = payment.amount_kes * TOPUP_TOKENS_PER_KES
                await self._repo.credit_wallet_tokens(
                    user_id=payment.user_id,
                    payment_id=payment.id,
                    tokens_to_add=tokens_to_credit,
                )
                await self._repo.add_outbox_event(
                    event_type="wallet.tokens_credited",
                    payload={"user_id": str(payment.user_id), "tokens": tokens_to_credit},
                )
        else:
            payment.status = "failed"
            logger.warning(
                "M-Pesa payment %s failed with code %d: %s", payment.id, result_code, result_desc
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

    async def get_wallet_balance(self, user_id: uuid.UUID) -> WalletBalanceResponse:
        """Get current user wallet tokens and active subscription."""
        wallet = await self._repo.get_or_create_wallet(user_id)
        sub = await self._repo.get_active_subscription(user_id)

        active_plan = sub.plan_key if sub else "free"
        plan_expires = sub.expires_at if sub else None

        return WalletBalanceResponse(
            balance_tokens=wallet.balance_tokens,
            active_plan=active_plan,
            plan_expires_at=plan_expires,
        )
