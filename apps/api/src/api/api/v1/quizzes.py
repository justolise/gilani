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
    QuizAnswerCheckRequest,
    QuizAnswerCheckResponse,
    QuizAttemptResponse,
    QuizFormOptionsResponse,
    QuizListResponse,
    QuizProgressResponse,
    QuizResponse,
    SubmitQuizAttemptRequest,
)
from api.services.quiz_service import QuizService
from api.services.rate_limiter_service import (
    RateLimiterService,
    resolve_user_plan_key,
)

router = APIRouter(prefix="/quizzes", tags=["quizzes"])


def _get_quiz_service(
    db: AsyncSession = Depends(get_db),
    redis_client: Redis | None = Depends(get_redis),
) -> QuizService:
    cache = CacheService(redis_client) if redis_client else None
    return QuizService(db, cache, redis_client)


@router.get("", response_model=QuizListResponse)
async def list_quizzes(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user_id: uuid.UUID = Depends(get_current_user_id),
    service: QuizService = Depends(_get_quiz_service),
) -> QuizListResponse:
    quizzes, total = await service.list_quizzes(user_id, limit=limit, offset=offset)
    return QuizListResponse(
        quizzes=[QuizResponse.model_validate(quiz) for quiz in quizzes],
        total=total,
    )


@router.get("/progress", response_model=QuizProgressResponse)
async def get_quiz_progress(
    user_id: uuid.UUID = Depends(get_current_user_id),
    service: QuizService = Depends(_get_quiz_service),
) -> QuizProgressResponse:
    """Return a private, answer-safe learning summary for the authenticated learner."""
    return QuizProgressResponse.model_validate(await service.get_progress_summary(user_id))


@router.post("", response_model=QuizResponse, status_code=status.HTTP_201_CREATED)
async def generate_quiz(
    body: GenerateQuizRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
    redis_client: Redis | None = Depends(get_redis),
    service: QuizService = Depends(_get_quiz_service),
) -> QuizResponse:
    plan_key = await resolve_user_plan_key(db, user_id)
    limiter = RateLimiterService(redis_client)
    await limiter.check_and_consume(user_id, "quizzes", plan_key=plan_key)
    try:
        quiz = await service.generate_quiz(
            user_id,
            topic=body.topic,
            difficulty=body.difficulty,
            question_count=body.question_count,
        )
    except Exception:
        await limiter.refund(user_id, "quizzes")
        raise
    return QuizResponse.model_validate(quiz)


@router.get("/options", response_model=QuizFormOptionsResponse)
async def get_quiz_options(
    user_id: uuid.UUID = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
    redis_client: Redis | None = Depends(get_redis),
) -> QuizFormOptionsResponse:
    """Return options and live daily quota for the quiz generation form."""
    plan_key = await resolve_user_plan_key(db, user_id)
    usage = await RateLimiterService(redis_client).get_usage_status(user_id, plan_key=plan_key)
    usage_available = bool(usage.get("available", True))
    limit = int(usage.get("daily_quizzes_limit", 2))
    remaining = int(usage.get("daily_quizzes_remaining", limit))
    return QuizFormOptionsResponse(
        plan=plan_key,
        max_questions=15,
        difficulties=["easy", "medium", "hard", "mixed"],
        quizzes_used_today=max(0, limit - remaining),
        quizzes_max_today=limit,
        usage_available=usage_available,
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


@router.post("/{quiz_id}/answers/check", response_model=QuizAnswerCheckResponse)
async def check_quiz_answer(
    quiz_id: uuid.UUID,
    body: QuizAnswerCheckRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    service: QuizService = Depends(_get_quiz_service),
) -> QuizAnswerCheckResponse:
    """Check one learner response and return its correct answer and explanation."""
    attempt_id = body.attempt_id or uuid.uuid5(
        uuid.NAMESPACE_URL, f"legacy-quiz-attempt:{user_id}:{quiz_id}"
    )
    result = await service.check_answer(
        quiz_id=quiz_id,
        user_id=user_id,
        attempt_id=attempt_id,
        question_id=body.question_id,
        selected_index=body.selected_index,
    )
    return QuizAnswerCheckResponse.model_validate(result)


@router.post(
    "/{quiz_id}/attempts", response_model=QuizAttemptResponse, status_code=status.HTTP_201_CREATED
)
async def submit_quiz_attempt(
    quiz_id: uuid.UUID,
    body: SubmitQuizAttemptRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    service: QuizService = Depends(_get_quiz_service),
) -> QuizAttemptResponse:
    attempt_id = body.attempt_id or uuid.uuid5(
        uuid.NAMESPACE_URL, f"legacy-quiz-attempt:{user_id}:{quiz_id}"
    )
    attempt, _, attempt_number = await service.submit_attempt(
        quiz_id=quiz_id,
        user_id=user_id,
        attempt_id=attempt_id,
        answers=[answer.model_dump() for answer in body.answers],
    )
    response = QuizAttemptResponse.model_validate(attempt)
    return response.model_copy(update={"attempt_number": attempt_number})
