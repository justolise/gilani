"""Admin-only AI model catalogue, provider pricing and task routing controls."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.guards import AuthenticatedPrincipal, get_current_principal, require_admin
from api.core.dependencies import get_db
from api.db.models.ai_billing import AIModelCatalog, AIModelPriceVersion
from api.schemas.ai_billing import (
    AIModelCreateRequest,
    AIModelListResponse,
    AIModelPriceCreateRequest,
    AIModelPriceListResponse,
    AIModelPriceResponse,
    AIModelResponse,
    AIModelUpdateRequest,
    AITaskRoutingPolicyListResponse,
    AITaskRoutingPolicyResponse,
    AITaskRoutingPolicyUpsertRequest,
)
from api.services.ai_model_registry_service import AIModelRegistryService

router = APIRouter(
    prefix="/admin/ai",
    tags=["admin-ai"],
    dependencies=[Depends(require_admin)],
)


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


@router.get("/models", response_model=AIModelListResponse)
async def list_ai_models(
    db: AsyncSession = Depends(get_db),
) -> AIModelListResponse:
    items, total = await AIModelRegistryService(db).list_models()
    return AIModelListResponse(
        items=[_model_response(model, price) for model, price in items],
        total=total,
    )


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
    model = await AIModelRegistryService(db).create_model(payload, principal.user_id)
    return _model_response(model)


@router.patch("/models/{model_id}", response_model=AIModelResponse)
async def update_ai_model(
    model_id: uuid.UUID,
    payload: AIModelUpdateRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> AIModelResponse:
    model = await AIModelRegistryService(db).update_model(
        model_id, payload, principal.user_id
    )
    return _model_response(model)


@router.get(
    "/models/{model_id}/prices",
    response_model=AIModelPriceListResponse,
)
async def list_ai_model_prices(
    model_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> AIModelPriceListResponse:
    items, total = await AIModelRegistryService(db).list_prices(model_id)
    return AIModelPriceListResponse(
        items=[AIModelPriceResponse.model_validate(item) for item in items],
        total=total,
    )


@router.post(
    "/models/{model_id}/prices",
    response_model=AIModelPriceResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_ai_model_price_version(
    model_id: uuid.UUID,
    payload: AIModelPriceCreateRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> AIModelPriceResponse:
    price = await AIModelRegistryService(db).create_price_version(
        model_id, payload, principal.user_id
    )
    return AIModelPriceResponse.model_validate(price)


@router.get(
    "/routing-policies",
    response_model=AITaskRoutingPolicyListResponse,
)
async def list_ai_routing_policies(
    db: AsyncSession = Depends(get_db),
) -> AITaskRoutingPolicyListResponse:
    items, total = await AIModelRegistryService(db).list_routing_policies()
    return AITaskRoutingPolicyListResponse(
        items=[AITaskRoutingPolicyResponse.model_validate(item) for item in items],
        total=total,
    )


@router.put(
    "/routing-policies",
    response_model=AITaskRoutingPolicyResponse,
)
async def upsert_ai_routing_policy(
    payload: AITaskRoutingPolicyUpsertRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> AITaskRoutingPolicyResponse:
    policy = await AIModelRegistryService(db).upsert_routing_policy(
        payload, principal.user_id
    )
    return AITaskRoutingPolicyResponse.model_validate(policy)
