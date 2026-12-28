"""Learner-facing AI credit balance and metered usage history."""

from __future__ import annotations

from datetime import UTC, date, datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.dependencies import get_current_principal
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.dependencies import get_db
from api.db.models.ai_billing import AIUsageEvent, PlanEntitlement
from api.db.models.commerce import Subscription, WalletAccount
from api.schemas.ai_billing import (
    AICreditSummaryResponse,
    AIUsageHistoryResponse,
    AIUsageItemResponse,
)

router = APIRouter(prefix="/billing", tags=["billing"])


@router.get("/summary", response_model=AICreditSummaryResponse)
async def get_ai_credit_summary(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> AICreditSummaryResponse:
    """Return the learner's purchased balance and current monthly allowance."""
    now = datetime.now(UTC)
    subscription_result = await db.execute(
        select(Subscription)
        .where(
            Subscription.user_id == principal.user_id,
            Subscription.status == "active",
            (Subscription.expires_at.is_(None)) | (Subscription.expires_at > now),
        )
        .order_by(Subscription.created_at.desc())
        .limit(1)
    )
    subscription = subscription_result.scalar_one_or_none()
    plan_key = subscription.plan_key if subscription else "free"

    wallet_result = await db.execute(
        select(WalletAccount).where(WalletAccount.user_id == principal.user_id)
    )
    wallet = wallet_result.scalar_one_or_none()

    entitlement_result = await db.execute(
        select(PlanEntitlement).where(
            PlanEntitlement.plan_key == plan_key,
            PlanEntitlement.enabled.is_(True),
        )
    )
    entitlement = entitlement_result.scalar_one_or_none()

    monthly_allowance = entitlement.monthly_included_credits if entitlement else 0
    today = now.date()
    current_period_start = today.replace(day=1)
    if today.month == 12:
        current_period_end = date(today.year + 1, 1, 1)
    else:
        current_period_end = date(today.year, today.month + 1, 1)
    wallet_period_is_current = bool(
        wallet
        and wallet.included_period_start == current_period_start
        and wallet.included_period_end == current_period_end
    )

    included_remaining = (
        wallet.included_credits_remaining
        if wallet is not None and wallet_period_is_current
        else monthly_allowance
    )

    return AICreditSummaryResponse(
        active_plan=plan_key,
        purchased_credits=wallet.balance_tokens if wallet else 0,
        included_credits_remaining=included_remaining,
        included_period_start=current_period_start,
        included_period_end=current_period_end,
        monthly_included_credits=monthly_allowance,
        max_operation_credits=entitlement.max_operation_credits if entitlement else 0,
    )


@router.get("/usage", response_model=AIUsageHistoryResponse)
async def get_ai_usage_history(
    limit: int = Query(default=50, ge=1, le=100),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> AIUsageHistoryResponse:
    """Return only the authenticated learner's provider usage events."""
    result = await db.execute(
        select(AIUsageEvent)
        .where(
            AIUsageEvent.user_id == principal.user_id,
            AIUsageEvent.billing_scope == "user",
        )
        .order_by(AIUsageEvent.created_at.desc())
        .limit(limit)
    )
    events = result.scalars().all()
    return AIUsageHistoryResponse(
        items=[
            AIUsageItemResponse(
                id=event.id,
                task_type=event.task_type,
                provider_key=event.provider_key,
                model_key=event.model_key,
                status=event.status,
                input_tokens=event.input_tokens,
                output_tokens=event.output_tokens,
                cached_input_tokens=event.cached_input_tokens,
                reasoning_tokens=event.reasoning_tokens,
                total_tokens=event.total_tokens,
                customer_charge_credits=event.quoted_customer_charge_credits,
                created_at=event.created_at,
            )
            for event in events
        ],
        limit=limit,
    )
