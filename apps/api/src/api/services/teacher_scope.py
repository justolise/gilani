from __future__ import annotations

import uuid

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from api.core.errors import NotFoundError
from api.db.models.identity import (
    TeacherProfile,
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
        # Use the SECURITY DEFINER roster function rather than querying membership
        # tables directly; teacher RLS intentionally limits direct membership reads.
        student_ids: set[uuid.UUID] = set()
        page_size = 200
        offset = 0
        while True:
            result = await db.execute(
                text(
                    "SELECT student_id, total_count "
                    "FROM identity.list_school_student_roster("
                    ":school_id, :search, :limit, :offset)"
                ),
                {
                    "school_id": profile.school_id,
                    "search": None,
                    "limit": page_size,
                    "offset": offset,
                },
            )
            rows = result.mappings().all()
            if not rows:
                break
            student_ids.update(row["student_id"] for row in rows)
            total = int(rows[0]["total_count"])
            offset += len(rows)
            if offset >= total:
                break
        return student_ids

    if profile.application_type == "independent":
        assignment_result = await db.execute(
            text(
                "SELECT DISTINCT assignment.student_id "
                "FROM identity.teacher_student_assignments AS assignment "
                "WHERE assignment.teacher_id = :teacher_id "
                "AND assignment.status = 'active' "
                "AND identity.teacher_can_review_student("
                ":teacher_id, assignment.student_id)"
            ),
            {"teacher_id": teacher_id},
        )
        return set(assignment_result.scalars().all())

    raise NotFoundError("No active, verified teacher found for this student.")


async def ensure_teacher_student_scope(
    db: AsyncSession,
    teacher_id: uuid.UUID,
    student_id: uuid.UUID,
) -> None:
    """Validate a teacher/student pair through the RLS-safe database function."""
    result = await db.execute(
        text(
            "SELECT identity.teacher_can_review_student("
            ":teacher_id, :student_id)"
        ),
        {"teacher_id": teacher_id, "student_id": student_id},
    )
    if not result.scalar_one():
        raise NotFoundError("No active, verified teacher found for this student.")
