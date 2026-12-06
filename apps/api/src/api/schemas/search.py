import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field


class SearchResultThread(BaseModel):
    id: uuid.UUID
    title: str | None = None
    subject: str | None = None
    curriculum: str | None = None
    created_at: datetime
    updated_at: datetime


class SearchResultMessage(BaseModel):
    id: uuid.UUID
    conversation_id: uuid.UUID
    conversation_title: str | None = None
    role: str
    content: str
    created_at: datetime


class SearchResultNote(BaseModel):
    id: uuid.UUID
    title: str
    summary: str | None = None
    status: str
    created_at: datetime


class SearchResultQuiz(BaseModel):
    id: uuid.UUID
    topic: str
    difficulty: str
    question_count: int
    created_at: datetime


class SearchResultPlanItem(BaseModel):
    id: uuid.UUID
    subject: str
    topic: str
    duration_minutes: int
    completed: bool
    scheduled_date: date


class SearchResultPlan(BaseModel):
    id: uuid.UUID
    goal: str
    exam_date: date | None = None
    matching_items: list[SearchResultPlanItem] = Field(default_factory=list)
    created_at: datetime


class SearchResponse(BaseModel):
    query: str | None = None
    subject: str | None = None
    curriculum: str | None = None
    threads: list[SearchResultThread] = Field(default_factory=list)
    messages: list[SearchResultMessage] = Field(default_factory=list)
    notes: list[SearchResultNote] = Field(default_factory=list)
    quizzes: list[SearchResultQuiz] = Field(default_factory=list)
    plans: list[SearchResultPlan] = Field(default_factory=list)
    total_results: int
