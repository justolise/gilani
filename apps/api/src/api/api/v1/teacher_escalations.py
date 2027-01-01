"""Teacher escalations API endpoints: list assigned escalations, review and resolve."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.dependencies import get_current_principal, require_roles
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.dependencies import get_db
from api.core.errors import BadRequestError, ConflictError, NotFoundError
from api.db.models.audit import AuditLog
from api.db.models.commerce import OutboxEvent
from api.db.models.communications import Notification
from api.db.models.learning import Message
from api.db.repositories.identity_repository import IdentityRepository
from api.db.repositories.learning_repository import LearningRepository
from api.jobs.tasks.outbox_worker import dispatch_outbox_in_background
from api.schemas.learning import (
    MessageListResponse,
    MessageResponse,
    ReviewEscalationRequest,
    StudentEscalationItemResponse,
    StudentEscalationListResponse,
    TeacherEscalationItemResponse,
    TeacherLookupResponse,
)
from api.services.teacher_scope import (
    ensure_teacher_student_scope,
    get_authorized_teacher_student_ids,
)

router = APIRouter(prefix="/teacher", tags=["teacher"])
student_router = APIRouter(prefix="/student", tags=["student-escalations"])


def _validate_escalation_transition(current_status: str, next_status: str) -> None:
    if current_status in {"open", "pending"} and next_status in {"resolved", "closed"}:
        raise BadRequestError("Move the escalation to in_review before resolving or closing it.")


def _validate_resolution_note(status: str, resolution_note: str | None) -> None:
    if status == "resolved" and not (resolution_note or "").strip():
        raise BadRequestError("A resolution note is required before resolving an escalation.")


@router.get("/lookup", response_model=TeacherLookupResponse)
async def lookup_teacher(
    email: str = Query(..., min_length=3, max_length=320),
    _principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> TeacherLookupResponse:
    """
    Look up a verified teacher or admin by email address.
    Used by students to route an escalation directly to their specific teacher.
    """
    identity_repo = IdentityRepository(db)
    user = await identity_repo.get_user_by_email(email)
    if not user or user.status != "active" or user.email_verified_at is None:
        raise NotFoundError("No active, verified teacher found for that email address.")

    try:
        await ensure_teacher_student_scope(db, user.id, _principal.user_id)
    except NotFoundError as exc:
        raise NotFoundError("No active, verified teacher found for that student.") from exc

    profile = await identity_repo.get_profile(user.id)
    display_name = (profile.display_name if profile and profile.display_name else None) or (
        user.email.split("@")[0] if user.email else "Teacher"
    )

    return TeacherLookupResponse(
        id=user.id,
        email=user.email or email,
        display_name=display_name,
    )


@router.get("/escalations", response_model=list[TeacherEscalationItemResponse])
async def list_teacher_escalations(
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    principal: AuthenticatedPrincipal = Depends(require_roles("teacher", "admin")),
    db: AsyncSession = Depends(get_db),
) -> list[TeacherEscalationItemResponse]:
    """List escalations assigned to this teacher; admins can inspect the full queue."""
    authorized_student_ids = await get_authorized_teacher_student_ids(db, principal.user_id)
    learning_repo = LearningRepository(db)
    identity_repo = IdentityRepository(db)

    escalations = await learning_repo.list_escalations_for_teacher(
        teacher_id=principal.user_id,
        status_filter=status_filter,
        limit=limit,
        offset=offset,
        include_assigned_to_others="admin" in principal.roles,
    )

    if authorized_student_ids is not None:
        escalations = [
            escalation for escalation in escalations if escalation.user_id in authorized_student_ids
        ]

    results: list[TeacherEscalationItemResponse] = []
    for esc in escalations:
        profile = await identity_repo.get_profile(esc.user_id)
        display_name = profile.display_name if profile else "Student"
        results.append(
            TeacherEscalationItemResponse(
                id=esc.id,
                conversation_id=esc.conversation_id,
                user_id=esc.user_id,
                student_display_name=display_name,
                reviewer_id=esc.reviewer_id,
                status="pending" if esc.status == "open" else esc.status,
                reason=esc.reason,
                created_at=esc.created_at,
                resolved_at=esc.resolved_at,
            )
        )
    return results


@router.get(
    "/escalations/{escalation_id}/messages",
    response_model=MessageListResponse,
)
async def get_escalation_messages(
    escalation_id: uuid.UUID,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    principal: AuthenticatedPrincipal = Depends(require_roles("teacher", "admin")),
    db: AsyncSession = Depends(get_db),
) -> MessageListResponse:
    """Read a student's conversation through an authorized teacher escalation."""
    learning_repo = LearningRepository(db)
    escalation = await learning_repo.get_escalation_by_id(escalation_id)
    if escalation is None:
        raise NotFoundError("Escalation not found.")

    is_admin = "admin" in principal.roles
    if not is_admin:
        if escalation.reviewer_id != principal.user_id:
            # Do not reveal the existence of an escalation assigned to another teacher.
            raise NotFoundError("Escalation not found.")
        await ensure_teacher_student_scope(db, principal.user_id, escalation.user_id)

    # Verify the conversation belongs to the student referenced by the escalation.
    thread = await learning_repo.get_thread(escalation.conversation_id, escalation.user_id)
    if thread is None:
        raise NotFoundError("Escalation conversation not found.")

    messages = await learning_repo.list_messages(
        escalation.conversation_id,
        limit=limit,
        offset=offset,
    )
    total = await learning_repo.count_messages(escalation.conversation_id)
    return MessageListResponse(
        messages=[MessageResponse.model_validate(message) for message in messages],
        total=total,
    )


