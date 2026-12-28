"""Admin-only AI model catalogue, price, plan and usage controls."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.guards import AuthenticatedPrincipal, get_current_principal, require_admin
from api.core.dependencies import get_db
from api.core.errors import BadRequestError, ConflictError, NotFoundError
from api.db.models.ai_billing import (
    AICreditReservation,
    AIModelCatalog,
    AIModelPriceVersion,
    AIUsageEvent,
    PlanEntitlement,
)
from api.db.models.audit import AuditLog
from api.db.models.commerce import WalletAccount, WalletLedgerEntry
from api.db.session import set_rls_user_context
from api.schemas.ai_billing import (
    AIModelCreateRequest,
    AIModelPriceCreateRequest,
    AIModelPriceResponse,
    AIModelResponse,
    AIModelUpdateRequest,
    AIReservationReviewItem,
    AIReservationWriteOffRequest,
    AIUsageReportRow,
    PlanEntitlementResponse,
    PlanEntitlementUpdateRequest,
)

router = APIRouter(
    prefix="/admin/ai-billing",
    tags=["admin-ai-billing"],
    dependencies=[Depends(require_admin)],
)

_ALLOWED_PROVIDERS = {"gemini", "groq", "openai", "anthropic"}
_ALLOWED_TASKS = {
    "chat",
    "quiz_generation",
    "study_plan_generation",
    "thread_title",
    "audio_transcription",
    "embedding",
    "document_extraction",
    "image_analysis",
    "marking",
    "tutor_feedback",
}


async def _admin_context(db: AsyncSession, principal: AuthenticatedPrincipal) -> None:
    await set_rls_user_context(db, principal.user_id)


def _audit(
    db: AsyncSession,
    principal: AuthenticatedPrincipal,
    action: str,
    subject_id: uuid.UUID | None,
    metadata: dict,
) -> None:
    db.add(
        AuditLog(
            id=uuid.uuid4(),
            actor_id=principal.user_id,
            action=action,
            subject_id=subject_id,
            metadata_=metadata,
            created_at=datetime.now(UTC),
        )
    )


async def _active_price(
    db: AsyncSession,
    model_id: uuid.UUID,
    at: datetime | None = None,
) -> AIModelPriceVersion | None:
    timestamp = at or datetime.now(UTC)
    result = await db.execute(
        select(AIModelPriceVersion)
        .where(
            AIModelPriceVersion.model_id == model_id,
            AIModelPriceVersion.effective_from <= timestamp,
            (AIModelPriceVersion.effective_to.is_(None))
            | (AIModelPriceVersion.effective_to > timestamp),
        )
        .order_by(AIModelPriceVersion.version.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


@router.get("/models", response_model=list[AIModelResponse])
async def list_ai_models(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> list[AIModelCatalog]:
    await _admin_context(db, principal)
    result = await db.execute(
        select(AIModelCatalog).order_by(
            AIModelCatalog.routing_priority,
            AIModelCatalog.provider_key,
            AIModelCatalog.model_key,
        )
    )
    return list(result.scalars().all())


@router.post("/models", response_model=AIModelResponse, status_code=201)
async def create_ai_model(
    payload: AIModelCreateRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> AIModelCatalog:
    await _admin_context(db, principal)
    provider_key = payload.provider_key.strip().lower()
    if provider_key not in _ALLOWED_PROVIDERS:
        raise BadRequestError("Unsupported AI provider key.")
    invalid_tasks = sorted(set(payload.supported_tasks) - _ALLOWED_TASKS)
    if invalid_tasks:
        raise BadRequestError(f"Unsupported AI task types: {', '.join(invalid_tasks)}.")
    if payload.enabled:
        raise BadRequestError("Create models disabled, add a price version, then enable the model.")

    model = AIModelCatalog(
        id=uuid.uuid4(),
        provider_key=provider_key,
        model_key=payload.model_key.strip(),
        display_name=payload.display_name.strip(),
        supported_tasks=sorted(set(payload.supported_tasks)),
        capabilities=payload.capabilities,
        context_window_tokens=payload.context_window_tokens,
        max_output_tokens=payload.max_output_tokens,
        enabled=False,
        routing_priority=payload.routing_priority,
        metadata_=payload.metadata,
    )
    db.add(model)
    _audit(
        db,
        principal,
        "ai_billing.model_created",
        model.id,
        {"provider": model.provider_key, "model": model.model_key},
    )
    await db.commit()
    await db.refresh(model)
    return model


@router.patch("/models/{model_id}", response_model=AIModelResponse)
async def update_ai_model(
    model_id: uuid.UUID,
    payload: AIModelUpdateRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> AIModelCatalog:
    await _admin_context(db, principal)
    result = await db.execute(
        select(AIModelCatalog).where(AIModelCatalog.id == model_id).with_for_update()
    )
    model = result.scalar_one_or_none()
    if model is None:
        raise NotFoundError("AI model not found.")

    changes = payload.model_dump(exclude_unset=True)
    if "supported_tasks" in changes and changes["supported_tasks"] is not None:
        invalid_tasks = sorted(set(changes["supported_tasks"]) - _ALLOWED_TASKS)
        if invalid_tasks:
            raise BadRequestError(f"Unsupported AI task types: {', '.join(invalid_tasks)}.")
        changes["supported_tasks"] = sorted(set(changes["supported_tasks"]))
    if changes.get("enabled") is True:
        price = await _active_price(db, model_id)
        if (
            price is None
            or price.input_credits_per_million is None
            or price.output_credits_per_million is None
        ):
            raise BadRequestError(
                "A current customer credit price is required before enabling a model."
            )
    if changes.get("enabled") is False:
        model.enabled = False
    for field, value in changes.items():
        if value is not None or field in {"capabilities", "metadata"}:
            setattr(model, "metadata_" if field == "metadata" else field, value)

    _audit(
        db,
        principal,
        "ai_billing.model_updated",
        model.id,
        {"changed_fields": sorted(changes)},
    )
    await db.commit()
    await db.refresh(model)
    return model


@router.get("/models/{model_id}/prices", response_model=list[AIModelPriceResponse])
async def list_ai_model_prices(
    model_id: uuid.UUID,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> list[AIModelPriceVersion]:
    await _admin_context(db, principal)
    model_result = await db.execute(select(AIModelCatalog.id).where(AIModelCatalog.id == model_id))
    if model_result.scalar_one_or_none() is None:
        raise NotFoundError("AI model not found.")
    result = await db.execute(
        select(AIModelPriceVersion)
        .where(AIModelPriceVersion.model_id == model_id)
        .order_by(AIModelPriceVersion.version.desc())
    )
    return list(result.scalars().all())


@router.post(
    "/models/{model_id}/prices",
    response_model=AIModelPriceResponse,
    status_code=201,
)
async def create_ai_model_price(
    model_id: uuid.UUID,
    payload: AIModelPriceCreateRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> AIModelPriceVersion:
    await _admin_context(db, principal)
    model_result = await db.execute(
        select(AIModelCatalog).where(AIModelCatalog.id == model_id).with_for_update()
    )
    model = model_result.scalar_one_or_none()
    if model is None:
        raise NotFoundError("AI model not found.")

    effective_from = payload.effective_from
    if effective_from.tzinfo is None:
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
    if payload.currency.upper() != "USD":
        raise BadRequestError("Provider model prices must be recorded in USD.")
    if current is not None and effective_from <= current.effective_from:
        raise ConflictError("A new price version must start after the current version.")
    if current is not None:
        current.effective_to = effective_from

    version_result = await db.execute(
        select(func.max(AIModelPriceVersion.version)).where(
            AIModelPriceVersion.model_id == model_id
        )
    )
    version = (version_result.scalar_one_or_none() or 0) + 1
    price = AIModelPriceVersion(
        id=uuid.uuid4(),
        model_id=model_id,
        version=version,
        currency=payload.currency.upper(),
        input_usd_per_million=payload.input_usd_per_million,
        output_usd_per_million=payload.output_usd_per_million,
        cached_input_usd_per_million=payload.cached_input_usd_per_million,
        reasoning_usd_per_million=payload.reasoning_usd_per_million,
        cache_write_usd_per_million=payload.cache_write_usd_per_million,
        audio_input_usd_per_million=payload.audio_input_usd_per_million,
        audio_input_credits_per_million=payload.audio_input_credits_per_million,
        audio_usd_per_minute=payload.audio_usd_per_minute,
        audio_credits_per_minute=payload.audio_credits_per_minute,
        input_credits_per_million=payload.input_credits_per_million,
        output_credits_per_million=payload.output_credits_per_million,
        cached_input_credits_per_million=payload.cached_input_credits_per_million,
        reasoning_credits_per_million=payload.reasoning_credits_per_million,
        cache_write_credits_per_million=payload.cache_write_credits_per_million,
        effective_from=effective_from,
        effective_to=None,
        source_reference=payload.source_reference,
        created_by=principal.user_id,
        created_at=datetime.now(UTC),
    )
    db.add(price)
    _audit(
        db,
        principal,
        "ai_billing.price_created",
        price.id,
        {
            "model_id": str(model_id),
            "version": version,
            "currency": payload.currency.upper(),
            "effective_from": effective_from.isoformat(),
        },
    )
    await db.commit()
    await db.refresh(price)
    return price


@router.get("/plans", response_model=list[PlanEntitlementResponse])
async def list_ai_plan_entitlements(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> list[PlanEntitlement]:
    await _admin_context(db, principal)
    result = await db.execute(select(PlanEntitlement).order_by(PlanEntitlement.plan_key))
    return list(result.scalars().all())


@router.put("/plans/{plan_key}", response_model=PlanEntitlementResponse)
async def update_ai_plan_entitlement(
    plan_key: str,
    payload: PlanEntitlementUpdateRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> PlanEntitlement:
    await _admin_context(db, principal)
    if payload.billing_enabled and (not payload.enabled or payload.max_operation_credits <= 0):
        raise BadRequestError(
            "Billing requires an enabled plan and a positive maximum operation credit cap."
        )

    result = await db.execute(
        select(PlanEntitlement).where(PlanEntitlement.plan_key == plan_key).with_for_update()
    )
    entitlement = result.scalar_one_or_none()
    if entitlement is None:
        entitlement = PlanEntitlement(plan_key=plan_key)
        db.add(entitlement)

    if payload.billing_enabled:
        model_result = await db.execute(
            select(AIModelCatalog).where(AIModelCatalog.enabled.is_(True))
        )
        enabled_models = list(model_result.scalars().all())
        if not enabled_models:
            raise BadRequestError("Enable and price at least one AI model before enabling billing.")
        for model in enabled_models:
            price = await _active_price(db, model.id)
            if (
                price is None
                or price.input_credits_per_million is None
                or price.output_credits_per_million is None
            ):
                raise BadRequestError(
                    "Enabled model "
                    f"{model.provider_key}/{model.model_key} has no active customer price."
                )

    entitlement.monthly_included_credits = payload.monthly_included_credits
    entitlement.max_operation_credits = payload.max_operation_credits
    entitlement.enabled = payload.enabled
    entitlement.billing_enabled = payload.billing_enabled
    entitlement.updated_by = principal.user_id
    _audit(
        db,
        principal,
        "ai_billing.plan_updated",
        None,
        {
            "plan_key": plan_key,
            "monthly_included_credits": payload.monthly_included_credits,
            "max_operation_credits": payload.max_operation_credits,
            "enabled": payload.enabled,
            "billing_enabled": payload.billing_enabled,
        },
    )
    await db.commit()
    await db.refresh(entitlement)
    return entitlement


@router.get("/usage", response_model=list[AIUsageReportRow])
async def get_ai_usage_report(
    start_at: datetime | None = None,
    end_at: datetime | None = None,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> list[AIUsageReportRow]:
    await _admin_context(db, principal)
    filters = []
    if start_at is not None:
        filters.append(AIUsageEvent.created_at >= start_at)
    if end_at is not None:
        filters.append(AIUsageEvent.created_at < end_at)
    result = await db.execute(
        select(
            AIUsageEvent.provider_key,
            AIUsageEvent.model_key,
            AIUsageEvent.task_type,
            func.count(AIUsageEvent.id).label("call_count"),
            func.coalesce(func.sum(AIUsageEvent.input_tokens), 0).label("input_tokens"),
            func.coalesce(func.sum(AIUsageEvent.output_tokens), 0).label("output_tokens"),
            func.coalesce(func.sum(AIUsageEvent.total_tokens), 0).label("total_tokens"),
            func.sum(AIUsageEvent.provider_cost_usd).label("provider_cost_usd"),
            func.sum(AIUsageEvent.quoted_customer_charge_credits).label(
                "customer_charge_credits"
            ),
        )
        .where(*filters)
        .group_by(
            AIUsageEvent.provider_key,
            AIUsageEvent.model_key,
            AIUsageEvent.task_type,
        )
        .order_by(AIUsageEvent.provider_key, AIUsageEvent.model_key, AIUsageEvent.task_type)
    )
    return [AIUsageReportRow(**row._mapping) for row in result.all()]


@router.get("/reservations/review", response_model=list[AIReservationReviewItem])
async def list_ai_reservations_for_review(
    limit: int = Query(default=50, ge=1, le=200),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> list[AICreditReservation]:
    await _admin_context(db, principal)
    result = await db.execute(
        select(AICreditReservation)
        .where(AICreditReservation.status == "needs_review")
        .order_by(AICreditReservation.created_at)
        .limit(limit)
    )
    return list(result.scalars().all())


@router.post("/reservations/{reservation_id}/write-off", response_model=AIReservationReviewItem)
async def write_off_ai_reservation_shortfall(
    reservation_id: uuid.UUID,
    payload: AIReservationWriteOffRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> AICreditReservation:
    await _admin_context(db, principal)
    result = await db.execute(
        select(AICreditReservation)
        .where(AICreditReservation.id == reservation_id)
        .with_for_update()
    )
    reservation = result.scalar_one_or_none()
    if reservation is None:
        raise NotFoundError("AI credit reservation not found.")
    if reservation.status != "needs_review" or reservation.unpaid_credits <= 0:
        raise ConflictError("This reservation has no outstanding shortfall to write off.")

    wallet_result = await db.execute(
        select(WalletAccount)
        .where(WalletAccount.user_id == reservation.user_id)
        .with_for_update()
    )
    wallet = wallet_result.scalar_one_or_none()
    if wallet is None:
        raise NotFoundError("Learner wallet not found.")

    amount = reservation.unpaid_credits
    db.add(
        WalletLedgerEntry(
            id=uuid.uuid4(),
            user_id=reservation.user_id,
            ai_credit_reservation_id=reservation.id,
            idempotency_key=f"ai-writeoff:{reservation.operation_id}",
            delta_tokens=0,
            entry_type="ai_shortfall_writeoff",
            created_at=datetime.now(UTC),
        )
    )
    reservation.unpaid_credits = 0
    reservation.status = "settled"
    reservation.settled_at = datetime.now(UTC)
    other_result = await db.execute(
        select(func.count(AICreditReservation.id)).where(
            AICreditReservation.user_id == reservation.user_id,
            AICreditReservation.status == "needs_review",
            AICreditReservation.unpaid_credits > 0,
            AICreditReservation.id != reservation.id,
        )
    )
    if other_result.scalar_one() == 0:
        wallet.billing_hold = False

    _audit(
        db,
        principal,
        "ai_billing.shortfall_written_off",
        reservation.id,
        {
            "user_id": str(reservation.user_id),
            "operation_id": str(reservation.operation_id),
            "credits": amount,
            "reason": payload.reason,
        },
    )
    await db.commit()
    await db.refresh(reservation)
    return reservation
