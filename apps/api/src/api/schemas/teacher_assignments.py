from __future__ import annotations

import re
import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class TeacherAssignmentCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    student_id: uuid.UUID | None = None
    student_email: str | None = Field(default=None, min_length=3, max_length=320)

    @field_validator("student_email")
    @classmethod
    def validate_student_email(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().lower()
        if not re.fullmatch(r"[^\\s@]+@[^\\s@]+\\.[^\\s@]+", cleaned):
            raise ValueError("Enter a valid student account email.")
        return cleaned

    @model_validator(mode="after")
    def require_one_student_identifier(self) -> TeacherAssignmentCreateRequest:
        if (self.student_id is None) == (self.student_email is None):
            raise ValueError("Provide exactly one of student_id or student_email.")
        return self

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