@router.patch("/escalations/{escalation_id}/review", response_model=TeacherEscalationItemResponse)
async def review_escalation(
    escalation_id: uuid.UUID,
    body: ReviewEscalationRequest,
    background_tasks: BackgroundTasks,
    principal: AuthenticatedPrincipal = Depends(require_roles("teacher", "admin")),
    db: AsyncSession = Depends(get_db),
) -> TeacherEscalationItemResponse:
    """Review and resolve an escalation."""
    learning_repo = LearningRepository(db)
    identity_repo = IdentityRepository(db)

    esc = await learning_repo.get_escalation_by_id(escalation_id)
    if not esc:
        raise NotFoundError("Escalation not found")
    _validate_escalation_transition(esc.status, body.status)
    _validate_resolution_note(body.status, body.resolution_note)
    if "admin" not in principal.roles:
        await ensure_teacher_student_scope(db, principal.user_id, esc.user_id)

    updated_esc = await learning_repo.claim_escalation_for_review(
        escalation_id,
        status=body.status,
        reviewer_id=principal.user_id,
        can_take_over="admin" in principal.roles,
    )
    if updated_esc is None:
        raise ConflictError("This escalation is already assigned or is no longer reviewable.")

    # If resolved with a resolution note, inject a teacher response message into the conversation
    teacher_profile = await identity_repo.get_profile(principal.user_id)
    teacher_name = teacher_profile.display_name if teacher_profile else "Teacher"
    reviewer_label = (
        "Administrator"
        if "admin" in principal.roles and "teacher" not in principal.roles
        else "Teacher"
    )

    if body.status == "resolved" and body.resolution_note:
        formatted_answer = (
            f"**{reviewer_label} Review** ({teacher_name}):\n\n{body.resolution_note}"
        )
        db.add(
            Message(
                id=uuid.uuid4(),
                conversation_id=esc.conversation_id,
                user_id=esc.user_id,
                role="assistant",
                content=formatted_answer,
                parts=[{"type": "text", "text": formatted_answer}],
                status="complete",
                created_at=datetime.now(UTC),
            )
        )
        # Notify the student via in-app notification
        db.add(
            Notification(
                id=uuid.uuid4(),
                user_id=esc.user_id,
                title=f"{reviewer_label} Review Available 📚",
                body=f"{reviewer_label} {teacher_name} has responded to your study session.",
                type="escalation",
                link=f"/app/chat/{esc.conversation_id}",
                read=False,
                created_at=datetime.now(UTC),
            )
        )

        # Enqueue transactional resolution email via Outbox (best-effort if user exists)
        try:
            student_user = await identity_repo.get_user_by_id(esc.user_id)
            student_email = getattr(student_user, "email", None)
            if student_email:
                student_profile = await identity_repo.get_profile(esc.user_id)
                student_display = getattr(student_profile, "display_name", None) or "Student"
                thread_title = "Study Session"
                thread = await learning_repo.get_thread(esc.conversation_id, esc.user_id)
                if thread and getattr(thread, "title", None):
                    thread_title = thread.title

                db.add(
                    OutboxEvent(
                        id=uuid.uuid4(),
                        event_type="learning.escalation_resolved",
                        payload={
                            "email": student_email,
                            "user_name": student_display,
                            "conversation_id": str(esc.conversation_id),
                            "conversation_title": thread_title,
                            "teacher_name": teacher_name,
                            "notes": body.resolution_note,
                        },
                        status="pending",
                    )
                )
        except Exception:
            pass

    # Write audit log for teacher action
    audit_entry = AuditLog(
        id=uuid.uuid4(),
        actor_id=principal.user_id,
        action="teacher.escalation.review",
        subject_id=escalation_id,
        metadata_={
            "new_status": body.status,
            "resolution_note": body.resolution_note,
            "student_id": str(esc.user_id),
            "conversation_id": str(esc.conversation_id),
        },
        created_at=datetime.now(UTC),
    )
    db.add(audit_entry)
    await db.commit()
    background_tasks.add_task(dispatch_outbox_in_background)

    profile = await identity_repo.get_profile(updated_esc.user_id)
    return TeacherEscalationItemResponse(
        id=updated_esc.id,
        conversation_id=updated_esc.conversation_id,
        user_id=updated_esc.user_id,
        student_display_name=profile.display_name if profile else "Student",
        reviewer_id=updated_esc.reviewer_id,
        status=updated_esc.status,
        reason=updated_esc.reason,
        created_at=updated_esc.created_at,
        resolved_at=updated_esc.resolved_at,
    )


@student_router.get(
    "/escalations",
    response_model=StudentEscalationListResponse,
    summary="List teacher review escalations submitted by the current student",
)
async def list_student_escalations(
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    principal: AuthenticatedPrincipal = Depends(require_roles("student")),
    db: AsyncSession = Depends(get_db),
) -> StudentEscalationListResponse:
    learning_repo = LearningRepository(db)
    identity_repo = IdentityRepository(db)
    escalations, total = await learning_repo.list_escalations_for_student(
        principal.user_id,
        status_filter=status_filter,
        limit=limit,
        offset=offset,
    )
    items: list[StudentEscalationItemResponse] = []
    for esc in escalations:
        reviewer_name: str | None = None
        if esc.reviewer_id is not None:
            reviewer_profile = await identity_repo.get_profile(esc.reviewer_id)
            if reviewer_profile and reviewer_profile.display_name:
                reviewer_name = reviewer_profile.display_name
        items.append(
            StudentEscalationItemResponse(
                id=esc.id,
                conversation_id=esc.conversation_id,
                reason=esc.reason,
                status=esc.status,
                reviewer_id=esc.reviewer_id,
                reviewer_display_name=reviewer_name,
                resolved_at=esc.resolved_at,
                created_at=esc.created_at,
            )
        )
    return StudentEscalationListResponse(items=items, total=total)
