"""Admin controls for model routing, effective prices and plan entitlements."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.dependencies import get_current_principal, require_admin
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.dependencies import get_db
from api.core.errors import BadRequestError, ConflictError, NotFoundError, request_id_ctx
from api.db.models.ai_billing import (
    AICreditReservation,
    AIModelCatalog,
    AIModelPriceVersion,
    AIUsageEvent,
    PlanEntitlement,
)
from api.db.models.audit import AuditLog
from api.schemas.admin_ai_billing import (
    AIModelCreateRequest,
    AIModelResponse,
    AIModelUpdateRequest,
    AIPlanEntitlementResponse,
    AIPlanEntitlementUpdateRequest,
    AIPriceVersionCreateRequest,
    AIPriceVersionResponse,
    AIUsageCostGroup,
    AIUsageCostReportResponse,
)

router = APIRouter(
    prefix="/admin/ai",
    tags=["admin-ai-billing"],
    dependencies=[Depends(require_admin)],
)

_AUDIO_TASK = "audio_transcription"


def _audit(
    db: AsyncSession,
    *,
    actor_id: uuid.UUID,
    action: str,
    subject_id: uuid.UUID | None,
    metadata: dict,
) -> None:
    db.add(
        AuditLog(
            id=uuid.uuid4(),
            actor_id=actor_id,
            action=action,
            subject_id=subject_id,
            request_id=request_id_ctx.get() or None,
            metadata_=metadata,
            created_at=datetime.now(UTC),
        )
    )


async def _has_customer_price(db: AsyncSession, model_id: uuid.UUID) -> bool:
    now = datetime.now(UTC)
    result = await db.execute(
        select(AIModelPriceVersion).where(
            AIModelPriceVersion.model_id == model_id,
            AIModelPriceVersion.effective_from <= now,
            (AIModelPriceVersion.effective_to.is_(None)) | (AIModelPriceVersion.effective_to > now),
        )
    )
    price = result.scalar_one_or_none()
    return bool(
        price
        and price.input_credits_per_million is not None
        and price.output_credits_per_million is not None
        and price.cached_input_credits_per_million is not None
        and price.reasoning_credits_per_million is not None
        and price.cache_write_credits_per_million is not None
    )


@router.get("/models", response_model=list[AIModelResponse])
async def list_ai_models(db: AsyncSession = Depends(get_db)) -> list[AIModelResponse]:
    result = await db.execute(
        select(AIModelCatalog).order_by(
            AIModelCatalog.routing_priority,
            AIModelCatalog.provider_key,
            AIModelCatalog.model_key,
        )
    )
    return [AIModelResponse.model_validate(model) for model in result.scalars().all()]


@router.post(
    "/models",
    response_model=AIModelResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_ai_model(
    payload: AIModelCreateRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> AIModelResponse:
    if payload.enabled:
        raise BadRequestError(
            "Create new model entries disabled; add and verify prices before enabling routing."
        )
    existing = await db.execute(
        select(AIModelCatalog).where(
            AIModelCatalog.provider_key == payload.provider_key,
            AIModelCatalog.model_key == payload.model_key,
        )
    )
    if existing.scalar_one_or_none() is not None:
        raise ConflictError("This provider/model pair already exists.")

    model = AIModelCatalog(
        id=uuid.uuid4(),
        provider_key=payload.provider_key,
        model_key=payload.model_key,
        display_name=payload.display_name,
        supported_tasks=payload.supported_tasks,
        capabilities=payload.capabilities,
        context_window_tokens=payload.context_window_tokens,
        max_output_tokens=payload.max_output_tokens,
        enabled=False,
        routing_priority=payload.routing_priority,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    db.add(model)
    _audit(
        db,
        actor_id=principal.user_id,
        action="ai.model.created",
        subject_id=model.id,
        metadata={
            "provider": model.provider_key,
            "model": model.model_key,
            "enabled": False,
        },
    )
    await db.commit()
    await db.refresh(model)
    return AIModelResponse.model_validate(model)


@router.patch("/models/{model_id}", response_model=AIModelResponse)
async def update_ai_model(
    model_id: uuid.UUID,
    payload: AIModelUpdateRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> AIModelResponse:
    result = await db.execute(
        select(AIModelCatalog).where(AIModelCatalog.id == model_id).with_for_update()
    )
    model = result.scalar_one_or_none()
    if model is None:
        raise NotFoundError("AI model catalogue entry was not found.")

    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        if value is None and field not in {"context_window_tokens", "max_output_tokens"}:
            raise BadRequestError(f"{field} cannot be cleared.")
    next_tasks = updates.get("supported_tasks", model.supported_tasks)
    next_enabled = updates.get("enabled", model.enabled)
    if next_enabled and _AUDIO_TASK in next_tasks:
        raise BadRequestError(
            "Audio models cannot be enabled until modality-specific tariffs are configured."
        )
    if next_enabled and not await _has_customer_price(db, model.id):
        raise BadRequestError(
            "A current provider price and customer-credit schedule are required before enabling."
        )

    for field, value in updates.items():
        setattr(model, field, value)
    _audit(
        db,
        actor_id=principal.user_id,
        action="ai.model.updated",
        subject_id=model.id,
        metadata={
            "enabled": model.enabled,
            "routing_priority": model.routing_priority,
            "supported_tasks": ",".join(model.supported_tasks),
            "display_name": model.display_name,
            "capabilities": ";".join(
                f"{key}={value}" for key, value in sorted(model.capabilities.items())
            ),
        },
    )
    await db.commit()
    await db.refresh(model)
    return AIModelResponse.model_validate(model)


@router.get(
    "/models/{model_id}/prices",
    response_model=list[AIPriceVersionResponse],
)
async def list_ai_model_prices(
    model_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> list[AIPriceVersionResponse]:
    model_result = await db.execute(select(AIModelCatalog.id).where(AIModelCatalog.id == model_id))
    if model_result.scalar_one_or_none() is None:
        raise NotFoundError("AI model catalogue entry was not found.")
    result = await db.execute(
        select(AIModelPriceVersion)
        .where(AIModelPriceVersion.model_id == model_id)
        .order_by(AIModelPriceVersion.version.desc())
    )
    return [AIPriceVersionResponse.model_validate(price) for price in result.scalars().all()]


@router.post(
    "/models/{model_id}/prices",
    response_model=AIPriceVersionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_ai_model_price(
    model_id: uuid.UUID,
    payload: AIPriceVersionCreateRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> AIPriceVersionResponse:
    model_result = await db.execute(
        select(AIModelCatalog).where(AIModelCatalog.id == model_id).with_for_update()
    )
    model = model_result.scalar_one_or_none()
    if model is None:
        raise NotFoundError("AI model catalogue entry was not found.")

    now = datetime.now(UTC)
    effective_from = payload.effective_from or now
    if effective_from.tzinfo is None or effective_from.utcoffset() is None:
        raise BadRequestError("Price effective_from must include a timezone.")
    current_result = await db.execute(
        select(AIModelPriceVersion)
        .where(
            AIModelPriceVersion.model_id == model_id,
            AIModelPriceVersion.effective_to.is_(None),
        )
        .with_for_update()
    )
    current = current_result.scalar_one_or_none()
    if current is not None and effective_from <= current.effective_from:
        raise BadRequestError("A new price version must start after the current version.")

    version_result = await db.execute(
        select(func.max(AIModelPriceVersion.version)).where(
            AIModelPriceVersion.model_id == model_id
        )
    )
    next_version = int(version_result.scalar_one_or_none() or 0) + 1
    if current is not None:
        current.effective_to = effective_from

    price = AIModelPriceVersion(
        id=uuid.uuid4(),
        model_id=model_id,
        version=next_version,
        currency="USD",
        input_usd_per_million=payload.input_usd_per_million,
        output_usd_per_million=payload.output_usd_per_million,
        cached_input_usd_per_million=payload.cached_input_usd_per_million,
        reasoning_usd_per_million=payload.reasoning_usd_per_million,
        cache_write_usd_per_million=payload.cache_write_usd_per_million,
        input_credits_per_million=payload.input_credits_per_million,
        output_credits_per_million=payload.output_credits_per_million,
        cached_input_credits_per_million=payload.cached_input_credits_per_million,
        reasoning_credits_per_million=payload.reasoning_credits_per_million,
        cache_write_credits_per_million=payload.cache_write_credits_per_million,
        effective_from=effective_from,
        effective_to=None,
        source_reference=payload.source_reference,
        created_by=principal.user_id,
        created_at=now,
    )
    db.add(price)
    _audit(
        db,
        actor_id=principal.user_id,
        action="ai.model.price.created",
        subject_id=model_id,
        metadata={
            "version": next_version,
            "effective_from": effective_from.isoformat(),
            "source_reference": payload.source_reference,
            "input_usd_per_million": str(payload.input_usd_per_million),
            "output_usd_per_million": str(payload.output_usd_per_million),
            "cached_input_usd_per_million": str(payload.cached_input_usd_per_million),
            "reasoning_usd_per_million": str(payload.reasoning_usd_per_million),
            "cache_write_usd_per_million": str(payload.cache_write_usd_per_million),
            "input_credits_per_million": (
                str(payload.input_credits_per_million)
                if payload.input_credits_per_million is not None
                else None
            ),
            "output_credits_per_million": (
                str(payload.output_credits_per_million)
                if payload.output_credits_per_million is not None
                else None
            ),
        },
    )
    await db.commit()
    await db.refresh(price)
    return AIPriceVersionResponse.model_validate(price)


@router.get("/plan-entitlements", response_model=list[AIPlanEntitlementResponse])
async def list_ai_plan_entitlements(
    db: AsyncSession = Depends(get_db),
) -> list[AIPlanEntitlementResponse]:
    result = await db.execute(select(PlanEntitlement).order_by(PlanEntitlement.plan_key))
    return [
        AIPlanEntitlementResponse.model_validate(entitlement)
        for entitlement in result.scalars().all()
    ]


@router.put(
    "/plan-entitlements/{plan_key}",
    response_model=AIPlanEntitlementResponse,
)
async def update_ai_plan_entitlement(
    plan_key: str,
    payload: AIPlanEntitlementUpdateRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> AIPlanEntitlementResponse:
    if plan_key not in {"free", "pro"}:
        raise BadRequestError("Only configured free and pro plan entitlements can be updated.")
    result = await db.execute(
        select(PlanEntitlement).where(PlanEntitlement.plan_key == plan_key).with_for_update()
    )
    entitlement = result.scalar_one_or_none()
    if entitlement is None:
        entitlement = PlanEntitlement(plan_key=plan_key)
        db.add(entitlement)

    entitlement.monthly_included_credits = payload.monthly_included_credits
    entitlement.max_operation_credits = payload.max_operation_credits
    entitlement.enabled = payload.enabled
    entitlement.updated_by = principal.user_id
    _audit(
        db,
        actor_id=principal.user_id,
        action="ai.plan_entitlement.updated",
        subject_id=None,
        metadata={
            "plan_key": plan_key,
            "monthly_included_credits": payload.monthly_included_credits,
            "max_operation_credits": payload.max_operation_credits,
            "enabled": payload.enabled,
        },
    )
    await db.commit()
    await db.refresh(entitlement)
    return AIPlanEntitlementResponse.model_validate(entitlement)


@router.get("/usage-costs", response_model=AIUsageCostReportResponse)
async def get_ai_usage_cost_report(
    start_at: datetime,
    end_at: datetime,
    db: AsyncSession = Depends(get_db),
) -> AIUsageCostReportResponse:
    if start_at.tzinfo is None or end_at.tzinfo is None:
        raise BadRequestError("Report date filters must include timezones.")
    if start_at >= end_at:
        raise BadRequestError("start_at must be earlier than end_at.")
    if end_at - start_at > timedelta(days=366):
        raise BadRequestError("AI cost reports are limited to 366 days per request.")

    stmt = (
        select(
            AIUsageEvent.billing_scope,
            AIUsageEvent.provider_key,
            AIUsageEvent.model_key,
            func.count(AIUsageEvent.id),
            func.sum(AIUsageEvent.input_tokens),
            func.sum(AIUsageEvent.output_tokens),
            func.sum(AIUsageEvent.cached_input_tokens),
            func.sum(AIUsageEvent.reasoning_tokens),
            func.sum(AIUsageEvent.provider_cost_usd),
            func.sum(AIUsageEvent.quoted_customer_charge_credits_exact),
            func.count(AIUsageEvent.provider_cost_usd),
            func.count(AIUsageEvent.quoted_customer_charge_credits_exact),
        )
        .where(
            AIUsageEvent.created_at >= start_at,
            AIUsageEvent.created_at < end_at,
        )
        .group_by(
            AIUsageEvent.billing_scope,
            AIUsageEvent.provider_key,
            AIUsageEvent.model_key,
        )
        .order_by(
            AIUsageEvent.billing_scope,
            AIUsageEvent.provider_key,
            AIUsageEvent.model_key,
        )
    )
    rows = (await db.execute(stmt)).all()
    groups: list[AIUsageCostGroup] = []
    for (
        billing_scope,
        provider_key,
        model_key,
        count,
        input_tokens,
        output_tokens,
        cached_input_tokens,
        reasoning_tokens,
        provider_cost,
        exact_customer_credits,
        priced_provider_count,
        priced_customer_count,
    ) in rows:
        groups.append(
            AIUsageCostGroup(
                billing_scope=billing_scope,
                provider_key=provider_key,
                model_key=model_key,
                request_count=int(count or 0),
                input_tokens=int(input_tokens or 0),
                output_tokens=int(output_tokens or 0),
                cached_input_tokens=int(cached_input_tokens or 0),
                reasoning_tokens=int(reasoning_tokens or 0),
                provider_cost_usd=(
                    Decimal(provider_cost)
                    if provider_cost is not None
                    and int(priced_provider_count or 0) == int(count or 0)
                    else None
                ),
                quoted_customer_credits=(
                    Decimal(exact_customer_credits)
                    if exact_customer_credits is not None
                    and int(priced_customer_count or 0) == int(count or 0)
                    else None
                ),
            )
        )

    settled_result = await db.execute(
        select(func.coalesce(func.sum(AICreditReservation.settled_credits), 0)).where(
            AICreditReservation.status == "settled",
            AICreditReservation.settled_at >= start_at,
            AICreditReservation.settled_at < end_at,
        )
    )
    review_result = await db.execute(
        select(func.count(AICreditReservation.id)).where(
            AICreditReservation.status == "needs_review",
            AICreditReservation.created_at >= start_at,
            AICreditReservation.created_at < end_at,
        )
    )
    unpriced_result = await db.execute(
        select(func.count(AIUsageEvent.id)).where(
            AIUsageEvent.created_at >= start_at,
            AIUsageEvent.created_at < end_at,
            AIUsageEvent.billing_scope == "user",
            AIUsageEvent.quoted_customer_charge_credits_exact.is_(None),
        )
    )

    return AIUsageCostReportResponse(
        start_at=start_at,
        end_at=end_at,
        groups=groups,
        settled_customer_credits=int(settled_result.scalar_one() or 0),
        operations_needing_review=int(review_result.scalar_one() or 0),
        unpriced_provider_calls=int(unpriced_result.scalar_one() or 0),
    )
