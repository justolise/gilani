"""Atomic AI credit reservation, settlement and release.

All methods participate in the caller's database transaction. The caller must
commit the reservation before starting a paid provider operation, then commit
settlement after provider usage has been persisted.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_CEILING, Decimal

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from api.core.errors import BadRequestError, ConflictError, NotFoundError
from api.db.models.ai_billing import (
    AICreditReservation,
    AIUsageEvent,
    PlanEntitlement,
)
from api.db.models.commerce import (
    Subscription,
    WalletAccount,
    WalletLedgerEntry,
)


class AICreditService:
    """Owns the transactional credit lifecycle for one learner operation."""

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def _lock_wallet(self, user_id: uuid.UUID) -> WalletAccount:
        await self._db.execute(
            insert(WalletAccount)
            .values(
                user_id=user_id,
                balance_tokens=0,
                included_credits_remaining=0,
            )
            .on_conflict_do_nothing(index_elements=[WalletAccount.user_id])
        )
        result = await self._db.execute(
            select(WalletAccount).where(WalletAccount.user_id == user_id).with_for_update()
        )
        wallet = result.scalar_one_or_none()
        if wallet is None:
            raise RuntimeError("Could not lock the learner wallet.")
        return wallet

    async def _active_plan(self, user_id: uuid.UUID) -> str:
        now = datetime.now(UTC)
        result = await self._db.execute(
            select(Subscription)
            .where(
                Subscription.user_id == user_id,
                Subscription.status == "active",
                (Subscription.expires_at.is_(None)) | (Subscription.expires_at > now),
            )
            .order_by(Subscription.created_at.desc())
            .limit(1)
        )
        subscription = result.scalar_one_or_none()
        return subscription.plan_key if subscription else "free"

    async def _refresh_included_credits(
        self,
        wallet: WalletAccount,
        user_id: uuid.UUID,
        today: date,
    ) -> tuple[date, date, int]:
        period_start = today.replace(day=1)
        if today.month == 12:
            period_end = date(today.year + 1, 1, 1)
        else:
            period_end = date(today.year, today.month + 1, 1)

        if (
            wallet.included_period_start == period_start
            and wallet.included_period_end == period_end
        ):
            return period_start, period_end, wallet.included_credits_remaining

        plan_key = await self._active_plan(user_id)
        result = await self._db.execute(
            select(PlanEntitlement).where(
                PlanEntitlement.plan_key == plan_key,
                PlanEntitlement.enabled.is_(True),
            )
        )
        entitlement = result.scalar_one_or_none()
        allowance = entitlement.monthly_included_credits if entitlement else 0
        wallet.included_credits_remaining = allowance
        wallet.included_period_start = period_start
        wallet.included_period_end = period_end
        return period_start, period_end, allowance

    async def reserve(
        self,
        *,
        user_id: uuid.UUID,
        operation_id: uuid.UUID,
        estimated_credits: int,
        ttl_seconds: int = 900,
    ) -> AICreditReservation:
        """Reserve included credits first, then purchased credits, exactly once."""
        if estimated_credits <= 0:
            raise BadRequestError("A positive server-calculated credit estimate is required.")
        if ttl_seconds < 60 or ttl_seconds > 3600:
            raise BadRequestError("Reservation lifetime must be between 60 and 3600 seconds.")

        existing_result = await self._db.execute(
            select(AICreditReservation)
            .where(AICreditReservation.operation_id == operation_id)
            .with_for_update()
        )
        existing = existing_result.scalar_one_or_none()
        if existing is not None:
            if existing.user_id != user_id or existing.reserved_credits != estimated_credits:
                raise ConflictError("AI billing operation ID was reused with different inputs.")
            return existing

        wallet = await self._lock_wallet(user_id)
        # Recheck after taking the wallet lock: another request using this
        # operation ID may have committed while this request waited.
        existing_result = await self._db.execute(
            select(AICreditReservation)
            .where(AICreditReservation.operation_id == operation_id)
            .with_for_update()
        )
        existing = existing_result.scalar_one_or_none()
        if existing is not None:
            if existing.user_id != user_id or existing.reserved_credits != estimated_credits:
                raise ConflictError("AI billing operation ID was reused with different inputs.")
            return existing

        today = datetime.now(UTC).date()
        period_start, period_end, included_available = await self._refresh_included_credits(
            wallet, user_id, today
        )
        plan_key = await self._active_plan(user_id)
        entitlement_result = await self._db.execute(
            select(PlanEntitlement).where(
                PlanEntitlement.plan_key == plan_key,
                PlanEntitlement.enabled.is_(True),
            )
        )
        entitlement = entitlement_result.scalar_one_or_none()
        if entitlement is None or entitlement.max_operation_credits <= 0:
            raise BadRequestError("AI credit spending is not enabled for this plan.")
        if estimated_credits > entitlement.max_operation_credits:
            raise BadRequestError(
                "This AI operation exceeds the plan's per-operation credit limit."
            )

        included_reserved = min(included_available, estimated_credits)
        purchased_reserved = estimated_credits - included_reserved
        if wallet.balance_tokens < purchased_reserved:
            raise BadRequestError(
                "Insufficient AI credits. Please top up or try a lower-cost task."
            )

        wallet.included_credits_remaining -= included_reserved
        wallet.balance_tokens -= purchased_reserved
        reservation = AICreditReservation(
            id=uuid.uuid4(),
            operation_id=operation_id,
            user_id=user_id,
            reserved_credits=estimated_credits,
            settled_credits=0,
            included_credits=included_reserved,
            purchased_credits=purchased_reserved,
            included_period_start=period_start if included_reserved else None,
            included_period_end=period_end if included_reserved else None,
            status="reserved",
            expires_at=datetime.now(UTC) + timedelta(seconds=ttl_seconds),
            created_at=datetime.now(UTC),
        )
        self._db.add(reservation)

        if purchased_reserved:
            self._db.add(
                WalletLedgerEntry(
                    id=uuid.uuid4(),
                    user_id=user_id,
                    ai_usage_event_id=None,
                    idempotency_key=f"ai-reserve:{operation_id}",
                    delta_tokens=-purchased_reserved,
                    entry_type="ai_reservation",
                    created_at=datetime.now(UTC),
                )
            )
        await self._db.flush()
        return reservation

    async def settle(
        self,
        *,
        user_id: uuid.UUID,
        operation_id: uuid.UUID,
    ) -> AICreditReservation:
        """Settle from immutable provider usage events; never trust client amounts."""
        result = await self._db.execute(
            select(AICreditReservation)
            .where(
                AICreditReservation.operation_id == operation_id,
                AICreditReservation.user_id == user_id,
            )
            .with_for_update()
        )
        reservation = result.scalar_one_or_none()
        if reservation is None:
            raise NotFoundError("AI credit reservation was not found.")
        if reservation.status == "settled":
            return reservation
        if reservation.status != "reserved":
            raise ConflictError(f"Cannot settle a reservation in '{reservation.status}' state.")
        usage_result = await self._db.execute(
            select(AIUsageEvent)
            .where(
                AIUsageEvent.operation_id == operation_id,
                AIUsageEvent.user_id == user_id,
                AIUsageEvent.billing_scope == "user",
            )
            .order_by(AIUsageEvent.provider_call_index)
        )
        events = list(usage_result.scalars().all())
        if not events:
            return await self.release(user_id=user_id, operation_id=operation_id)

        if any(event.quoted_customer_charge_credits_exact is None for event in events):
            reservation.status = "needs_review"
            await self._db.flush()
            return reservation

        exact_operation_charge = sum(
            (
                Decimal(event.quoted_customer_charge_credits_exact)
                for event in events
                if event.quoted_customer_charge_credits_exact is not None
            ),
            start=Decimal("0"),
        )
        # Round once per logical operation, not once per provider fallback call.
        actual_credits = int(exact_operation_charge.to_integral_value(rounding=ROUND_CEILING))
        plan_key = await self._active_plan(user_id)
        entitlement_result = await self._db.execute(
            select(PlanEntitlement).where(
                PlanEntitlement.plan_key == plan_key,
                PlanEntitlement.enabled.is_(True),
            )
        )
        entitlement = entitlement_result.scalar_one_or_none()
        if entitlement is None or actual_credits > entitlement.max_operation_credits:
            reservation.status = "needs_review"
            await self._db.flush()
            return reservation

        wallet = await self._lock_wallet(user_id)
        now = datetime.now(UTC)
        included_reserved = reservation.included_credits
        purchased_reserved = reservation.purchased_credits
        total_reserved = included_reserved + purchased_reserved
        if total_reserved != reservation.reserved_credits:
            raise RuntimeError("Reservation allocation does not match its reserved total.")

        if actual_credits > total_reserved:
            extra = actual_credits - total_reserved
            today = now.date()
            _, _, included_available = await self._refresh_included_credits(wallet, user_id, today)
            extra_included = min(included_available, extra)
            extra_purchased = extra - extra_included
            if wallet.balance_tokens < extra_purchased:
                reservation.status = "needs_review"
                await self._db.flush()
                return reservation
            wallet.included_credits_remaining -= extra_included
            wallet.balance_tokens -= extra_purchased
            if extra_purchased:
                self._db.add(
                    WalletLedgerEntry(
                        id=uuid.uuid4(),
                        user_id=user_id,
                        ai_usage_event_id=events[-1].id,
                        idempotency_key=f"ai-settle-extra:{operation_id}",
                        delta_tokens=-extra_purchased,
                        entry_type="ai_usage_debit",
                        created_at=now,
                    )
                )
            reservation.included_credits += extra_included
            reservation.purchased_credits += extra_purchased
            reservation.reserved_credits += extra
            included_reserved += extra_included
            purchased_reserved += extra_purchased
            total_reserved += extra

        included_consumed = min(actual_credits, included_reserved)
        purchased_consumed = actual_credits - included_consumed
        included_refund = included_reserved - included_consumed
        purchased_refund = purchased_reserved - purchased_consumed

        if (
            included_refund
            and reservation.included_period_start == wallet.included_period_start
            and reservation.included_period_end == wallet.included_period_end
        ):
            wallet.included_credits_remaining += included_refund
        if purchased_refund:
            wallet.balance_tokens += purchased_refund
            self._db.add(
                WalletLedgerEntry(
                    id=uuid.uuid4(),
                    user_id=user_id,
                    ai_usage_event_id=events[-1].id,
                    idempotency_key=f"ai-settle-refund:{operation_id}",
                    delta_tokens=purchased_refund,
                    entry_type="ai_usage_refund",
                    created_at=now,
                )
            )

        reservation.settled_credits = actual_credits
        reservation.status = "settled"
        reservation.settled_at = now
        await self._db.flush()
        return reservation

    async def release(
        self,
        *,
        user_id: uuid.UUID,
        operation_id: uuid.UUID,
    ) -> AICreditReservation:
        """Release an unused reservation after a provider operation fails or is cancelled."""
        result = await self._db.execute(
            select(AICreditReservation)
            .where(
                AICreditReservation.operation_id == operation_id,
                AICreditReservation.user_id == user_id,
            )
            .with_for_update()
        )
        reservation = result.scalar_one_or_none()
        if reservation is None:
            raise NotFoundError("AI credit reservation was not found.")
        if reservation.status == "released":
            return reservation
        if reservation.status not in {"reserved", "expired"}:
            raise ConflictError(f"Cannot release a reservation in '{reservation.status}' state.")

        wallet = await self._lock_wallet(user_id)
        now = datetime.now(UTC)
        if (
            reservation.included_credits
            and reservation.included_period_start == wallet.included_period_start
            and reservation.included_period_end == wallet.included_period_end
        ):
            wallet.included_credits_remaining += reservation.included_credits
        if reservation.purchased_credits:
            wallet.balance_tokens += reservation.purchased_credits
            self._db.add(
                WalletLedgerEntry(
                    id=uuid.uuid4(),
                    user_id=user_id,
                    ai_usage_event_id=None,
                    idempotency_key=f"ai-release:{operation_id}",
                    delta_tokens=reservation.purchased_credits,
                    entry_type="ai_reservation_release",
                    created_at=now,
                )
            )
        reservation.status = "released"
        reservation.settled_credits = 0
        reservation.settled_at = now
        await self._db.flush()
        return reservation
