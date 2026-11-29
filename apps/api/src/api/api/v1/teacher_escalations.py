"""Teacher escalations API endpoints: list assigned escalations, review and resolve."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.dependencies import require_roles
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.dependencies import get_db
from api.core.errors import NotFoundError
from api.db.models.audit import AuditLog
from api.db.models.communications import Notification
from api.db.models.learning import Message
from api.db.repositories.identity_repository import IdentityRepository
from api.db.repositories.learning_repository import LearningRepository
from api.schemas.learning import (
    ReviewEscalationRequest,
    TeacherEscalationItemResponse,
)

router = APIRouter(prefix="/teacher/escalations", tags=["teacher-escalations"])


@router.get("", response_model=list[TeacherEscalationItemResponse])
async def list_teacher_escalations(
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    principal: AuthenticatedPrincipal = Depends(require_roles("teacher", "admin")),
    db: AsyncSession = Depends(get_db),
) -> list[TeacherEscalationItemResponse]:
    """List escalations assigned to this teacher or unassigned in the queue."""
    learning_repo = LearningRepository(db)
    identity_repo = IdentityRepository(db)

    escalations = await learning_repo.list_escalations_for_teacher(
        teacher_id=principal.user_id,
        status_filter=status_filter,
        limit=limit,
        offset=offset,
    )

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
                status=esc.status,
                reason=esc.reason,
                created_at=esc.created_at,
                resolved_at=esc.resolved_at,
            )
        )
    return results


@router.patch("/{escalation_id}/review", response_model=TeacherEscalationItemResponse)
async def review_escalation(
    escalation_id: uuid.UUID,
    body: ReviewEscalationRequest,
    principal: AuthenticatedPrincipal = Depends(require_roles("teacher", "admin")),
    db: AsyncSession = Depends(get_db),
) -> TeacherEscalationItemResponse:
    """Review and resolve an escalation."""
    learning_repo = LearningRepository(db)
    identity_repo = IdentityRepository(db)

    esc = await learning_repo.get_escalation_by_id(escalation_id)
    if not esc:
        raise NotFoundError("Escalation not found")

    updated_esc = await learning_repo.update_escalation_status(
        esc,
        status=body.status,
        reviewer_id=principal.user_id,
    )

    # If resolved with a resolution note, inject a teacher response message into the conversation
    teacher_profile = await identity_repo.get_profile(principal.user_id)
    teacher_name = teacher_profile.display_name if teacher_profile else "Teacher"

    if body.status == "resolved" and body.resolution_note:
        formatted_answer = f"**Teacher Review** ({teacher_name}):\n\n{body.resolution_note}"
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
                title="Teacher Review Available 📚",
                body=f"{teacher_name} has responded to your escalated study session.",
                type="escalation",
                link=f"/tutor/{esc.conversation_id}",
                read=False,
                created_at=datetime.now(UTC),
            )
        )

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
