from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.core.errors import NotFoundError
from api.db.models.identity import (
    School,
    SchoolMembership,
    TeacherProfile,
    TeacherStudentAssignment,
    User,
    UserRole,
)


async def get_authorized_teacher_student_ids(
    db: AsyncSession,
    teacher_id: uuid.UUID,
) -> set[uuid.UUID] | None:
    """Return students a teacher may support; None means the account is an admin."""
    teacher_user = (
        await db.execute(
            select(User).where(
                User.id == teacher_id,
                User.status == "active",
                User.email_verified_at.is_not(None),
            )
        )
    ).scalar_one_or_none()
    if teacher_user is None:
        raise NotFoundError("No active, verified teacher found for this student.")

    role_result = await db.execute(
        select(UserRole.role_key).where(
            UserRole.user_id == teacher_id,
            UserRole.revoked_at.is_(None),
        )
    )
    roles = set(role_result.scalars().all())
    if "admin" in roles:
        return None
    if "teacher" not in roles:
        raise NotFoundError("No active, verified teacher found for this student.")

    profile = (
        await db.execute(
            select(TeacherProfile).where(
                TeacherProfile.user_id == teacher_id,
                TeacherProfile.verification_status == "verified",
            )
        )
    ).scalar_one_or_none()
    if profile is None:
        raise NotFoundError("No active, verified teacher found for this student.")

    if profile.application_type == "school" and profile.school_id:
        school = (
            await db.execute(
                select(School.id).where(
                    School.id == profile.school_id,
                    School.status == "verified",
                )
            )
        ).scalar_one_or_none()
        teacher_membership = (
            await db.execute(
                select(SchoolMembership.id).where(
                    SchoolMembership.school_id == profile.school_id,
                    SchoolMembership.user_id == teacher_id,
                    SchoolMembership.member_role == "teacher",
                    SchoolMembership.status == "active",
                )
            )
        ).scalar_one_or_none()
        if school is None or teacher_membership is None:
            raise NotFoundError("No active, verified teacher found for this student.")

        student_result = await db.execute(
            select(SchoolMembership.user_id)
            .join(User, User.id == SchoolMembership.user_id)
            .join(UserRole, UserRole.user_id == User.id)
            .where(
                SchoolMembership.school_id == profile.school_id,
                SchoolMembership.member_role == "student",
                SchoolMembership.status == "active",
                User.status == "active",
                UserRole.role_key == "student",
                UserRole.revoked_at.is_(None),
            )
            .distinct()
        )
        return set(student_result.scalars().all())

    if profile.application_type == "independent":
        assignment_result = await db.execute(
            select(TeacherStudentAssignment.student_id)
            .join(User, User.id == TeacherStudentAssignment.student_id)
            .join(UserRole, UserRole.user_id == User.id)
            .where(
                TeacherStudentAssignment.teacher_id == teacher_id,
                TeacherStudentAssignment.status == "active",
                User.status == "active",
                UserRole.role_key == "student",
                UserRole.revoked_at.is_(None),
            )
            .distinct()
        )
        return set(assignment_result.scalars().all())

    raise NotFoundError("No active, verified teacher found for this student.")


async def ensure_teacher_student_scope(
    db: AsyncSession,
    teacher_id: uuid.UUID,
    student_id: uuid.UUID,
) -> None:
    """Reject teacher review access unless a current school/assignment scope exists."""
    authorized_student_ids = await get_authorized_teacher_student_ids(db, teacher_id)
    if authorized_student_ids is not None and student_id not in authorized_student_ids:
        raise NotFoundError("No active, verified teacher found for this student.")
