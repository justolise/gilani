"""Schemas for the downloadable learning-resource catalogue."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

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


class ResourceSourceMetadata(BaseModel):
    """Qualification and provenance details used for curriculum-aware retrieval."""

    jurisdiction: str | None = Field(default=None, max_length=80)
    awarding_body: str | None = Field(default=None, max_length=120)
    qualification: str | None = Field(default=None, max_length=160)
    pathway: str | None = Field(default=None, max_length=120)
    assessment_type: str | None = Field(default=None, max_length=120)
    learning_outcome: str | None = Field(default=None, max_length=500)
    syllabus_edition: str | None = Field(default=None, max_length=120)
    effective_date: str | None = Field(default=None, max_length=32)
    source_class: (
        Literal[
            "official_curriculum",
            "approved_learning_resource",
            "academic_source",
        ]
        | None
    ) = None
    source_url: str | None = Field(default=None, max_length=1024)

    @field_validator("source_url")
    @classmethod
    def validate_source_url(cls, value: str | None) -> str | None:
        if value is not None and not value.startswith("https://"):
            raise ValueError("Source URLs must use HTTPS.")
        return value

    model_config = {"extra": "forbid"}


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
    source_metadata: ResourceSourceMetadata = Field(default_factory=ResourceSourceMetadata)
    file_name: str
    content_type: str
    file_size_bytes: int
    ingestion_status: str = "not_indexed"
    ingestion_error: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}

    @model_validator(mode="before")
    @classmethod
    def hydrate_source_metadata(cls, value):
        if isinstance(value, dict):
            data = dict(value)
            metadata = data.get("metadata_") or {}
        else:
            data = {
                field_name: getattr(value, field_name)
                for field_name in cls.model_fields
                if field_name != "source_metadata" and hasattr(value, field_name)
            }
            metadata = getattr(value, "metadata_", {}) or {}
        if isinstance(metadata, dict):
            allowed = ResourceSourceMetadata.model_fields
            data["source_metadata"] = {
                key: metadata[key]
                for key in allowed
                if isinstance(metadata.get(key), str)
                and (key != "source_url" or metadata[key].startswith("https://"))
            }
            data["ingestion_status"] = metadata.get("_ingestion_status", "not_indexed")
            data["ingestion_error"] = metadata.get("_ingestion_error")
        return data


class ResourceListResponse(BaseModel):
    items: list[ResourceResponse]
    total: int
    limit: int
    offset: int


class ResourceUploadResponse(BaseModel):
    id: uuid.UUID
    title: str
    publication_status: str
    ingestion_status: str = "queued"
    message: str = "Resource uploaded as a draft and queued for indexing."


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
    source_metadata: ResourceSourceMetadata | None = None
    redistribution_allowed: bool | None = None

    @model_validator(mode="after")
    def public_publication_requires_redistribution_rights(self) -> ResourceUpdateRequest:
        if self.publication_status == "published" and self.access_type == "public":
            if self.redistribution_allowed is False:
                raise ValueError("Public resources must have redistribution permission.")
        return self
