"""PostgreSQL concurrency coverage for idempotent M-Pesa fulfilment claims."""

from __future__ import annotations

import asyncio
import os
import uuid

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from api.db.models.commerce import Payment, PaymentFulfilment, WalletAccount, WalletLedgerEntry
from api.db.models.identity import User
from api.db.repositories.commerce_repository import CommerceRepository
from api.db.session import set_rls_user_context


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


@pytest.mark.asyncio
async def test_concurrent_wallet_credits_and_duplicate_payment_idempotency() -> None:
    database_url = _integration_database_url()
    if not database_url:
        pytest.skip("INTEGRATION_DATABASE_URL is not configured.")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    user_id = uuid.uuid4()
    payment_a = uuid.uuid4()
    payment_b = uuid.uuid4()
    try:
        async with AsyncSession(engine, expire_on_commit=False) as setup_session:
            setup_session.add(
                User(
                    id=user_id,
                    email=f"{user_id}@wallet-concurrency.test",
                    status="active",
                )
            )
            await setup_session.flush()
            setup_session.add_all(
                [
                    Payment(
                        id=payment_a,
                        user_id=user_id,
                        idempotency_key=f"wallet-conc-a-{uuid.uuid4().hex}",
                        phone_number="254712345678",
                        checkout_request_id=f"ws_CO_{uuid.uuid4().hex}",
                        amount_kes=10,
                        plan_key="topup",
                        payment_price_version_id=None,
                        topup_credits=10_000,
                        status="paid",
                    ),
                    Payment(
                        id=payment_b,
                        user_id=user_id,
                        idempotency_key=f"wallet-conc-b-{uuid.uuid4().hex}",
                        phone_number="254712345678",
                        checkout_request_id=f"ws_CO_{uuid.uuid4().hex}",
                        amount_kes=25,
                        plan_key="topup",
                        payment_price_version_id=None,
                        topup_credits=25_000,
                        status="paid",
                    ),
                ]
            )
            await setup_session.commit()

        async def credit(payment_id: uuid.UUID, amount: int) -> int:
            async with AsyncSession(engine, expire_on_commit=False) as session:
                await session.execute(text("SET ROLE gilani_runtime"))
                await set_rls_user_context(session, user_id)
                wallet = await CommerceRepository(session).credit_wallet_tokens(
                    user_id=user_id,
                    payment_id=payment_id,
                    tokens_to_add=amount,
                )
                await session.commit()
                return wallet.balance_tokens

        # Fire two distinct payments + one duplicate concurrently on a brand-new wallet
        await asyncio.gather(
            credit(payment_a, 10_000),
            credit(payment_b, 25_000),
            credit(payment_a, 10_000),
        )

        async with AsyncSession(engine, expire_on_commit=False) as verify_session:
            await verify_session.execute(text("SET ROLE gilani_runtime"))
            await set_rls_user_context(verify_session, user_id)
            wallet = (
                await verify_session.execute(
                    select(WalletAccount).where(WalletAccount.user_id == user_id)
                )
            ).scalar_one()
            ledger_sum = await verify_session.scalar(
                select(func.coalesce(func.sum(WalletLedgerEntry.delta_tokens), 0)).where(
                    WalletLedgerEntry.user_id == user_id
                )
            )
            ledger_count = await verify_session.scalar(
                select(func.count())
                .select_from(WalletLedgerEntry)
                .where(WalletLedgerEntry.user_id == user_id)
            )
            assert wallet.balance_tokens == 35_000
            assert ledger_sum == 35_000
            assert ledger_count == 2
    finally:
        await engine.dispose()
