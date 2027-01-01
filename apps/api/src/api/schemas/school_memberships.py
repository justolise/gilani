from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class VerifiedSchoolItem(BaseModel):
    id: uuid.UUID
    name: str
    country: str
    address: str | None = None


class VerifiedSchoolListResponse(BaseModel):
    items: list[VerifiedSchoolItem]
    total: int


class StudentSchoolMembershipRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    school_id: uuid.UUID


SchoolMembershipStatus = Literal["pending", "active", "rejected", "revoked"]


class StudentSchoolMembershipItem(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    school_name: str
    country: str
    status: SchoolMembershipStatus
    requested_at: datetime
    reviewed_at: datetime | None = None
    review_note: str | None = None


class StudentSchoolMembershipListResponse(BaseModel):
    items: list[StudentSchoolMembershipItem]


class AdminSchoolMembershipItem(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    school_name: str
    student_id: uuid.UUID
    student_email: str | None
    student_display_name: str
    grade_level: str | None = None
    curriculum: str | None = None
    status: Literal["pending", "active", "rejected", "revoked"]
    requested_at: datetime
    reviewed_at: datetime | None = None
    review_note: str | None = None


class AdminSchoolMembershipListResponse(BaseModel):
    items: list[AdminSchoolMembershipItem]
    total: int


class AdminSchoolMembershipReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["active", "rejected"]
    review_note: str | None = Field(default=None, max_length=1000)

    @field_validator("review_note")
    @classmethod
    def normalize_review_note(cls, value: str | None) -> str | None:
        return value.strip() if value and value.strip() else None


class TeacherSchoolRosterItem(BaseModel):
    student_id: uuid.UUID
    display_name: str
    grade_level: str | None = None
    curriculum: str | None = None


class TeacherSchoolRosterResponse(BaseModel):
    school_id: uuid.UUID
    school_name: str
    students: list[TeacherSchoolRosterItem]
    total: int
