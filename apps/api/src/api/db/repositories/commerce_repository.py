"""
Commerce and payments repository.

Provides atomic transactional access to:
- commerce.payments
- commerce.subscriptions
- commerce.wallet_accounts
- commerce.wallet_ledger_entries
- commerce.payment_fulfilments
- commerce.outbox_events
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from api.db.models.audit import AuditLog
from api.db.models.commerce import (
    OutboxEvent,
    Payment,
    PaymentFulfilment,
    PaymentPriceVersion,
    Subscription,
    WalletAccount,
    WalletLedgerEntry,
)


class CommerceRepository:
    """Repository handling all commerce entities without independent commits."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_payment_intent(
        self,
        *,
        payment_id: uuid.UUID,
        user_id: uuid.UUID,
        idempotency_key: str,
        amount_kes: int,
        plan_key: str,
        payment_price_version_id: uuid.UUID,
        topup_credits: int = 0,
        phone_number: str | None = None,
        checkout_request_id: str | None = None,
        status: str = "pending",
    ) -> Payment:
        payment = Payment(
            id=payment_id,
            user_id=user_id,
            idempotency_key=idempotency_key,
            phone_number=phone_number,
            amount_kes=amount_kes,
            plan_key=plan_key,
            payment_price_version_id=payment_price_version_id,
            topup_credits=topup_credits,
            checkout_request_id=checkout_request_id,
            status=status,
        )
        self._session.add(payment)
        await self._session.flush()
        return payment

    async def get_active_payment_price(self, plan_key: str) -> PaymentPriceVersion | None:
        """Return the currently effective server-owned price for a payment plan."""
        now = datetime.now(UTC)
        stmt = (
            select(PaymentPriceVersion)
            .where(
                PaymentPriceVersion.plan_key == plan_key,
                PaymentPriceVersion.effective_from <= now,
                (PaymentPriceVersion.effective_to.is_(None))
                | (PaymentPriceVersion.effective_to > now),
            )
            .order_by(PaymentPriceVersion.version.desc())
            .limit(1)
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def get_payment_by_idempotency_key(self, idempotency_key: str) -> Payment | None:
        stmt = select(Payment).where(Payment.idempotency_key == idempotency_key)
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def get_payment_by_id(self, payment_id: uuid.UUID) -> Payment | None:
        stmt = select(Payment).where(Payment.id == payment_id)
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def list_payments_for_user(
        self,
        user_id: uuid.UUID,
        *,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[Payment], int]:
        from sqlalchemy import func

        count_stmt = select(func.count()).select_from(Payment).where(Payment.user_id == user_id)
        total = (await self._session.execute(count_stmt)).scalar_one()
        stmt = (
            select(Payment)
            .where(Payment.user_id == user_id)
            .order_by(Payment.created_at.desc())
            .limit(min(max(limit, 1), 100))
            .offset(max(offset, 0))
        )
        rows = list((await self._session.execute(stmt)).scalars().all())
        return rows, total

    async def get_payment_for_update(self, payment_id: uuid.UUID) -> Payment | None:
        stmt = select(Payment).where(Payment.id == payment_id).with_for_update()
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def has_fulfilment(self, payment_id: uuid.UUID) -> bool:
        stmt = (
            select(PaymentFulfilment.id).where(PaymentFulfilment.payment_id == payment_id).limit(1)
        )
        return (await self._session.execute(stmt)).scalar_one_or_none() is not None

    async def has_wallet_credit(self, payment_id: uuid.UUID) -> bool:
        stmt = (
            select(WalletLedgerEntry.id).where(WalletLedgerEntry.payment_id == payment_id).limit(1)
        )
        return (await self._session.execute(stmt)).scalar_one_or_none() is not None

    async def has_subscription_for_payment(self, payment_id: uuid.UUID) -> bool:
        stmt = select(Subscription.id).where(Subscription.source_payment_id == payment_id).limit(1)
        return (await self._session.execute(stmt)).scalar_one_or_none() is not None

    async def has_pre_dispatch_failure_audit(self, payment_id: uuid.UUID) -> bool:
        from api.db.models.audit import AuditLog

        stmt = (
            select(AuditLog.id)
            .where(
                AuditLog.subject_id == payment_id,
                AuditLog.action.in_(
                    (
                        "payment.initiation.config_rejected",
                        "payment.initiation.rejected_pre_dispatch",
                    )
                ),
            )
            .limit(1)
        )
        return (await self._session.execute(stmt)).scalar_one_or_none() is not None

    async def get_verified_callback_evidence(
        self, *, payment_id: uuid.UUID, checkout_request_id: str
    ) -> dict[str, Any] | None:
        """Return the latest authenticated successful Daraja callback evidence."""
        stmt = (
            select(AuditLog.metadata_)
            .where(
                AuditLog.subject_id == payment_id,
                AuditLog.action == "payment.provider_callback.verified",
                AuditLog.metadata_.contains({"checkout_request_id": checkout_request_id}),
            )
            .order_by(AuditLog.created_at.desc())
            .limit(1)
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def get_payment_by_checkout_id(self, checkout_request_id: str) -> Payment | None:
        stmt = select(Payment).where(Payment.checkout_request_id == checkout_request_id)
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def get_payment_by_checkout_id_for_update(
        self, checkout_request_id: str
    ) -> Payment | None:
        stmt = (
            select(Payment)
            .where(Payment.checkout_request_id == checkout_request_id)
            .with_for_update()
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def get_or_create_wallet(self, user_id: uuid.UUID) -> WalletAccount:
        stmt = (
            insert(WalletAccount)
            .values(user_id=user_id, balance_tokens=0)
            .on_conflict_do_nothing(index_elements=["user_id"])
        )
        await self._session.execute(stmt)
        wallet_stmt = select(WalletAccount).where(WalletAccount.user_id == user_id)
        wallet = (await self._session.execute(wallet_stmt)).scalar_one()
        return wallet

    async def credit_wallet_tokens(
        self,
        *,
        user_id: uuid.UUID,
        payment_id: uuid.UUID,
        tokens_to_add: int,
        entry_type: str = "topup_credit",
    ) -> WalletAccount:
        await self._session.execute(
            insert(WalletAccount)
            .values(user_id=user_id, balance_tokens=0)
            .on_conflict_do_nothing(index_elements=["user_id"])
        )

        idempotency_key = f"payment:{payment_id}:{entry_type}"
        ledger_stmt = (
            insert(WalletLedgerEntry)
            .values(
                id=uuid.uuid4(),
                user_id=user_id,
                payment_id=payment_id,
                idempotency_key=idempotency_key,
                delta_tokens=tokens_to_add,
                entry_type=entry_type,
                created_at=datetime.now(UTC),
            )
            .on_conflict_do_nothing(index_elements=["idempotency_key"])
            .returning(WalletLedgerEntry.id)
        )
        inserted_ledger_id = (await self._session.execute(ledger_stmt)).scalar_one_or_none()

        if inserted_ledger_id is not None and tokens_to_add != 0:
            from sqlalchemy import update

            await self._session.execute(
                update(WalletAccount)
                .where(WalletAccount.user_id == user_id)
                .values(balance_tokens=WalletAccount.balance_tokens + tokens_to_add)
            )

        wallet_stmt = select(WalletAccount).where(WalletAccount.user_id == user_id)
        wallet = (await self._session.execute(wallet_stmt)).scalar_one()
        await self._session.refresh(wallet)
        return wallet

    async def get_active_subscription(self, user_id: uuid.UUID) -> Subscription | None:
        now = datetime.now(UTC)
        stmt = (
            select(Subscription)
            .where(
                Subscription.user_id == user_id,
                Subscription.status == "active",
                (Subscription.expires_at.is_(None)) | (Subscription.expires_at > now),
            )
            .order_by(Subscription.created_at.desc())
            .limit(1)
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def activate_subscription(
        self,
        *,
        user_id: uuid.UUID,
        payment_id: uuid.UUID,
        plan_key: str,
        expires_at: datetime | None,
    ) -> Subscription:
        subscription = Subscription(
            id=uuid.uuid4(),
            user_id=user_id,
            plan_key=plan_key,
            status="active",
            expires_at=expires_at,
            source_payment_id=payment_id,
        )
        self._session.add(subscription)
        await self._session.flush()
        return subscription

    async def record_fulfilment(self, payment_id: uuid.UUID) -> bool:
        """
        Idempotent fulfilment marker. Returns True if recorded, False if already fulfilled.
        """
        # One atomic INSERT ... ON CONFLICT prevents concurrent callbacks from
        # both passing a read-before-write check and fulfilling the same payment.
        stmt = (
            insert(PaymentFulfilment)
            .values(
                id=uuid.uuid4(),
                payment_id=payment_id,
                fulfilled_at=datetime.now(UTC),
            )
            .on_conflict_do_nothing(constraint="uq_payment_fulfilments_payment_id")
            .returning(PaymentFulfilment.id)
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none() is not None

    async def add_outbox_event(self, event_type: str, payload: dict[str, Any]) -> OutboxEvent:
        event = OutboxEvent(
            id=uuid.uuid4(),
            event_type=event_type,
            payload=payload,
            status="pending",
        )
        self._session.add(event)
        await self._session.flush()
        return event
