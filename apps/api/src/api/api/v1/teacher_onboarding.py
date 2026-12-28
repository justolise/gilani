from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.guards import AuthenticatedPrincipal, get_current_principal
from api.core.dependencies import get_db
from api.schemas.teacher import (
    TeacherApplicationCreateRequest,
    TeacherApplicationResponse,
    TeacherApplicationStatusResponse,
    TeacherApplicationUpdateRequest,
    TeacherSchoolListResponse,
)
from api.services.teacher_onboarding_service import TeacherOnboardingService

router = APIRouter(prefix="/teacher", tags=["teacher-onboarding"])


@router.get(
    "/application",
    response_model=TeacherApplicationStatusResponse,
    summary="Get the current teacher application and approved profile",
)
async def get_teacher_application(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> TeacherApplicationStatusResponse:
    return await TeacherOnboardingService(db).get_status(principal)


@router.get(
    "/schools",
    response_model=TeacherSchoolListResponse,
    summary="List verified schools available for teacher affiliation",
)
async def list_verified_schools(
    search: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=50, ge=1, le=100),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> TeacherSchoolListResponse:
    del principal
    return await TeacherOnboardingService(db).list_schools(search, limit)


@router.post(
    "/applications",
    response_model=TeacherApplicationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit an independent or school-affiliated teacher application",
)
async def submit_teacher_application(
    payload: TeacherApplicationCreateRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> TeacherApplicationResponse:
    return await TeacherOnboardingService(db).submit_application(principal, payload)


@router.patch(
    "/applications/{application_id}",
    response_model=TeacherApplicationResponse,
    summary="Update a pending teacher application or answer an admin information request",
)
async def update_teacher_application(
    application_id: uuid.UUID,
    payload: TeacherApplicationUpdateRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> TeacherApplicationResponse:
    return await TeacherOnboardingService(db).update_application(
        principal, application_id, payload
    )


@router.post(
    "/applications/{application_id}/withdraw",
    response_model=TeacherApplicationResponse,
    summary="Withdraw an open teacher application",
)
async def withdraw_teacher_application(
    application_id: uuid.UUID,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> TeacherApplicationResponse:
    return await TeacherOnboardingService(db).withdraw_application(
        principal, application_id
    )
