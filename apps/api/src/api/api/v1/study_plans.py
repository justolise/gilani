"""Study Planner API endpoints: generate plans, list plans, toggle completion."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from api.core.cache import CacheService
from api.core.dependencies import get_current_user_id, get_db, get_redis
from api.schemas.learning import (
    GenerateStudyPlanRequest,
    StudyPlanItemSchema,
    StudyPlanListResponse,
    StudyPlanResponse,
    ToggleStudyPlanItemRequest,
)
from api.services.rate_limiter_service import (
    RateLimiterService,
    get_eat_midnight_seconds,
    resolve_user_plan_key,
)
from api.services.study_planner_service import StudyPlannerService

router = APIRouter(prefix="/study-plans", tags=["study-plans"])


def _get_study_planner_service(
    db: AsyncSession = Depends(get_db),
    redis_client: Redis | None = Depends(get_redis),
) -> StudyPlannerService:
    cache = CacheService(redis_client) if redis_client else None
    return StudyPlannerService(db, cache, redis_client)


@router.get("", response_model=StudyPlanListResponse)
async def list_study_plans(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user_id: uuid.UUID = Depends(get_current_user_id),
    service: StudyPlannerService = Depends(_get_study_planner_service),
) -> StudyPlanListResponse:
    plans, total = await service.list_plans(user_id, limit=limit, offset=offset)
    return StudyPlanListResponse(
        plans=[StudyPlanResponse.model_validate(p) for p in plans],
        total=total,
    )


@router.post("", response_model=StudyPlanResponse, status_code=status.HTTP_201_CREATED)
async def generate_study_plan(
    body: GenerateStudyPlanRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
    redis_client: Redis | None = Depends(get_redis),
    service: StudyPlannerService = Depends(_get_study_planner_service),
) -> StudyPlanResponse:
    plan_key = await resolve_user_plan_key(db, user_id)
    limiter = RateLimiterService(redis_client)
    reservation_date = get_eat_midnight_seconds()[0]
    await limiter.check_and_consume(
        user_id, "planners", plan_key=plan_key, reservation_date=reservation_date
    )
    try:
        plan = await service.generate_plan(
            user_id,
            goal=body.goal,
            exam_date_str=body.exam_date,
            subjects=body.subjects,
            daily_hours=body.daily_hours,
        )
    except Exception:
        await limiter.refund(user_id, "planners", reservation_date=reservation_date)
        raise
    return StudyPlanResponse.model_validate(plan)


@router.get("/{plan_id}", response_model=StudyPlanResponse)
async def get_study_plan(
    plan_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user_id),
    service: StudyPlannerService = Depends(_get_study_planner_service),
) -> StudyPlanResponse:
    plan = await service.get_plan(plan_id, user_id)
    return StudyPlanResponse.model_validate(plan)


@router.delete("/{plan_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_study_plan(
    plan_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user_id),
    service: StudyPlannerService = Depends(_get_study_planner_service),
) -> None:
    await service.delete_plan(plan_id, user_id)


@router.patch("/items/{item_id}", response_model=StudyPlanItemSchema)
async def toggle_study_plan_item(
    item_id: uuid.UUID,
    body: ToggleStudyPlanItemRequest | None = None,
    user_id: uuid.UUID = Depends(get_current_user_id),
    service: StudyPlannerService = Depends(_get_study_planner_service),
) -> StudyPlanItemSchema:
    item = await service.toggle_item(item_id, user_id, completed=body.completed if body else None)
    return StudyPlanItemSchema(
        id=str(item.id),
        scheduled_date=str(item.scheduled_date),
        subject=item.subject,
        topic=item.topic,
        duration_minutes=item.duration_minutes,
        completed=item.completed,
    )
