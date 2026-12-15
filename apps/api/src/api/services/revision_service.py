"""Spaced-repetition scheduling driven by server-graded quiz attempts."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession


def is_review_due(next_review_at: datetime | None, now: datetime) -> bool:
    return next_review_at is None or next_review_at <= now


def next_review_interval(repetitions: int, accuracy: float) -> tuple[int, int]:
    """Return the next interval and successful-review count.

    A result below 70% resets the topic to a one-day interval. Successful
    reviews advance through 1, 3, 7, 14 and 30 days.
    """
    interval_steps_days = (1, 3, 7, 14, 30)
    if accuracy < 70:
        return 1, 0
    next_repetition = max(0, repetitions) + 1
    interval_index = min(next_repetition - 1, len(interval_steps_days) - 1)
    interval = interval_steps_days[interval_index]
    return interval, next_repetition


class RevisionService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def record_attempt(
        self, user_id: uuid.UUID, evaluated_answers: list[dict[str, Any]]
    ) -> None:
        """Update each topic's schedule using server-evaluated answers only."""
        from api.db.models.learning import RevisionSchedule

        topic_results: dict[str, dict[str, int | str]] = {}
        for answer in evaluated_answers:
            if not isinstance(answer, dict):
                continue
            topic = str(answer.get("topic") or "").strip()
            if not topic:
                continue
            key = topic.casefold()
            stats = topic_results.setdefault(key, {"topic": topic, "answered": 0, "correct": 0})
            stats["answered"] = int(stats["answered"]) + 1
            stats["correct"] = int(stats["correct"]) + int(answer.get("correct") is True)

        now = datetime.now(UTC)
        for key, stats in topic_results.items():
            answered = int(stats["answered"])
            if answered == 0:
                continue
            accuracy = round(int(stats["correct"]) / answered * 100, 1)
            existing = await self._session.scalar(
                select(RevisionSchedule).where(
                    RevisionSchedule.user_id == user_id,
                    RevisionSchedule.topic_key == key,
                )
            )
            if existing and not is_review_due(existing.next_review_at, now):
                continue
            interval, repetitions = next_review_interval(
                existing.repetitions if existing else 0, accuracy
            )
            values = {
                "topic": str(stats["topic"]),
                "interval_days": interval,
                "repetitions": repetitions,
                "last_accuracy": accuracy,
                "last_reviewed_at": now,
                "next_review_at": now + timedelta(days=interval),
                "updated_at": now,
            }
            statement = insert(RevisionSchedule).values(
                id=uuid.uuid4(), user_id=user_id, topic_key=key, created_at=now, **values
            )
            statement = statement.on_conflict_do_update(
                index_elements=["user_id", "topic_key"], set_=values
            )
            await self._session.execute(statement)

    async def get_schedule(self, user_id: uuid.UUID, *, limit: int = 20) -> dict[str, Any]:
        from api.db.models.learning import RevisionSchedule

        now = datetime.now(UTC)
        due_count = await self._session.scalar(
            select(func.count())
            .select_from(RevisionSchedule)
            .where(
                RevisionSchedule.user_id == user_id,
                RevisionSchedule.next_review_at <= now,
            )
        )
        rows = (
            (
                await self._session.execute(
                    select(RevisionSchedule)
                    .where(RevisionSchedule.user_id == user_id)
                    .order_by(RevisionSchedule.next_review_at.asc())
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )
        return {
            "due_count": int(due_count or 0),
            "items": [
                {
                    "id": row.id,
                    "topic": row.topic,
                    "interval_days": row.interval_days,
                    "repetitions": row.repetitions,
                    "last_accuracy": row.last_accuracy,
                    "last_reviewed_at": row.last_reviewed_at,
                    "next_review_at": row.next_review_at,
                    "is_due": row.next_review_at <= now,
                }
                for row in rows
            ],
        }
