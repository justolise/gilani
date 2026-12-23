"""Quiz repository: persistence for quizzes and attempts."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.db.models.learning import Quiz, QuizAttempt


class QuizRepository:
    """Repository for learning.{quizzes, quiz_attempts}."""

    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def list_quizzes(
        self, user_id: uuid.UUID, *, limit: int = 50, offset: int = 0
    ) -> tuple[list[Quiz], int]:
        count_stmt = select(func.count()).select_from(Quiz).where(Quiz.user_id == user_id)
        total = (await self._s.execute(count_stmt)).scalar() or 0

        stmt = (
            select(Quiz)
            .where(Quiz.user_id == user_id)
            .order_by(Quiz.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        items = list((await self._s.execute(stmt)).scalars().all())
        return items, total

    async def get_quiz(self, quiz_id: uuid.UUID, user_id: uuid.UUID) -> Quiz | None:
        stmt = select(Quiz).where(
            Quiz.id == quiz_id,
            Quiz.user_id == user_id,
        )
        return (await self._s.execute(stmt)).scalar_one_or_none()

    async def create_quiz(
        self,
        *,
        user_id: uuid.UUID,
        topic: str,
        difficulty: str,
        questions: list[dict[str, Any]],
        quiz_id: uuid.UUID | None = None,
    ) -> Quiz:
        quiz = Quiz(
            id=quiz_id or uuid.uuid4(),
            user_id=user_id,
            topic=topic,
            difficulty=difficulty,
            questions=questions,
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
        self._s.add(quiz)
        await self._s.flush()
        return quiz

    async def delete_quiz(self, quiz_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        quiz = await self.get_quiz(quiz_id, user_id)
        if not quiz:
            return False
        # Delete attempts first
        attempts_stmt = select(QuizAttempt).where(QuizAttempt.quiz_id == quiz_id)
        attempts = (await self._s.execute(attempts_stmt)).scalars().all()
        for attempt in attempts:
            await self._s.delete(attempt)
        await self._s.delete(quiz)
        await self._s.flush()
        return True

    async def get_latest_attempt(
        self, quiz_id: uuid.UUID, user_id: uuid.UUID
    ) -> QuizAttempt | None:
        # Serialize submissions for this quiz using a PostgreSQL row lock. Unlike a
        # Redis TTL lock, this lock is held until the attempt transaction commits or
        # rolls back, so a process crash cannot strand the learner behind an expired
        # or orphaned submission claim.
        await self._s.execute(
            select(Quiz.id).where(Quiz.id == quiz_id, Quiz.user_id == user_id).with_for_update()
        )
        stmt = (
            select(QuizAttempt)
            .where(
                QuizAttempt.quiz_id == quiz_id,
                QuizAttempt.user_id == user_id,
            )
            .order_by(QuizAttempt.created_at.desc())
            .limit(1)
        )
        return (await self._s.execute(stmt)).scalars().first()

    async def get_attempt_count(self, quiz_id: uuid.UUID, user_id: uuid.UUID) -> int:
        """Count attempts while the caller holds the parent quiz row lock."""
        stmt = (
            select(func.count())
            .select_from(QuizAttempt)
            .where(
                QuizAttempt.quiz_id == quiz_id,
                QuizAttempt.user_id == user_id,
            )
        )
        return int((await self._s.execute(stmt)).scalar() or 0)

    async def create_attempt(
        self,
        *,
        quiz_id: uuid.UUID,
        user_id: uuid.UUID,
        answers: dict[str, Any],
        score: int,
        total: int,
    ) -> QuizAttempt:
        attempt = QuizAttempt(
            id=uuid.uuid4(),
            quiz_id=quiz_id,
            user_id=user_id,
            answers=answers,
            score=score,
            total=total,
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
        self._s.add(attempt)
        await self._s.flush()
        return attempt

    async def list_recent_attempts_with_topics(
        self, user_id: uuid.UUID, *, limit: int = 500
    ) -> list[tuple[QuizAttempt, str]]:
        """Return a bounded, newest-first slice of the learner's own attempts."""
        stmt = (
            select(QuizAttempt, Quiz.topic)
            .join(Quiz, Quiz.id == QuizAttempt.quiz_id)
            .where(QuizAttempt.user_id == user_id, Quiz.user_id == user_id)
            .order_by(QuizAttempt.created_at.desc())
            .limit(limit)
        )
        rows = (await self._s.execute(stmt)).all()
        return [(attempt, topic) for attempt, topic in rows]

    async def get_recent_weak_topics(self, user_id: uuid.UUID, limit: int = 10) -> list[str]:
        stmt = (
            select(QuizAttempt)
            .where(QuizAttempt.user_id == user_id)
            .order_by(QuizAttempt.created_at.desc())
            .limit(limit)
        )
        attempts = (await self._s.execute(stmt)).scalars().all()
        weak_topics: list[str] = []
        for attempt in attempts:
            if isinstance(attempt.answers, dict) and "weak_topics" in attempt.answers:
                weak = attempt.answers.get("weak_topics")
                if isinstance(weak, list):
                    weak_topics.extend(str(topic) for topic in weak if topic)
            elif isinstance(attempt.answers, list):
                for item in attempt.answers:
                    if isinstance(item, dict) and not item.get("correct") and item.get("topic"):
                        weak_topics.append(str(item["topic"]))
        return list(dict.fromkeys(weak_topics))[:15]
