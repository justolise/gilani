import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select, text, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from api.db.models.ai_billing import AIModelPriceVersion, AITaskRoutingPolicy
from api.db.models.commerce import OutboxEvent
from api.db.models.identity import User, UserRole
from api.db.session import set_rls_service_context, set_rls_user_context
from api.schemas.ai_billing import (
    AIModelCreateRequest,
    AIModelPriceCreateRequest,
    AITaskRoutingPolicyUpsertRequest,
)
from api.services.ai_model_registry_service import AIModelRegistryService


def _integration_database_url() -> str | None:
    import os

    if os.getenv("RUN_AI_MODEL_REGISTRY_INTEGRATION") != "1":
        return None
    return os.getenv("INTEGRATION_DATABASE_URL")


@pytest.mark.asyncio
async def test_admin_model_registry_versions_prices_and_scopes_routing_policy() -> None:
    database_url = _integration_database_url()
    if not database_url:
        pytest.skip("INTEGRATION_DATABASE_URL is not configured.")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    admin_id = uuid.uuid4()
    learner_id = uuid.uuid4()
    model_key = f"registry-test-{uuid.uuid4().hex[:12]}"
    now = datetime.now(UTC)

    try:
        async with AsyncSession(engine, expire_on_commit=False) as setup_session:
            setup_session.add_all(
                [
                    User(
                        id=admin_id,
                        email=f"{admin_id}@registry.test",
                        status="active",
                        email_verified_at=now,
                    ),
                    User(id=learner_id, email=f"{learner_id}@registry.test", status="active"),
                    UserRole(id=uuid.uuid4(), user_id=admin_id, role_key="admin"),
                ]
            )
            await setup_session.commit()

        async with AsyncSession(engine, expire_on_commit=False) as admin_session:
            await admin_session.execute(text("SET ROLE gilani_runtime"))
            await set_rls_user_context(admin_session, admin_id)
            service = AIModelRegistryService(admin_session)

            model = await service.create_model(
                AIModelCreateRequest(
                    provider_key="gemini",
                    model_key=model_key,
                    display_name="Registry integration model",
                    supported_tasks=["chat"],
                    enabled=True,
                    context_window_tokens=128_000,
                    max_output_tokens=8_192,
                ),
                admin_id,
            )
            first_price = await service.create_price_version(
                model.id,
                AIModelPriceCreateRequest(
                    input_usd_per_million=Decimal("1"),
                    output_usd_per_million=Decimal("2"),
                    input_credits_per_million=Decimal("1000"),
                    output_credits_per_million=Decimal("2000"),
                    effective_from=now - timedelta(days=2),
                    source_reference="https://provider.example/pricing-v1",
                ),
                admin_id,
            )
            next_effective = now + timedelta(days=2)
            second_price = await service.create_price_version(
                model.id,
                AIModelPriceCreateRequest(
                    input_usd_per_million=Decimal("1.5"),
                    output_usd_per_million=Decimal("2.5"),
                    input_credits_per_million=Decimal("1500"),
                    output_credits_per_million=Decimal("2500"),
                    effective_from=next_effective,
                    source_reference="https://provider.example/pricing-v2",
                ),
                admin_id,
            )
            assert first_price.version == 1
            assert second_price.version == 2
            assert first_price.effective_to == next_effective

            await set_rls_service_context(admin_session, "outbox_worker")
            price_alerts = (
                (
                    await admin_session.execute(
                        select(OutboxEvent).where(
                            OutboxEvent.event_type == "admin.ai_model_price_version_created"
                        )
                    )
                )
                .scalars()
                .all()
            )
            model_alerts = [
                event for event in price_alerts if event.payload.get("model_key") == model_key
            ]
            assert {event.payload["version"] for event in model_alerts} == {1, 2}
            assert all(event.status == "pending" for event in model_alerts)

            policy = await service.upsert_routing_policy(
                AITaskRoutingPolicyUpsertRequest(
                    task_type="chat",
                    plan_key="free",
                    primary_model_id=model.id,
                    enabled=False,
                    max_input_tokens=64_000,
                    max_output_tokens=4_096,
                ),
                admin_id,
            )
            assert policy.version == 1
            assert policy.primary_model_id == model.id
            policy_id = policy.id
            listed_policies, _total = await service.list_routing_policies()
            model_policies = [item for item in listed_policies if item.primary_model_id == model.id]
            assert len(model_policies) == 1
            assert model_policies[0].id == policy.id

            with pytest.raises(DBAPIError):
                await admin_session.execute(
                    update(AIModelPriceVersion)
                    .where(AIModelPriceVersion.id == first_price.id)
                    .values(input_usd_per_million=Decimal("99"))
                )
                await admin_session.commit()
            await admin_session.rollback()

        async with AsyncSession(engine, expire_on_commit=False) as learner_session:
            await learner_session.execute(text("SET ROLE gilani_runtime"))
            await set_rls_user_context(learner_session, learner_id)
            visible_policies = (
                (await learner_session.execute(select(AITaskRoutingPolicy))).scalars().all()
            )
            assert all(item.id != policy_id for item in visible_policies)
    finally:
        await engine.dispose()
