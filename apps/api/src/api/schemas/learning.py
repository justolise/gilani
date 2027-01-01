"""
Pydantic v2 schemas for the learning domain (threads, messages, feedback, escalations).
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class ThreadResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    title: str | None = None
    subject: str | None = None
    curriculum: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class ThreadListResponse(BaseModel):
    threads: list[ThreadResponse]
    total: int


class CreateThreadRequest(BaseModel):
    title: str | None = Field(default=None, max_length=255)
    subject: str | None = Field(default=None, max_length=64)
    curriculum: str | None = Field(default=None, max_length=32)


class UpdateThreadRequest(BaseModel):
    title: str = Field(min_length=1, max_length=255)


class GenerateTitleRequest(BaseModel):
    text: str | None = Field(default=None, max_length=1000)


class GenerateTitleResponse(BaseModel):
    thread_id: uuid.UUID
    title: str


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    conversation_id: uuid.UUID
    role: str
    content: str
    parts: list[Any] = Field(default_factory=list)
    status: str | None = "complete"
    feedback_rating: int | None = Field(default=None, ge=1, le=5)
    citations: list[dict[str, Any]] = Field(default_factory=list)
    created_at: datetime | None = None

    @model_validator(mode="before")
    @classmethod
    def _hydrate_citations_from_usage(cls, value: Any) -> Any:
        if isinstance(value, dict):
            data = dict(value)
            usage = data.get("usage")
            if not data.get("citations") and isinstance(usage, dict):
                data["citations"] = usage.get("citations", [])
            return data

        usage = getattr(value, "usage", None)
        citations = usage.get("citations", []) if isinstance(usage, dict) else []
        if citations:
            return {
                "id": value.id,
                "conversation_id": value.conversation_id,
                "role": value.role,
                "content": value.content,
                "parts": value.parts,
                "status": value.status,
                "feedback_rating": getattr(value, "feedback_rating", None),
                "citations": citations,
                "created_at": value.created_at,
            }
        return value

    @field_validator("parts", mode="before")
    @classmethod
    def _coerce_parts_list(cls, value: Any) -> list[Any]:
        if value is None:
            return []
        if isinstance(value, str):
            try:
                parsed = json.loads(value)
                return parsed if isinstance(parsed, list) else []
            except ValueError:
                return []
        return value if isinstance(value, list) else []


class EditMessageRequest(BaseModel):
    content: str = Field(min_length=1, max_length=50_000)


class EditMessageResponse(BaseModel):
    edited_message: MessageResponse
    deleted_subsequent_count: int


class MessageListResponse(BaseModel):
    messages: list[MessageResponse]
    total: int


class ChatMessageInput(BaseModel):
    role: str = Field(pattern=r"^(user|assistant|system|tool)$")
    content: str = Field(max_length=50_000)


class MessageAttachmentInput(BaseModel):
    file_id: uuid.UUID | None = None
    url: str | None = Field(default=None, min_length=1, max_length=1000)
    filename: str | None = Field(default=None, max_length=255)
    content_type: str | None = Field(default=None, max_length=120)

    @model_validator(mode="after")
    def validate_attachment_reference(self) -> MessageAttachmentInput:
        if self.file_id is None and not self.url:
            raise ValueError("An attachment must include file_id or url.")
        return self


class SendMessageRequest(BaseModel):
    messages: list[ChatMessageInput] = Field(min_length=1, max_length=100)
    model: str | None = Field(default=None, max_length=80)
    is_retry: bool = False
    attachment_url: str | None = Field(default=None, max_length=1000)
    attachment_filename: str | None = Field(default=None, max_length=255)
    attachment_content_type: str | None = Field(default=None, max_length=120)
    attachments: list[MessageAttachmentInput] = Field(default_factory=list, max_length=5)

    @model_validator(mode="after")
    def validate_chat_turn(self) -> SendMessageRequest:
        if self.messages[-1].role != "user":
            raise ValueError("The final message must be a user message.")
        if sum(len(message.content) for message in self.messages) > 60_000:
            raise ValueError("Chat request exceeds the total content limit.")
        return self


class FeedbackRequest(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str | None = Field(default=None, max_length=2000)


class FeedbackResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    message_id: uuid.UUID
    rating: int
    comment: str | None = None
    created_at: datetime | None = None


class EscalationRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=500)
    reviewer_id: uuid.UUID | None = None


class EscalationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    conversation_id: uuid.UUID
    status: str
    reason: str | None = None
    reviewer_id: uuid.UUID | None = None
    created_at: datetime | None = None
    already_open: bool = False


class StudentEscalationItemResponse(BaseModel):
    """Single escalation item visible to the owning student."""

    id: uuid.UUID
    conversation_id: uuid.UUID
    reason: str | None = None
    status: str
    reviewer_id: uuid.UUID | None = None
    reviewer_display_name: str | None = None
    resolved_at: datetime | None = None
    created_at: datetime | None = None


class StudentEscalationListResponse(BaseModel):
    """Paginated escalation list for the authenticated student."""

    items: list[StudentEscalationItemResponse]
    total: int


class QuizQuestionItem(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    question: str = Field(min_length=5, max_length=1000)
    options: list[str] = Field(min_length=4, max_length=4)
    correct_index: int = Field(ge=0, le=3, strict=True)
    explanation: str = Field(min_length=5, max_length=2000)
    difficulty: str = Field(default="medium")
    topic: str = Field(min_length=1, max_length=200)


class GenerateQuizRequest(BaseModel):
    topic: str = Field(min_length=2, max_length=200)
    difficulty: str = Field(default="mixed")
    question_count: int = Field(default=5, ge=1, le=20)


class QuizResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    topic: str
    difficulty: str
    questions: list[dict[str, Any]]
    created_at: datetime | None = None

    @field_validator("questions", mode="before")
    @classmethod
    def _hide_answer_key(cls, value: Any) -> Any:
        """Never expose correct answers in quiz list/detail/generation responses."""
        if not isinstance(value, list):
            return value
        return [
            (
                {
                    key: item
                    for key, item in question.items()
                    if key in {"id", "question", "options", "difficulty", "topic"}
                }
                if isinstance(question, dict)
                else question
            )
            for question in value
        ]


class QuizAnswerCheckRequest(BaseModel):
    attempt_id: uuid.UUID | None = None
    question_id: str = Field(min_length=1, max_length=64, strict=True)
    selected_index: int = Field(ge=0, le=3, strict=True)


class QuizAnswerCheckResponse(BaseModel):
    question_id: str
    selected_index: int
    correct_index: int
    correct: bool
    correct_answer: str
    explanation: str
    topic: str


class QuizListResponse(BaseModel):
    quizzes: list[QuizResponse]
    total: int


class QuizAnswerItem(BaseModel):
    question_id: str = Field(min_length=1, max_length=64, strict=True)
    selected_index: int = Field(ge=0, le=3, strict=True)
    topic: str | None = None


class SubmitQuizAttemptRequest(BaseModel):
    attempt_id: uuid.UUID | None = None
    answers: list[QuizAnswerItem] = Field(min_length=1, max_length=20)


class QuizAttemptResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    quiz_id: uuid.UUID
    user_id: uuid.UUID
    score: int
    total: int
    answers: dict[str, Any]
    attempt_number: int = Field(default=1, ge=1, le=5)
    max_attempts: int = Field(default=5, ge=1, le=5)
    created_at: datetime | None = None

    @field_validator("answers", mode="before")
    @classmethod
    def _hide_attempt_answer_key(cls, value: Any) -> Any:
        """Remove answer-key material from public attempt responses, including old rows."""
        if isinstance(value, list):
            evaluated = value
            safe: dict[str, Any] = {}
        elif isinstance(value, dict):
            safe = {key: value[key] for key in ("weak_topics", "correct_count") if key in value}
            evaluated = value.get("evaluated")
        else:
            return {}

        if isinstance(evaluated, list):
            safe["evaluated"] = [
                {
                    key: item[key]
                    for key in ("question_id", "selected_index", "correct", "topic")
                    if key in item
                }
                for item in evaluated
                if isinstance(item, dict)
            ]
        return safe


class QuizTopicProgressResponse(BaseModel):
    topic: str
    questions_answered: int
    correct_answers: int
    accuracy: float
    needs_review: bool


class QuizRecentAttemptResponse(BaseModel):
    quiz_id: uuid.UUID
    topic: str
    score: int
    total: int
    created_at: datetime | None = None


class QuizProgressResponse(BaseModel):
    attempts_count: int
    average_score: float | None = None
    latest_score: int | None = None
    questions_answered: int
    correct_answers: int
    topic_performance: list[QuizTopicProgressResponse]
    recent_attempts: list[QuizRecentAttemptResponse]


class QuizFormOptionsResponse(BaseModel):
    plan: str
    usage_available: bool = True
    max_questions: int
    difficulties: list[str]
    quizzes_used_today: int
    quizzes_max_today: int


class StudyPlanItemSchema(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    scheduled_date: str = Field(description="YYYY-MM-DD")
    subject: str = Field(min_length=1, max_length=100)
    topic: str = Field(min_length=1, max_length=200)
    duration_minutes: int = Field(ge=5, le=480)
    completed: bool = False


class GenerateStudyPlanRequest(BaseModel):
    goal: str = Field(min_length=2, max_length=255)
    exam_date: str | None = None
    subjects: list[str] = Field(default_factory=list)
    daily_hours: float = Field(default=2.0, ge=0.5, le=12.0)


class StudyPlanResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    goal: str
    exam_date: str | None = None
    items: list[dict[str, Any]] = Field(default_factory=list)
    created_at: datetime | None = None


class StudyPlanListResponse(BaseModel):
    plans: list[StudyPlanResponse]
    total: int


class ToggleStudyPlanItemRequest(BaseModel):
    completed: bool | None = None


class ReviewEscalationRequest(BaseModel):
    resolution_note: str | None = Field(default=None, max_length=2000)
    status: str = Field(default="resolved", pattern=r"^(in_review|resolved|closed)$")


class TeacherEscalationItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    conversation_id: uuid.UUID
    user_id: uuid.UUID
    student_display_name: str | None = None
    reviewer_id: uuid.UUID | None = None
    status: str
    reason: str | None = None
    created_at: datetime | None = None
    resolved_at: datetime | None = None


class TeacherLookupResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    display_name: str


class ChatAttachmentUploadResponse(BaseModel):
    file_id: uuid.UUID
    storage_key: str
    filename: str
    content_type: str
    size_bytes: int
    url: str
    expires_in_seconds: int = 604800


class ChatAttachmentDownloadUrlResponse(BaseModel):
    url: str
    expires_in_seconds: int = 300
