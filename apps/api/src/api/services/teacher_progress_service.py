from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.provisioning import AuthenticatedPrincipal
from api.core.errors import ForbiddenError, NotFoundError
from api.schemas.teacher_progress import TeacherLearnerProgressResponse


class TeacherProgressService:
    """Read aggregate learning progress for a teacher's active assigned learner."""

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def get_student_progress(
        self,
        principal: AuthenticatedPrincipal,
        student_id: uuid.UUID,
    ) -> TeacherLearnerProgressResponse:
        if "teacher" not in principal.roles:
            raise ForbiddenError("A teacher account is required to view learner progress.")

        result = await self._db.execute(
            select(func.identity.teacher_student_progress_summary(student_id))
        )
        summary = result.scalar_one_or_none()
        if not isinstance(summary, dict):
            raise NotFoundError("An active teacher relationship with this learner was not found.")

        return TeacherLearnerProgressResponse.model_validate(summary)
