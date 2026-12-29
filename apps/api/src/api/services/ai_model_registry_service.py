"""Admin-managed AI model catalogue, price versions and task routing policies."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from api.core.config import settings
from api.core.errors import (
    BadRequestError,
    ConflictError,
    NotFoundError,
    request_id_ctx,
)
from api.db.models.ai_billing import (
    AIModelCatalog,
    AIModelPriceVersion,
    AITaskRoutingPolicy,
    PlanEntitlement,
)
from api.db.models.audit import AuditLog
from api.db.models.commerce import OutboxEvent
from api.schemas.ai_billing import (
    AIModelCreateRequest,
    AIModelPriceCreateRequest,
    AIModelUpdateRequest,
    AITaskRoutingPolicyUpsertRequest,
)

_ALLOWED_TASKS = frozenset(
    {
        "chat",
        "quiz_generation",
        "study_plan_generation",
        "thread_title",
        "rag_query_embedding",
        "quiz_rag_embedding",
        "note_embedding",
        "global_resource_embedding",
        "audio_transcription",
    }
)
_EMBEDDING_ROUTING_TASKS = frozenset(
    {"rag_query_embedding", "quiz_rag_embedding", "note_embedding"}
)
_ALLOWED_ROUTING_TASKS = frozenset(
    {
        "chat",
        "quiz_generation",
        "study_plan_generation",
        "thread_title",
        "audio_transcription",
        *_EMBEDDING_ROUTING_TASKS,
    }
)


class AIModelRegistryService:
    """Owns admin changes to model availability, price history and routing policy."""

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def list_models(
        self,
    ) -> tuple[list[tuple[AIModelCatalog, AIModelPriceVersion | None]], int]:
        now = datetime.now(UTC)
        total = int((await self._db.execute(select(func.count(AIModelCatalog.id)))).scalar_one())
        models = (
            (
                await self._db.execute(
                    select(AIModelCatalog).order_by(
                        AIModelCatalog.routing_priority.asc(),
                        AIModelCatalog.provider_key.asc(),
                        AIModelCatalog.model_key.asc(),
                    )
                )
            )
            .scalars()
            .all()
        )
        if not models:
            return [], total

        prices = (
            (
                await self._db.execute(
                    select(AIModelPriceVersion)
                    .where(
                        AIModelPriceVersion.model_id.in_([model.id for model in models]),
                        AIModelPriceVersion.effective_from <= now,
                        or_(
                            AIModelPriceVersion.effective_to.is_(None),
                            AIModelPriceVersion.effective_to > now,
                        ),
                    )
                    .order_by(AIModelPriceVersion.version.desc())
                )
            )
            .scalars()
            .all()
        )
        active_prices: dict[uuid.UUID, AIModelPriceVersion] = {}
        for price in prices:
            active_prices.setdefault(price.model_id, price)
        return [(model, active_prices.get(model.id)) for model in models], total

    async def list_prices(self, model_id: uuid.UUID) -> tuple[list[AIModelPriceVersion], int]:
        await self._get_model(model_id)
        stmt = (
            select(AIModelPriceVersion)
            .where(AIModelPriceVersion.model_id == model_id)
            .order_by(AIModelPriceVersion.version.desc())
        )
        items = (await self._db.execute(stmt)).scalars().all()
        return list(items), len(items)

    async def create_model(
        self, payload: AIModelCreateRequest, actor_id: uuid.UUID
    ) -> AIModelCatalog:
        tasks = self._validate_tasks(payload.supported_tasks)
        if (
            payload.context_window_tokens is not None
            and payload.max_output_tokens is not None
            and payload.max_output_tokens > payload.context_window_tokens
        ):
            raise BadRequestError("Model output limit cannot exceed its context window.")
        model = AIModelCatalog(
            id=uuid.uuid4(),
            provider_key=payload.provider_key,
            model_key=payload.model_key.strip(),
            display_name=payload.display_name.strip(),
            supported_tasks=tasks,
            capabilities=payload.capabilities,
            context_window_tokens=payload.context_window_tokens,
            max_output_tokens=payload.max_output_tokens,
            enabled=payload.enabled,
            routing_priority=payload.routing_priority,
            metadata_=payload.metadata,
        )
        self._db.add(model)
        self._add_audit(
            actor_id,
            "admin.ai.model_created",
            model.id,
            {
                "provider_key": model.provider_key,
                "model_key": model.model_key,
                "supported_tasks": tasks,
                "enabled": model.enabled,
            },
        )
        try:
            await self._db.commit()
        except IntegrityError as exc:
            await self._db.rollback()
            raise ConflictError("That provider/model combination already exists.") from exc
        await self._db.refresh(model)
        return model

    async def update_model(
        self,
        model_id: uuid.UUID,
        payload: AIModelUpdateRequest,
        actor_id: uuid.UUID,
    ) -> AIModelCatalog:
        model = await self._get_model(model_id, lock=True)
        changes: dict[str, Any] = {}
        fields = payload.model_fields_set
        for field in (
            "display_name",
            "supported_tasks",
            "capabilities",
            "context_window_tokens",
            "max_output_tokens",
            "enabled",
            "routing_priority",
            "metadata",
        ):
            if field not in fields:
                continue
            value = getattr(payload, field)
            if (
                field
                in {
                    "display_name",
                    "supported_tasks",
                    "capabilities",
                    "enabled",
                    "routing_priority",
                }
                and value is None
            ):
                raise BadRequestError(f"{field} cannot be null.")
            if field == "supported_tasks" and value is not None:
                value = self._validate_tasks(value)
            if field == "metadata":
                model.__setattr__("metadata_", value or {})
            else:
                setattr(model, field, value)
            changes[field] = value

        if not changes:
            raise BadRequestError("Provide at least one model field to update.")
        if (
            model.context_window_tokens is not None
            and model.max_output_tokens is not None
            and model.max_output_tokens > model.context_window_tokens
        ):
            raise BadRequestError("Model output limit cannot exceed its context window.")
        if any(
            field in changes
            for field in (
                "enabled",
                "supported_tasks",
                "context_window_tokens",
                "max_output_tokens",
            )
        ) and await self._model_has_enabled_policy(model_id):
            raise ConflictError(
                "Disable every enabled routing policy using this model before changing its "
                "availability, task support or token limits."
            )

        self._add_audit(
            actor_id,
            "admin.ai.model_updated",
            model.id,
            {"changed_fields": sorted(changes)},
        )
        await self._db.commit()
        await self._db.refresh(model)
        return model

    async def create_price_version(
        self,
        model_id: uuid.UUID,
        payload: AIModelPriceCreateRequest,
        actor_id: uuid.UUID,
    ) -> AIModelPriceVersion:
        model = await self._get_model(model_id, lock=True)
        effective_from = payload.effective_from or datetime.now(UTC)
        if effective_from.tzinfo is None:
            raise BadRequestError("Price effective_from must include a timezone.")

        latest = (
            await self._db.execute(
                select(AIModelPriceVersion)
                .where(AIModelPriceVersion.model_id == model_id)
                .order_by(AIModelPriceVersion.version.desc())
                .limit(1)
                .with_for_update()
            )
        ).scalar_one_or_none()
        current = latest if latest is not None and latest.effective_to is None else None
        if (
            latest is not None
            and latest.effective_to is not None
            and effective_from < latest.effective_to
        ):
            raise BadRequestError("The new price version would overlap an existing version.")
        max_version = await self._db.scalar(
            select(func.max(AIModelPriceVersion.version)).where(
                AIModelPriceVersion.model_id == model_id
            )
        )
        version = int(max_version or 0) + 1
        if current is not None:
            if effective_from <= current.effective_from:
                raise BadRequestError(
                    "A new price version must start after the current version's start."
                )
            current.effective_to = effective_from

        price = AIModelPriceVersion(
            id=uuid.uuid4(),
            model_id=model.id,
            version=version,
            currency=payload.currency,
            input_usd_per_million=payload.input_usd_per_million,
            output_usd_per_million=payload.output_usd_per_million,
            cached_input_usd_per_million=payload.cached_input_usd_per_million,
            reasoning_usd_per_million=payload.reasoning_usd_per_million,
            cache_write_usd_per_million=payload.cache_write_usd_per_million,
            input_credits_per_million=payload.input_credits_per_million,
            output_credits_per_million=payload.output_credits_per_million,
            cached_input_credits_per_million=payload.cached_input_credits_per_million,
            reasoning_credits_per_million=payload.reasoning_credits_per_million,
            cache_write_credits_per_million=payload.cache_write_credits_per_million,
            audio_input_usd_per_million=payload.audio_input_usd_per_million,
            audio_input_credits_per_million=payload.audio_input_credits_per_million,
            audio_usd_per_minute=payload.audio_usd_per_minute,
            audio_credits_per_minute=payload.audio_credits_per_minute,
            audio_input_usd_per_minute=payload.audio_input_usd_per_minute,
            audio_output_usd_per_minute=payload.audio_output_usd_per_minute,
            audio_input_credits_per_minute=payload.audio_input_credits_per_minute,
            audio_output_credits_per_minute=payload.audio_output_credits_per_minute,
            effective_from=effective_from,
            source_reference=payload.source_reference.strip(),
            created_by=actor_id,
            created_at=datetime.now(UTC),
        )
        self._db.add(price)
        self._db.add(
            OutboxEvent(
                id=uuid.uuid4(),
                event_type="admin.ai_model_price_version_created",
                payload={
                    "provider_key": model.provider_key,
                    "model_key": model.model_key,
                    "display_name": model.display_name,
                    "version": version,
                    "currency": payload.currency,
                    "input_usd_per_million": str(payload.input_usd_per_million),
                    "output_usd_per_million": str(payload.output_usd_per_million),
                    "effective_from": effective_from.isoformat(),
                    "source_reference": payload.source_reference.strip(),
                },
                status="pending",
                attempts=0,
                created_at=datetime.now(UTC),
            )
        )
        self._add_audit(
            actor_id,
            "admin.ai.price_version_created",
            model.id,
            {
                "model_id": str(model.id),
                "version": version,
                "source_reference": payload.source_reference.strip(),
                "effective_from": effective_from.isoformat(),
            },
        )
        try:
            await self._db.commit()
        except IntegrityError as exc:
            await self._db.rollback()
            raise ConflictError(
                "The model price version conflicts with an existing version."
            ) from exc
        await self._db.refresh(price)
        return price

    async def list_routing_policies(self) -> tuple[list[AITaskRoutingPolicy], int]:
        stmt = select(AITaskRoutingPolicy).order_by(
            AITaskRoutingPolicy.task_type.asc(),
            AITaskRoutingPolicy.plan_key.asc(),
        )
        items = (await self._db.execute(stmt)).scalars().all()
        return list(items), len(items)

    async def upsert_routing_policy(
        self,
        payload: AITaskRoutingPolicyUpsertRequest,
        actor_id: uuid.UUID,
    ) -> AITaskRoutingPolicy:
        if payload.task_type not in _ALLOWED_ROUTING_TASKS:
            raise BadRequestError("Unsupported AI task type.")
        if payload.plan_key != "*":
            plan_result = await self._db.execute(
                select(PlanEntitlement).where(PlanEntitlement.plan_key == payload.plan_key)
            )
            plan = plan_result.scalar_one_or_none()
            if plan is None or not plan.enabled:
                raise BadRequestError(
                    "The routing policy plan key is not an enabled plan entitlement."
                )
            if (
                payload.max_operation_credits is not None
                and payload.max_operation_credits > plan.max_operation_credits
            ):
                raise BadRequestError(
                    "The routing policy credit cap cannot exceed the plan operation cap."
                )
        if payload.primary_model_id in payload.fallback_model_ids:
            raise BadRequestError("The primary model cannot also be a fallback model.")
        if payload.fallback_model_ids and not payload.allow_fallback:
            raise BadRequestError("Fallback models require allow_fallback=true.")

        embedding_task = payload.task_type in _EMBEDDING_ROUTING_TASKS
        if payload.enabled and (
            payload.max_input_tokens is None
            or (not embedding_task and payload.max_output_tokens is None)
            or payload.max_operation_cost_usd is None
        ):
            required = (
                "input-token and provider-cost budgets"
                if embedding_task
                else "input, output and provider-cost budgets"
            )
            raise BadRequestError(f"Enabled routing policies require {required}.")
        model_ids = [payload.primary_model_id, *payload.fallback_model_ids]
        models = (
            (
                await self._db.execute(
                    select(AIModelCatalog).where(AIModelCatalog.id.in_(model_ids)).with_for_update()
                )
            )
            .scalars()
            .all()
        )
        model_map = {model.id: model for model in models}
        if len(model_map) != len(set(model_ids)):
            raise NotFoundError("One or more routing models do not exist.")

        now = datetime.now(UTC)
        for model_id in model_ids:
            model = model_map[model_id]
            if not payload.enabled:
                continue
            if payload.task_type not in (model.supported_tasks or []):
                raise BadRequestError(
                    f"Model {model.model_key} does not support task {payload.task_type}."
                )
            if not model.enabled:
                raise BadRequestError(f"Model {model.model_key} is disabled.")
            if embedding_task:
                if model.provider_key != "gemini":
                    raise BadRequestError(
                        "Embedding routing currently supports Gemini embedding models only."
                    )
                if (model.capabilities or {}).get("embedding_dimensions") != 768:
                    raise BadRequestError(
                        f"Embedding model {model.model_key} must declare embedding_dimensions=768."
                    )
                if (
                    model.context_window_tokens is None
                    or payload.max_input_tokens is None
                    or payload.max_input_tokens > model.context_window_tokens
                ):
                    raise BadRequestError(
                        f"Embedding model {model.model_key} must define a context window "
                        "at least as large as the input-token budget."
                    )
            else:
                if model.context_window_tokens is None or model.max_output_tokens is None:
                    raise BadRequestError(
                        f"Model {model.model_key} must define context and output limits "
                        "before routing."
                    )
                if (
                    payload.max_input_tokens is not None
                    and payload.max_output_tokens is not None
                    and payload.max_input_tokens + payload.max_output_tokens
                    > model.context_window_tokens
                ):
                    raise BadRequestError(
                        f"Combined input/output budget exceeds the context window "
                        f"for {model.model_key}."
                    )
                if (
                    payload.max_output_tokens is not None
                    and model.max_output_tokens is not None
                    and payload.max_output_tokens > model.max_output_tokens
                ):
                    raise BadRequestError(
                        f"Output budget exceeds the configured maximum for {model.model_key}."
                    )
            if not self._provider_configured(model.provider_key, payload.task_type):
                raise BadRequestError(
                    f"Provider credentials for {model.provider_key} are not configured."
                )
            active_price = await self._active_price(model_id, now)
            if active_price is None:
                raise BadRequestError(
                    f"Model {model.model_key} needs an active price version before routing."
                )

        policy = (
            await self._db.execute(
                select(AITaskRoutingPolicy)
                .where(
                    AITaskRoutingPolicy.task_type == payload.task_type,
                    AITaskRoutingPolicy.plan_key == payload.plan_key,
                )
                .with_for_update()
            )
        ).scalar_one_or_none()
        if policy is None:
            policy = AITaskRoutingPolicy(
                id=uuid.uuid4(),
                task_type=payload.task_type,
                plan_key=payload.plan_key,
                version=1,
                created_by=actor_id,
            )
            self._db.add(policy)
        else:
            policy.version += 1

        policy.primary_model_id = payload.primary_model_id
        policy.fallback_model_ids = [str(item) for item in payload.fallback_model_ids]
        policy.allow_fallback = payload.allow_fallback
        policy.max_input_tokens = payload.max_input_tokens
        policy.max_output_tokens = payload.max_output_tokens
        policy.max_operation_cost_usd = payload.max_operation_cost_usd
        policy.max_operation_credits = payload.max_operation_credits
        policy.enabled = payload.enabled
        policy.updated_by = actor_id
        self._add_audit(
            actor_id,
            "admin.ai.routing_policy_updated",
            policy.id,
            {
                "task_type": policy.task_type,
                "plan_key": policy.plan_key,
                "version": policy.version,
                "primary_model_id": str(policy.primary_model_id),
                "fallback_model_ids": policy.fallback_model_ids,
                "enabled": policy.enabled,
            },
        )
        try:
            await self._db.commit()
        except IntegrityError as exc:
            await self._db.rollback()
            raise ConflictError("The routing policy conflicts with an existing policy.") from exc
        await self._db.refresh(policy)
        return policy

    async def _get_model(self, model_id: uuid.UUID, *, lock: bool = False) -> AIModelCatalog:
        stmt = select(AIModelCatalog).where(AIModelCatalog.id == model_id)
        if lock:
            stmt = stmt.with_for_update()
        model = (await self._db.execute(stmt)).scalar_one_or_none()
        if model is None:
            raise NotFoundError("AI model not found.")
        return model

    async def _active_price(self, model_id: uuid.UUID, now: datetime) -> AIModelPriceVersion | None:
        stmt = (
            select(AIModelPriceVersion)
            .where(
                AIModelPriceVersion.model_id == model_id,
                AIModelPriceVersion.effective_from <= now,
                or_(
                    AIModelPriceVersion.effective_to.is_(None),
                    AIModelPriceVersion.effective_to > now,
                ),
            )
            .order_by(AIModelPriceVersion.version.desc())
            .limit(1)
        )
        return (await self._db.execute(stmt)).scalar_one_or_none()

    async def _model_has_enabled_policy(self, model_id: uuid.UUID) -> bool:
        primary = await self._db.scalar(
            select(func.count(AITaskRoutingPolicy.id)).where(
                AITaskRoutingPolicy.enabled.is_(True),
                AITaskRoutingPolicy.primary_model_id == model_id,
            )
        )
        fallback = await self._db.scalar(
            select(func.count(AITaskRoutingPolicy.id)).where(
                AITaskRoutingPolicy.enabled.is_(True),
                AITaskRoutingPolicy.fallback_model_ids.contains([str(model_id)]),
            )
        )
        return bool(primary or fallback)

    def _validate_tasks(self, tasks: Sequence[str]) -> list[str]:
        if not tasks or any(task not in _ALLOWED_TASKS for task in tasks):
            raise BadRequestError("The model contains an unsupported or empty task list.")
        if len(tasks) != len(set(tasks)):
            raise BadRequestError("Supported tasks must be unique.")
        return list(tasks)

    @staticmethod
    def _provider_configured(provider_key: str, task_type: str | None = None) -> bool:
        if task_type in _EMBEDDING_ROUTING_TASKS and provider_key == "gemini":
            return bool(settings.embedding_api_key or settings.gemini_api_key)
        credentials = {
            "gemini": settings.gemini_api_key,
            "openai": settings.openai_api_key,
            "anthropic": settings.anthropic_api_key,
            "groq": settings.groq_api_key,
        }
        return bool(credentials.get(provider_key))

    def _add_audit(
        self,
        actor_id: uuid.UUID,
        action: str,
        subject_id: uuid.UUID,
        metadata: dict[str, Any],
    ) -> None:
        self._db.add(
            AuditLog(
                id=uuid.uuid4(),
                actor_id=actor_id,
                action=action,
                subject_id=subject_id,
                request_id=request_id_ctx.get() or None,
                metadata_=metadata,
                created_at=datetime.now(UTC),
            )
        )
