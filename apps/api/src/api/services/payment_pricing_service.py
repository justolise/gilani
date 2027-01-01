"""Admin-managed effective-dated M-Pesa plan and top-up pricing."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from api.core.errors import BadRequestError, ConflictError, request_id_ctx
from api.db.models.audit import AuditLog
from api.db.models.commerce import PaymentPriceVersion
from api.schemas.payment_pricing import PaymentPriceVersionCreateRequest


class PaymentPricingService:
    """Append-only price history; an active version can only be closed once."""

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def list_versions(self) -> list[PaymentPriceVersion]:
        result = await self._db.execute(
            select(PaymentPriceVersion).order_by(
                PaymentPriceVersion.plan_key.asc(),
                PaymentPriceVersion.version.desc(),
            )
        )
        return list(result.scalars().all())

    async def create_version(
        self,
        payload: PaymentPriceVersionCreateRequest,
        actor_id: uuid.UUID,
    ) -> PaymentPriceVersion:
        effective_from = payload.effective_from or datetime.now(UTC)
        if effective_from.tzinfo is None:
            raise BadRequestError("Payment price effective_from must include a timezone.")

        current_result = await self._db.execute(
            select(PaymentPriceVersion)
            .where(
                PaymentPriceVersion.plan_key == payload.plan_key,
                PaymentPriceVersion.effective_to.is_(None),
            )
            .with_for_update()
        )
        current = current_result.scalar_one_or_none()
        if current is not None and effective_from <= current.effective_from:
            raise BadRequestError(
                "A new payment price must become effective after the current version starts."
            )
        if current is None:
            latest_result = await self._db.execute(
                select(PaymentPriceVersion)
                .where(PaymentPriceVersion.plan_key == payload.plan_key)
                .order_by(PaymentPriceVersion.version.desc())
                .limit(1)
                .with_for_update()
            )
            latest = latest_result.scalar_one_or_none()
            if latest is not None and (
                latest.effective_to is None or effective_from < latest.effective_to
            ):
                raise BadRequestError(
                    "A new payment price cannot overlap the previous effective period."
                )

        max_version = await self._db.scalar(
            select(func.max(PaymentPriceVersion.version)).where(
                PaymentPriceVersion.plan_key == payload.plan_key
            )
        )
        version = int(max_version or 0) + 1
        if current is not None:
            current.effective_to = effective_from

        price = PaymentPriceVersion(
            id=uuid.uuid4(),
            plan_key=payload.plan_key,
            version=version,
            currency="KES",
            amount_kes=payload.amount_kes,
            tokens_per_kes=payload.tokens_per_kes,
            minimum_amount_kes=payload.minimum_amount_kes,
            effective_from=effective_from,
            effective_to=None,
            source_reference=payload.source_reference,
            created_by=actor_id,
            created_at=datetime.now(UTC),
        )
        self._db.add(price)
        self._db.add(
            AuditLog(
                id=uuid.uuid4(),
                actor_id=actor_id,
                action="admin.commerce.payment_price_created",
                subject_id=price.id,
                request_id=request_id_ctx.get() or None,
                metadata_={
                    "plan_key": payload.plan_key,
                    "price_version": version,
                    "amount_kes": payload.amount_kes,
                    "tokens_per_kes": payload.tokens_per_kes,
                    "minimum_amount_kes": payload.minimum_amount_kes,
                    "effective_from": effective_from.isoformat(),
                    "source_reference": payload.source_reference,
                    "change_reason": payload.change_reason,
                },
                created_at=datetime.now(UTC),
            )
        )
        try:
            await self._db.commit()
        except IntegrityError as exc:
            await self._db.rollback()
            raise ConflictError(
                "A concurrent payment pricing update created a conflicting version."
            ) from exc
        await self._db.refresh(price)
        return price
