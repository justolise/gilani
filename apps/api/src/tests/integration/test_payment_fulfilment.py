"""PostgreSQL concurrency coverage for idempotent M-Pesa fulfilment claims."""

from __future__ import annotations

import asyncio
import os
import uuid

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from api.db.models.commerce import Payment, PaymentFulfilment
from api.db.models.identity import User
from api.db.repositories.commerce_repository import CommerceRepository


def _integration_database_url() -> str | None:
    if os.getenv("RUN_PAYMENT_FULFILMENT_INTEGRATION") != "1":
        return None
    return os.getenv("INTEGRATION_DATABASE_URL")


@pytest.mark.asyncio
async def test_concurrent_callbacks_can_claim_one_payment_fulfilment() -> None:
    database_url = _integration_database_url()
    if not database_url:
        pytest.skip("INTEGRATION_DATABASE_URL is not configured.")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    user_id = uuid.uuid4()
    payment_id = uuid.uuid4()
    try:
        async with AsyncSession(engine, expire_on_commit=False) as setup_session:
            setup_session.add(
                User(
                    id=user_id,
                    email=f"{user_id}@payment-fulfilment.test",
                    status="active",
                )
            )
            await setup_session.commit()
            setup_session.add(
                Payment(
                    id=payment_id,
                    user_id=user_id,
                    idempotency_key=f"payment-fulfilment-{uuid.uuid4().hex}",
                    phone_number="254712345678",
                    checkout_request_id=f"ws_CO_{uuid.uuid4().hex}",
                    amount_kes=10,
                    plan_key="topup",
                    payment_price_version_id=None,
                    topup_credits=10_000,
                    status="pending",
                )
            )
            await setup_session.commit()

        async def claim_fulfilment() -> bool:
            async with AsyncSession(engine, expire_on_commit=False) as session:
                await session.execute(text("SET ROLE gilani_runtime"))
                claimed = await CommerceRepository(session).record_fulfilment(payment_id)
                await session.commit()
                return claimed

        results = await asyncio.gather(claim_fulfilment(), claim_fulfilment())

        assert sorted(results) == [False, True]
        async with AsyncSession(engine, expire_on_commit=False) as verify_session:
            await verify_session.execute(text("SET ROLE gilani_runtime"))
            count = await verify_session.scalar(
                select(func.count())
                .select_from(PaymentFulfilment)
                .where(PaymentFulfilment.payment_id == payment_id)
            )
            assert count == 1
    finally:
        # The integration database is disposable; the fulfilment marker is immutable history.
        await engine.dispose()
