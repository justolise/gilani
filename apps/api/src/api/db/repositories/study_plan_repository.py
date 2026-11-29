"""Study Plan repository: persistence for study plans and scheduled items."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.db.models.learning import StudyPlan, StudyPlanItem


class StudyPlanRepository:
    """Repository for learning.{study_plans, study_plan_items}."""

    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def list_plans(
        self, user_id: uuid.UUID, *, limit: int = 50, offset: int = 0
    ) -> tuple[list[StudyPlan], int]:
        count_stmt = select(func.count()).select_from(StudyPlan).where(StudyPlan.user_id == user_id)
        total = (await self._s.execute(count_stmt)).scalar() or 0

        stmt = (
            select(StudyPlan)
            .where(StudyPlan.user_id == user_id)
            .order_by(StudyPlan.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        plans = list((await self._s.execute(stmt)).scalars().all())
        return plans, total

    async def get_plan(self, plan_id: uuid.UUID, user_id: uuid.UUID) -> StudyPlan | None:
        stmt = select(StudyPlan).where(
            StudyPlan.id == plan_id,
            StudyPlan.user_id == user_id,
        )
        return (await self._s.execute(stmt)).scalar_one_or_none()

    async def get_plan_items(self, plan_id: uuid.UUID, user_id: uuid.UUID) -> list[StudyPlanItem]:
        stmt = (
            select(StudyPlanItem)
            .where(
                StudyPlanItem.study_plan_id == plan_id,
                StudyPlanItem.user_id == user_id,
            )
            .order_by(StudyPlanItem.scheduled_date.asc(), StudyPlanItem.created_at.asc())
        )
        return list((await self._s.execute(stmt)).scalars().all())

    async def create_plan(
        self,
        *,
        user_id: uuid.UUID,
        goal: str,
        exam_date: date | None = None,
        plan_id: uuid.UUID | None = None,
    ) -> StudyPlan:
        plan = StudyPlan(
            id=plan_id or uuid.uuid4(),
            user_id=user_id,
            goal=goal,
            exam_date=exam_date,
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
        self._s.add(plan)
        await self._s.flush()
        return plan

    async def create_plan_items(
        self,
        *,
        plan_id: uuid.UUID,
        user_id: uuid.UUID,
        items: list[dict[str, Any]],
    ) -> list[StudyPlanItem]:
        created_items: list[StudyPlanItem] = []
        for it in items:
            raw_date = it.get("scheduled_date")
            scheduled_date = (
                date.fromisoformat(raw_date)
                if isinstance(raw_date, str)
                else (raw_date or date.today())
            )
            item = StudyPlanItem(
                id=uuid.UUID(it["id"])
                if "id" in it and isinstance(it["id"], str)
                else uuid.uuid4(),
                study_plan_id=plan_id,
                user_id=user_id,
                scheduled_date=scheduled_date,
                subject=str(it.get("subject", "General")),
                topic=str(it.get("topic", "Topic")),
                duration_minutes=int(it.get("duration_minutes", 30)),
                completed=bool(it.get("completed", False)),
                created_at=datetime.now(UTC),
                updated_at=datetime.now(UTC),
            )
            self._s.add(item)
            created_items.append(item)
        await self._s.flush()
        return created_items

    async def toggle_item(
        self,
        item_id: uuid.UUID,
        user_id: uuid.UUID,
        completed: bool | None = None,
    ) -> StudyPlanItem | None:
        stmt = select(StudyPlanItem).where(
            StudyPlanItem.id == item_id,
            StudyPlanItem.user_id == user_id,
        )
        item = (await self._s.execute(stmt)).scalar_one_or_none()
        if not item:
            return None
        item.completed = not item.completed if completed is None else completed
        item.updated_at = datetime.now(UTC)
        await self._s.flush()
        return item

    async def delete_plan(self, plan_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        plan = await self.get_plan(plan_id, user_id)
        if not plan:
            return False
        # Delete items first
        items = await self.get_plan_items(plan_id, user_id)
        for it in items:
            await self._s.delete(it)
        await self._s.delete(plan)
        await self._s.flush()
        return True
