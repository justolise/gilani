"""Admin-only AI model catalogue, price, plan and usage controls."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.guards import AuthenticatedPrincipal, get_current_principal, require_admin
from api.core.dependencies import get_db
from api.core.errors import AppError, BadRequestError, ConflictError, NotFoundError
from api.db.models.ai_billing import (
    AICreditReservation,
    AIModelCatalog,
    AIModelPriceVersion,
    AIProviderSpendLimit,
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
    AIProviderInvoiceImportRequest,
    AIProviderInvoiceReconciliationResponse,
    AIProviderInvoiceResponse,
    AIProviderSpendLimitResponse,
    AIProviderSpendLimitUpdateRequest,
    AIReservationReleaseRequest,
    AIReservationReviewItem,
    AIReservationWriteOffRequest,
    AIUsageReportRow,
    PlanEntitlementResponse,
    PlanEntitlementUpdateRequest,
)
from api.services.ai_credit_billing_service import AICreditBillingService
from api.services.ai_model_registry_service import AIModelRegistryService
from api.services.ai_provider_invoice_service import AIProviderInvoiceService

router = APIRouter(
    prefix="/admin/ai-billing",
    tags=["admin-ai-billing"],
    dependencies=[Depends(require_admin)],
)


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
) -> AIModelPriceVersion | None:
    result = await db.execute(
        select(AIModelPriceVersion)
        .where(
            AIModelPriceVersion.model_id == model_id,
            AIModelPriceVersion.effective_to.is_(None),
        )
        .order_by(AIModelPriceVersion.effective_from.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


def _model_response(
    model: AIModelCatalog,
    price: AIModelPriceVersion | None = None,
) -> AIModelResponse:
    return AIModelResponse(
        id=model.id,
        provider_key=model.provider_key,
        model_key=model.model_key,
        display_name=model.display_name,
        supported_tasks=list(model.supported_tasks or []),
        capabilities=dict(model.capabilities or {}),
        context_window_tokens=model.context_window_tokens,
        max_output_tokens=model.max_output_tokens,
        enabled=model.enabled,
        routing_priority=model.routing_priority,
        metadata=dict(model.metadata_ or {}),
        active_price_version=AIModelPriceResponse.model_validate(price) if price else None,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


@router.get("/models", response_model=list[AIModelResponse])
async def list_ai_models(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> list[AIModelResponse]:
    await _admin_context(db, principal)
    items, _ = await AIModelRegistryService(db).list_models()
    return [_model_response(model, price) for model, price in items]


@router.post("/models", response_model=AIModelResponse, status_code=201)
async def create_ai_model(
    payload: AIModelCreateRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> AIModelResponse:
    await _admin_context(db, principal)
    model = await AIModelRegistryService(db).create_model(payload, principal.user_id)
    return _model_response(model)


@router.patch("/models/{model_id}", response_model=AIModelResponse)
async def update_ai_model(
    model_id: uuid.UUID,
    payload: AIModelUpdateRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> AIModelResponse:
    await _admin_context(db, principal)
    model = await AIModelRegistryService(db).update_model(
        model_id,
        payload,
        principal.user_id,
    )
    return _model_response(model)


@router.get("/models/{model_id}/prices", response_model=list[AIModelPriceResponse])
async def list_ai_model_prices(
    model_id: uuid.UUID,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> list[AIModelPriceResponse]:
    await _admin_context(db, principal)
    items, _ = await AIModelRegistryService(db).list_prices(model_id)
    return [AIModelPriceResponse.model_validate(item) for item in items]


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
) -> AIModelPriceResponse:
    await _admin_context(db, principal)
    price = await AIModelRegistryService(db).create_price_version(
        model_id,
        payload,
        principal.user_id,
    )
    return AIModelPriceResponse.model_validate(price)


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
    if (
        payload.monthly_credit_spend_cap is not None
        and payload.monthly_credit_spend_cap < payload.monthly_included_credits
    ):
        raise BadRequestError(
            "The monthly credit spend cap cannot be lower than the included monthly allowance."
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
                or price.input_usd_per_million is None
                or price.output_usd_per_million is None
                or price.input_credits_per_million is None
                or price.output_credits_per_million is None
                or (
                    "audio_transcription" in (model.supported_tasks or [])
                    and (
                        (
                            price.audio_input_usd_per_minute is None
                            and price.audio_usd_per_minute is None
                        )
                        or (
                            price.audio_input_credits_per_minute is None
                            and price.audio_credits_per_minute is None
                        )
                    )
                )
            ):
                raise BadRequestError(
                    "Enabled model "
                    f"{model.provider_key}/{model.model_key} has no active customer price."
                )

    entitlement.monthly_included_credits = payload.monthly_included_credits
    entitlement.max_operation_credits = payload.max_operation_credits
    entitlement.monthly_credit_spend_cap = payload.monthly_credit_spend_cap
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
            "monthly_credit_spend_cap": payload.monthly_credit_spend_cap,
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
            func.sum(AIUsageEvent.quoted_customer_charge_credits).label("customer_charge_credits"),
        )
        .where(*filters)
        .group_by(
            AIUsageEvent.provider_key,
            AIUsageEvent.model_key,
            AIUsageEvent.task_type,
        )
        .order_by(AIUsageEvent.provider_key, AIUsageEvent.model_key, AIUsageEvent.task_type)
    )
    return [AIUsageReportRow.model_validate(row._mapping) for row in result.all()]


@router.get("/reservations/review", response_model=list[AIReservationReviewItem])
async def list_ai_reservations_for_review(
    limit: int = Query(default=50, ge=1, le=200),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> list[AIReservationReviewItem]:
    await _admin_context(db, principal)
    result = await db.execute(
        select(AICreditReservation)
        .where(AICreditReservation.status == "needs_review")
        .order_by(AICreditReservation.created_at)
        .limit(limit)
    )
    reservations = list(result.scalars().all())
    if not reservations:
        return []
    usage_result = await db.execute(
        select(AIUsageEvent.operation_id, func.count(AIUsageEvent.id))
        .where(
            AIUsageEvent.operation_id.in_(
                [reservation.operation_id for reservation in reservations]
            ),
            AIUsageEvent.billing_scope == "user",
        )
        .group_by(AIUsageEvent.operation_id)
    )
    usage_counts = {operation_id: count for operation_id, count in usage_result.all()}
    return [
        AIReservationReviewItem.model_validate(reservation).model_copy(
            update={"usage_event_count": usage_counts.get(reservation.operation_id, 0)}
        )
        for reservation in reservations
    ]


@router.post(
    "/reservations/{reservation_id}/release-unused",
    response_model=AIReservationReviewItem,
)
async def release_unused_ai_reservation(
    reservation_id: uuid.UUID,
    payload: AIReservationReleaseRequest,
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
    return await AICreditBillingService(db).release_reviewed_unused(
        user_id=reservation.user_id,
        operation_id=reservation.operation_id,
        admin_actor_id=principal.user_id,
        reason=payload.reason,
    )


@router.post(
    "/reservations/{reservation_id}/resolve-review",
    response_model=AIReservationReviewItem,
)
async def resolve_reviewed_ai_reservation(
    reservation_id: uuid.UUID,
    payload: AIReservationReleaseRequest,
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
    return await AICreditBillingService(db).resolve_reviewed_reservation(
        user_id=reservation.user_id,
        operation_id=reservation.operation_id,
        admin_actor_id=principal.user_id,
        reason=payload.reason,
    )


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
        select(WalletAccount).where(WalletAccount.user_id == reservation.user_id).with_for_update()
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


@router.get("/spend-limits", response_model=list[AIProviderSpendLimitResponse])
async def list_ai_provider_spend_limits(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> list[AIProviderSpendLimit]:
    await _admin_context(db, principal)
    result = await db.execute(
        select(AIProviderSpendLimit).order_by(AIProviderSpendLimit.provider_key)
    )
    return list(result.scalars().all())


@router.put(
    "/spend-limits/{provider_key}",
    response_model=AIProviderSpendLimitResponse,
)
async def update_ai_provider_spend_limit(
    provider_key: str,
    payload: AIProviderSpendLimitUpdateRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> AIProviderSpendLimit:
    await _admin_context(db, principal)
    normalized_provider = "*" if provider_key == "global" else provider_key
    if normalized_provider not in {"*", "gemini", "openai", "anthropic", "groq"}:
        raise BadRequestError("Unsupported AI provider spend-limit key.")

    # Take the exclusive sentinel lock before the advisory budget lock. Learner
    # reservations hold a shared sentinel lock until their reservation commits.
    guard_result = await db.execute(
        select(AIProviderSpendLimit)
        .where(AIProviderSpendLimit.provider_key == "*")
        .with_for_update()
    )
    if guard_result.scalar_one_or_none() is None:
        raise AppError(
            "AI_SPEND_LIMIT_GUARD_UNAVAILABLE",
            "The provider spend guard is not initialized.",
            503,
        )
    await db.execute(select(func.pg_advisory_xact_lock(74125, 1)))
    result = await db.execute(
        select(AIProviderSpendLimit)
        .where(AIProviderSpendLimit.provider_key == normalized_provider)
        .with_for_update()
    )
    limit = result.scalar_one_or_none()
    if limit is None:
        limit = AIProviderSpendLimit(provider_key=normalized_provider)
        db.add(limit)

    limit.monthly_limit_usd = payload.monthly_limit_usd
    limit.enabled = payload.enabled
    limit.updated_by = principal.user_id
    _audit(
        db,
        principal,
        "ai_billing.provider_spend_limit_updated",
        None,
        {
            "provider_key": normalized_provider,
            "monthly_limit_usd": str(payload.monthly_limit_usd),
            "enabled": payload.enabled,
        },
    )
    await db.commit()
    await db.refresh(limit)
    return limit


@router.post(
    "/provider-invoices",
    response_model=AIProviderInvoiceResponse,
    status_code=201,
)
async def import_provider_invoice(
    payload: AIProviderInvoiceImportRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> AIProviderInvoiceResponse:
    await _admin_context(db, principal)
    invoice = await AIProviderInvoiceService(db).import_invoice(
        payload,
        admin_actor_id=principal.user_id,
    )
    return AIProviderInvoiceResponse.model_validate(invoice)


@router.get(
    "/provider-invoices",
    response_model=list[AIProviderInvoiceResponse],
)
async def list_provider_invoices(
    limit: int = Query(default=50, ge=1, le=100),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> list[AIProviderInvoiceResponse]:
    await _admin_context(db, principal)
    invoices = await AIProviderInvoiceService(db).list_invoices(limit=limit)
    return [AIProviderInvoiceResponse.model_validate(invoice) for invoice in invoices]


@router.get(
    "/provider-invoices/{invoice_id}/reconciliation",
    response_model=AIProviderInvoiceReconciliationResponse,
)
async def reconcile_provider_invoice(
    invoice_id: uuid.UUID,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> AIProviderInvoiceReconciliationResponse:
    await _admin_context(db, principal)
    return await AIProviderInvoiceService(db).reconcile_invoice(invoice_id)
