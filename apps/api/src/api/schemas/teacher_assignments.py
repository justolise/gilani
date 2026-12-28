from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class TeacherAssignmentCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    student_email: EmailStr


class TeacherAssignmentRespondRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["active", "declined"]


class TeacherAssignmentItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    teacher_id: uuid.UUID
    student_id: uuid.UUID
    school_id: uuid.UUID | None = None
    requested_by: uuid.UUID
    status: Literal["pending", "active", "declined", "revoked"]
    accepted_at: datetime | None = None
    ended_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    student_display_name: str | None = None
    student_grade_level: str | None = None
    student_curriculum: str | None = None
    teacher_display_name: str | None = None
    teacher_subjects: list[str] = Field(default_factory=list)
    teacher_professional_bio: str | None = None
    school_name: str | None = None


class TeacherAssignmentListResponse(BaseModel):
    items: list[TeacherAssignmentItemResponse]
    total: int
