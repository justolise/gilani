"""Durable AI provider usage metering and immutable pricing lookup."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import and_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from api.db.models.ai_billing import AIModelCatalog, AIModelPriceVersion, AIUsageEvent
from api.schemas.ai_billing import AIUsageHistoryItem
from api.services.ai_usage_metering import calculate_usage_cost, normalize_provider_usage


class AIUsageService:
    """Persist one idempotent record per provider invocation.

    This service never commits. The caller owns the transaction so usage,
    assistant-message state and any eventual credit settlement can be committed
    atomically.
    """

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def _current_price(
        self,
        provider_key: str,
        model_key: str,
        at: datetime,
    ) -> tuple[AIModelCatalog | None, AIModelPriceVersion | None]:
        model_result = await self._db.execute(
            select(AIModelCatalog).where(
                AIModelCatalog.provider_key == provider_key,
                AIModelCatalog.model_key == model_key,
            )
        )
        model = model_result.scalar_one_or_none()
        if model is None:
            return None, None

        price_result = await self._db.execute(
            select(AIModelPriceVersion)
            .where(
                AIModelPriceVersion.model_id == model.id,
                AIModelPriceVersion.effective_from <= at,
                (AIModelPriceVersion.effective_to.is_(None))
                | (AIModelPriceVersion.effective_to > at),
            )
            .order_by(AIModelPriceVersion.version.desc())
            .limit(1)
        )
        return model, price_result.scalar_one_or_none()

    async def record_provider_call(
        self,
        *,
        operation_id: uuid.UUID,
        provider_call_index: int,
        user_id: uuid.UUID | None,
        task_type: str,
        billing_scope: str = "user",
        provider_key: str,
        model_key: str,
        raw_usage: dict[str, Any] | None,
        fallback_total_tokens: int = 0,
        assistant_message_id: uuid.UUID | None = None,
        request_id: str | None = None,
        status: str = "completed",
        latency_ms: int | None = None,
        error_code: str | None = None,
        routing_policy_version: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> AIUsageEvent:
        """Record actual usage, preserving raw provider fields for reconciliation."""
        if billing_scope not in {"user", "platform"}:
            raise ValueError("Unsupported AI usage billing scope.")
        if (billing_scope == "user" and user_id is None) or (
            billing_scope == "platform" and user_id is not None
        ):
            raise ValueError("AI usage user_id must match its billing scope.")
        if provider_call_index < 0:
            raise ValueError("Provider call index cannot be negative.")
        if billing_scope == "platform" and task_type != "global_resource_embedding":
            raise ValueError("Platform usage is restricted to global curriculum ingestion.")
        if billing_scope == "platform":
            from api.db.session import set_rls_service_context

            await set_rls_service_context(self._db, "curriculum_ingestion")

        now = datetime.now(UTC)
        provider = provider_key.strip().lower()
        _model, price = await self._current_price(provider, model_key, now)
        usage = normalize_provider_usage(
            provider,
            raw_usage,
            fallback_total_tokens=fallback_total_tokens,
        )
        cost = calculate_usage_cost(usage, price, task_type=task_type)

        values = {
            "id": uuid.uuid4(),
            "operation_id": operation_id,
            "provider_call_index": provider_call_index,
            "user_id": user_id,
            "billing_scope": billing_scope,
            "assistant_message_id": assistant_message_id,
            "request_id": request_id,
            "task_type": task_type,
            "provider_key": provider,
            "model_key": model_key,
            "status": status,
            "usage_source": usage.usage_source,
            "input_tokens": usage.input_tokens,
            "output_tokens": usage.output_tokens,
            "cached_input_tokens": usage.cached_input_tokens,
            "cache_write_input_tokens": usage.cache_write_input_tokens,
            "reasoning_tokens": usage.reasoning_tokens,
            "total_tokens": usage.total_tokens,
            "modality_usage": usage.modality_usage or {},
            "provider_usage": usage.provider_usage or {},
            "provider_cost_usd": cost.provider_cost_usd,
            "quoted_customer_charge_credits": (
                cost.customer_charge_credits if billing_scope == "user" else None
            ),
            "quoted_customer_charge_exact": (
                cost.customer_charge_exact if billing_scope == "user" else None
            ),
            "price_version_id": price.id if price else None,
            "routing_policy_version": routing_policy_version,
            "latency_ms": max(latency_ms, 0) if latency_ms is not None else None,
            "error_code": error_code[:64] if error_code is not None else None,
            "metadata_": metadata or {},
            "created_at": now,
        }

        statement = (
            insert(AIUsageEvent)
            .values(**values)
            .on_conflict_do_nothing(constraint="uq_ai_usage_operation_call")
            .returning(AIUsageEvent.id)
        )
        inserted_id = (await self._db.execute(statement)).scalar_one_or_none()
        if inserted_id is not None:
            result = await self._db.execute(
                select(AIUsageEvent).where(AIUsageEvent.id == inserted_id)
            )
            return result.scalar_one()

        existing_result = await self._db.execute(
            select(AIUsageEvent).where(
                AIUsageEvent.operation_id == operation_id,
                AIUsageEvent.provider_call_index == provider_call_index,
            )
        )
        existing = existing_result.scalar_one_or_none()
        if existing is None:
            raise RuntimeError("AI usage idempotency conflict could not be resolved.")
        if (
            existing.user_id != user_id
            or existing.billing_scope != billing_scope
            or existing.provider_key != provider
            or existing.model_key != model_key
            or existing.task_type != task_type
        ):
            raise RuntimeError("AI usage operation ID was reused across different billing scopes.")
        return existing

    async def record_provider_attempts(
        self,
        *,
        operation_id: uuid.UUID,
        user_id: uuid.UUID,
        task_type: str,
        attempts: list[dict[str, Any]],
        assistant_message_id: uuid.UUID | None = None,
        request_id: str | None = None,
        routing_policy_version: str | None = None,
    ) -> list[AIUsageEvent]:
        """Persist every fallback attempt under a distinct provider-call index."""
        events: list[AIUsageEvent] = []
        for index, attempt in enumerate(attempts):
            raw_usage = attempt.get("raw_usage")
            events.append(
                await self.record_provider_call(
                    operation_id=operation_id,
                    provider_call_index=index,
                    user_id=user_id,
                    task_type=task_type,
                    provider_key=str(attempt.get("provider_key") or "unknown"),
                    model_key=str(attempt.get("model_key") or "unknown"),
                    raw_usage=raw_usage if isinstance(raw_usage, dict) else None,
                    fallback_total_tokens=int(attempt.get("fallback_total_tokens") or 0),
                    assistant_message_id=assistant_message_id,
                    request_id=request_id,
                    status=str(attempt.get("status") or "unknown"),
                    latency_ms=attempt.get("latency_ms"),
                    error_code=attempt.get("error_code"),
                    routing_policy_version=routing_policy_version,
                    metadata={
                        "finish_reason": attempt.get("finish_reason"),
                        "fallback_attempt": True,
                    },
                )
            )
        return events


async def list_user_ai_usage_history(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    limit: int,
    offset: int,
) -> list[AIUsageHistoryItem]:
    """Return learner-safe AI usage history using configured catalog display names."""
    result = await db.execute(
        select(AIUsageEvent, AIModelCatalog.display_name)
        .outerjoin(
            AIModelCatalog,
            and_(
                AIModelCatalog.provider_key == AIUsageEvent.provider_key,
                AIModelCatalog.model_key == AIUsageEvent.model_key,
            ),
        )
        .where(
            AIUsageEvent.user_id == user_id,
            AIUsageEvent.billing_scope == "user",
        )
        .order_by(AIUsageEvent.created_at.desc(), AIUsageEvent.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return [
        AIUsageHistoryItem(
            operation_id=event.operation_id,
            created_at=event.created_at,
            task_type=event.task_type,
            display_name=display_name,
            status=event.status,
            usage_source=event.usage_source,
            input_tokens=event.input_tokens,
            output_tokens=event.output_tokens,
            cached_input_tokens=event.cached_input_tokens,
            reasoning_tokens=event.reasoning_tokens,
            total_tokens=event.total_tokens,
            quoted_customer_charge_credits=event.quoted_customer_charge_credits,
            quoted_customer_charge_exact=event.quoted_customer_charge_exact,
        )
        for event, display_name in result.all()
    ]
