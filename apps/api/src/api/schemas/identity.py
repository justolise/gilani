import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class MeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: uuid.UUID
    email: str | None
    status: str
    roles: list[str]
    display_name: str | None = None
    curriculum: str | None = None
    grade_level: str | None = None
    onboarding_completed: bool = False
    preferences: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime | None = None


class MeUpdateRequest(BaseModel):
    display_name: str | None = Field(default=None, max_length=120)
    curriculum: str | None = Field(default=None, max_length=120)
    grade_level: str | None = Field(default=None, max_length=120)
    onboarding_completed: bool | None = None
    preferences: dict[str, Any] | None = None
