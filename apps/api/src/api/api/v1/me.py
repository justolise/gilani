from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.dependencies import get_current_principal
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.dependencies import get_db
from api.db.models.ai_billing import AIUsageEvent
from api.schemas.ai_billing import AIMonthlySpendStatus, AIUsageHistoryItem
from api.services.ai_credit_billing_service import AICreditBillingService
from api.schemas.identity import MeResponse, MeUpdateRequest
from api.services.identity_service import IdentityService

router = APIRouter(tags=["identity"])


@router.get("/me", response_model=MeResponse)
async def get_me(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> MeResponse:
    """Return the authenticated user's profile, roles, and preferences."""
    return await IdentityService(db).get_me(principal)


@router.patch("/me", response_model=MeResponse)
async def update_me(
    payload: MeUpdateRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> MeResponse:
    """Update the authenticated user's own profile and learning preferences."""
    return await IdentityService(db).update_me(principal, payload)


@router.get("/me/ai-usage", response_model=list[AIUsageHistoryItem])
async def get_my_ai_usage_history(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=100_000),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> list[AIUsageHistoryItem]:
    """Return the authenticated learner's own measured AI usage and credit quotes."""
    result = await db.execute(
        select(AIUsageEvent)
        .where(
            AIUsageEvent.user_id == principal.user_id,
            AIUsageEvent.billing_scope == "user",
        )
        .order_by(AIUsageEvent.created_at.desc(), AIUsageEvent.id.desc())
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


@router.get("/me/ai-spend", response_model=AIMonthlySpendStatus)
async def get_my_ai_monthly_spend(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> AIMonthlySpendStatus:
    """Return the learner's current monthly AI spend cap and consumption."""
    status = await AICreditBillingService(db).get_monthly_spend_status(principal.user_id)
    return AIMonthlySpendStatus(**status)
