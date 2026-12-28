"""Study Planner service: orchestrates AI plan generation, item scheduling, and tracking."""

from __future__ import annotations

import json
import logging
import time
import uuid
from datetime import date
from typing import Any

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from api.ai.base import ChatMessage
from api.ai.factory import get_task_llm_provider
from api.ai.prompts.planner import build_planner_prompt
from api.core.cache import CacheService
from api.core.config import settings
from api.core.errors import AppError, NotFoundError, UnprocessableEntityError, request_id_ctx
from api.db.models.learning import StudyPlan, StudyPlanItem
from api.db.repositories.identity_repository import IdentityRepository
from api.db.repositories.quiz_repository import QuizRepository
from api.db.repositories.study_plan_repository import StudyPlanRepository
from api.schemas.ai_contracts import StudyPlanGenerationSchema

logger = logging.getLogger(__name__)


class StudyPlannerService:
    """Business logic for generating and managing personalized study plans."""

    def __init__(
        self,
        session: AsyncSession,
        cache: CacheService | None = None,
        redis_client: Redis | None = None,
    ) -> None:
        self._s = session
        self._plan_repo = StudyPlanRepository(session)
        self._quiz_repo = QuizRepository(session)
        self._identity_repo = IdentityRepository(session)
        self._cache = cache
        self._redis = redis_client

    async def list_plans(
        self, user_id: uuid.UUID, *, limit: int = 50, offset: int = 0
    ) -> tuple[list[dict[str, Any]], int]:
        plans, total = await self._plan_repo.list_plans(user_id, limit=limit, offset=offset)
        result = []
        for p in plans:
            items = await self._plan_repo.get_plan_items(p.id, user_id)
            result.append(self._format_plan_dict(p, items))
        return result, total

    async def get_plan(self, plan_id: uuid.UUID, user_id: uuid.UUID) -> dict[str, Any]:
        plan = await self._plan_repo.get_plan(plan_id, user_id)
        if not plan:
            raise NotFoundError("Study plan not found")
        items = await self._plan_repo.get_plan_items(plan_id, user_id)
        return self._format_plan_dict(plan, items)

    async def delete_plan(self, plan_id: uuid.UUID, user_id: uuid.UUID) -> None:
        deleted = await self._plan_repo.delete_plan(plan_id, user_id)
        if not deleted:
            raise NotFoundError("Study plan not found")
        await self._s.commit()

    async def toggle_item(
        self, item_id: uuid.UUID, user_id: uuid.UUID, completed: bool | None = None
    ) -> StudyPlanItem:
        item = await self._plan_repo.toggle_item(item_id, user_id, completed=completed)
        if not item:
            raise NotFoundError("Study plan item not found")
        await self._s.commit()
        return item

    async def generate_plan(
        self,
        user_id: uuid.UUID,
        *,
        goal: str,
        exam_date_str: str | None = None,
        subjects: list[str] | None = None,
        daily_hours: float = 2.0,
    ) -> dict[str, Any]:
        parsed_exam_date: date | None = None
        if exam_date_str:
            try:
                parsed_exam_date = date.fromisoformat(exam_date_str)
            except ValueError:
                pass

        # Retrieve student weak topics from quiz history to prioritize
        weak_topics = await self._quiz_repo.get_recent_weak_topics(user_id, limit=10)

        # Retrieve student curriculum profile
        profile = await self._identity_repo.get_profile(user_id)
        curriculum = profile.curriculum if (profile and profile.curriculum) else "general"

        prompt = self._build_planner_prompt(
            goal=goal,
            exam_date=str(parsed_exam_date) if parsed_exam_date else "Not specified",
            subjects=", ".join(subjects) if subjects else "General Core Subjects",
            daily_hours=daily_hours,
            curriculum=curriculum,
            weak_topics=", ".join(weak_topics) if weak_topics else "None detected yet",
        )

        # Release read-only DB work before the provider stream.
        await self._s.commit()
        provider = await get_task_llm_provider(
            self._s,
            task_type="study_plan_generation",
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
            task_type="study_plan_generation",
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
                    task_type="study_plan_generation",
                    attempts=attempts,
                    request_id=request_id_ctx.get() or None,
                )
            else:
                await usage_service.record_provider_call(
                    operation_id=operation_id,
                    provider_call_index=0,
                    user_id=user_id,
                    task_type="study_plan_generation",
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
            "You are a strict JSON study plan generator. Output raw JSON only with no markdown."
        )
        try:
            async for chunk in provider.stream(
                messages,
                model=settings.gemini_model,
                temperature=0.2,
                system_prompt=system_prompt,
                response_schema=StudyPlanGenerationSchema,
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
            logger.error("LLM study plan generation failed: %s", exc)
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
                logger.exception("Could not persist failed study-plan usage")
            raise AppError(
                code="AI_GENERATION_FAILED",
                message="Failed to generate study plan",
                status_code=502,
            ) from exc

        items_data = self._parse_items_json(collected_text)
        if not items_data:
            raise UnprocessableEntityError(
                "AI returned an invalid study plan format. Please try again."
            )

        plan = await self._plan_repo.create_plan(
            user_id=user_id,
            goal=goal,
            exam_date=parsed_exam_date,
        )
        created_items = await self._plan_repo.create_plan_items(
            plan_id=plan.id,
            user_id=user_id,
            items=items_data,
        )
        await self._s.commit()
        return self._format_plan_dict(plan, created_items)

    def _format_plan_dict(self, plan: StudyPlan, items: list[StudyPlanItem]) -> dict[str, Any]:
        return {
            "id": plan.id,
            "user_id": plan.user_id,
            "goal": plan.goal,
            "exam_date": str(plan.exam_date) if plan.exam_date else None,
            "items": [
                {
                    "id": str(it.id),
                    "scheduled_date": str(it.scheduled_date),
                    "subject": it.subject,
                    "topic": it.topic,
                    "duration_minutes": it.duration_minutes,
                    "completed": it.completed,
                }
                for it in items
            ],
            "created_at": plan.created_at,
        }

    def _build_planner_prompt(
        self,
        *,
        goal: str,
        exam_date: str,
        subjects: str,
        daily_hours: float,
        curriculum: str,
        weak_topics: str,
    ) -> str:
        today = date.today().isoformat()
        date_instruction = (
            f"The plan should target the exam date: {exam_date} starting from {today}."
            if exam_date
            else f"No fixed exam date was given — build a focused 7-day plan starting from {today}."
        )
        weak_context = (
            "The student has recently struggled with these specific sub-topics in quizzes — "
            f"prioritize extra time on these where they overlap: {weak_topics}."
            if weak_topics
            else None
        )
        base_prompt = build_planner_prompt(
            exam_name=goal,
            subjects=subjects,
            date_instruction=date_instruction,
            hours_per_day=daily_hours,
            curriculum=curriculum,
            weak_topics_context=weak_context,
        )
        json_schema_prompt = f"""

--- JSON RESPONSE REQUIREMENT ---
You must return ONLY a valid JSON object matching this schema:
{{
  "items": [
    {{
      "scheduled_date": "{today}",
      "subject": "Mathematics",
      "topic": "Quadratic Equations",
      "task": "Complete 10 practice questions on factorising quadratics.",
      "duration_minutes": 60,
      "priority": "high",
      "completed": false
    }}
  ]
}}
Do NOT output code fences (```json). Raw JSON only."""
        return base_prompt + json_schema_prompt

    def _parse_items_json(self, raw_text: str) -> list[dict[str, Any]]:
        clean_text = raw_text.strip()
        if clean_text.startswith("```json"):
            clean_text = clean_text[7:]
        elif clean_text.startswith("```"):
            clean_text = clean_text[3:]
        if clean_text.endswith("```"):
            clean_text = clean_text[:-3]
        clean_text = clean_text.strip()

        try:
            # First try parsing via strict Pydantic model contract
            plan_contract = StudyPlanGenerationSchema.model_validate_json(clean_text)
            return [
                {
                    "id": str(uuid.uuid4()),
                    "scheduled_date": it.scheduled_date,
                    "subject": it.subject,
                    "topic": it.topic,
                    "duration_minutes": it.duration_minutes,
                    "completed": it.completed,
                }
                for it in plan_contract.items
            ]
        except Exception:
            pass

        try:
            parsed = json.loads(clean_text)
            items = parsed.get("items") if isinstance(parsed, dict) else parsed
            if not isinstance(items, list):
                return []
            validated = []
            for it in items:
                if not isinstance(it, dict):
                    continue
                validated.append(
                    {
                        "id": str(uuid.uuid4()),
                        "scheduled_date": str(it.get("scheduled_date", date.today().isoformat())),
                        "subject": str(it.get("subject", "General")),
                        "topic": str(it.get("topic", "Study Topic")),
                        "duration_minutes": int(it.get("duration_minutes", 45)),
                        "completed": bool(it.get("completed", False)),
                    }
                )
            return validated
        except Exception as exc:
            logger.warning("Failed to parse AI study plan JSON: %s", exc)
            return []
