from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Literal, cast

from sqlalchemy import case, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from api.auth.provisioning import AuthenticatedPrincipal
from api.core.errors import (
    BadRequestError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    request_id_ctx,
)
from api.db.models.audit import AuditLog
from api.db.models.communications import Notification
from api.db.models.identity import (
    School,
    TeacherProfile,
    TeacherStudentAssignment,
    User,
    UserProfile,
    UserRole,
)
from api.schemas.teacher_assignments import (
    TeacherAssignmentCreateRequest,
    TeacherAssignmentItemResponse,
    TeacherAssignmentListResponse,
    TeacherAssignmentRespondRequest,
)


class TeacherAssignmentService:
    _VALID_STATUSES = {"pending", "active", "declined", "revoked"}

    def __init__(self, db: AsyncSession):
        self._db = db

    async def create_for_teacher(
        self,
        principal: AuthenticatedPrincipal,
        payload: TeacherAssignmentCreateRequest,
    ) -> TeacherAssignmentItemResponse:
        teacher_profile = await self._get_verified_teacher(principal)
        student_id: uuid.UUID | None = getattr(payload, "student_id", None)
        if student_id is not None:
            if teacher_profile.application_type != "school":
                raise ForbiddenError(
                    "Only school-affiliated teachers can select learners from a school roster."
                )
            student_query = select(User).where(User.id == student_id)
        else:
            student_query = select(User).where(
                func.lower(User.email) == (payload.student_email or "").lower()
            )
        student_result = await self._db.execute(student_query)
        student = student_result.scalar_one_or_none()
        if not student or student.status != "active" or student.email_verified_at is None:
            raise NotFoundError("No active, verified student account was found for that email.")

        if student.id == principal.user_id:
            raise BadRequestError("You cannot request an assignment with your own account.")

        student_role_result = await self._db.execute(
            select(UserRole.id).where(
                UserRole.user_id == student.id,
                UserRole.role_key == "student",
                UserRole.revoked_at.is_(None),
            )
        )
        if student_role_result.scalar_one_or_none() is None:
            raise NotFoundError("No active, verified student account was found for that email.")

        school_id = await self._resolve_teacher_school(teacher_profile, student.id)

        existing_result = await self._db.execute(
            select(TeacherStudentAssignment.id)
            .where(
                TeacherStudentAssignment.teacher_id == principal.user_id,
                TeacherStudentAssignment.student_id == student.id,
                TeacherStudentAssignment.status.in_(("pending", "active")),
            )
            .with_for_update()
        )
        if existing_result.scalar_one_or_none():
            raise ConflictError("A pending or active teacher relationship already exists.")

        now = datetime.now(UTC)
        assignment = TeacherStudentAssignment(
            id=uuid.uuid4(),
            teacher_id=principal.user_id,
            student_id=student.id,
            school_id=school_id,
            requested_by=principal.user_id,
            status="pending",
            created_at=now,
            updated_at=now,
        )
        teacher_name = await self._display_name(principal.user_id, fallback="Your teacher")
        self._db.add(assignment)
        self._db.add(
            Notification(
                id=uuid.uuid4(),
                user_id=student.id,
                title="Teacher connection request",
                body=f"{teacher_name} would like to support your learning.",
                type="teacher_assignment",
                link="/app/teachers",
                read=False,
                created_at=now,
            )
        )
        self._db.add(
            AuditLog(
                id=uuid.uuid4(),
                actor_id=principal.user_id,
                action="teacher.assignment.requested",
                subject_id=assignment.id,
                request_id=request_id_ctx.get() or None,
                metadata_={
                    "student_id": str(student.id),
                    "school_id": str(school_id) if school_id else None,
                },
                created_at=now,
            )
        )

        try:
            await self._db.commit()
        except IntegrityError as exc:
            await self._db.rollback()
            raise ConflictError("A pending or active teacher relationship already exists.") from exc

        return await self._get_item(assignment.id)

    async def list_for_teacher(
        self,
        principal: AuthenticatedPrincipal,
        status_filter: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> TeacherAssignmentListResponse:
        await self._get_verified_teacher(principal)
        filters = [TeacherStudentAssignment.teacher_id == principal.user_id]
        self._add_status_filter(filters, status_filter)
        return await self._list_items(filters, limit, offset)

    async def list_learners(
        self,
        principal: AuthenticatedPrincipal,
        limit: int = 100,
        offset: int = 0,
    ) -> TeacherAssignmentListResponse:
        await self._get_verified_teacher(principal)
        return await self._list_items(
            [
                TeacherStudentAssignment.teacher_id == principal.user_id,
                TeacherStudentAssignment.status == "active",
            ],
            limit,
            offset,
        )

    async def revoke_for_teacher(
        self,
        principal: AuthenticatedPrincipal,
        assignment_id: uuid.UUID,
    ) -> TeacherAssignmentItemResponse:
        await self._get_verified_teacher(principal)
        result = await self._db.execute(
            select(TeacherStudentAssignment)
            .where(
                TeacherStudentAssignment.id == assignment_id,
                TeacherStudentAssignment.teacher_id == principal.user_id,
                TeacherStudentAssignment.status.in_(("pending", "active")),
            )
            .with_for_update()
        )
        assignment = result.scalar_one_or_none()
        if not assignment:
            raise NotFoundError("Teacher relationship not found.")

        now = datetime.now(UTC)
        assignment.status = "revoked"
        assignment.ended_at = now
        self._db.add(
            Notification(
                id=uuid.uuid4(),
                user_id=assignment.student_id,
                title="Teacher relationship ended",
                body="Your teacher has ended this learning relationship.",
                type="teacher_assignment",
                link="/app/teachers",
                read=False,
                created_at=now,
            )
        )
        self._db.add(
            AuditLog(
                id=uuid.uuid4(),
                actor_id=principal.user_id,
                action="teacher.assignment.revoked",
                subject_id=assignment.id,
                request_id=request_id_ctx.get() or None,
                metadata_={"student_id": str(assignment.student_id)},
                created_at=now,
            )
        )
        await self._db.commit()
        return await self._get_item(assignment.id)

    async def list_for_student(
        self,
        principal: AuthenticatedPrincipal,
        status_filter: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> TeacherAssignmentListResponse:
        if "student" not in principal.roles:
            raise ForbiddenError("Only student accounts can view teacher relationship requests.")
        filters = [TeacherStudentAssignment.student_id == principal.user_id]
        self._add_status_filter(filters, status_filter)
        return await self._list_items(filters, limit, offset)

    async def end_as_student(
        self,
        principal: AuthenticatedPrincipal,
        assignment_id: uuid.UUID,
    ) -> TeacherAssignmentItemResponse:
        if "student" not in principal.roles:
            raise ForbiddenError("Only student accounts can end teacher relationships.")

        result = await self._db.execute(
            select(TeacherStudentAssignment)
            .where(
                TeacherStudentAssignment.id == assignment_id,
                TeacherStudentAssignment.student_id == principal.user_id,
                TeacherStudentAssignment.status == "active",
            )
            .with_for_update()
        )
        assignment = result.scalar_one_or_none()
        if not assignment:
            raise NotFoundError("Active teacher relationship not found.")

        now = datetime.now(UTC)
        assignment.status = "revoked"
        assignment.ended_at = now
        self._db.add(
            Notification(
                id=uuid.uuid4(),
                user_id=assignment.teacher_id,
                title="Student ended teacher relationship",
                body="A student ended the teacher relationship.",
                type="teacher_assignment",
                link="/teacher/learners",
                read=False,
                created_at=now,
            )
        )
        self._db.add(
            AuditLog(
                id=uuid.uuid4(),
                actor_id=principal.user_id,
                action="student.teacher_assignment.revoked",
                subject_id=assignment.id,
                request_id=request_id_ctx.get() or None,
                metadata_={"teacher_id": str(assignment.teacher_id)},
                created_at=now,
            )
        )
        await self._db.commit()
        return await self._get_item(assignment.id)

    async def respond_as_student(
        self,
        principal: AuthenticatedPrincipal,
        assignment_id: uuid.UUID,
        payload: TeacherAssignmentRespondRequest,
    ) -> TeacherAssignmentItemResponse:
        if "student" not in principal.roles:
            raise ForbiddenError(
                "Only student accounts can respond to teacher relationship requests."
            )

        result = await self._db.execute(
            select(TeacherStudentAssignment)
            .where(
                TeacherStudentAssignment.id == assignment_id,
                TeacherStudentAssignment.student_id == principal.user_id,
                TeacherStudentAssignment.status == "pending",
            )
            .with_for_update()
        )
        assignment = result.scalar_one_or_none()
        if not assignment:
            raise NotFoundError("Pending teacher relationship request not found.")

        now = datetime.now(UTC)
        assignment.status = payload.status
        if payload.status == "active":
            assignment.accepted_at = now
            assignment.ended_at = None
            notification_title = "Teacher request accepted"
            notification_body = "A student accepted your teacher relationship request."
            action = "student.teacher_assignment.accepted"
        else:
            assignment.accepted_at = None
            assignment.ended_at = now
            notification_title = "Teacher request declined"
            notification_body = "A student declined your teacher relationship request."
            action = "student.teacher_assignment.declined"

        self._db.add(
            Notification(
                id=uuid.uuid4(),
                user_id=assignment.teacher_id,
                title=notification_title,
                body=notification_body,
                type="teacher_assignment",
                link="/teacher/learners",
                read=False,
                created_at=now,
            )
        )
        self._db.add(
            AuditLog(
                id=uuid.uuid4(),
                actor_id=principal.user_id,
                action=action,
                subject_id=assignment.id,
                request_id=request_id_ctx.get() or None,
                metadata_={"teacher_id": str(assignment.teacher_id)},
                created_at=now,
            )
        )
        await self._db.commit()
        return await self._get_item(assignment.id)

    async def _get_verified_teacher(self, principal: AuthenticatedPrincipal) -> TeacherProfile:
        if "teacher" not in principal.roles:
            raise ForbiddenError("A verified teacher account is required.")
        authority_result = await self._db.execute(
            select(func.identity.is_verified_teacher(principal.user_id))
        )
        if not authority_result.scalar_one():
            raise ForbiddenError("A verified, active teacher affiliation is required.")

        result = await self._db.execute(
            select(TeacherProfile).where(TeacherProfile.user_id == principal.user_id)
        )
        profile = result.scalar_one_or_none()
        if not profile or profile.verification_status != "verified":
            raise ForbiddenError("A verified teacher profile is required.")
        return profile

    async def _resolve_teacher_school(
        self,
        teacher_profile: TeacherProfile,
        student_id: uuid.UUID,
    ) -> uuid.UUID | None:
        if teacher_profile.application_type == "independent":
            if teacher_profile.school_id is not None:
                raise ForbiddenError("The independent teacher profile has an invalid school scope.")
            return None

        school_id = teacher_profile.school_id
        if school_id is None:
            raise ForbiddenError("A verified school affiliation is required for this teacher.")

        school_result = await self._db.execute(
            select(School.id)
            .where(School.id == school_id, School.status == "verified")
            .with_for_update()
        )
        if school_result.scalar_one_or_none() is None:
            raise ForbiddenError("The teacher's school is not currently verified.")

        teacher_membership_result = await self._db.execute(
            select(
                func.identity.has_active_school_membership(
                    school_id, teacher_profile.user_id, "teacher"
                )
            )
        )
        if not teacher_membership_result.scalar_one():
            raise ForbiddenError("An active school membership is required to request learners.")

        student_membership_result = await self._db.execute(
            select(func.identity.has_active_school_membership(school_id, student_id, "student"))
        )
        if not student_membership_result.scalar_one():
            raise ForbiddenError("The student must be an active member of your verified school.")

        return school_id

    async def _display_name(self, user_id: uuid.UUID, fallback: str) -> str:
        result = await self._db.execute(
            select(UserProfile.display_name).where(UserProfile.user_id == user_id)
        )
        return result.scalar_one_or_none() or fallback

    async def _get_item(self, assignment_id: uuid.UUID) -> TeacherAssignmentItemResponse:
        result = await self._list_items(
            [TeacherStudentAssignment.id == assignment_id],
            limit=1,
            offset=0,
        )
        if not result.items:
            raise NotFoundError("Teacher relationship not found.")
        return result.items[0]

    async def _list_items(
        self,
        filters: list,
        limit: int,
        offset: int,
    ) -> TeacherAssignmentListResponse:
        safe_limit = min(max(limit, 1), 100)
        safe_offset = max(offset, 0)
        student_profile = aliased(UserProfile)
        count_result = await self._db.execute(
            select(func.count()).select_from(TeacherStudentAssignment).where(*filters)
        )
        total = int(count_result.scalar_one())

        query = (
            select(
                TeacherStudentAssignment,
                case(
                    (
                        TeacherStudentAssignment.status == "active",
                        student_profile.display_name,
                    ),
                    else_=None,
                ),
                case(
                    (
                        TeacherStudentAssignment.status == "active",
                        student_profile.grade_level,
                    ),
                    else_=None,
                ),
                case(
                    (
                        TeacherStudentAssignment.status == "active",
                        student_profile.curriculum,
                    ),
                    else_=None,
                ),
                func.identity.assigned_teacher_display_name(TeacherStudentAssignment.teacher_id),
                TeacherProfile.subjects,
                TeacherProfile.professional_bio,
                School.name,
            )
            .outerjoin(
                student_profile,
                student_profile.user_id == TeacherStudentAssignment.student_id,
            )
            .outerjoin(
                TeacherProfile,
                TeacherProfile.user_id == TeacherStudentAssignment.teacher_id,
            )
            .outerjoin(School, School.id == TeacherStudentAssignment.school_id)
            .where(*filters)
            .order_by(TeacherStudentAssignment.created_at.desc())
            .limit(safe_limit)
            .offset(safe_offset)
        )
        rows = (await self._db.execute(query)).all()
        items = [
            TeacherAssignmentItemResponse(
                id=assignment.id,
                teacher_id=assignment.teacher_id,
                student_id=assignment.student_id,
                school_id=assignment.school_id,
                requested_by=assignment.requested_by,
                status=cast(
                    Literal["pending", "active", "declined", "revoked"],
                    assignment.status,
                ),
                accepted_at=assignment.accepted_at,
                ended_at=assignment.ended_at,
                created_at=assignment.created_at,
                updated_at=assignment.updated_at,
                student_display_name=student_name,
                student_grade_level=student_grade_level,
                student_curriculum=student_curriculum,
                teacher_display_name=teacher_name,
                teacher_subjects=teacher_subjects or [],
                teacher_professional_bio=teacher_bio,
                school_name=school_name,
            )
            for (
                assignment,
                student_name,
                student_grade_level,
                student_curriculum,
                teacher_name,
                teacher_subjects,
                teacher_bio,
                school_name,
            ) in rows
        ]
        return TeacherAssignmentListResponse(items=items, total=total)

    def _add_status_filter(self, filters: list, status_filter: str | None) -> None:
        if status_filter is None or status_filter == "all":
            return
        if status_filter not in self._VALID_STATUSES:
            raise BadRequestError("Invalid teacher relationship status filter.")
        filters.append(TeacherStudentAssignment.status == status_filter)
