"""Schemas for the downloadable learning-resource catalogue."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

ResourceType = Literal[
    "notes",
    "past_paper",
    "marking_scheme",
    "revision",
    "textbook",
    "worksheet",
    "other",
]
PublicationStatus = Literal["draft", "published", "archived"]
AccessType = Literal["public", "restricted"]


class ResourceResponse(BaseModel):
    id: uuid.UUID
    title: str
    description: str | None
    topic: str | None
    module: str | None
    curriculum: str
    subject: str
    level: str | None
    resource_type: str
    academic_year: int | None
    language: str
    publication_status: str
    access_type: str
    redistribution_allowed: bool
    license_name: str | None
    license_url: str | None
    source_attribution: str | None
    file_name: str
    content_type: str
    file_size_bytes: int
    created_at: datetime

    model_config = {"from_attributes": True}


class ResourceListResponse(BaseModel):
    items: list[ResourceResponse]
    total: int
    limit: int
    offset: int


class ResourceUploadResponse(BaseModel):
    id: uuid.UUID
    title: str
    publication_status: str
    message: str = "Resource uploaded as a draft. Publish it when it is ready."


class ResourceUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    topic: str | None = Field(default=None, max_length=120)
    module: str | None = Field(default=None, max_length=120)
    curriculum: str | None = Field(default=None, min_length=1, max_length=32)
    subject: str | None = Field(default=None, min_length=1, max_length=64)
    level: str | None = Field(default=None, max_length=32)
    resource_type: ResourceType | None = None
    academic_year: int | None = Field(default=None, ge=1900, le=2200)
    language: str | None = Field(default=None, min_length=2, max_length=12)
    access_type: AccessType | None = None
    publication_status: PublicationStatus | None = None
    license_name: str | None = Field(default=None, max_length=120)
    license_url: str | None = Field(default=None, max_length=1024)
    source_attribution: str | None = None
    redistribution_allowed: bool | None = None

    @model_validator(mode="after")
    def public_publication_requires_redistribution_rights(self) -> ResourceUpdateRequest:
        if self.publication_status == "published" and self.access_type == "public":
            if self.redistribution_allowed is False:
                raise ValueError("Public resources must have redistribution permission.")
        return self
