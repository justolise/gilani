from datetime import datetime
import uuid

from pydantic import BaseModel, ConfigDict, Field


class TeacherLearnerProgressResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    student_id: uuid.UUID
    quiz_attempts: int = Field(ge=0)
    quiz_average_accuracy_percent: float = Field(ge=0, le=100)
    study_tasks_completed: int = Field(ge=0)
    study_tasks_total: int = Field(ge=0)
    study_tasks_completion_percent: float = Field(ge=0, le=100)
    upcoming_study_tasks: int = Field(ge=0)
    last_activity_at: datetime | None = None
