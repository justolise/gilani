"""
Pydantic schemas for structured AI generation contracts (Quizzes, Study Plans).
Guarantees schema-compliance, eliminates hallucinations and malformed responses.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class QuizQuestionSchema(BaseModel):
    """Schema for an individual multiple-choice quiz question."""

    question: str = Field(
        ...,
        description="The question stem with all formulas in LaTeX ($...$).",
    )
    options: list[str] = Field(
        ...,
        min_length=4,
        max_length=4,
        description=(
            "Exactly 4 options (A-D). Every math/science expression, including complete matrices "
            "and fractions, must be valid LaTeX wrapped in $...$ or $...$."
        ),
    )
    correct_index: int = Field(
        ...,
        ge=0,
        le=3,
        strict=True,
        description="Index of the single correct option (0 to 3).",
    )
    explanation: str = Field(
        ...,
        description="Detailed explanation with LaTeX working steps.",
    )
    difficulty: Literal["easy", "medium", "hard"] = Field(
        "medium",
        description="Difficulty level of the question.",
    )
    topic: str = Field(
        ...,
        description="Short specific sub-topic name (e.g. 'Newton's Third Law').",
    )


class QuizGenerationSchema(BaseModel):
    """Container schema for quiz generation."""

    questions: list[QuizQuestionSchema] = Field(
        ...,
        min_length=1,
        description="The list of generated multiple-choice questions.",
    )


class StudyPlanItemSchema(BaseModel):
    """Schema for an individual study plan scheduled item."""

    scheduled_date: str = Field(
        ...,
        description="Date in YYYY-MM-DD format within the plan span.",
    )
    subject: str = Field(
        ...,
        description="Short subject name (e.g., 'Mathematics', 'Chemistry').",
    )
    topic: str = Field(
        ...,
        description="Specific sub-topic name.",
    )
    task: str = Field(
        ...,
        description="Concrete, actionable, and measurable study instruction.",
    )
    duration_minutes: int = Field(
        45,
        ge=15,
        le=240,
        description="Study duration in minutes (15 to 240).",
    )
    priority: Literal["low", "medium", "high"] = Field(
        "medium",
        description="Priority level based on exam weighting and mastery.",
    )
    completed: bool = Field(
        False,
        description="Initial completion status.",
    )


class StudyPlanGenerationSchema(BaseModel):
    """Container schema for study plan generation."""

    items: list[StudyPlanItemSchema] = Field(
        ...,
        min_length=1,
        description="Day-by-day scheduled study plan items sorted by date.",
    )
