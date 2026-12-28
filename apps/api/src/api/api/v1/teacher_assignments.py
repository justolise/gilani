from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.dependencies import require_roles
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.dependencies import get_db
from api.schemas.teacher_assignments import (
    TeacherAssignmentCreateRequest,
    TeacherAssignmentItemResponse,
    TeacherAssignmentListResponse,
    TeacherAssignmentRespondRequest,
)
from api.schemas.teacher_progress import TeacherLearnerProgressResponse
from api.services.teacher_assignment_service import TeacherAssignmentService
from api.services.teacher_progress_service import TeacherProgressService

teacher_router = APIRouter(prefix="/teacher", tags=["teacher-assignments"])
student_router = APIRouter(prefix="/student", tags=["student-teacher-assignments"])


@teacher_router.get(
    "/assignments",
    response_model=TeacherAssignmentListResponse,
    summary="List teacher relationship requests and assigned learners",
)
async def list_teacher_assignments(
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    principal: AuthenticatedPrincipal = Depends(require_roles("teacher")),
    db: AsyncSession = Depends(get_db),
) -> TeacherAssignmentListResponse:
    return await TeacherAssignmentService(db).list_for_teacher(
        principal, status_filter, limit, offset
    )


@teacher_router.get(
    "/learners",
    response_model=TeacherAssignmentListResponse,
    summary="List learners who accepted this teacher's assignment requests",
)
async def list_assigned_learners(
    limit: int = Query(default=100, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    principal: AuthenticatedPrincipal = Depends(require_roles("teacher")),
    db: AsyncSession = Depends(get_db),
) -> TeacherAssignmentListResponse:
    return await TeacherAssignmentService(db).list_learners(principal, limit, offset)


@teacher_router.get(
    "/learners/{student_id}/progress",
    response_model=TeacherLearnerProgressResponse,
    summary="Read aggregate progress for an actively assigned learner",
)
async def get_teacher_learner_progress(
    student_id: uuid.UUID,
    principal: AuthenticatedPrincipal = Depends(require_roles("teacher")),
    db: AsyncSession = Depends(get_db),
) -> TeacherLearnerProgressResponse:
    return await TeacherProgressService(db).get_student_progress(principal, student_id)


@teacher_router.post(
    "/assignments",
    response_model=TeacherAssignmentItemResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Request a learning relationship with a verified student",
)
async def create_teacher_assignment(
    payload: TeacherAssignmentCreateRequest,
    principal: AuthenticatedPrincipal = Depends(require_roles("teacher")),
    db: AsyncSession = Depends(get_db),
) -> TeacherAssignmentItemResponse:
    return await TeacherAssignmentService(db).create_for_teacher(principal, payload)


@teacher_router.post(
    "/assignments/{assignment_id}/revoke",
    response_model=TeacherAssignmentItemResponse,
    summary="End a pending or active teacher-student relationship",
)
async def revoke_teacher_assignment(
    assignment_id: uuid.UUID,
    principal: AuthenticatedPrincipal = Depends(require_roles("teacher")),
    db: AsyncSession = Depends(get_db),
) -> TeacherAssignmentItemResponse:
    return await TeacherAssignmentService(db).revoke_for_teacher(principal, assignment_id)


@student_router.get(
    "/teacher-assignments",
    response_model=TeacherAssignmentListResponse,
    summary="List teacher relationship requests and current teachers",
)
async def list_student_teacher_assignments(
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    principal: AuthenticatedPrincipal = Depends(require_roles("student")),
    db: AsyncSession = Depends(get_db),
) -> TeacherAssignmentListResponse:
    return await TeacherAssignmentService(db).list_for_student(
        principal, status_filter, limit, offset
    )


@student_router.post(
    "/teacher-assignments/{assignment_id}/end",
    response_model=TeacherAssignmentItemResponse,
    summary="End an active teacher relationship as the student",
)
async def end_student_teacher_assignment(
    assignment_id: uuid.UUID,
    principal: AuthenticatedPrincipal = Depends(require_roles("student")),
    db: AsyncSession = Depends(get_db),
) -> TeacherAssignmentItemResponse:
    return await TeacherAssignmentService(db).end_as_student(principal, assignment_id)


@student_router.patch(
    "/teacher-assignments/{assignment_id}",
    response_model=TeacherAssignmentItemResponse,
    summary="Accept or decline a teacher relationship request",
)
async def respond_to_teacher_assignment(
    assignment_id: uuid.UUID,
    payload: TeacherAssignmentRespondRequest,
    principal: AuthenticatedPrincipal = Depends(require_roles("student")),
    db: AsyncSession = Depends(get_db),
) -> TeacherAssignmentItemResponse:
    return await TeacherAssignmentService(db).respond_as_student(principal, assignment_id, payload)
