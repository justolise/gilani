"""Learning-domain repository: threads, messages, feedback, escalations."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import and_, delete, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from api.db.models.learning import (
    Conversation,
    Escalation,
    Message,
    MessageFeedback,
)


class LearningRepository:
    """
    Repository for learning.{conversations, messages, message_feedback, escalations}.
    Never commits — services own transaction boundaries.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._s = session
        self._message_cache: dict[uuid.UUID, Message] = {}

    # ------------------------------------------------------------------ #
    # Threads / Conversations
    # ------------------------------------------------------------------ #

    async def list_threads(
        self, user_id: uuid.UUID, *, limit: int = 50, offset: int = 0
    ) -> list[Conversation]:
        stmt = (
            select(Conversation)
            .where(Conversation.user_id == user_id)
            .order_by(Conversation.updated_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list((await self._s.execute(stmt)).scalars().all())

    async def count_threads(self, user_id: uuid.UUID) -> int:
        from sqlalchemy import func

        stmt = select(func.count(Conversation.id)).where(Conversation.user_id == user_id)
        return (await self._s.execute(stmt)).scalar() or 0

    async def get_thread(self, thread_id: uuid.UUID, user_id: uuid.UUID) -> Conversation | None:
        stmt = select(Conversation).where(
            Conversation.id == thread_id,
            Conversation.user_id == user_id,
        )
        return (await self._s.execute(stmt)).scalar_one_or_none()

    async def create_thread(
        self,
        user_id: uuid.UUID,
        *,
        thread_id: uuid.UUID | None = None,
        title: str | None = None,
        subject: str | None = None,
        curriculum: str | None = None,
    ) -> Conversation:
        now = datetime.now(UTC)
        tid = thread_id or uuid.uuid4()
        stmt = (
            pg_insert(Conversation)
            .values(
                id=tid,
                user_id=user_id,
                title=title,
                subject=subject,
                curriculum=curriculum,
                created_at=now,
                updated_at=now,
            )
            .on_conflict_do_nothing(index_elements=[Conversation.id])
            .returning(Conversation)
        )
        result = (await self._s.execute(stmt)).scalar_one_or_none()
        if result is None:
            # Race: thread already created, fetch it
            return await self.get_thread(tid, user_id)  # type: ignore[return-value]
        return result

    async def update_thread_title(
        self, thread_id: uuid.UUID, user_id: uuid.UUID, title: str
    ) -> None:
        stmt = (
            update(Conversation)
            .where(Conversation.id == thread_id, Conversation.user_id == user_id)
            .values(title=title, updated_at=datetime.now(UTC))
        )
        await self._s.execute(stmt)

    async def delete_thread(self, thread_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        thread = await self.get_thread(thread_id, user_id)
        if thread is None:
            return False
        await self._s.delete(thread)
        return True

    # ------------------------------------------------------------------ #
    # Messages
    # ------------------------------------------------------------------ #

    async def list_messages(
        self,
        thread_id: uuid.UUID,
        *,
        limit: int = 100,
        offset: int = 0,
        before_id: uuid.UUID | None = None,
    ) -> list[Message]:
        """Return the newest page first, with each page in chronological order.

        A stable before_id cursor is preferred for older-page loading because
        offset pagination can skip rows when new messages arrive between pages.
        Offset remains available for existing clients.
        """
        filters = [Message.conversation_id == thread_id]
        if before_id is not None:
            cursor = await self.get_message(before_id)
            if cursor is None or cursor.conversation_id != thread_id:
                return []
            filters.append(
                or_(
                    Message.created_at < cursor.created_at,
                    and_(
                        Message.created_at == cursor.created_at,
                        Message.id < cursor.id,
                    ),
                )
            )
            offset = 0

        stmt = (
            select(Message)
            .where(*filters)
            .order_by(Message.created_at.desc(), Message.id.desc())
            .limit(limit)
            .offset(offset)
        )
        newest_first = list((await self._s.execute(stmt)).scalars().all())
        return list(reversed(newest_first))

    async def list_feedback_ratings(
        self, user_id: uuid.UUID, message_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, int]:
        """Return only the authenticated user's feedback for the supplied messages."""
        if not message_ids:
            return {}
        stmt = select(MessageFeedback.message_id, MessageFeedback.rating).where(
            MessageFeedback.user_id == user_id,
            MessageFeedback.message_id.in_(message_ids),
        )
        rows = (await self._s.execute(stmt)).all()
        return {message_id: rating for message_id, rating in rows}

    async def count_messages(self, thread_id: uuid.UUID) -> int:
        from sqlalchemy import func

        stmt = select(func.count(Message.id)).where(Message.conversation_id == thread_id)
        return (await self._s.execute(stmt)).scalar() or 0

    async def get_message(self, message_id: uuid.UUID) -> Message | None:
        return (
            await self._s.execute(select(Message).where(Message.id == message_id))
        ).scalar_one_or_none()

    async def get_last_message(self, thread_id: uuid.UUID) -> Message | None:
        stmt = (
            select(Message)
            .where(Message.conversation_id == thread_id)
            .order_by(Message.created_at.desc())
            .limit(1)
        )
        return (await self._s.execute(stmt)).scalar_one_or_none()

    async def get_last_user_message(self, thread_id: uuid.UUID) -> Message | None:
        """Return the newest persisted user turn, independent of assistant/tool records."""
        stmt = (
            select(Message)
            .where(
                Message.conversation_id == thread_id,
                Message.role == "user",
            )
            .order_by(Message.created_at.desc())
            .limit(1)
        )
        return (await self._s.execute(stmt)).scalar_one_or_none()

    async def list_recent_messages(
        self, thread_id: uuid.UUID, *, limit: int = 100
    ) -> list[Message]:
        """Load the newest messages while returning them in chronological order."""
        stmt = (
            select(Message)
            .where(Message.conversation_id == thread_id)
            .order_by(Message.created_at.desc())
            .limit(limit)
        )
        rows = list((await self._s.execute(stmt)).scalars().all())
        rows.reverse()
        return rows

    async def insert_message(
        self,
        *,
        thread_id: uuid.UUID,
        user_id: uuid.UUID,
        role: str,
        content: str,
        parts: list[dict[str, Any]] | None = None,
        status: str = "complete",
        usage: dict[str, Any] | None = None,
    ) -> Message:
        msg = Message(
            id=uuid.uuid4(),
            conversation_id=thread_id,
            user_id=user_id,
            role=role,
            content=content,
            parts=parts or [{"type": "text", "text": content}],
            status=status,
            usage=usage,
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
        self._s.add(msg)
        await self._s.flush()
        self._message_cache[msg.id] = msg
        return msg

    def evict_message(self, message_id: uuid.UUID) -> None:
        """Drop cached ORM state before a transaction rollback expires it."""
        self._message_cache.pop(message_id, None)

    async def update_message_state(
        self,
        message_id: uuid.UUID | Message,
        *,
        content: str,
        status: str,
        usage: dict[str, Any] | None = None,
    ) -> Message | None:
        """Update a streamed assistant message without creating a duplicate row."""
        if isinstance(message_id, Message):
            msg = message_id
        else:
            msg = self._message_cache.get(message_id)
            if msg is None:
                msg = await self.get_message(message_id)
        if msg is None:
            return None
        msg.content = content
        msg.parts = [{"type": "text", "text": content}]
        msg.status = status
        if usage is not None:
            msg.usage = usage
        msg.updated_at = datetime.now(UTC)
        await self._s.flush()
        return msg

    async def delete_message(self, message_id: uuid.UUID) -> bool:
        msg = await self.get_message(message_id)
        if msg is None:
            return False
        await self._s.delete(msg)
        self._message_cache.pop(message_id, None)
        return True

    async def edit_message_and_truncate_subsequent(
        self,
        thread_id: uuid.UUID,
        message_id: uuid.UUID,
        new_content: str,
    ) -> tuple[Message | None, int]:
        """
        Updates the content of a user message and deletes all subsequent messages
        in the conversation to branch a clean retry.
        """
        msg = await self.get_message(message_id)
        if msg is None or msg.conversation_id != thread_id:
            return None, 0

        # Update target message content and parts
        msg.content = new_content
        msg.parts = [{"type": "text", "text": new_content}]

        # Delete all subsequent messages in this conversation if created_at exists
        if msg.created_at is not None:
            del_stmt = delete(Message).where(
                Message.conversation_id == thread_id,
                Message.created_at > msg.created_at,
            )
            del_res = await self._s.execute(del_stmt)
            deleted_count = del_res.rowcount or 0  # type: ignore[attr-defined]
        else:
            deleted_count = 0

        await self._s.flush()
        return msg, deleted_count

    # ------------------------------------------------------------------ #
    # Message Feedback
    # ------------------------------------------------------------------ #

    async def upsert_feedback(
        self,
        *,
        message_id: uuid.UUID,
        user_id: uuid.UUID,
        rating: int,
        comment: str | None = None,
    ) -> MessageFeedback:
        stmt = (
            pg_insert(MessageFeedback)
            .values(
                id=uuid.uuid4(),
                message_id=message_id,
                user_id=user_id,
                rating=rating,
                comment=comment,
                created_at=datetime.now(UTC),
                updated_at=datetime.now(UTC),
            )
            .on_conflict_do_update(
                index_elements=[MessageFeedback.message_id, MessageFeedback.user_id],
                set_={"rating": rating, "comment": comment, "updated_at": datetime.now(UTC)},
            )
            .returning(MessageFeedback)
        )
        return (await self._s.execute(stmt)).scalar_one()

    # ------------------------------------------------------------------ #
    # Escalations
    # ------------------------------------------------------------------ #

    async def get_open_escalation(self, thread_id: uuid.UUID) -> Escalation | None:
        stmt = select(Escalation).where(
            Escalation.conversation_id == thread_id,
            Escalation.status.in_(["open", "in_review"]),
        )
        return (await self._s.execute(stmt)).scalar_one_or_none()

    async def create_escalation(
        self,
        *,
        thread_id: uuid.UUID,
        user_id: uuid.UUID,
        reason: str | None = None,
        reviewer_id: uuid.UUID | None = None,
    ) -> Escalation:
        esc = Escalation(
            id=uuid.uuid4(),
            conversation_id=thread_id,
            user_id=user_id,
            reason=reason,
            reviewer_id=reviewer_id,
            status="open",
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
        self._s.add(esc)
        await self._s.flush()
        return esc

    async def list_escalations_for_teacher(
        self,
        teacher_id: uuid.UUID,
        *,
        status_filter: str | None = None,
        limit: int = 50,
        offset: int = 0,
        include_assigned_to_others: bool = False,
    ) -> list[Escalation]:
        stmt = select(Escalation)
        if not include_assigned_to_others:
            # Teachers only see escalations explicitly assigned to them.
            # Unassigned work is visible to admins, who can route it deliberately.
            stmt = stmt.where(Escalation.reviewer_id == teacher_id)
        if status_filter == "pending":
            stmt = stmt.where(Escalation.status == "open")
        elif status_filter == "reviewed":
            stmt = stmt.where(Escalation.status.in_(["resolved", "closed"]))
        elif status_filter:
            stmt = stmt.where(Escalation.status == status_filter)
        stmt = stmt.order_by(Escalation.created_at.desc()).limit(limit).offset(offset)
        return list((await self._s.execute(stmt)).scalars().all())

    async def list_escalations_for_student(
        self,
        student_id: uuid.UUID,
        *,
        status_filter: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Escalation], int]:
        from sqlalchemy import func

        filters = [Escalation.user_id == student_id]
        if status_filter == "pending":
            filters.append(Escalation.status.in_(["open", "in_review"]))
        elif status_filter == "reviewed":
            filters.append(Escalation.status.in_(["resolved", "closed"]))
        elif status_filter:
            filters.append(Escalation.status == status_filter)

        count_stmt = select(func.count()).select_from(Escalation).where(*filters)
        total = (await self._s.execute(count_stmt)).scalar_one()
        stmt = (
            select(Escalation)
            .where(*filters)
            .order_by(Escalation.created_at.desc())
            .limit(min(max(limit, 1), 100))
            .offset(max(offset, 0))
        )
        return list((await self._s.execute(stmt)).scalars().all()), total

    async def get_escalation_by_id(self, escalation_id: uuid.UUID) -> Escalation | None:
        stmt = select(Escalation).where(Escalation.id == escalation_id)
        return (await self._s.execute(stmt)).scalar_one_or_none()

    async def claim_escalation_for_review(
        self,
        escalation_id: uuid.UUID,
        *,
        reviewer_id: uuid.UUID,
        status: str,
        can_take_over: bool = False,
    ) -> Escalation | None:
        """Atomically update an escalation assigned to this reviewer (or admin takeover)."""
        predicates = [
            Escalation.id == escalation_id,
            Escalation.status.in_(["open", "in_review"]),
        ]
        if not can_take_over:
            predicates.append(Escalation.reviewer_id == reviewer_id)
        stmt = (
            update(Escalation)
            .where(*predicates)
            .values(
                status=status,
                reviewer_id=reviewer_id,
                updated_at=datetime.now(UTC),
                resolved_at=(datetime.now(UTC) if status in ("resolved", "closed") else None),
            )
            .returning(Escalation)
        )
        return (await self._s.execute(stmt)).scalar_one_or_none()

    async def update_escalation_status(
        self,
        escalation: Escalation,
        *,
        status: str,
        reviewer_id: uuid.UUID,
    ) -> Escalation:
        escalation.status = status
        escalation.reviewer_id = reviewer_id
        escalation.updated_at = datetime.now(UTC)
        if status in ("resolved", "closed"):
            escalation.resolved_at = datetime.now(UTC)
        await self._s.flush()
        return escalation
