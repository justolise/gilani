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
import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.dependencies import get_current_principal
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.config import settings
from api.core.dependencies import get_db
from api.core.errors import ForbiddenError
from api.schemas.commerce import (
    MpesaCallbackPayload,
    MpesaInitiateRequest,
    MpesaInitiateResponse,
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
    description="Initiates an STK push payment for Pro subscription (KES 500) or token top-up.",
)
async def initiate_mpesa_payment(
    req: MpesaInitiateRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    service: PaymentService = Depends(get_payment_service),
) -> Any:
    return await service.initiate_payment(user_id=principal.user_id, req=req)


@router.post(
    "/mpesa/callback",
    status_code=status.HTTP_200_OK,
    summary="M-Pesa payment callback",
    description="Webhook invoked by Safaricom Daraja upon STK push completion.",
)
async def mpesa_callback(
    payload: MpesaCallbackPayload,
    token: str | None = Query(default=None),
    service: PaymentService = Depends(get_payment_service),
) -> Any:
    expected_secret = getattr(settings, "mpesa_callback_secret", "")
    if expected_secret and token:
        # Constant-time comparison
        if not hmac.compare_digest(token, expected_secret):
            raise ForbiddenError("Invalid callback token.")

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
    "/plans",
    response_model=list[PlanDetailsResponse],
    status_code=status.HTTP_200_OK,
    summary="List available plans",
    description="Returns public pricing, limits, and feature lists for all plans.",
)
async def list_plans() -> Any:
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
        ),
        PlanDetailsResponse(
            id="pro",
            label="Pro Plan",
            description="50 AI tutor messages/day, quizzes, planner, and 5 note summaries/day",
            price_kes=500,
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
        ),
    ]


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
