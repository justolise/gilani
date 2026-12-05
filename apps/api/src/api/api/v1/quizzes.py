"""Quiz API endpoints: generate quizzes, fetch history, submit attempts."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from api.core.cache import CacheService
from api.core.dependencies import get_current_user_id, get_db, get_redis
from api.schemas.learning import (
    GenerateQuizRequest,
    QuizAttemptResponse,
    QuizFormOptionsResponse,
    QuizListResponse,
    QuizResponse,
    SubmitQuizAttemptRequest,
)
from api.services.quiz_service import QuizService

router = APIRouter(prefix="/quizzes", tags=["quizzes"])


def _get_quiz_service(
    db: AsyncSession = Depends(get_db),
    redis_client: Redis | None = Depends(get_redis),
) -> QuizService:
    cache = CacheService(redis_client) if redis_client else None
    return QuizService(db, cache)


@router.get("", response_model=QuizListResponse)
async def list_quizzes(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user_id: uuid.UUID = Depends(get_current_user_id),
    service: QuizService = Depends(_get_quiz_service),
) -> QuizListResponse:
    quizzes, total = await service.list_quizzes(user_id, limit=limit, offset=offset)
    return QuizListResponse(
        quizzes=[QuizResponse.model_validate(q) for q in quizzes],
        total=total,
    )


@router.post("", response_model=QuizResponse, status_code=status.HTTP_201_CREATED)
async def generate_quiz(
    body: GenerateQuizRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    service: QuizService = Depends(_get_quiz_service),
) -> QuizResponse:
    quiz = await service.generate_quiz(
        user_id,
        topic=body.topic,
        difficulty=body.difficulty,
        question_count=body.question_count,
    )
    return QuizResponse.model_validate(quiz)


@router.get("/options", response_model=QuizFormOptionsResponse)
async def get_quiz_options() -> QuizFormOptionsResponse:
    """Return options for the quiz generation form."""
    return QuizFormOptionsResponse(
        plan="standard",
        max_questions=15,
        difficulties=["easy", "medium", "hard", "mixed"],
        quizzes_used_today=0,
        quizzes_max_today=20,
    )


@router.get("/{quiz_id}", response_model=QuizResponse)
async def get_quiz(
    quiz_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user_id),
    service: QuizService = Depends(_get_quiz_service),
) -> QuizResponse:
    quiz = await service.get_quiz(quiz_id, user_id)
    return QuizResponse.model_validate(quiz)


@router.delete("/{quiz_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_quiz(
    quiz_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user_id),
    service: QuizService = Depends(_get_quiz_service),
) -> None:
    await service.delete_quiz(quiz_id, user_id)


@router.post(
    "/{quiz_id}/attempts", response_model=QuizAttemptResponse, status_code=status.HTTP_201_CREATED
)
async def submit_quiz_attempt(
    quiz_id: uuid.UUID,
    body: SubmitQuizAttemptRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    service: QuizService = Depends(_get_quiz_service),
) -> QuizAttemptResponse:
    attempt, _ = await service.submit_attempt(
        quiz_id=quiz_id,
        user_id=user_id,
        answers=[a.model_dump() for a in body.answers],
    )
    return QuizAttemptResponse.model_validate(attempt)
