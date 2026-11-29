"""
Universal Search Service for GilaniAI.
Performs scoped, tenant-isolated full searches across:
  - Threads (conversations)
  - Messages
  - Knowledge notes
  - Quizzes
  - Study plans and scheduled items
Filters supported: keyword (q), subject, curriculum, scope.
"""

from __future__ import annotations

import uuid

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.db.models.knowledge import Note
from api.db.models.learning import Conversation, Message, Quiz, StudyPlan, StudyPlanItem
from api.schemas.search import (
    SearchResponse,
    SearchResultMessage,
    SearchResultNote,
    SearchResultPlan,
    SearchResultPlanItem,
    SearchResultQuiz,
    SearchResultThread,
)


class SearchService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def search(
        self,
        *,
        user_id: uuid.UUID,
        q: str | None = None,
        subject: str | None = None,
        curriculum: str | None = None,
        scope: str = "all",
        limit: int = 20,
    ) -> SearchResponse:
        """
        Execute unified search strictly scoped to user_id.
        """
        keyword = q.strip() if q else ""
        subj = subject.strip() if subject else ""
        curr = curriculum.strip() if curriculum else ""

        threads_res: list[SearchResultThread] = []
        messages_res: list[SearchResultMessage] = []
        notes_res: list[SearchResultNote] = []
        quizzes_res: list[SearchResultQuiz] = []
        plans_res: list[SearchResultPlan] = []

        # ── 1. Threads ────────────────────────────────────────────────────────
        if scope in ("all", "threads"):
            t_stmt = select(Conversation).where(Conversation.user_id == user_id)
            if keyword:
                t_stmt = t_stmt.where(
                    or_(
                        Conversation.title.ilike(f"%{keyword}%"),
                        Conversation.subject.ilike(f"%{keyword}%"),
                    )
                )
            if subj:
                t_stmt = t_stmt.where(Conversation.subject.ilike(f"%{subj}%"))
            if curr:
                t_stmt = t_stmt.where(Conversation.curriculum == curr)

            t_stmt = t_stmt.order_by(Conversation.updated_at.desc()).limit(limit)
            convos = (await self._session.execute(t_stmt)).scalars().all()
            for c in convos:
                threads_res.append(
                    SearchResultThread(
                        id=c.id,
                        title=c.title,
                        subject=c.subject,
                        curriculum=c.curriculum,
                        created_at=c.created_at,
                        updated_at=c.updated_at,
                    )
                )

        # ── 2. Messages ───────────────────────────────────────────────────────
        if scope in ("all", "messages") and keyword:
            m_stmt = (
                select(Message, Conversation.title)
                .join(Conversation, Message.conversation_id == Conversation.id)
                .where(
                    Conversation.user_id == user_id,
                    Message.content.ilike(f"%{keyword}%"),
                )
            )
            if subj:
                m_stmt = m_stmt.where(Conversation.subject.ilike(f"%{subj}%"))
            if curr:
                m_stmt = m_stmt.where(Conversation.curriculum == curr)

            m_stmt = m_stmt.order_by(Message.created_at.desc()).limit(limit)
            rows = (await self._session.execute(m_stmt)).all()
            for msg, c_title in rows:
                messages_res.append(
                    SearchResultMessage(
                        id=msg.id,
                        conversation_id=msg.conversation_id,
                        conversation_title=c_title,
                        role=msg.role,
                        content=msg.content,
                        created_at=msg.created_at,
                    )
                )

        # ── 3. Notes ──────────────────────────────────────────────────────────
        if scope in ("all", "notes"):
            n_stmt = select(Note).where(Note.user_id == user_id)
            if keyword:
                n_stmt = n_stmt.where(
                    or_(
                        Note.title.ilike(f"%{keyword}%"),
                        Note.summary.ilike(f"%{keyword}%"),
                    )
                )
            n_stmt = n_stmt.order_by(Note.created_at.desc()).limit(limit)
            notes = (await self._session.execute(n_stmt)).scalars().all()
            for n in notes:
                notes_res.append(
                    SearchResultNote(
                        id=n.id,
                        title=n.title,
                        summary=n.summary,
                        status=n.status,
                        created_at=n.created_at,
                    )
                )

        # ── 4. Quizzes ────────────────────────────────────────────────────────
        if scope in ("all", "quizzes"):
            q_stmt = select(Quiz).where(Quiz.user_id == user_id)
            if keyword:
                q_stmt = q_stmt.where(Quiz.topic.ilike(f"%{keyword}%"))
            if subj:
                q_stmt = q_stmt.where(Quiz.topic.ilike(f"%{subj}%"))

            q_stmt = q_stmt.order_by(Quiz.created_at.desc()).limit(limit)
            quizzes = (await self._session.execute(q_stmt)).scalars().all()
            for qz in quizzes:
                quizzes_res.append(
                    SearchResultQuiz(
                        id=qz.id,
                        topic=qz.topic,
                        difficulty=qz.difficulty,
                        question_count=len(qz.questions) if qz.questions else 0,
                        created_at=qz.created_at,
                    )
                )

        # ── 5. Study Plans ────────────────────────────────────────────────────
        if scope in ("all", "plans"):
            p_stmt = select(StudyPlan).where(StudyPlan.user_id == user_id)
            if keyword:
                p_stmt = p_stmt.where(StudyPlan.goal.ilike(f"%{keyword}%"))

            p_stmt = p_stmt.order_by(StudyPlan.created_at.desc()).limit(limit)
            plans = list((await self._session.execute(p_stmt)).scalars().all())

            # Also check matching items
            plan_ids = [p.id for p in plans]
            items_stmt = select(StudyPlanItem).where(StudyPlanItem.user_id == user_id)
            if subj:
                items_stmt = items_stmt.where(StudyPlanItem.subject.ilike(f"%{subj}%"))
            if keyword:
                items_stmt = items_stmt.where(
                    or_(
                        StudyPlanItem.topic.ilike(f"%{keyword}%"),
                        StudyPlanItem.subject.ilike(f"%{keyword}%"),
                    )
                )
            items = list((await self._session.execute(items_stmt)).scalars().all())

            # Group items by plan
            items_by_plan: dict[uuid.UUID, list[SearchResultPlanItem]] = {}
            for itm in items:
                items_by_plan.setdefault(itm.study_plan_id, []).append(
                    SearchResultPlanItem(
                        id=itm.id,
                        subject=itm.subject,
                        topic=itm.topic,
                        duration_minutes=itm.duration_minutes,
                        completed=itm.completed,
                        scheduled_date=itm.scheduled_date,
                    )
                )

            # If user filtered by subject or keyword matched item, bring in matching plans
            extra_plan_ids = [
                pid for pid in items_by_plan if pid not in plan_ids
            ]
            if extra_plan_ids:
                extra_plans = list(
                    (
                        await self._session.execute(
                            select(StudyPlan).where(StudyPlan.id.in_(extra_plan_ids))
                        )
                    )
                    .scalars()
                    .all()
                )
                plans.extend(extra_plans)

            for p in plans:
                plans_res.append(
                    SearchResultPlan(
                        id=p.id,
                        goal=p.goal,
                        exam_date=p.exam_date,
                        matching_items=items_by_plan.get(p.id, []),
                        created_at=p.created_at,
                    )
                )

        total = (
            len(threads_res)
            + len(messages_res)
            + len(notes_res)
            + len(quizzes_res)
            + len(plans_res)
        )

        return SearchResponse(
            query=keyword or None,
            subject=subj or None,
            curriculum=curr or None,
            threads=threads_res,
            messages=messages_res,
            notes=notes_res,
            quizzes=quizzes_res,
            plans=plans_res,
            total_results=total,
        )
