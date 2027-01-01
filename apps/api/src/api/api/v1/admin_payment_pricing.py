"""Admin-only effective-dated M-Pesa plan and wallet top-up pricing."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.guards import AuthenticatedPrincipal, get_current_principal, require_admin
from api.core.dependencies import get_db
from api.schemas.payment_pricing import (
    PaymentPriceVersionCreateRequest,
    PaymentPriceVersionListResponse,
    PaymentPriceVersionResponse,
)
from api.services.payment_pricing_service import PaymentPricingService

router = APIRouter(
    prefix="/admin/payment-prices",
    tags=["admin-payment-pricing"],
    dependencies=[Depends(require_admin)],
)


@router.get("", response_model=PaymentPriceVersionListResponse)
async def list_payment_price_versions(
    db: AsyncSession = Depends(get_db),
) -> PaymentPriceVersionListResponse:
    items = await PaymentPricingService(db).list_versions()
    return PaymentPriceVersionListResponse(
        items=[PaymentPriceVersionResponse.model_validate(item) for item in items],
        total=len(items),
    )


@router.post(
    "",
    response_model=PaymentPriceVersionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_payment_price_version(
    payload: PaymentPriceVersionCreateRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> PaymentPriceVersionResponse:
    price = await PaymentPricingService(db).create_version(payload, principal.user_id)
    return PaymentPriceVersionResponse.model_validate(price)
