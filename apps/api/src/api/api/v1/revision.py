"""Learner revision schedule endpoint."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from api.core.dependencies import get_current_user_id, get_db
from api.schemas.revision import RevisionScheduleResponse
from api.services.revision_service import RevisionService

router = APIRouter(prefix="/revision", tags=["revision"])


@router.get("", response_model=RevisionScheduleResponse)
async def get_revision_schedule(
    limit: int = Query(default=20, ge=1, le=50),
    user_id: uuid.UUID = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
) -> RevisionScheduleResponse:
    """Return only the authenticated learner's due and upcoming topics."""
    schedule = await RevisionService(db).get_schedule(user_id, limit=limit)
    return RevisionScheduleResponse.model_validate(schedule)
