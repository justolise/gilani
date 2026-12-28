from __future__ import annotations

import re
import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class TeacherApplicationCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    application_type: Literal["independent", "school"]
    school_id: uuid.UUID | None = None
    school_name: str | None = Field(default=None, max_length=180)
    school_contact_email: str | None = Field(default=None, max_length=320)
    school_website: str | None = Field(default=None, max_length=512)
    subjects: list[str] = Field(min_length=1, max_length=20)
    qualifications: list[str] = Field(min_length=1, max_length=20)
    years_experience: int = Field(default=0, ge=0, le=60)
    professional_bio: str = Field(min_length=30, max_length=2000)

    @field_validator("subjects", "qualifications")
    @classmethod
    def clean_string_list(cls, values: list[str]) -> list[str]:
        cleaned = list(dict.fromkeys(value.strip() for value in values if value.strip()))
        if not cleaned:
            raise ValueError("Provide at least one item.")
        if any(len(value) > 120 for value in cleaned):
            raise ValueError("Each item must be 120 characters or fewer.")
        return cleaned

    @field_validator("professional_bio")
    @classmethod
    def clean_professional_bio(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 30:
            raise ValueError("Professional summary must contain at least 30 characters.")
        return cleaned

    @field_validator("school_name")
    @classmethod
    def clean_school_name(cls, value: str | None) -> str | None:
        return value.strip() if value and value.strip() else None

    @field_validator("school_contact_email")
    @classmethod
    def clean_school_email(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().lower()
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", cleaned):
            raise ValueError("Enter a valid school contact email.")
        return cleaned

    @field_validator("school_website")
    @classmethod
    def clean_school_website(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        cleaned = value.strip()
        if not cleaned.startswith(("https://", "http://")):
            raise ValueError("School website must start with http:// or https://.")
        return cleaned

    @model_validator(mode="after")
    def validate_affiliation_fields(self) -> TeacherApplicationCreateRequest:
        school_fields = (
            self.school_id,
            self.school_name,
            self.school_contact_email,
            self.school_website,
        )
        if self.application_type == "independent" and any(school_fields):
            raise ValueError("Independent teacher applications cannot include school details.")
        if self.application_type == "school":
            if self.school_id and self.school_name:
                raise ValueError("Choose a verified school or register a new school, not both.")
            if not self.school_id and not self.school_name:
                raise ValueError("Select a verified school or provide your school's details.")
            if not self.school_id and not self.school_contact_email:
                raise ValueError("A school contact email is required when registering a school.")
        return self


class TeacherApplicationUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subjects: list[str] = Field(min_length=1, max_length=20)
    qualifications: list[str] = Field(min_length=1, max_length=20)
    years_experience: int = Field(ge=0, le=60)
    professional_bio: str = Field(min_length=30, max_length=2000)

    @field_validator("subjects", "qualifications")
    @classmethod
    def clean_string_list(cls, values: list[str]) -> list[str]:
        cleaned = list(dict.fromkeys(value.strip() for value in values if value.strip()))
        if not cleaned:
            raise ValueError("Provide at least one item.")
        if any(len(value) > 120 for value in cleaned):
            raise ValueError("Each item must be 120 characters or fewer.")
        return cleaned

    @field_validator("professional_bio")
    @classmethod
    def clean_professional_bio(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 30:
            raise ValueError("Professional summary must contain at least 30 characters.")
        return cleaned


class TeacherSchoolOption(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    website: str | None = None


class TeacherSchoolListResponse(BaseModel):
    items: list[TeacherSchoolOption]
    total: int


class TeacherApplicationResponse(BaseModel):
    id: uuid.UUID
    application_type: Literal["independent", "school"]
    school_id: uuid.UUID | None = None
    school_name: str | None = None
    school_status: str | None = None
    subjects: list[str]
    qualifications: list[str]
    years_experience: int
    professional_bio: str
    status: Literal["pending", "needs_information", "approved", "rejected", "withdrawn"]
    submitted_at: datetime
    reviewed_at: datetime | None = None
    review_note: str | None = None


class TeacherProfileResponse(BaseModel):
    application_type: Literal["independent", "school"]
    school_id: uuid.UUID | None = None
    subjects: list[str]
    qualifications: list[str]
    years_experience: int
    professional_bio: str
    verification_status: Literal["pending", "verified", "suspended"]
    approved_at: datetime | None = None


class TeacherApplicationStatusResponse(BaseModel):
    application: TeacherApplicationResponse | None = None
    teacher_profile: TeacherProfileResponse | None = None
