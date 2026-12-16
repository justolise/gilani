"""Quiz service: orchestrates quiz generation, evaluation, and attempt persistence."""

from __future__ import annotations

import json
import logging
import uuid
from typing import Any

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from api.ai.base import ChatMessage
from api.ai.factory import get_llm_provider
from api.ai.prompts.quiz import build_quiz_prompt
from api.core.cache import CacheService
from api.core.config import settings
from api.core.errors import AppError, NotFoundError, UnprocessableEntityError
from api.db.models.learning import Quiz, QuizAttempt
from api.db.repositories.identity_repository import IdentityRepository
from api.db.repositories.quiz_repository import QuizRepository
from api.db.repositories.vector_repository import VectorRepository
from api.schemas.ai_contracts import QuizGenerationSchema
from api.services.learning_progress import build_quiz_progress
from api.services.revision_service import RevisionService

logger = logging.getLogger(__name__)
QUIZ_PROMPT_VERSION = "quiz-v1"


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

                embedding = await KnowledgeService._embed(topic)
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

        provider = get_llm_provider(redis_client=self._redis)
        messages = [ChatMessage(role="user", content=prompt)]

        collected_text = ""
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
        except Exception as exc:
            logger.error("LLM quiz generation failed: %s", exc)
            raise AppError(
                code="AI_GENERATION_FAILED", message="Failed to generate quiz", status_code=502
            ) from exc

        questions = self._parse_quiz_json(collected_text, default_topic=topic)
        if not questions:
            raise UnprocessableEntityError(
                "AI returned an invalid quiz structure. Please try again."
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

    async def submit_attempt(
        self,
        quiz_id: uuid.UUID,
        user_id: uuid.UUID,
        answers: list[dict[str, Any]],
    ) -> tuple[QuizAttempt, list[str]]:
        quiz = await self.get_quiz(quiz_id, user_id)
        stored_questions: list[dict[str, Any]] = (
            quiz.questions if isinstance(quiz.questions, list) else []
        )

        question_map = {q.get("id"): q for q in stored_questions if isinstance(q, dict)}

        evaluated: list[dict[str, Any]] = []
        weak_topics: list[str] = []

        for ans in answers:
            qid = ans.get("question_id")
            selected_idx = ans.get("selected_index", -1)
            q = question_map.get(qid)
            correct_idx = q.get("correct_index", 0) if q else 0
            is_correct = selected_idx == correct_idx
            # Topic attribution must come from the stored quiz question, not the client.
            q_topic = q.get("topic") if q else "General"

            if not is_correct and q_topic:
                weak_topics.append(str(q_topic))

            evaluated.append(
                {
                    "question_id": qid,
                    "selected_index": selected_idx,
                    "correct_index": correct_idx,
                    "correct": is_correct,
                    "topic": q_topic,
                }
            )

        total = len(evaluated)
        correct_count = sum(1 for item in evaluated if item["correct"])
        score = round((correct_count / max(1, total)) * 100)
        unique_weak = list(dict.fromkeys(weak_topics))

        attempt_answers = {
            "evaluated": evaluated,
            "weak_topics": unique_weak,
            "correct_count": correct_count,
        }

        attempt = await self._quiz_repo.create_attempt(
            quiz_id=quiz_id,
            user_id=user_id,
            answers=attempt_answers,
            score=score,
            total=total,
        )
        await self._revision_service.record_attempt(user_id, evaluated)
        await self._s.commit()
        return attempt, unique_weak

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
        except Exception:
            pass

        try:
            parsed = json.loads(clean_text)
            questions_list = parsed.get("questions") if isinstance(parsed, dict) else parsed
            if not isinstance(questions_list, list):
                return []
            validated = []
            for item in questions_list:
                if not isinstance(item, dict):
                    continue
                validated.append(
                    {
                        "id": str(uuid.uuid4()),
                        "question": str(item.get("question", "")),
                        "options": [str(option) for option in item.get("options", [])],
                        "correct_index": int(item.get("correct_index", 0)),
                        "explanation": str(item.get("explanation", "")),
                        "difficulty": str(item.get("difficulty", "medium")),
                        "topic": str(item.get("topic", default_topic)),
                    }
                )
            return validated
        except Exception as exc:
            logger.warning(
                "Failed to parse AI quiz response as JSON: %s\nRaw: %s", exc, raw_text[:200]
            )
            return []
