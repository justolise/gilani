from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class AdminTeacherApplicationItem(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    user_email: str | None = None
    user_display_name: str | None = None
    application_type: str
    school_id: uuid.UUID | None = None
    school_name: str | None = None
    school_status: str | None = None
    subjects: list[str]
    qualifications: list[str]
    years_experience: int
    professional_bio: str
    status: str
    submitted_at: datetime
    reviewed_at: datetime | None = None
    review_note: str | None = None


class AdminTeacherApplicationListResponse(BaseModel):
    items: list[AdminTeacherApplicationItem]
    total: int


class AdminTeacherApplicationReviewRequest(BaseModel):
    status: Literal["approved", "rejected", "needs_information"]
    review_note: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def require_review_note_when_needed(self) -> AdminTeacherApplicationReviewRequest:
        if self.status in {"rejected", "needs_information"} and not (
            self.review_note and self.review_note.strip()
        ):
            raise ValueError("A review note is required for this decision.")
        return self


class AdminSchoolItem(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    contact_email: str | None = None
    website: str | None = None
    address: str | None = None
    country: str
    status: str
    created_by: uuid.UUID | None = None
    reviewed_at: datetime | None = None
    review_note: str | None = None


class AdminSchoolListResponse(BaseModel):
    items: list[AdminSchoolItem]
    total: int


class AdminSchoolCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=160)
    contact_email: str | None = Field(default=None, max_length=255)
    website: str | None = Field(default=None, max_length=255)
    address: str | None = Field(default=None, max_length=255)
    country: str = Field(default="KE", min_length=2, max_length=80)
    status: Literal["verified", "pending"] = "verified"

    @model_validator(mode="after")
    def strip_fields(self) -> AdminSchoolCreateRequest:
        self.name = self.name.strip()
        if not self.name:
            raise ValueError("School name is required.")
        self.contact_email = self.contact_email.strip() if self.contact_email else None
        self.website = self.website.strip() if self.website else None
        self.address = self.address.strip() if self.address else None
        self.country = self.country.strip() or "KE"
        return self


class AdminSchoolReviewRequest(BaseModel):
    status: Literal["verified", "rejected", "suspended"]
    review_note: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def require_note_when_rejecting(self) -> AdminSchoolReviewRequest:
        if self.status in {"rejected", "suspended"} and not (
            self.review_note and self.review_note.strip()
        ):
            raise ValueError("A review note is required for this decision.")
        return self
