from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.dependencies import require_roles
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.dependencies import get_db
from api.schemas.school_memberships import (
    AdminSchoolMembershipItem,
    AdminSchoolMembershipListResponse,
    AdminSchoolMembershipReviewRequest,
    StudentSchoolMembershipItem,
    StudentSchoolMembershipListResponse,
    StudentSchoolMembershipRequest,
    TeacherSchoolRosterResponse,
    VerifiedSchoolListResponse,
)
from api.services.school_membership_service import SchoolMembershipService

student_router = APIRouter(prefix="/student", tags=["student-school-memberships"])
teacher_router = APIRouter(prefix="/teacher", tags=["teacher-school-roster"])
admin_router = APIRouter(prefix="/admin/teachers", tags=["admin-school-memberships"])


@student_router.get(
    "/schools",
    response_model=VerifiedSchoolListResponse,
    summary="List verified schools a student can request to join",
)
async def list_verified_schools(
    search: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    principal: AuthenticatedPrincipal = Depends(require_roles("student")),
    db: AsyncSession = Depends(get_db),
) -> VerifiedSchoolListResponse:
    return await SchoolMembershipService(db).list_verified_schools(search, limit, offset)


@student_router.get(
    "/school-memberships",
    response_model=StudentSchoolMembershipListResponse,
    summary="List the current student's school memberships",
)
async def list_student_school_memberships(
    principal: AuthenticatedPrincipal = Depends(require_roles("student")),
    db: AsyncSession = Depends(get_db),
) -> StudentSchoolMembershipListResponse:
    return await SchoolMembershipService(db).list_student_memberships(principal)


@student_router.post(
    "/school-memberships",
    response_model=StudentSchoolMembershipItem,
    status_code=status.HTTP_201_CREATED,
    summary="Request membership in a verified school",
)
async def request_student_school_membership(
    payload: StudentSchoolMembershipRequest,
    principal: AuthenticatedPrincipal = Depends(require_roles("student")),
    db: AsyncSession = Depends(get_db),
) -> StudentSchoolMembershipItem:
    return await SchoolMembershipService(db).request_student_membership(principal, payload)


@student_router.post(
    "/school-memberships/{membership_id}/withdraw",
    response_model=StudentSchoolMembershipItem,
    summary="Withdraw a pending school membership request",
)
async def withdraw_student_school_membership(
    membership_id: uuid.UUID,
    principal: AuthenticatedPrincipal = Depends(require_roles("student")),
    db: AsyncSession = Depends(get_db),
) -> StudentSchoolMembershipItem:
    return await SchoolMembershipService(db).withdraw_student_membership(principal, membership_id)


@teacher_router.get(
    "/school/roster",
    response_model=TeacherSchoolRosterResponse,
    summary="List the active student roster for the verified teacher's school",
)
async def list_teacher_school_roster(
    search: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=100, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    principal: AuthenticatedPrincipal = Depends(require_roles("teacher")),
    db: AsyncSession = Depends(get_db),
) -> TeacherSchoolRosterResponse:
    return await SchoolMembershipService(db).list_teacher_school_roster(
        principal, search, limit, offset
    )


@admin_router.get(
    "/school-memberships",
    response_model=AdminSchoolMembershipListResponse,
    summary="List student school membership requests for admin review",
)
async def list_admin_student_school_memberships(
    status_filter: str | None = Query(default="pending", alias="status"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    principal: AuthenticatedPrincipal = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> AdminSchoolMembershipListResponse:
    return await SchoolMembershipService(db).list_admin_student_memberships(
        status_filter, limit, offset
    )


@admin_router.patch(
    "/school-memberships/{membership_id}",
    response_model=AdminSchoolMembershipItem,
    summary="Approve or reject a student school membership request",
)
async def review_admin_student_school_membership(
    membership_id: uuid.UUID,
    payload: AdminSchoolMembershipReviewRequest,
    principal: AuthenticatedPrincipal = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> AdminSchoolMembershipItem:
    return await SchoolMembershipService(db).review_student_membership(
        principal, membership_id, payload
    )
