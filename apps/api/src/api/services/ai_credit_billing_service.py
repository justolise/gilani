"""Atomic AI credit reservations, settlement and refunds.

The service owns its transaction boundaries because a reservation must be durable
before an external AI provider is called. It never treats provider tokens as wallet
credits; all wallet movements use the customer-credit rates captured on usage events.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, time, timedelta
from decimal import ROUND_CEILING, Decimal
from typing import Any

from sqlalchemy import case, func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from api.core.config import settings
from api.core.errors import (
    AppError,
    BadRequestError,
    ConflictError,
    NotFoundError,
    request_id_ctx,
)
from api.db.models.ai_billing import (
    AICreditReservation,
    AIModelCatalog,
    AIModelPriceVersion,
    AITaskRoutingPolicy,
    AIUsageEvent,
    PlanEntitlement,
)
from api.db.models.audit import AuditLog
from api.db.models.commerce import (
    Subscription,
    WalletAccount,
    WalletLedgerEntry,
)


class AICreditBillingService:
    """Reserve credits before generation and settle only from captured provider usage."""

    _RESERVATION_SAFETY_FACTOR = Decimal("1.20")
    _CREDITS_PER_MILLION = Decimal("1000000")
    _EMBEDDING_TASK_TYPES = frozenset(
        {"rag_query_embedding", "quiz_rag_embedding", "note_embedding"}
    )

    @classmethod
    def _estimate_operation_credits(
        cls,
        prompt_text: str,
        priced_candidates: list[tuple[AIModelCatalog, AIModelPriceVersion]],
        *,
        max_tool_steps: int,
        policy_max_input_tokens: int | None,
        policy_max_output_tokens: int | None,
    ) -> int:
        """Estimate a bounded worst-case reserve across tool steps and fallback models.

        UTF-8 bytes / 2 is intentionally conservative for a preflight estimate.
        Actual provider usage remains authoritative at settlement.
        """
        if not 1 <= max_tool_steps <= 8:
            raise ValueError("AI tool steps must be between 1 and 8.")
        if not prompt_text.strip() or not priced_candidates:
            raise ValueError("A prompt and at least one priced model are required.")

        prompt_bytes = len(prompt_text.encode("utf-8"))
        prompt_tokens = max(1, (prompt_bytes + 1) // 2)
        total_input_tokens = 0
        total_output_tokens = 0
        total_customer_credits = Decimal("0")

        for model, price in priced_candidates:
            context_window = model.context_window_tokens
            if model.max_output_tokens is not None and policy_max_output_tokens is not None:
                per_step_policy_cap = max(
                    1, policy_max_output_tokens // (max_tool_steps * len(priced_candidates))
                )
                output_cap = min(model.max_output_tokens, per_step_policy_cap)
            else:
                output_cap = model.max_output_tokens or policy_max_output_tokens
            if context_window is None or output_cap is None:
                raise AppError(
                    "AI_BILLING_NOT_CONFIGURED",
                    "Every billable model needs a context window and output-token limit "
                    "before customer billing can be enabled.",
                    503,
                )
            if context_window <= output_cap or output_cap <= 0:
                raise AppError(
                    "AI_BILLING_NOT_CONFIGURED",
                    "The model output limit must be lower than its context window.",
                    503,
                )

            candidate_input_tokens = 0
            for step_index in range(max_tool_steps):
                step_input_tokens = prompt_tokens + (step_index * output_cap)
                if step_input_tokens + output_cap > context_window:
                    raise AppError(
                        "AI_OPERATION_LIMIT",
                        "The prompt and configured tool-step output budget exceed the "
                        "selected model context window.",
                        402,
                    )
                candidate_input_tokens += step_input_tokens
            candidate_output_tokens = output_cap * max_tool_steps
            total_input_tokens += candidate_input_tokens
            total_output_tokens += candidate_output_tokens

            if price.input_credits_per_million is None or price.output_credits_per_million is None:
                raise AppError(
                    "AI_BILLING_NOT_CONFIGURED",
                    "Every billable model needs active input and output credit rates.",
                    503,
                )
            input_rate = Decimal(price.input_credits_per_million)
            output_rate = Decimal(price.output_credits_per_million)
            cached_rate = (
                Decimal(price.cached_input_credits_per_million)
                if price.cached_input_credits_per_million is not None
                else input_rate
            )
            cache_write_rate = (
                Decimal(price.cache_write_credits_per_million)
                if price.cache_write_credits_per_million is not None
                else input_rate
            )
            reasoning_rate = (
                Decimal(price.reasoning_credits_per_million)
                if price.reasoning_credits_per_million is not None
                else output_rate
            )
            total_customer_credits += Decimal(candidate_input_tokens) * max(
                input_rate, cached_rate, cache_write_rate
            ) + Decimal(candidate_output_tokens) * max(output_rate, reasoning_rate)

        if policy_max_input_tokens is not None and total_input_tokens > policy_max_input_tokens:
            raise AppError(
                "AI_OPERATION_LIMIT",
                "The estimated input-token budget exceeds the configured task policy limit.",
                402,
            )
        if policy_max_output_tokens is not None and total_output_tokens > policy_max_output_tokens:
            raise AppError(
                "AI_OPERATION_LIMIT",
                "The estimated output-token budget exceeds the configured task policy limit.",
                402,
            )

        buffered_credits = (
            total_customer_credits * cls._RESERVATION_SAFETY_FACTOR / cls._CREDITS_PER_MILLION
        ).to_integral_value(rounding=ROUND_CEILING)
        return max(1, int(buffered_credits))

    @classmethod
    def _estimate_embedding_operation_credits(
        cls,
        prompt_text: str,
        priced_candidates: list[tuple[AIModelCatalog, AIModelPriceVersion]],
        *,
        policy_max_input_tokens: int | None,
    ) -> int:
        """Estimate input-only embedding credits across all configured fallback models."""
        if not prompt_text.strip() or not priced_candidates:
            raise ValueError("Embedding text and at least one priced model are required.")

        estimated_input_tokens = max(1, (len(prompt_text.encode("utf-8")) + 1) // 2)
        total_input_tokens = estimated_input_tokens * len(priced_candidates)
        if policy_max_input_tokens is not None and total_input_tokens > policy_max_input_tokens:
            raise AppError(
                "AI_OPERATION_LIMIT",
                "The estimated embedding input exceeds the configured task policy limit.",
                402,
            )

        total_customer_credits = Decimal("0")
        for model, price in priced_candidates:
            if (
                model.context_window_tokens is None
                or estimated_input_tokens > model.context_window_tokens
            ):
                raise AppError(
                    "AI_OPERATION_LIMIT",
                    f"The embedding input exceeds the context window for {model.model_key}.",
                    402,
                )
            if price.input_credits_per_million is None:
                raise AppError(
                    "AI_BILLING_NOT_CONFIGURED",
                    "Every embedding model needs an active input credit rate.",
                    503,
                )
            input_rate = Decimal(price.input_credits_per_million)
            cached_rate = (
                Decimal(price.cached_input_credits_per_million)
                if price.cached_input_credits_per_million is not None
                else input_rate
            )
            cache_write_rate = (
                Decimal(price.cache_write_credits_per_million)
                if price.cache_write_credits_per_million is not None
                else input_rate
            )
            total_customer_credits += Decimal(estimated_input_tokens) * max(
                input_rate, cached_rate, cache_write_rate
            )

        buffered_credits = (
            total_customer_credits * cls._RESERVATION_SAFETY_FACTOR / cls._CREDITS_PER_MILLION
        ).to_integral_value(rounding=ROUND_CEILING)
        return max(1, int(buffered_credits))

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def _set_user_context(self, user_id: uuid.UUID) -> None:
        from api.db.session import set_rls_user_context

        await set_rls_user_context(self._db, user_id)

    async def _wallet_for_update(self, user_id: uuid.UUID) -> WalletAccount:
        statement = (
            insert(WalletAccount)
            .values(
                user_id=user_id,
                balance_tokens=0,
                included_credits_remaining=0,
                billing_hold=False,
            )
            .on_conflict_do_nothing(index_elements=[WalletAccount.user_id])
        )
        await self._db.execute(statement)
        result = await self._db.execute(
            select(WalletAccount).where(WalletAccount.user_id == user_id).with_for_update()
        )
        wallet = result.scalar_one_or_none()
        if wallet is None:
            raise RuntimeError("Could not lock the learner wallet.")
        return wallet

    async def _active_plan_key(self, user_id: uuid.UUID) -> str:
        now = datetime.now(UTC)
        result = await self._db.execute(
            select(Subscription.plan_key)
            .where(
                Subscription.user_id == user_id,
                Subscription.status == "active",
                (Subscription.expires_at.is_(None)) | (Subscription.expires_at > now),
            )
            .order_by(Subscription.created_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none() or "free"

    def _month_window(self, today: date) -> tuple[date, date]:
        start = today.replace(day=1)
        if start.month == 12:
            end = date(start.year + 1, 1, 1)
        else:
            end = date(start.year, start.month + 1, 1)
        return start, end

    async def get_monthly_spend_status(self, user_id: uuid.UUID) -> dict[str, Any]:
        """Return the current learner plan's UTC-month cap and reserved/settled spend."""
        plan_key = await self._active_plan_key(user_id)
        entitlement = await self._db.get(PlanEntitlement, plan_key)
        period_start, period_end = self._month_window(datetime.now(UTC).date())
        spent = await self._monthly_credit_spend(
            user_id=user_id,
            period_start=period_start,
            period_end=period_end,
        )
        cap = (
            entitlement.monthly_credit_spend_cap
            if entitlement is not None and entitlement.enabled
            else None
        )
        included = entitlement.monthly_included_credits if entitlement is not None else 0
        return {
            "plan_key": plan_key,
            "period_start": period_start,
            "period_end": period_end,
            "monthly_included_credits": included,
            "monthly_credit_spend_cap": cap,
            "spent_credits": spent,
            "remaining_credits": max(cap - spent, 0) if cap is not None else None,
        }

    async def _monthly_credit_spend(
        self,
        *,
        user_id: uuid.UUID,
        period_start: date,
        period_end: date,
        exclude_reservation_id: uuid.UUID | None = None,
    ) -> int:
        """Count settled charges and outstanding reservations in one UTC month."""
        start_at = datetime.combine(period_start, time.min, tzinfo=UTC)
        end_at = datetime.combine(period_end, time.min, tzinfo=UTC)
        spent_expression = case(
            (
                AICreditReservation.status == "settled",
                AICreditReservation.settled_credits,
            ),
            (
                AICreditReservation.status == "needs_review",
                func.greatest(
                    AICreditReservation.reserved_credits,
                    AICreditReservation.settled_credits,
                ),
            ),
            else_=AICreditReservation.reserved_credits,
        )
        statement = select(func.coalesce(func.sum(spent_expression), 0)).where(
            AICreditReservation.user_id == user_id,
            AICreditReservation.created_at >= start_at,
            AICreditReservation.created_at < end_at,
            AICreditReservation.status.in_(["reserved", "settled", "needs_review"]),
        )
        if exclude_reservation_id is not None:
            statement = statement.where(AICreditReservation.id != exclude_reservation_id)
        result = await self._db.execute(statement)
        return int(result.scalar_one_or_none() or 0)

    async def _enforce_provider_spend_limits(
        self,
        *,
        provider_keys: list[str],
        operation_cost_cap: Decimal | None,
        now: datetime,
    ) -> None:
        """Reserve monthly provider/global budget under a transaction-scoped lock."""
        # Shared sentinel lock lets requests proceed concurrently while disabled,
        # but prevents an administrator enabling a ceiling mid-reservation.
        await self._db.execute(select(func.commerce.lock_ai_provider_spend_guard()))
        limits_query = text(
            "SELECT provider_key, monthly_limit_usd FROM commerce.get_ai_provider_spend_limits()"
        )
        limits_result = await self._db.execute(limits_query)
        limits = {
            str(row.provider_key): Decimal(row.monthly_limit_usd) for row in limits_result.all()
        }
        if not limits:
            return

        # Serialize reservations across API replicas and workers.
        await self._db.execute(select(func.pg_advisory_xact_lock(74125, 1)))
        limits_result = await self._db.execute(limits_query)
        limits = {
            str(row.provider_key): Decimal(row.monthly_limit_usd) for row in limits_result.all()
        }
        if not limits:
            return
        if operation_cost_cap is None:
            raise AppError(
                "AI_SPEND_LIMIT_NOT_CONFIGURED",
                "This task has no provider-cost reservation cap and cannot run while "
                "monthly provider spend ceilings are enabled.",
                503,
            )

        period_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        if period_start.month == 12:
            period_end = period_start.replace(year=period_start.year + 1, month=1)
        else:
            period_end = period_start.replace(month=period_start.month + 1)

        provider_checks = ["*"] if "*" in limits else []
        provider_checks.extend(
            provider_key for provider_key in sorted(set(provider_keys)) if provider_key in limits
        )
        for provider_key in provider_checks:
            totals_result = await self._db.execute(
                text(
                    "SELECT actual_cost_usd, reserved_cost_usd, unbounded_reservation_count "
                    "FROM commerce.get_ai_provider_spend_totals("
                    ":provider_key, :period_start, :period_end)"
                ),
                {
                    "provider_key": provider_key,
                    "period_start": period_start,
                    "period_end": period_end,
                },
            )
            actual_cost, reserved_cost, unbounded_reservations = totals_result.one()
            if unbounded_reservations:
                raise AppError(
                    "AI_SPEND_LIMIT_REVIEW_REQUIRED",
                    "Existing AI operations without provider-cost caps must finish or be reviewed "
                    "before monthly spend ceilings can be enforced.",
                    503,
                )
            current_spend = Decimal(actual_cost or 0) + Decimal(reserved_cost or 0)
            if current_spend + operation_cost_cap > limits[provider_key]:
                if provider_key == "*":
                    raise AppError(
                        "AI_GLOBAL_PROVIDER_SPEND_LIMIT",
                        "The global monthly AI provider budget has been reached.",
                        503,
                    )
                raise AppError(
                    "AI_PROVIDER_SPEND_LIMIT",
                    f"The monthly AI provider budget for {provider_key} has been reached.",
                    503,
                )

    def _add_ledger_entry(
        self,
        *,
        user_id: uuid.UUID,
        reservation_id: uuid.UUID | None,
        delta: int,
        entry_type: str,
        idempotency_key: str,
        usage_event_id: uuid.UUID | None = None,
    ) -> None:
        self._db.add(
            WalletLedgerEntry(
                id=uuid.uuid4(),
                user_id=user_id,
                ai_credit_reservation_id=reservation_id,
                ai_usage_event_id=usage_event_id,
                delta_tokens=delta,
                entry_type=entry_type,
                idempotency_key=idempotency_key,
                created_at=datetime.now(UTC),
            )
        )

    async def reserve(
        self,
        *,
        user_id: uuid.UUID,
        operation_id: uuid.UUID,
        requested_credits: int | None = None,
        task_type: str | None = None,
        provider_key: str | None = None,
        model_key: str | None = None,
        provider_models: list[tuple[str, str]] | None = None,
        prompt_text: str | None = None,
        max_tool_steps: int = 1,
        ttl: timedelta = timedelta(minutes=20),
    ) -> AICreditReservation | None:
        """Reserve an estimated text-operation budget or the strict cap when unknown.

        Returns None while the plan's billing switch is off. This keeps the metering
        rollout safe: no learner is charged until an administrator enables a fully
        configured plan entitlement.
        """
        if not settings.ai_billing_enabled:
            return None
        if requested_credits is not None and requested_credits <= 0:
            raise ValueError("Requested reservation credits must be positive.")
        if ttl <= timedelta(0):
            raise ValueError("Reservation TTL must be positive.")

        await self._set_user_context(user_id)
        existing_result = await self._db.execute(
            select(AICreditReservation).where(AICreditReservation.operation_id == operation_id)
        )
        existing = existing_result.scalar_one_or_none()
        if existing is not None:
            if existing.user_id != user_id:
                raise ConflictError("This AI operation is already reserved for another account.")
            if existing.status == "reserved":
                if requested_credits is not None and requested_credits != existing.reserved_credits:
                    raise ConflictError("The AI operation reservation amount cannot be changed.")
                return existing
            raise ConflictError("This AI operation has already been settled or released.")

        hold_result = await self._db.execute(
            select(WalletAccount.billing_hold).where(WalletAccount.user_id == user_id)
        )
        if hold_result.scalar_one_or_none() is True:
            raise AppError(
                "AI_BILLING_REVIEW_REQUIRED",
                "AI usage is paused while a previous billing shortfall is reviewed.",
                402,
            )
        plan_key = await self._active_plan_key(user_id)
        entitlement_result = await self._db.execute(
            select(PlanEntitlement).where(PlanEntitlement.plan_key == plan_key)
        )
        entitlement = entitlement_result.scalar_one_or_none()
        if not isinstance(entitlement, PlanEntitlement) or not entitlement.enabled:
            # No entitlement row means billing has not been configured for this plan.
            # Keep the metering-only rollout safe rather than inventing a price.
            return None
        if not entitlement.billing_enabled:
            return None

        routing_policy: AITaskRoutingPolicy | None = None
        allowed_policy_models: set[tuple[str, str]] | None = None
        if settings.ai_model_routing_enabled:
            if not task_type:
                raise AppError(
                    "AI_ROUTING_POLICY_NOT_CONFIGURED",
                    "A task type is required when policy-based routing is enabled.",
                    503,
                )
            policy_result = await self._db.execute(
                select(AITaskRoutingPolicy)
                .where(
                    AITaskRoutingPolicy.task_type == task_type,
                    AITaskRoutingPolicy.plan_key == plan_key,
                    AITaskRoutingPolicy.enabled.is_(True),
                )
                .limit(1)
            )
            routing_policy = policy_result.scalar_one_or_none()
            if routing_policy is None:
                policy_result = await self._db.execute(
                    select(AITaskRoutingPolicy)
                    .where(
                        AITaskRoutingPolicy.task_type == task_type,
                        AITaskRoutingPolicy.plan_key == "*",
                        AITaskRoutingPolicy.enabled.is_(True),
                    )
                    .limit(1)
                )
                routing_policy = policy_result.scalar_one_or_none()
            if routing_policy is None:
                raise AppError(
                    "AI_ROUTING_POLICY_NOT_CONFIGURED",
                    f"No enabled AI routing policy is configured for {task_type}/{plan_key}.",
                    503,
                )
            policy_model_ids = [routing_policy.primary_model_id]
            if routing_policy.allow_fallback:
                policy_model_ids.extend(
                    uuid.UUID(model_id) for model_id in (routing_policy.fallback_model_ids or [])
                )
            policy_models_result = await self._db.execute(
                select(AIModelCatalog).where(AIModelCatalog.id.in_(policy_model_ids))
            )
            allowed_policy_models = {
                (model.provider_key, model.model_key)
                for model in policy_models_result.scalars().all()
            }

        operation_cap = entitlement.max_operation_credits
        if routing_policy and routing_policy.max_operation_credits is not None:
            operation_cap = min(operation_cap, routing_policy.max_operation_credits)
        if operation_cap <= 0:
            raise AppError(
                "AI_BILLING_NOT_CONFIGURED",
                "AI billing is enabled but its operation credit cap is not configured.",
                503,
            )
        candidate_models = provider_models or (
            [(provider_key, model_key)] if provider_key and model_key else []
        )
        if (
            not task_type
            or not candidate_models
            or any(
                not provider_name or not model_name
                for provider_name, model_name in candidate_models
            )
        ):
            raise AppError(
                "AI_BILLING_NOT_CONFIGURED",
                "The selected provider, model and task must be identified before "
                "reserving credits.",
                503,
            )
        if allowed_policy_models is not None and any(
            candidate not in allowed_policy_models for candidate in candidate_models
        ):
            raise AppError(
                "AI_ROUTING_POLICY_MODEL_MISMATCH",
                "The selected provider chain does not match the active task routing policy.",
                503,
            )
        now = datetime.now(UTC)
        priced_candidates: list[tuple[AIModelCatalog, AIModelPriceVersion]] = []
        for candidate_provider, candidate_model in dict.fromkeys(candidate_models):
            model_result = await self._db.execute(
                select(AIModelCatalog).where(
                    AIModelCatalog.provider_key == candidate_provider,
                    AIModelCatalog.model_key == candidate_model,
                    AIModelCatalog.enabled.is_(True),
                    AIModelCatalog.supported_tasks.contains([task_type]),
                )
            )
            billable_model = model_result.scalar_one_or_none()
            if not isinstance(billable_model, AIModelCatalog):
                raise AppError(
                    "AI_BILLING_NOT_CONFIGURED",
                    f"The selected {candidate_provider}/{candidate_model} model "
                    f"is not enabled for {task_type}.",
                    503,
                )
            price_result = await self._db.execute(
                select(AIModelPriceVersion).where(
                    AIModelPriceVersion.model_id == billable_model.id,
                    AIModelPriceVersion.effective_from <= now,
                    (AIModelPriceVersion.effective_to.is_(None))
                    | (AIModelPriceVersion.effective_to > now),
                )
            )
            price = price_result.scalar_one_or_none()
            if price is None:
                has_customer_price = False
                has_provider_price = False
            elif task_type == "audio_transcription":
                audio_provider_rate = price.audio_input_usd_per_minute
                if audio_provider_rate is None:
                    audio_provider_rate = price.audio_usd_per_minute
                audio_customer_rate = price.audio_input_credits_per_minute
                if audio_customer_rate is None:
                    audio_customer_rate = price.audio_credits_per_minute
                has_customer_price = audio_customer_rate is not None
                has_provider_price = audio_provider_rate is not None
            else:
                has_customer_price = (
                    price.input_credits_per_million is not None
                    and price.output_credits_per_million is not None
                )
                has_provider_price = (
                    price.input_usd_per_million is not None
                    and price.output_usd_per_million is not None
                )
            if price is None or not has_customer_price or not has_provider_price:
                raise AppError(
                    "AI_BILLING_NOT_CONFIGURED",
                    f"The selected {candidate_provider}/{candidate_model} model "
                    "has no active customer and provider price for this task.",
                    503,
                )
            priced_candidates.append((billable_model, price))

        estimated_credits: int | None = None
        if prompt_text is not None and task_type in self._EMBEDDING_TASK_TYPES:
            estimated_credits = self._estimate_embedding_operation_credits(
                prompt_text,
                priced_candidates,
                policy_max_input_tokens=(
                    routing_policy.max_input_tokens if routing_policy else None
                ),
            )
        elif prompt_text is not None and task_type != "audio_transcription":
            estimated_credits = self._estimate_operation_credits(
                prompt_text,
                priced_candidates,
                max_tool_steps=max_tool_steps,
                policy_max_input_tokens=(
                    routing_policy.max_input_tokens if routing_policy else None
                ),
                policy_max_output_tokens=(
                    routing_policy.max_output_tokens if routing_policy else None
                ),
            )
        reserve_amount = max(requested_credits or 0, estimated_credits or 0)
        if reserve_amount == 0:
            # Audio duration is provider-reported and cannot be safely inferred
            # from upload size. Keep the configured strict cap until a validated
            # media-duration preflight is available.
            reserve_amount = operation_cap
        if reserve_amount > operation_cap:
            raise AppError(
                "AI_OPERATION_LIMIT",
                "This AI operation exceeds the maximum credit allowance.",
                402,
            )

        wallet = await self._wallet_for_update(user_id)
        # The wallet row serializes concurrent reservations for the same learner.
        # Recheck the operation key after acquiring it to close the read-before-write race.
        concurrent_result = await self._db.execute(
            select(AICreditReservation).where(AICreditReservation.operation_id == operation_id)
        )
        concurrent_reservation = concurrent_result.scalar_one_or_none()
        if concurrent_reservation is not None:
            if concurrent_reservation.user_id != user_id:
                raise ConflictError("This AI operation is already reserved for another account.")
            if concurrent_reservation.status == "reserved":
                if requested_credits is not None and (
                    requested_credits != concurrent_reservation.reserved_credits
                ):
                    raise ConflictError("The AI operation reservation amount cannot be changed.")
                return concurrent_reservation
            raise ConflictError("This AI operation has already been settled or released.")
        if wallet.billing_hold:
            raise AppError(
                "AI_BILLING_REVIEW_REQUIRED",
                "AI usage is temporarily paused while a previous charge is reviewed.",
                402,
            )

        spend_guard_now = datetime.now(UTC)
        candidate_provider_keys = sorted({provider_name for provider_name, _ in candidate_models})
        try:
            await self._enforce_provider_spend_limits(
                provider_keys=candidate_provider_keys,
                operation_cost_cap=(
                    routing_policy.max_operation_cost_usd if routing_policy else None
                ),
                now=spend_guard_now,
            )
        except AppError:
            await self._db.rollback()
            raise

        today = spend_guard_now.date()
        period_start, period_end = self._month_window(today)
        if entitlement.monthly_credit_spend_cap is not None:
            monthly_spent = await self._monthly_credit_spend(
                user_id=user_id,
                period_start=period_start,
                period_end=period_end,
            )
            if monthly_spent + reserve_amount > entitlement.monthly_credit_spend_cap:
                await self._db.rollback()
                raise AppError(
                    "AI_MONTHLY_CREDIT_LIMIT",
                    "This operation would exceed your monthly AI credit spending limit.",
                    402,
                )
        included_available = wallet.included_credits_remaining
        allowance_refresh = (
            wallet.included_period_end is None or wallet.included_period_end <= today
        )
        if allowance_refresh:
            included_available = entitlement.monthly_included_credits

        included_reserved = min(reserve_amount, included_available)
        purchased_reserved = reserve_amount - included_reserved
        purchased_available = wallet.balance_tokens
        if purchased_reserved > purchased_available:
            await self._db.rollback()
            raise AppError(
                "INSUFFICIENT_AI_CREDITS",
                "There are not enough AI credits for this operation. Top up your wallet "
                "or wait for the monthly allowance to renew.",
                402,
            )

        if allowance_refresh:
            wallet.included_credits_remaining = entitlement.monthly_included_credits
            wallet.included_period_start = period_start
            wallet.included_period_end = period_end
            if entitlement.monthly_included_credits:
                self._add_ledger_entry(
                    user_id=user_id,
                    reservation_id=None,
                    delta=entitlement.monthly_included_credits,
                    entry_type="monthly_allowance",
                    idempotency_key=f"ai-allowance:{user_id}:{period_start.isoformat()}",
                )

        wallet.included_credits_remaining -= included_reserved
        wallet.balance_tokens -= purchased_reserved
        reservation = AICreditReservation(
            id=uuid.uuid4(),
            operation_id=operation_id,
            user_id=user_id,
            plan_key=plan_key,
            reserved_credits=reserve_amount,
            settled_credits=0,
            unpaid_credits=0,
            included_credits=included_reserved,
            purchased_credits=purchased_reserved,
            included_period_start=period_start if included_reserved else None,
            included_period_end=period_end if included_reserved else None,
            task_type=task_type,
            routing_policy_version=(str(routing_policy.version) if routing_policy else None),
            max_operation_cost_usd=(
                routing_policy.max_operation_cost_usd if routing_policy else None
            ),
            provider_cost_reserved_usd=(
                routing_policy.max_operation_cost_usd if routing_policy else None
            ),
            provider_cost_provider_keys=candidate_provider_keys,
            max_operation_credits=operation_cap,
            monthly_credit_spend_cap=entitlement.monthly_credit_spend_cap,
            max_input_tokens=(routing_policy.max_input_tokens if routing_policy else None),
            max_output_tokens=(routing_policy.max_output_tokens if routing_policy else None),
            status="reserved",
            expires_at=datetime.now(UTC) + ttl,
            created_at=datetime.now(UTC),
        )
        self._db.add(reservation)
        await self._db.flush()

        if included_reserved:
            self._add_ledger_entry(
                user_id=user_id,
                reservation_id=reservation.id,
                delta=-included_reserved,
                entry_type="ai_reserve_included",
                idempotency_key=f"ai-reserve:{operation_id}:included",
            )
        if purchased_reserved:
            self._add_ledger_entry(
                user_id=user_id,
                reservation_id=reservation.id,
                delta=-purchased_reserved,
                entry_type="ai_reserve_purchased",
                idempotency_key=f"ai-reserve:{operation_id}:purchased",
            )
        await self._db.commit()
        return reservation

    async def settle(
        self,
        *,
        user_id: uuid.UUID,
        operation_id: uuid.UUID,
        actual_credits: int,
        actual_provider_cost_usd: Decimal | None = None,
    ) -> AICreditReservation:
        """Settle actual customer credits, refund unused reserve, and record any debt."""
        if actual_credits < 0:
            raise ValueError("Actual AI credits cannot be negative.")
        await self._set_user_context(user_id)
        result = await self._db.execute(
            select(AICreditReservation)
            .where(AICreditReservation.operation_id == operation_id)
            .with_for_update()
        )
        reservation = result.scalar_one_or_none()
        if reservation is None or reservation.user_id != user_id:
            raise NotFoundError("AI credit reservation not found.")
        if reservation.status in {"settled", "needs_review", "released", "expired"}:
            return reservation
        if reservation.status != "reserved":
            raise ConflictError("AI credit reservation is not settleable.")

        entitlement_result = await self._db.execute(
            select(PlanEntitlement).where(PlanEntitlement.plan_key == reservation.plan_key)
        )
        entitlement = entitlement_result.scalar_one_or_none()
        credit_cap = reservation.max_operation_credits
        if credit_cap is None and entitlement is not None:
            credit_cap = entitlement.max_operation_credits
        cost_cap_exceeded = reservation.max_operation_cost_usd is not None and (
            actual_provider_cost_usd is None
            or actual_provider_cost_usd > reservation.max_operation_cost_usd
        )
        if (
            entitlement is None
            or credit_cap is None
            or actual_credits > credit_cap
            or cost_cap_exceeded
        ):
            wallet = await self._wallet_for_update(user_id)
            reservation.status = "needs_review"
            reservation.settled_at = datetime.now(UTC)
            wallet.billing_hold = True
            await self._db.commit()
            return reservation

        wallet = await self._wallet_for_update(user_id)
        if reservation.monthly_credit_spend_cap is not None:
            spend_period_start, spend_period_end = self._month_window(
                reservation.created_at.astimezone(UTC).date()
            )
            monthly_spent = await self._monthly_credit_spend(
                user_id=user_id,
                period_start=spend_period_start,
                period_end=spend_period_end,
                exclude_reservation_id=reservation.id,
            )
            if monthly_spent + actual_credits > reservation.monthly_credit_spend_cap:
                reservation.status = "needs_review"
                reservation.settled_at = datetime.now(UTC)
                wallet.billing_hold = True
                await self._db.commit()
                return reservation
        included_reserved = reservation.included_credits
        purchased_reserved = reservation.purchased_credits
        included_consumed = min(actual_credits, included_reserved)
        purchased_consumed = min(max(actual_credits - included_reserved, 0), purchased_reserved)
        extra_needed = max(actual_credits - reservation.reserved_credits, 0)

        extra_included = min(extra_needed, wallet.included_credits_remaining)
        wallet.included_credits_remaining -= extra_included
        extra_needed -= extra_included
        extra_purchased = min(extra_needed, wallet.balance_tokens)
        wallet.balance_tokens -= extra_purchased
        extra_unpaid = extra_needed - extra_purchased

        included_refund = included_reserved - included_consumed
        purchased_refund = purchased_reserved - purchased_consumed
        included_period_active = (
            reservation.included_period_end is not None
            and reservation.included_period_end == wallet.included_period_end
            and (
                reservation.included_period_start is None
                or reservation.included_period_start == wallet.included_period_start
            )
            and reservation.included_period_end > datetime.now(UTC).date()
        )
        if included_period_active and included_refund:
            wallet.included_credits_remaining += included_refund
            self._add_ledger_entry(
                user_id=user_id,
                reservation_id=reservation.id,
                delta=included_refund,
                entry_type="ai_reservation_release_included",
                idempotency_key=f"ai-settle:{operation_id}:refund-included",
            )
        if purchased_refund:
            wallet.balance_tokens += purchased_refund
            self._add_ledger_entry(
                user_id=user_id,
                reservation_id=reservation.id,
                delta=purchased_refund,
                entry_type="ai_reservation_release_purchased",
                idempotency_key=f"ai-settle:{operation_id}:refund-purchased",
            )
        if extra_included:
            self._add_ledger_entry(
                user_id=user_id,
                reservation_id=reservation.id,
                delta=-extra_included,
                entry_type="ai_settlement_extra_included",
                idempotency_key=f"ai-settle:{operation_id}:extra-included",
            )
        if extra_purchased:
            self._add_ledger_entry(
                user_id=user_id,
                reservation_id=reservation.id,
                delta=-extra_purchased,
                entry_type="ai_settlement_extra_purchased",
                idempotency_key=f"ai-settle:{operation_id}:extra-purchased",
            )

        reservation.settled_credits = actual_credits
        reservation.unpaid_credits = extra_unpaid
        reservation.settled_at = datetime.now(UTC)
        reservation.status = "needs_review" if extra_unpaid else "settled"
        if extra_unpaid:
            wallet.billing_hold = True
        await self._db.commit()
        return reservation

    async def settle_from_usage(
        self,
        *,
        user_id: uuid.UUID,
        operation_id: uuid.UUID,
    ) -> AICreditReservation:
        """Settle only when every provider call has a known customer quote.

        Unknown or unpriced provider usage keeps the reserve held and places the
        wallet on billing hold; it is never silently treated as a free operation.
        """
        await self._set_user_context(user_id)
        result = await self._db.execute(
            select(AIUsageEvent).where(
                AIUsageEvent.operation_id == operation_id,
                AIUsageEvent.user_id == user_id,
                AIUsageEvent.billing_scope == "user",
            )
        )
        events = list(result.scalars().all())
        if not events or any(
            event.quoted_customer_charge_exact is None
            and event.quoted_customer_charge_credits is None
            for event in events
        ):
            reservation_result = await self._db.execute(
                select(AICreditReservation)
                .where(AICreditReservation.operation_id == operation_id)
                .with_for_update()
            )
            reservation = reservation_result.scalar_one_or_none()
            if reservation is None or reservation.user_id != user_id:
                raise NotFoundError("AI credit reservation not found.")
            if reservation.status == "reserved":
                wallet = await self._wallet_for_update(user_id)
                for event in events:
                    self._add_ledger_entry(
                        user_id=user_id,
                        reservation_id=reservation.id,
                        usage_event_id=event.id,
                        delta=0,
                        entry_type="ai_usage_attribution",
                        idempotency_key=f"ai-usage:{event.id}",
                    )
                reservation.status = "needs_review"
                reservation.settled_at = datetime.now(UTC)
                wallet.billing_hold = True
                await self._db.commit()
            return reservation

        reservation_result = await self._db.execute(
            select(AICreditReservation)
            .where(AICreditReservation.operation_id == operation_id)
            .with_for_update()
        )
        reservation = reservation_result.scalar_one_or_none()
        if reservation is None or reservation.user_id != user_id:
            raise NotFoundError("AI credit reservation not found.")
        if reservation.status != "reserved":
            return reservation

        provider_cost_total = Decimal("0")
        provider_cost_unknown = False
        total_input_tokens = 0
        total_output_tokens = 0
        has_priced_event = any(
            getattr(event, "provider_cost_usd", None) is not None for event in events
        )
        for event in events:
            event_provider_cost = getattr(event, "provider_cost_usd", None)
            if event_provider_cost is None:
                is_zero_token_failed_fallback = (
                    has_priced_event
                    and getattr(event, "status", None) == "failed"
                    and getattr(event, "total_tokens", 0) == 0
                )
                if not is_zero_token_failed_fallback:
                    provider_cost_unknown = True
            else:
                provider_cost_total += Decimal(event_provider_cost)
            total_input_tokens += getattr(event, "input_tokens", 0)
            total_output_tokens += getattr(event, "output_tokens", 0) + getattr(
                event, "reasoning_tokens", 0
            )

        policy_version_mismatch = bool(
            reservation.routing_policy_version
            and any(
                getattr(event, "routing_policy_version", None) != reservation.routing_policy_version
                for event in events
            )
        )
        policy_budget_exceeded = (
            policy_version_mismatch
            or (
                reservation.max_input_tokens is not None
                and total_input_tokens > reservation.max_input_tokens
            )
            or (
                reservation.max_output_tokens is not None
                and total_output_tokens > reservation.max_output_tokens
            )
            or (
                reservation.max_operation_cost_usd is not None
                and (
                    provider_cost_unknown
                    or provider_cost_total > reservation.max_operation_cost_usd
                )
            )
        )
        if policy_budget_exceeded:
            wallet = await self._wallet_for_update(user_id)
            for event in events:
                self._add_ledger_entry(
                    user_id=user_id,
                    reservation_id=reservation.id,
                    usage_event_id=event.id,
                    delta=0,
                    entry_type="ai_usage_attribution",
                    idempotency_key=f"ai-usage:{event.id}",
                )
            reservation.status = "needs_review"
            reservation.settled_at = datetime.now(UTC)
            wallet.billing_hold = True
            await self._db.commit()
            return reservation

        for event in events:
            self._add_ledger_entry(
                user_id=user_id,
                reservation_id=reservation.id,
                usage_event_id=event.id,
                delta=0,
                entry_type="ai_usage_attribution",
                idempotency_key=f"ai-usage:{event.id}",
            )
        exact_total = Decimal("0")
        for event in events:
            event_charge = (
                Decimal(event.quoted_customer_charge_exact)
                if event.quoted_customer_charge_exact is not None
                else Decimal(event.quoted_customer_charge_credits or 0)
            )
            exact_total += event_charge
        actual_credits = int(exact_total.to_integral_value(rounding=ROUND_CEILING))
        return await self.settle(
            user_id=user_id,
            operation_id=operation_id,
            actual_credits=actual_credits,
            actual_provider_cost_usd=provider_cost_total,
        )

    async def release(
        self,
        *,
        user_id: uuid.UUID,
        operation_id: uuid.UUID,
        expired: bool = False,
    ) -> AICreditReservation:
        """Release an unused reservation after a confirmed pre-provider failure."""
        await self._set_user_context(user_id)
        result = await self._db.execute(
            select(AICreditReservation)
            .where(AICreditReservation.operation_id == operation_id)
            .with_for_update()
        )
        reservation = result.scalar_one_or_none()
        if reservation is None or reservation.user_id != user_id:
            raise NotFoundError("AI credit reservation not found.")
        if reservation.status in {"released", "expired", "settled", "needs_review"}:
            return reservation
        if reservation.status != "reserved":
            raise ConflictError("AI credit reservation cannot be released.")

        wallet = await self._wallet_for_update(user_id)
        included_period_active = (
            reservation.included_period_end is not None
            and reservation.included_period_end == wallet.included_period_end
            and (
                reservation.included_period_start is None
                or reservation.included_period_start == wallet.included_period_start
            )
            and reservation.included_period_end > datetime.now(UTC).date()
        )
        if reservation.included_credits and included_period_active:
            wallet.included_credits_remaining += reservation.included_credits
            self._add_ledger_entry(
                user_id=user_id,
                reservation_id=reservation.id,
                delta=reservation.included_credits,
                entry_type="ai_reservation_release_included",
                idempotency_key=f"ai-release:{operation_id}:included",
            )
        if reservation.purchased_credits:
            wallet.balance_tokens += reservation.purchased_credits
            self._add_ledger_entry(
                user_id=user_id,
                reservation_id=reservation.id,
                delta=reservation.purchased_credits,
                entry_type="ai_reservation_release_purchased",
                idempotency_key=f"ai-release:{operation_id}:purchased",
            )
        reservation.status = "expired" if expired else "released"
        reservation.settled_at = datetime.now(UTC)
        await self._db.commit()
        return reservation

    async def release_reviewed_unused(
        self,
        *,
        user_id: uuid.UUID,
        operation_id: uuid.UUID,
        admin_actor_id: uuid.UUID,
        reason: str,
    ) -> AICreditReservation:
        """Release a reviewed reservation only when no provider usage was recorded."""
        normalized_reason = reason.strip()
        if len(normalized_reason) < 10:
            raise BadRequestError(
                "A meaningful review reason is required to release unused credits."
            )

        await self._set_user_context(user_id)
        result = await self._db.execute(
            select(AICreditReservation)
            .where(AICreditReservation.operation_id == operation_id)
            .with_for_update()
        )
        reservation = result.scalar_one_or_none()
        if reservation is None or reservation.user_id != user_id:
            raise NotFoundError("AI credit reservation not found.")
        if reservation.status == "released":
            return reservation
        if (
            reservation.status != "needs_review"
            or reservation.unpaid_credits > 0
            or reservation.settled_credits > 0
        ):
            raise ConflictError(
                "Only an unused reviewed reservation without a settled charge "
                "or shortfall can be released."
            )

        usage_result = await self._db.execute(
            select(AIUsageEvent.id)
            .where(
                AIUsageEvent.operation_id == operation_id,
                AIUsageEvent.user_id == user_id,
                AIUsageEvent.billing_scope == "user",
            )
            .limit(1)
        )
        if usage_result.scalar_one_or_none() is not None:
            raise ConflictError(
                "Provider usage exists for this operation; it cannot be released as unused."
            )

        wallet = await self._wallet_for_update(user_id)
        now = datetime.now(UTC)
        included_period_active = (
            reservation.included_period_end is not None
            and reservation.included_period_end == wallet.included_period_end
            and reservation.included_period_start == wallet.included_period_start
            and reservation.included_period_end > now.date()
        )
        included_refund = reservation.included_credits if included_period_active else 0
        purchased_refund = reservation.purchased_credits

        if included_refund:
            wallet.included_credits_remaining += included_refund
            self._add_ledger_entry(
                user_id=user_id,
                reservation_id=reservation.id,
                delta=included_refund,
                entry_type="ai_reservation_release_included",
                idempotency_key=f"ai-review-release:{operation_id}:included",
            )
        if purchased_refund:
            wallet.balance_tokens += purchased_refund
            self._add_ledger_entry(
                user_id=user_id,
                reservation_id=reservation.id,
                delta=purchased_refund,
                entry_type="ai_reservation_release_purchased",
                idempotency_key=f"ai-review-release:{operation_id}:purchased",
            )

        reservation.status = "released"
        reservation.settled_at = now
        other_review_result = await self._db.execute(
            select(func.count(AICreditReservation.id)).where(
                AICreditReservation.user_id == user_id,
                AICreditReservation.status == "needs_review",
                AICreditReservation.id != reservation.id,
            )
        )
        if (other_review_result.scalar_one() or 0) == 0:
            wallet.billing_hold = False

        await self._set_user_context(admin_actor_id)
        self._db.add(
            AuditLog(
                id=uuid.uuid4(),
                actor_id=admin_actor_id,
                action="ai_billing.unused_reservation_released",
                subject_id=reservation.id,
                request_id=request_id_ctx.get() or None,
                metadata_={
                    "user_id": str(user_id),
                    "operation_id": str(operation_id),
                    "reserved_credits": reservation.reserved_credits,
                    "included_refunded": included_refund,
                    "purchased_refunded": purchased_refund,
                    "reason": normalized_reason,
                },
                created_at=now,
            )
        )
        await self._db.commit()
        return reservation

    async def resolve_reviewed_reservation(
        self,
        *,
        user_id: uuid.UUID,
        operation_id: uuid.UUID,
        admin_actor_id: uuid.UUID,
        reason: str,
    ) -> AICreditReservation:
        """Resolve a reviewed reservation with no unpaid shortfall and clear wallet hold."""
        normalized_reason = reason.strip()
        if len(normalized_reason) < 10:
            raise BadRequestError(
                "A meaningful review reason is required to resolve this reservation."
            )

        await self._set_user_context(user_id)
        result = await self._db.execute(
            select(AICreditReservation)
            .where(AICreditReservation.operation_id == operation_id)
            .with_for_update()
        )
        reservation = result.scalar_one_or_none()
        if reservation is None or reservation.user_id != user_id:
            raise NotFoundError("AI credit reservation not found.")
        if reservation.status == "settled":
            return reservation
        if reservation.status != "needs_review" or reservation.unpaid_credits > 0:
            raise ConflictError(
                "Only a reviewed reservation without an unpaid shortfall can be resolved here."
            )

        wallet = await self._wallet_for_update(user_id)
        now = datetime.now(UTC)
        included_refund = 0
        purchased_refund = 0
        if reservation.settled_credits == 0:
            included_period_active = (
                reservation.included_period_end is not None
                and reservation.included_period_end == wallet.included_period_end
                and reservation.included_period_start == wallet.included_period_start
                and reservation.included_period_end > now.date()
            )
            included_refund = reservation.included_credits if included_period_active else 0
            purchased_refund = reservation.purchased_credits
            if included_refund:
                wallet.included_credits_remaining += included_refund
                self._add_ledger_entry(
                    user_id=user_id,
                    reservation_id=reservation.id,
                    delta=included_refund,
                    entry_type="ai_reservation_release_included",
                    idempotency_key=f"ai-review-resolve:{operation_id}:included",
                )
            if purchased_refund:
                wallet.balance_tokens += purchased_refund
                self._add_ledger_entry(
                    user_id=user_id,
                    reservation_id=reservation.id,
                    delta=purchased_refund,
                    entry_type="ai_reservation_release_purchased",
                    idempotency_key=f"ai-review-resolve:{operation_id}:purchased",
                )

        reservation.status = "settled"
        reservation.settled_at = now
        other_review_result = await self._db.execute(
            select(func.count(AICreditReservation.id)).where(
                AICreditReservation.user_id == user_id,
                AICreditReservation.status == "needs_review",
                AICreditReservation.id != reservation.id,
            )
        )
        if (other_review_result.scalar_one() or 0) == 0:
            wallet.billing_hold = False

        await self._set_user_context(admin_actor_id)
        self._db.add(
            AuditLog(
                id=uuid.uuid4(),
                actor_id=admin_actor_id,
                action="ai_billing.reservation_review_resolved",
                subject_id=reservation.id,
                request_id=request_id_ctx.get() or None,
                metadata_={
                    "user_id": str(user_id),
                    "operation_id": str(operation_id),
                    "reserved_credits": reservation.reserved_credits,
                    "settled_credits": reservation.settled_credits,
                    "included_refunded": included_refund,
                    "purchased_refunded": purchased_refund,
                    "reason": normalized_reason,
                },
                created_at=now,
            )
        )
        await self._db.commit()
        return reservation
