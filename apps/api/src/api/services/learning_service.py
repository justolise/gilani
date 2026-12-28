"""
LearningService — domain service for all learning operations.

Owns transaction boundaries for thread management, message persistence,
feedback recording, and escalation creation.  The SSE streaming pipeline
is handled separately in api/api/v1/chat.py (FastAPI StreamingResponse).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.provisioning import AuthenticatedPrincipal
from api.core.errors import ConflictError, ForbiddenError, NotFoundError, request_id_ctx
from api.db.models.audit import AuditLog
from api.db.models.commerce import OutboxEvent
from api.db.models.communications import Notification
from api.db.models.identity import User, UserProfile, UserRole
from api.db.repositories.learning_repository import LearningRepository
from api.schemas.learning import (
    CreateThreadRequest,
    EditMessageRequest,
    EditMessageResponse,
    EscalationRequest,
    EscalationResponse,
    FeedbackRequest,
    FeedbackResponse,
    GenerateTitleRequest,
    GenerateTitleResponse,
    MessageListResponse,
    MessageResponse,
    ThreadListResponse,
    ThreadResponse,
    UpdateThreadRequest,
)
from api.services.teacher_scope import ensure_teacher_student_scope


class LearningService:
    """Domain service for the learning vertical (threads, messages, feedback, escalations)."""

    def __init__(self, session: AsyncSession) -> None:
        self._s = session
        self._repo = LearningRepository(session)

    # ------------------------------------------------------------------ #
    # Threads
    # ------------------------------------------------------------------ #

    async def list_threads(
        self, principal: AuthenticatedPrincipal, *, limit: int = 50, offset: int = 0
    ) -> ThreadListResponse:
        threads = await self._repo.list_threads(principal.user_id, limit=limit, offset=offset)
        total = await self._repo.count_threads(principal.user_id)
        return ThreadListResponse(
            threads=[ThreadResponse.model_validate(t) for t in threads],
            total=total,
        )

    async def get_thread(
        self, principal: AuthenticatedPrincipal, thread_id: uuid.UUID
    ) -> ThreadResponse:
        thread = await self._repo.get_thread(thread_id, principal.user_id)
        if thread is None:
            raise NotFoundError(f"Thread {thread_id} not found.")
        return ThreadResponse.model_validate(thread)

    async def create_thread(
        self, principal: AuthenticatedPrincipal, payload: CreateThreadRequest
    ) -> ThreadResponse:
        thread = await self._repo.create_thread(
            principal.user_id,
            title=payload.title,
            subject=payload.subject,
            curriculum=payload.curriculum,
        )
        await self._s.commit()
        return ThreadResponse.model_validate(thread)

    async def update_thread(
        self,
        principal: AuthenticatedPrincipal,
        thread_id: uuid.UUID,
        payload: UpdateThreadRequest,
    ) -> ThreadResponse:
        thread = await self._repo.get_thread(thread_id, principal.user_id)
        if thread is None:
            raise NotFoundError(f"Thread {thread_id} not found.")
        await self._repo.update_thread_title(thread_id, principal.user_id, payload.title)
        await self._s.commit()
        updated = await self._repo.get_thread(thread_id, principal.user_id)
        return ThreadResponse.model_validate(updated)

    async def generate_and_update_title(
        self,
        principal: AuthenticatedPrincipal,
        thread_id: uuid.UUID,
        payload: GenerateTitleRequest | None = None,
    ) -> GenerateTitleResponse:
        thread = await self._repo.get_thread(thread_id, principal.user_id)
        if thread is None:
            raise NotFoundError(f"Thread {thread_id} not found.")

        # Determine seed text: provided in payload or first user message in thread
        seed_text = payload.text if payload and payload.text else None
        if not seed_text:
            total_messages = await self._repo.count_messages(thread_id)
            oldest_offset = max(total_messages - 5, 0)
            msgs = await self._repo.list_messages(
                thread_id,
                limit=5,
                offset=oldest_offset,
            )
            first_user = next((m.content for m in msgs if m.role == "user"), "")
            seed_text = first_user or thread.title or "Study Session"

        from api.ai.title_generator import generate_thread_title

        new_title = await generate_thread_title(seed_text)
        await self._repo.update_thread_title(thread_id, principal.user_id, new_title)
        await self._s.commit()
        return GenerateTitleResponse(thread_id=thread_id, title=new_title)

    async def delete_thread(self, principal: AuthenticatedPrincipal, thread_id: uuid.UUID) -> None:
        deleted = await self._repo.delete_thread(thread_id, principal.user_id)
        if not deleted:
            raise NotFoundError(f"Thread {thread_id} not found.")
        self._s.add(
            AuditLog(
                id=uuid.uuid4(),
                actor_id=principal.user_id,
                action="thread.deleted",
                subject_id=thread_id,
                request_id=request_id_ctx.get() or None,
                metadata_={"thread_id": str(thread_id)},
                created_at=datetime.now(UTC),
            )
        )
        await self._s.commit()

    # ------------------------------------------------------------------ #
    # Messages
    # ------------------------------------------------------------------ #

    async def list_messages(
        self,
        principal: AuthenticatedPrincipal,
        thread_id: uuid.UUID,
        *,
        limit: int = 100,
        offset: int = 0,
        before_id: uuid.UUID | None = None,
    ) -> MessageListResponse:
        # Verify ownership
        thread = await self._repo.get_thread(thread_id, principal.user_id)
        if thread is None:
            raise NotFoundError(f"Thread {thread_id} not found.")
        messages = await self._repo.list_messages(
            thread_id,
            limit=limit,
            offset=offset,
            before_id=before_id,
        )
        feedback_ratings = await self._repo.list_feedback_ratings(
            principal.user_id, [message.id for message in messages]
        )
        total = await self._repo.count_messages(thread_id)
        return MessageListResponse(
            messages=[
                MessageResponse.model_validate(message).model_copy(
                    update={"feedback_rating": feedback_ratings.get(message.id)}
                )
                for message in messages
            ],
            total=total,
        )

    async def delete_message(
        self,
        principal: AuthenticatedPrincipal,
        thread_id: uuid.UUID,
        message_id: uuid.UUID,
    ) -> None:
        thread = await self._repo.get_thread(thread_id, principal.user_id)
        if thread is None:
            raise NotFoundError(f"Thread {thread_id} not found.")

        msg = await self._repo.get_message(message_id)
        if msg is None or msg.conversation_id != thread_id:
            raise NotFoundError(f"Message {message_id} not found in thread {thread_id}.")

        await self._repo.delete_message(message_id)
        await self._s.commit()

    async def edit_message(
        self,
        principal: AuthenticatedPrincipal,
        thread_id: uuid.UUID,
        message_id: uuid.UUID,
        payload: EditMessageRequest,
    ) -> EditMessageResponse:
        thread = await self._repo.get_thread(thread_id, principal.user_id)
        if thread is None:
            raise NotFoundError(f"Thread {thread_id} not found.")

        msg = await self._repo.get_message(message_id)
        if msg is None or msg.conversation_id != thread_id:
            raise NotFoundError(f"Message {message_id} not found in thread {thread_id}.")
        if msg.role != "user":
            raise ForbiddenError("Only user messages can be edited.")

        edited_msg, del_count = await self._repo.edit_message_and_truncate_subsequent(
            thread_id=thread_id,
            message_id=message_id,
            new_content=payload.content,
        )
        await self._s.commit()
        return EditMessageResponse(
            edited_message=MessageResponse.model_validate(edited_msg),
            deleted_subsequent_count=del_count,
        )

    # ------------------------------------------------------------------ #
    # Feedback
    # ------------------------------------------------------------------ #

    async def submit_feedback(
        self,
        principal: AuthenticatedPrincipal,
        thread_id: uuid.UUID,
        message_id: uuid.UUID,
        payload: FeedbackRequest,
    ) -> FeedbackResponse:
        # Confirm thread ownership
        thread = await self._repo.get_thread(thread_id, principal.user_id)
        if thread is None:
            raise NotFoundError(f"Thread {thread_id} not found.")

        # Confirm message belongs to this thread
        msg = await self._repo.get_message(message_id)
        if msg is None or msg.conversation_id != thread_id:
            raise NotFoundError(f"Message {message_id} not found in thread {thread_id}.")
        if msg.role != "assistant":
            raise ForbiddenError("Feedback may only be submitted for assistant messages.")

        feedback = await self._repo.upsert_feedback(
            message_id=message_id,
            user_id=principal.user_id,
            rating=payload.rating,
            comment=payload.comment,
        )
        self._s.add(
            AuditLog(
                id=uuid.uuid4(),
                actor_id=principal.user_id,
                action="message.feedback",
                subject_id=message_id,
                request_id=request_id_ctx.get() or None,
                metadata_={"rating": payload.rating, "thread_id": str(thread_id)},
                created_at=datetime.now(UTC),
            )
        )
        await self._s.commit()
        return FeedbackResponse.model_validate(feedback)

    # ------------------------------------------------------------------ #
    # Escalations
    # ------------------------------------------------------------------ #

    async def create_escalation(
        self,
        principal: AuthenticatedPrincipal,
        thread_id: uuid.UUID,
        payload: EscalationRequest,
    ) -> EscalationResponse:
        if "student" not in principal.roles:
            raise ForbiddenError("Only student accounts can create teacher-review escalations.")

        thread = await self._repo.get_thread(thread_id, principal.user_id)
        if thread is None:
            raise NotFoundError(f"Thread {thread_id} not found.")

        existing = await self._repo.get_open_escalation(thread_id)
        if existing is not None:
            return EscalationResponse(
                id=existing.id,
                conversation_id=existing.conversation_id,
                status=existing.status,
                reason=existing.reason,
                reviewer_id=existing.reviewer_id,
                created_at=existing.created_at,
                already_open=True,
            )

        reviewer_id = payload.reviewer_id
        if reviewer_id and reviewer_id == principal.user_id:
            raise ConflictError("Cannot assign an escalation to yourself.")
        if reviewer_id:
            await ensure_teacher_student_scope(
                self._s,
                teacher_id=reviewer_id,
                student_id=principal.user_id,
            )

        esc = await self._repo.create_escalation(
            thread_id=thread_id,
            user_id=principal.user_id,
            reason=payload.reason,
            reviewer_id=reviewer_id,
        )
        self._s.add(
            AuditLog(
                id=uuid.uuid4(),
                actor_id=principal.user_id,
                action="escalation.created",
                subject_id=esc.id,
                request_id=request_id_ctx.get() or None,
                metadata_={
                    "thread_id": str(thread_id),
                    "reviewer_id": str(reviewer_id) if reviewer_id else None,
                },
                created_at=datetime.now(UTC),
            )
        )

        # Assigned reviewers are notified directly; unassigned escalations are admin-only.
        try:
            student_profile = (
                await self._s.execute(
                    select(UserProfile.display_name).where(UserProfile.user_id == principal.user_id)
                )
            ).scalar_one_or_none()
            student_name = student_profile or principal.email or "A student"
            thread_title = getattr(thread, "title", None) or "Study Session"

            if reviewer_id:
                recipient_stmt = select(User).where(
                    User.id == reviewer_id,
                    User.status == "active",
                )
            else:
                recipient_stmt = (
                    select(User)
                    .join(UserRole, UserRole.user_id == User.id)
                    .where(
                        UserRole.role_key == "admin",
                        UserRole.revoked_at.is_(None),
                        User.status == "active",
                        User.id != principal.user_id,
                    )
                    .distinct()
                )
            recipients = list((await self._s.execute(recipient_stmt)).scalars().all())
            reason_preview = f" — {payload.reason[:100]}" if payload.reason else ""
            for recipient in recipients:
                self._s.add(
                    Notification(
                        id=uuid.uuid4(),
                        user_id=recipient.id,
                        student_id=principal.user_id,
                        title="New Student Escalation",
                        body=(
                            f'{student_name} escalated "{thread_title}" for review{reason_preview}.'
                        ),
                        type="escalation",
                        link="/teacher/escalations",
                        read=False,
                        created_at=datetime.now(UTC),
                    )
                )
                if recipient.email:
                    rec_profile = (
                        await self._s.execute(
                            select(UserProfile.display_name).where(
                                UserProfile.user_id == recipient.id
                            )
                        )
                    ).scalar_one_or_none()
                    self._s.add(
                        OutboxEvent(
                            id=uuid.uuid4(),
                            event_type="learning.escalation_created",
                            payload={
                                "email": recipient.email,
                                "teacher_id": str(recipient.id),
                                "student_id": str(principal.user_id),
                                "recipient_name": rec_profile or "Teacher",
                                "student_name": student_name,
                                "conversation_title": thread_title,
                                "reason": payload.reason,
                            },
                            status="pending",
                        )
                    )
        except Exception:
            pass

        await self._s.commit()
        return EscalationResponse.model_validate(esc)
