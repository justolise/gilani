"""
Payments API routes (/v1/payments).

Endpoints:
- POST /v1/payments/mpesa/initiate: Initiates STK push for plan or top-up tokens
- POST /v1/payments/mpesa/callback: Safaricom M-Pesa webhook callback
- GET /v1/payments/{payment_id}: Check payment status
- GET /v1/payments/wallet: Get token balance and active plan
- GET /v1/payments/plans: Public plans pricing and features
"""

from __future__ import annotations

import hmac
import ipaddress
import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.dependencies import get_current_principal
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.config import settings
from api.core.dependencies import get_db
from api.core.errors import ForbiddenError
from api.db.models.ai_billing import AIUsageEvent
from api.db.session import set_rls_service_context, set_rls_user_context
from api.schemas.ai_billing import AIUsageHistoryItem
from api.schemas.commerce import (
    MpesaCallbackPayload,
    MpesaInitiateRequest,
    MpesaInitiateResponse,
    PaymentHistoryResponse,
    PaymentStatusResponse,
    PlanDetailsResponse,
    WalletBalanceResponse,
)
from api.services.payment_service import PaymentService

router = APIRouter(prefix="/payments", tags=["payments"])


def get_payment_service(db: AsyncSession = Depends(get_db)) -> PaymentService:
    return PaymentService(db=db)


@router.post(
    "/mpesa/initiate",
    response_model=MpesaInitiateResponse,
    status_code=status.HTTP_200_OK,
    summary="Initiate M-Pesa STK Push",
    description="Initiates an STK push payment using the active server-owned Pro or top-up price.",
)
async def initiate_mpesa_payment(
    req: MpesaInitiateRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    service: PaymentService = Depends(get_payment_service),
) -> Any:
    return await service.initiate_payment(user_id=principal.user_id, req=req)


def _extract_client_ip(request: Request, trusted_proxy_entries: list[str]) -> str | None:
    """
    Resolve the client address without trusting arbitrary X-Forwarded-For input.

    Forwarded addresses are considered only when the immediate TCP peer is
    explicitly configured as a trusted proxy. Walk the chain from right to
    left so a client-supplied leftmost value cannot override the proxy's hop.
    """
    peer_ip = request.client.host if request.client and request.client.host else None
    if not peer_ip:
        return None
    if not trusted_proxy_entries or not _is_ip_allowed(peer_ip, trusted_proxy_entries):
        return peer_ip

    forwarded = request.headers.get("x-forwarded-for", "")
    if not forwarded:
        return peer_ip

    try:
        chain = [str(ipaddress.ip_address(value.strip())) for value in forwarded.split(",")]
    except ValueError:
        return peer_ip

    chain.append(peer_ip)
    while len(chain) > 1 and _is_ip_allowed(chain[-1], trusted_proxy_entries):
        chain.pop()
    return chain[-1]


def _is_ip_allowed(client_ip: str | None, allowed_entries: list[str]) -> bool:
    if not client_ip:
        return False
    try:
        ip_obj = ipaddress.ip_address(client_ip)
    except ValueError:
        return False
    for entry in allowed_entries:
        try:
            if "/" in entry:
                if ip_obj in ipaddress.ip_network(entry, strict=False):
                    return True
            elif ip_obj == ipaddress.ip_address(entry):
                return True
        except ValueError:
            continue
    return False


@router.post(
    "/mpesa/callback",
    status_code=status.HTTP_200_OK,
    summary="M-Pesa payment callback",
    description="Webhook invoked by Safaricom Daraja upon STK push completion.",
)
async def mpesa_callback(
    request: Request,
    payload: MpesaCallbackPayload,
    db: AsyncSession = Depends(get_db),
    service: PaymentService = Depends(get_payment_service),
) -> Any:
    expected_secret = getattr(settings, "mpesa_callback_secret", "")
    allowed_ips_raw = getattr(settings, "mpesa_allowed_ips", "")
    env = getattr(settings, "environment", "development").lower()

    if env not in {"development", "test"} and not expected_secret:
        raise ForbiddenError("M-Pesa callback authentication is not configured.")
    token = getattr(request.state, "mpesa_callback_token", None)
    if expected_secret and (not token or not hmac.compare_digest(token, expected_secret)):
        raise ForbiddenError("Invalid callback token.")

    # IP filtering is opt-in because hosted platforms may terminate the
    # connection at a reverse proxy. Never guess proxy ranges or trust XFF.
    allowed_list = [ip.strip() for ip in allowed_ips_raw.split(",") if ip.strip()]

    trusted_proxies_raw = getattr(settings, "mpesa_trusted_proxy_ips", "")
    trusted_proxy_list = [ip.strip() for ip in trusted_proxies_raw.split(",") if ip.strip()]

    if allowed_list:
        client_ip = _extract_client_ip(request, trusted_proxy_list)
        if not _is_ip_allowed(client_ip, allowed_list):
            raise ForbiddenError("Callback source IP not allowlisted.")

    # Callback credentials and the optional source-IP allow-list are verified
    # above. Grant this transaction only the commerce access it needs.
    await set_rls_service_context(db, "payments_callback")
    return await service.process_callback(payload)


