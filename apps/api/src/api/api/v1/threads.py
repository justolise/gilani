"""
Threads REST API — CRUD for learning.conversations.

Routes:
  GET    /v1/threads                            → list user's threads
  POST   /v1/threads                            → create a new thread
  GET    /v1/threads/{thread_id}                → get single thread
  PATCH  /v1/threads/{thread_id}                → rename thread
  DELETE /v1/threads/{thread_id}                → delete thread
  GET    /v1/threads/{thread_id}/messages       → list messages in thread
  POST   /v1/threads/{thread_id}/messages/{id}/feedback  → submit feedback
  POST   /v1/threads/{thread_id}/escalate       → request teacher review
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.dependencies import get_current_principal
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.dependencies import get_db
from api.jobs.tasks.outbox_worker import dispatch_outbox_in_background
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
    ThreadListResponse,
    ThreadResponse,
    UpdateThreadRequest,
)
from api.services.learning_service import LearningService

router = APIRouter(tags=["threads"])


# ─────────────────────────── Threads ───────────────────────────────────────


@router.get("/threads", response_model=ThreadListResponse)
async def list_threads(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> ThreadListResponse:
    """List the authenticated user's study session threads, newest first."""
    return await LearningService(db).list_threads(principal, limit=limit, offset=offset)


@router.post("/threads", response_model=ThreadResponse, status_code=status.HTTP_201_CREATED)
async def create_thread(
    payload: CreateThreadRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> ThreadResponse:
    """Create a new study session thread."""
    return await LearningService(db).create_thread(principal, payload)


@router.get("/threads/{thread_id}", response_model=ThreadResponse)
async def get_thread(
    thread_id: uuid.UUID,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> ThreadResponse:
    """Get a single thread by ID (must be owned by the authenticated user)."""
    return await LearningService(db).get_thread(principal, thread_id)


@router.patch("/threads/{thread_id}", response_model=ThreadResponse)
async def update_thread(
    thread_id: uuid.UUID,
    payload: UpdateThreadRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> ThreadResponse:
    """Rename a study session thread."""
    return await LearningService(db).update_thread(principal, thread_id, payload)


@router.post("/threads/{thread_id}/title", response_model=GenerateTitleResponse)
async def generate_title(
    thread_id: uuid.UUID,
    payload: GenerateTitleRequest | None = None,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> GenerateTitleResponse:
    """Generate and persist an AI-assisted topic title for the study session."""
    return await LearningService(db).generate_and_update_title(principal, thread_id, payload)


@router.delete("/threads/{thread_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_thread(
    thread_id: uuid.UUID,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Permanently delete a study session thread and all its messages."""
    await LearningService(db).delete_thread(principal, thread_id)


# ─────────────────────────── Messages ──────────────────────────────────────


@router.get("/threads/{thread_id}/messages", response_model=MessageListResponse)
async def list_messages(
    thread_id: uuid.UUID,
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    before_id: uuid.UUID | None = Query(default=None),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> MessageListResponse:
    """List messages in a thread, ordered oldest-first."""
    return await LearningService(db).list_messages(
        principal,
        thread_id,
        limit=limit,
        offset=offset,
        before_id=before_id,
    )


@router.patch("/threads/{thread_id}/messages/{message_id}", response_model=EditMessageResponse)
async def edit_message(
    thread_id: uuid.UUID,
    message_id: uuid.UUID,
    payload: EditMessageRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> EditMessageResponse:
    """Edit a user message and truncate subsequent conversation branch."""
    return await LearningService(db).edit_message(principal, thread_id, message_id, payload)


@router.delete("/threads/{thread_id}/messages/{message_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_message(
    thread_id: uuid.UUID,
    message_id: uuid.UUID,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete a single message from a thread."""
    await LearningService(db).delete_message(principal, thread_id, message_id)


# ─────────────────────────── Feedback ──────────────────────────────────────


@router.post(
    "/threads/{thread_id}/messages/{message_id}/feedback",
    response_model=FeedbackResponse,
    status_code=status.HTTP_201_CREATED,
)
async def submit_feedback(
    thread_id: uuid.UUID,
    message_id: uuid.UUID,
    payload: FeedbackRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> FeedbackResponse:
    """Submit or update (1-5 star) feedback for an assistant message."""
    return await LearningService(db).submit_feedback(principal, thread_id, message_id, payload)


# ─────────────────────────── Escalations ───────────────────────────────────


@router.post(
    "/threads/{thread_id}/escalate",
    response_model=EscalationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def escalate_thread(
    thread_id: uuid.UUID,
    payload: EscalationRequest,
    background_tasks: BackgroundTasks,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> EscalationResponse:
    """Request a teacher or admin review for this study session thread."""
    res = await LearningService(db).create_escalation(principal, thread_id, payload)
    if not res.already_open:
        background_tasks.add_task(dispatch_outbox_in_background)
    return res
