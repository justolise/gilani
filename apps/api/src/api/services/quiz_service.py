"""Quiz service: orchestrates quiz generation, evaluation, and attempt persistence."""

from __future__ import annotations

import hashlib
import json
import logging
import time
import uuid
from typing import Any

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from api.ai.base import ChatMessage
from api.ai.factory import get_task_llm_provider
from api.ai.prompts.quiz import build_quiz_prompt
from api.core.cache import CacheService
from api.core.config import settings
from api.core.errors import (
    AppError,
    ConflictError,
    NotFoundError,
    UnprocessableEntityError,
    request_id_ctx,
)
from api.db.models.learning import Quiz, QuizAttempt
from api.db.repositories.identity_repository import IdentityRepository
from api.db.repositories.quiz_repository import QuizRepository
from api.db.repositories.vector_repository import VectorRepository
from api.schemas.ai_contracts import QuizGenerationSchema
from api.services.learning_progress import build_quiz_progress
from api.services.revision_service import RevisionService

logger = logging.getLogger(__name__)
QUIZ_PROMPT_VERSION = "quiz-v1"
MAX_QUIZ_ATTEMPTS = 5


class QuizService:
    """Business logic for Quiz generation, scoring, history, and progress."""

    def __init__(
        self,
        session: AsyncSession,
        cache: CacheService | None = None,
        redis_client: Redis | None = None,
    ) -> None:
        self._s = session
        self._quiz_repo = QuizRepository(session)
        self._identity_repo = IdentityRepository(session)
        self._vector_repo = VectorRepository(session)
        self._revision_service = RevisionService(session)
        self._cache = cache
        self._redis = redis_client

    async def list_quizzes(
        self, user_id: uuid.UUID, *, limit: int = 50, offset: int = 0
    ) -> tuple[list[Quiz], int]:
        return await self._quiz_repo.list_quizzes(user_id, limit=limit, offset=offset)

    async def get_progress_summary(self, user_id: uuid.UUID) -> dict[str, Any]:
        rows = await self._quiz_repo.list_recent_attempts_with_topics(user_id, limit=500)
        return build_quiz_progress(rows)

    async def get_quiz(self, quiz_id: uuid.UUID, user_id: uuid.UUID) -> Quiz:
        quiz = await self._quiz_repo.get_quiz(quiz_id, user_id)
        if not quiz:
            raise NotFoundError("Quiz not found")
        return quiz

    async def delete_quiz(self, quiz_id: uuid.UUID, user_id: uuid.UUID) -> None:
        deleted = await self._quiz_repo.delete_quiz(quiz_id, user_id)
        if not deleted:
            raise NotFoundError("Quiz not found")
        await self._s.commit()

    async def generate_quiz(
        self,
        user_id: uuid.UUID,
        *,
        topic: str,
        difficulty: str = "mixed",
        question_count: int = 5,
    ) -> Quiz:
        profile = await self._identity_repo.get_profile(user_id)
        curriculum = profile.curriculum if (profile and profile.curriculum) else "general"
        cache_key = (
            f"quiz:{QUIZ_PROMPT_VERSION}:{user_id}:{curriculum.lower().strip()}:"
            f"{settings.gemini_model}:{topic.lower().strip()}:{difficulty}:{question_count}"
        )
        if self._cache:
            cached_data = await self._cache.get_json(cache_key)
            if cached_data and isinstance(cached_data, dict) and "quiz_id" in cached_data:
                cached_quiz = await self._quiz_repo.get_quiz(
                    uuid.UUID(cached_data["quiz_id"]), user_id
                )
                if cached_quiz:
                    return cached_quiz

        rag_context = ""
        try:
            if settings.gemini_api_key:
                from api.services.knowledge_service import KnowledgeService

                embedding = await KnowledgeService._embed(
                    topic,
                    db=self._s,
                    user_id=user_id,
                    billing_task_type="quiz_rag_embedding",
                )
                if embedding:
                    search_results = await self._vector_repo.search_user_note_chunks(
                        user_id=user_id,
                        embedding=embedding,
                        limit=4,
                    )
                    if search_results:
                        rag_context = "\n---\n".join(chunk.content for chunk, _ in search_results)
        except Exception as exc:
            logger.warning("RAG retrieval skipped for quiz: %s", exc)

        prompt = self._build_quiz_prompt(
            topic=topic,
            difficulty=difficulty,
            question_count=question_count,
            curriculum=curriculum,
            rag_context=rag_context,
        )

        # Release read-only DB work before the provider stream.
        await self._s.commit()
        provider = await get_task_llm_provider(
            self._s,
            task_type="quiz_generation",
            user_id=user_id,
            redis_client=self._redis,
            preferred_model=settings.gemini_model,
        )
        provider_model = getattr(provider, "resolved_model", None) or settings.gemini_model
        operation_id = uuid.uuid4()
        from api.services.ai_credit_billing_service import AICreditBillingService

        credit_reservation = await AICreditBillingService(self._s).reserve(
            user_id=user_id,
            operation_id=operation_id,
            task_type="quiz_generation",
            provider_key=getattr(provider, "provider_name", None) or settings.llm_provider,
            model_key=provider_model,
            provider_models=(
                provider.get_provider_models(settings.gemini_model)
                if callable(getattr(provider, "get_provider_models", None))
                else [
                    (
                        getattr(provider, "provider_name", None) or settings.llm_provider,
                        getattr(provider, "resolved_model", None) or settings.gemini_model,
                    )
                ]
            ),
        )
        provider_started_at = time.perf_counter()
        provider_usage: dict[str, Any] | None = None
        provider_total_tokens = 0
        messages = [ChatMessage(role="user", content=prompt)]

        collected_text = ""

        async def persist_provider_usage(
            status: str,
            error_code: str | None = None,
        ) -> None:
            from api.db.session import set_rls_user_context
            from api.services.ai_usage_service import AIUsageService

            await set_rls_user_context(self._s, user_id)
            usage_service = AIUsageService(self._s)
            attempts = getattr(provider, "attempt_records", None)
            if isinstance(attempts, list) and attempts:
                await usage_service.record_provider_attempts(
                    operation_id=operation_id,
                    user_id=user_id,
                    task_type="quiz_generation",
                    attempts=attempts,
                    request_id=request_id_ctx.get() or None,
                )
            else:
                await usage_service.record_provider_call(
                    operation_id=operation_id,
                    provider_call_index=0,
                    user_id=user_id,
                    task_type="quiz_generation",
                    provider_key=getattr(provider, "provider_name", None) or settings.llm_provider,
                    model_key=getattr(provider, "resolved_model", None) or settings.gemini_model,
                    raw_usage=provider_usage,
                    fallback_total_tokens=provider_total_tokens,
                    request_id=request_id_ctx.get() or None,
                    status=status,
                    latency_ms=int((time.perf_counter() - provider_started_at) * 1000),
                    error_code=error_code,
                )
            await self._s.commit()

        system_prompt = (
            "You are a strict JSON quiz generator. "
            "You only output valid JSON with no markdown formatting. "
            "Every mathematical expression in the question, each option, and each explanation "
            "must be wrapped in $...$ or $...$. "
            "Matrices must be complete LaTeX environments inside delimiters; "
            "never return bare matrix commands."
        )
        try:
            async for chunk in provider.stream(
                messages,
                model=settings.gemini_model,
                temperature=0.2,
                system_prompt=system_prompt,
                response_schema=QuizGenerationSchema,
            ):
                if chunk.text:
                    collected_text += chunk.text
                if chunk.is_final:
                    provider_usage = dict(chunk.usage)
                    provider_total_tokens = chunk.total_tokens
            await persist_provider_usage("completed")
            if credit_reservation is not None:
                await AICreditBillingService(self._s).settle_from_usage(
                    user_id=user_id,
                    operation_id=operation_id,
                )
        except Exception as exc:
            logger.error("LLM quiz generation failed: %s", exc)
            try:
                await persist_provider_usage(
                    "failed",
                    getattr(exc, "code", "AI_GENERATION_FAILED"),
                )
                if credit_reservation is not None:
                    await AICreditBillingService(self._s).settle_from_usage(
                        user_id=user_id,
                        operation_id=operation_id,
                    )
            except Exception:
                logger.exception("Could not persist failed quiz-generation usage")
            raise AppError(
                code="AI_GENERATION_FAILED", message="Failed to generate quiz", status_code=502
            ) from exc

        questions = self._parse_quiz_json(collected_text, default_topic=topic)
        if len(questions) != question_count:
            raise UnprocessableEntityError(
                f"AI returned {len(questions)} valid questions; {question_count} were requested. "
                "Please generate the quiz again."
            )

        quiz = await self._quiz_repo.create_quiz(
            user_id=user_id,
            topic=topic,
            difficulty=difficulty,
            questions=questions,
        )
        await self._s.commit()

        if self._cache:
            await self._cache.set_json(cache_key, {"quiz_id": str(quiz.id)}, ttl_seconds=300)

        return quiz

    async def _claim_answer_selection(
        self,
        quiz_id: uuid.UUID,
        user_id: uuid.UUID,
        attempt_id: uuid.UUID,
        question_id: str,
        selected_index: int,
    ) -> None:
        """Atomically lock one selection per question within a specific attempt."""
        if self._redis is None:
            raise AppError(
                code="QUIZ_FEEDBACK_UNAVAILABLE",
                message="Answer feedback is temporarily unavailable. Please try again later.",
                status_code=503,
            )

        key = f"quiz:answer-check:{user_id}:{quiz_id}:{attempt_id}:{question_id}"
        try:
            claimed = await self._redis.set(
                key,
                str(selected_index),
                nx=True,
                ex=30 * 24 * 60 * 60,
            )
            if claimed:
                return

            previous = await self._redis.get(key)
            if previous is None:
                claimed = await self._redis.set(
                    key,
                    str(selected_index),
                    nx=True,
                    ex=30 * 24 * 60 * 60,
                )
                if claimed:
                    return
                previous = await self._redis.get(key)

            if previous is None:
                raise AppError(
                    code="QUIZ_FEEDBACK_UNAVAILABLE",
                    message="Answer feedback is temporarily unavailable. Please try again later.",
                    status_code=503,
                )

            previous_value = (
                previous.decode("utf-8") if isinstance(previous, bytes) else str(previous)
            )
            if previous_value != str(selected_index):
                raise ConflictError("This question has already been answered in this attempt.")
        except (AppError, ConflictError):
            raise
        except Exception as exc:
            logger.exception("Could not enforce one-answer-per-question quiz feedback")
            raise AppError(
                code="QUIZ_FEEDBACK_UNAVAILABLE",
                message="Answer feedback is temporarily unavailable. Please try again later.",
                status_code=503,
            ) from exc

    async def check_answer(
        self,
        quiz_id: uuid.UUID,
        user_id: uuid.UUID,
        *,
        attempt_id: uuid.UUID,
        question_id: str,
        selected_index: int,
    ) -> dict[str, Any]:
        """Grade one answer and reveal its explanation immediately after selection."""
        quiz = await self.get_quiz(quiz_id, user_id)
        questions = quiz.questions if isinstance(quiz.questions, list) else []
        question = next(
            (
                item
                for item in questions
                if isinstance(item, dict) and item.get("id") == question_id
            ),
            None,
        )
        if question is None:
            raise NotFoundError("Quiz question not found.")
        if await self._quiz_repo.get_attempt_count(quiz_id, user_id) >= MAX_QUIZ_ATTEMPTS:
            raise ConflictError(
                f"You have reached the {MAX_QUIZ_ATTEMPTS}-attempt limit for this quiz."
            )
        options = question.get("options")
        correct_index = question.get("correct_index")
        if (
            not isinstance(options, list)
            or len(options) != 4
            or not isinstance(correct_index, int)
            or isinstance(correct_index, bool)
            or not 0 <= correct_index < len(options)
        ):
            raise UnprocessableEntityError("This quiz question has an invalid answer key.")
        if (
            not isinstance(selected_index, int)
            or isinstance(selected_index, bool)
            or not 0 <= selected_index < len(options)
        ):
            raise UnprocessableEntityError("Select one of the available answer options.")
        await self._claim_answer_selection(
            quiz_id, user_id, attempt_id, question_id, selected_index
        )
        return {
            "question_id": question_id,
            "selected_index": selected_index,
            "correct_index": correct_index,
            "correct": selected_index == correct_index,
            "correct_answer": str(options[correct_index]),
            "explanation": str(question.get("explanation") or "Review the concept and try again."),
            "topic": str(question.get("topic") or quiz.topic),
        }

    async def submit_attempt(
        self,
        quiz_id: uuid.UUID,
        user_id: uuid.UUID,
        *,
        attempt_id: uuid.UUID,
        answers: list[dict[str, Any]],
    ) -> tuple[QuizAttempt, list[str], int]:
        quiz = await self.get_quiz(quiz_id, user_id)
        stored_questions: list[dict[str, Any]] = (
            quiz.questions if isinstance(quiz.questions, list) else []
        )

        question_ids = [
            question.get("id") for question in stored_questions if isinstance(question, dict)
        ]
        if (
            not stored_questions
            or len(question_ids) != len(stored_questions)
            or any(
                not isinstance(question_id, str) or not question_id for question_id in question_ids
            )
            or len(set(question_ids)) != len(question_ids)
        ):
            raise UnprocessableEntityError(
                "This quiz has invalid question identifiers. Please regenerate it."
            )
        question_map = {question["id"]: question for question in stored_questions}

        evaluated: list[dict[str, Any]] = []
        weak_topics: list[str] = []

        if not answers:
            raise UnprocessableEntityError("Submit at least one quiz answer.")
        seen_question_ids: set[str] = set()
        for ans in answers:
            qid = ans.get("question_id")
            selected_idx = ans.get("selected_index", -1)
            if not isinstance(qid, str) or qid in seen_question_ids:
                raise UnprocessableEntityError(
                    "Quiz answers contain a missing or duplicate question."
                )
            seen_question_ids.add(qid)
            question = question_map.get(qid)
            if question is None:
                raise UnprocessableEntityError("A submitted question does not belong to this quiz.")
            options = question.get("options")
            correct_idx = question.get("correct_index")
            if (
                not isinstance(options, list)
                or len(options) != 4
                or not isinstance(correct_idx, int)
                or isinstance(correct_idx, bool)
                or not 0 <= correct_idx < len(options)
                or not isinstance(selected_idx, int)
                or isinstance(selected_idx, bool)
                or not 0 <= selected_idx < len(options)
            ):
                raise UnprocessableEntityError("A quiz answer is invalid. Please reload the quiz.")
            is_correct = selected_idx == correct_idx
            q_topic = question.get("topic") or quiz.topic
            if not is_correct and q_topic:
                weak_topics.append(str(q_topic))
            evaluated.append(
                {
                    "question_id": qid,
                    "selected_index": selected_idx,
                    "correct": is_correct,
                    "topic": q_topic,
                }
            )

        if seen_question_ids != set(question_map):
            raise UnprocessableEntityError(
                "Submit an answer for every question before finishing this quiz."
            )

        if self._redis is None:
            raise AppError(
                code="QUIZ_FEEDBACK_UNAVAILABLE",
                message="Quiz submission is temporarily unavailable. Please try again later.",
                status_code=503,
            )

        submitted_selection = [
            {"question_id": item["question_id"], "selected_index": item["selected_index"]}
            for item in evaluated
        ]
        submission_hash = hashlib.sha256(
            json.dumps(
                {"attempt_id": str(attempt_id), "answers": submitted_selection},
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest()

        # Lock the parent quiz row before counting attempts. This serializes all
        # submissions for this learner's quiz and makes the five-attempt cap atomic.
        existing_attempt = await self._quiz_repo.get_latest_attempt(quiz_id, user_id)
        attempt_count = await self._quiz_repo.get_attempt_count(quiz_id, user_id)
        if existing_attempt is not None:
            existing_answers = (
                existing_attempt.answers if isinstance(existing_attempt.answers, dict) else {}
            )
            # A network retry of the most recent successful submission must not
            # consume another attempt, even though its answer-check keys were cleared.
            if existing_answers.get("submission_hash") == submission_hash:
                return (
                    existing_attempt,
                    list(existing_answers.get("weak_topics") or []),
                    attempt_count,
                )

        if attempt_count >= MAX_QUIZ_ATTEMPTS:
            raise ConflictError(
                f"You have reached the {MAX_QUIZ_ATTEMPTS}-attempt limit for this quiz."
            )

        # Final grading must use the selections checked for this attempt; otherwise
        # the score endpoint becomes an answer oracle.
        for answer in evaluated:
            answer_key = (
                f"quiz:answer-check:{user_id}:{quiz_id}:{attempt_id}:{answer['question_id']}"
            )
            checked_index = await self._redis.get(answer_key)
            if checked_index is None:
                raise UnprocessableEntityError("Check every question before submitting the quiz.")
            checked_value = (
                checked_index.decode("utf-8")
                if isinstance(checked_index, bytes)
                else str(checked_index)
            )
            if checked_value != str(answer["selected_index"]):
                raise ConflictError(
                    "Submitted answers must match the answers checked during the quiz."
                )

        unique_weak = list(dict.fromkeys(weak_topics))
        attempt_answers = {
            "attempt_id": str(attempt_id),
            "evaluated": evaluated,
            "weak_topics": unique_weak,
            "correct_count": sum(1 for item in evaluated if item["correct"]),
            "submission_hash": submission_hash,
        }

        try:
            attempt = await self._quiz_repo.create_attempt(
                quiz_id=quiz_id,
                user_id=user_id,
                answers=attempt_answers,
                score=round((attempt_answers["correct_count"] / max(1, len(evaluated))) * 100),
                total=len(evaluated),
            )
            await self._revision_service.record_attempt(user_id, evaluated)
            await self._s.commit()
        except Exception:
            await self._s.rollback()
            raise

        # A completed attempt starts a fresh answer-check round. Clear only after
        # the database commit so failed submissions retain their checked selections.
        answer_keys = [
            f"quiz:answer-check:{user_id}:{quiz_id}:{attempt_id}:{question_id}"
            for question_id in question_ids
        ]
        try:
            await self._redis.delete(*answer_keys)
        except Exception:
            logger.warning(
                "Quiz attempt %s was saved, but answer-check state could not be reset",
                attempt.id,
                exc_info=True,
            )

        return attempt, unique_weak, attempt_count + 1

    def _build_quiz_prompt(
        self,
        *,
        topic: str,
        difficulty: str,
        question_count: int,
        curriculum: str,
        rag_context: str,
    ) -> str:
        prompt_body = build_quiz_prompt(
            topic=topic,
            question_count=question_count,
            difficulty=difficulty,
            curriculum=curriculum,
            notes_context=rag_context or None,
        )
        json_contract = f"""

--- JSON RESPONSE FORMAT ---
You must return ONLY a valid JSON object matching this schema:
{{
  "questions": [
    {{
      "question": "string with LaTeX math ($...$)",
      "options": ["A", "B", "C", "D"],
      "correct_index": 0,
      "explanation": "string with LaTeX math",
      "difficulty": "{difficulty}",
      "topic": "specific subtopic name"
    }}
  ]
}}
DO NOT include markdown code fences (```json). Output raw JSON only."""
        return prompt_body + json_contract

    def _parse_quiz_json(self, raw_text: str, default_topic: str) -> list[dict[str, Any]]:
        """Accept only the structured quiz contract; never coerce malformed answer keys."""
        clean_text = raw_text.strip()
        if clean_text.startswith("```json"):
            clean_text = clean_text[7:]
        elif clean_text.startswith("```"):
            clean_text = clean_text[3:]
        if clean_text.endswith("```"):
            clean_text = clean_text[:-3]
        clean_text = clean_text.strip()
        try:
            parsed_contract = QuizGenerationSchema.model_validate_json(clean_text)
        except Exception as exc:
            logger.warning("AI returned an invalid quiz contract: %s", exc)
            return []
        return [
            {
                "id": str(uuid.uuid4()),
                "question": question.question,
                "options": question.options,
                "correct_index": question.correct_index,
                "explanation": question.explanation,
                "difficulty": question.difficulty,
                "topic": question.topic or default_topic,
            }
            for question in parsed_contract.questions
        ]