@router.get(
    "/wallet",
    response_model=WalletBalanceResponse,
    status_code=status.HTTP_200_OK,
    summary="Get user wallet and subscription",
    description="Returns token balance and active plan details.",
)
async def get_wallet(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    service: PaymentService = Depends(get_payment_service),
) -> Any:
    return await service.get_wallet_balance(user_id=principal.user_id)


@router.get(
    "/ai-usage",
    response_model=list[AIUsageHistoryItem],
    status_code=status.HTTP_200_OK,
    summary="List the authenticated learner's AI usage and credit charges",
)
async def get_ai_usage_history(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> list[AIUsageHistoryItem]:
    await set_rls_user_context(db, principal.user_id)
    result = await db.execute(
        select(AIUsageEvent)
        .where(
            AIUsageEvent.user_id == principal.user_id,
            AIUsageEvent.billing_scope == "user",
        )
        .order_by(AIUsageEvent.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return [
        AIUsageHistoryItem(
            operation_id=event.operation_id,
            created_at=event.created_at,
            task_type=event.task_type,
            provider_key=event.provider_key,
            model_key=event.model_key,
            status=event.status,
            usage_source=event.usage_source,
            input_tokens=event.input_tokens,
            output_tokens=event.output_tokens,
            cached_input_tokens=event.cached_input_tokens,
            reasoning_tokens=event.reasoning_tokens,
            total_tokens=event.total_tokens,
            quoted_customer_charge_credits=event.quoted_customer_charge_credits,
            quoted_customer_charge_exact=event.quoted_customer_charge_exact,
        )
        for event in result.scalars().all()
    ]


@router.get(
    "/plans",
    response_model=list[PlanDetailsResponse],
    status_code=status.HTTP_200_OK,
    summary="List available plans",
    description="Returns public pricing, limits, and feature lists for all plans.",
)
async def list_plans(
    service: PaymentService = Depends(get_payment_service),
) -> Any:
    pricing = await service.get_public_pricing()
    return [
        PlanDetailsResponse(
            id="free",
            label="Free Plan",
            description="10 AI tutor messages/day, Socratic guidance",
            price_kes=0,
            daily_messages=10,
            daily_quizzes=2,
            daily_planners=2,
            daily_notes=2,
            features=[
                "10 Socratic AI tutor messages per day",
                "Socratic hints & step-by-step guidance",
                "Standard response speed",
                "Standard PDF & Word session exports",
            ],
            topup_tokens_per_kes=pricing["topup_tokens_per_kes"],
            topup_min_kes=pricing["topup_min_kes"],
            topup_non_expiring=True,
            topup_non_refundable=True,
        ),
        PlanDetailsResponse(
            id="pro",
            label="Pro Plan",
            description="50 AI tutor messages/day, quizzes, planner, and 5 note summaries/day",
            price_kes=pricing["pro_price_kes"],
            daily_messages=50,
            daily_quizzes=10,
            daily_planners=10,
            daily_notes=5,
            features=[
                "50 AI tutor messages per day",
                "10 Quiz generation per day",
                "10 Study Planners per day",
                "5 AI note summaries per day",
                "Priority response speed",
                "Interactive learning dashboard & stats",
            ],
            topup_tokens_per_kes=pricing["topup_tokens_per_kes"],
            topup_min_kes=pricing["topup_min_kes"],
            topup_non_expiring=True,
            topup_non_refundable=True,
        ),
    ]


@router.get(
    "",
    response_model=PaymentHistoryResponse,
    status_code=status.HTTP_200_OK,
    summary="List user payment history",
    description="Returns paginated payment history scoped to the authenticated user.",
)
async def list_my_payments(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=100_000),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    service: PaymentService = Depends(get_payment_service),
) -> PaymentHistoryResponse:
    return await service.list_user_payments(
        user_id=principal.user_id,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{payment_id}",
    response_model=PaymentStatusResponse,
    status_code=status.HTTP_200_OK,
    summary="Check payment status",
    description="Returns current status of an initiated payment.",
)
async def get_payment_status(
    payment_id: uuid.UUID,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    service: PaymentService = Depends(get_payment_service),
) -> Any:
    return await service.get_payment_status(payment_id=payment_id, user_id=principal.user_id)
