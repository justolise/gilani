from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.guards import AuthenticatedPrincipal, get_current_principal, require_admin
from api.core.dependencies import get_db
from api.schemas.admin_teachers import (
    AdminSchoolCreateRequest,
    AdminSchoolItem,
    AdminSchoolListResponse,
    AdminSchoolReviewRequest,
    AdminTeacherApplicationItem,
    AdminTeacherApplicationListResponse,
    AdminTeacherApplicationReviewRequest,
)
from api.services.teacher_admin_service import TeacherAdminService

router = APIRouter(
    prefix="/admin/teachers",
    tags=["admin-teachers"],
    dependencies=[Depends(require_admin)],
)


@router.get(
    "/applications",
    response_model=AdminTeacherApplicationListResponse,
    summary="List teacher applications for admin review",
)
async def list_teacher_applications(
    status_filter: str | None = Query(default="pending", alias="status"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> AdminTeacherApplicationListResponse:
    return await TeacherAdminService(db).list_applications(status_filter, limit, offset)


@router.patch(
    "/applications/{application_id}",
    response_model=AdminTeacherApplicationItem,
    summary="Approve, reject, or request more information for a teacher application",
)
async def review_teacher_application(
    application_id: uuid.UUID,
    payload: AdminTeacherApplicationReviewRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> AdminTeacherApplicationItem:
    return await TeacherAdminService(db).review_application(principal, application_id, payload)


@router.get(
    "/schools",
    response_model=AdminSchoolListResponse,
    summary="List schools awaiting verification or view school records",
)
async def list_teacher_schools(
    status_filter: str | None = Query(default="pending", alias="status"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> AdminSchoolListResponse:
    return await TeacherAdminService(db).list_schools(status_filter, limit, offset)


@router.post(
    "/schools",
    response_model=AdminSchoolItem,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new school record (Admin only)",
)
async def create_teacher_school(
    payload: AdminSchoolCreateRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> AdminSchoolItem:
    return await TeacherAdminService(db).create_school(principal, payload)


@router.patch(
    "/schools/{school_id}",
    response_model=AdminSchoolItem,
    summary="Verify, reject, or suspend a school",
)
async def review_teacher_school(
    school_id: uuid.UUID,
    payload: AdminSchoolReviewRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> AdminSchoolItem:
    return await TeacherAdminService(db).review_school(principal, school_id, payload)
