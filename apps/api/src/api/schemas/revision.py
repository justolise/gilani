"""Response schemas for learner revision scheduling."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class RevisionScheduleItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    topic: str
    interval_days: int
    repetitions: int
    last_accuracy: float
    last_reviewed_at: datetime
    next_review_at: datetime
    is_due: bool


class RevisionScheduleResponse(BaseModel):
    due_count: int
    items: list[RevisionScheduleItemResponse]
