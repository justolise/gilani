"""PostgreSQL integration coverage for the complete account-deletion lifecycle."""

from __future__ import annotations

import hashlib
import json
import os
import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, func, or_, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from api.auth.dependencies import get_current_principal
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.dependencies import get_db, get_redis
from api.db.models.audit import AuditLog
from api.db.models.commerce import OutboxEvent
from api.db.models.identity import User, UserIdentity, UserProfile
from api.db.models.knowledge import Note
from api.db.models.learning import Conversation, Message
from api.db.session import set_rls_service_context, set_rls_user_context
from api.jobs.tasks.outbox_worker import process_outbox_events
from api.main import app

pytestmark = pytest.mark.integration


def _database_url() -> str | None:
    url = os.environ.get("INTEGRATION_DATABASE_URL")
    if url and url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+asyncpg://", 1)
    return url


class _FakeRedis:
    def __init__(self) -> None:
        self.values: dict[str, str | int] = {}

    async def set(
        self,
        key: str,
        value: str,
        ex: int | None = None,
        nx: bool = False,
    ) -> bool | None:
        if nx and key in self.values:
            return None
        self.values[key] = value
        return True

    async def get(self, key: str) -> str | None:
        value = self.values.get(key)
        return str(value) if value is not None else None

    async def delete(self, *keys: str) -> int:
        for key in keys:
            self.values.pop(key, None)
        return len(keys)

    async def eval(
        self,
        script: str,
        numkeys: int,
        key: str,
        field: str,
        expected: str,
    ) -> int:
        raw = self.values.get(key)
        if raw is None:
            return 0
        payload = json.loads(str(raw))
        if payload.get(field) != expected:
            return 0
        self.values.pop(key, None)
        return 1

    async def incr(self, key: str) -> int:
        value = int(self.values.get(key, 0)) + 1
        self.values[key] = value
        return value

    async def expire(self, key: str, ttl: int) -> bool:
        return key in self.values

    async def scan_iter(self, match: str):
        prefix = match.removesuffix("*")
        for key in list(self.values):
            if key.startswith(prefix):
                yield key


class _FakeStorage:
    def __init__(self) -> None:
        self.delete_prefix = AsyncMock(return_value=2)
        self.delete_object = AsyncMock(return_value=None)


@pytest.mark.asyncio
async def test_otp_to_erasure_retries_commit_failure_and_preserves_status_token() -> None:
    database_url = _database_url()
    if not database_url:
        pytest.skip("INTEGRATION_DATABASE_URL is not configured.")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    user_id = uuid.uuid4()
    identity_subject = uuid.uuid4()
    conversation_id = uuid.uuid4()
    note_id = uuid.uuid4()
    attachment_id = uuid.uuid4()
    redis = _FakeRedis()
    storage = _FakeStorage()
    duplicate_id: uuid.UUID | None = None
    principal = AuthenticatedPrincipal(
        user_id=user_id,
        email="deletion-lifecycle@example.test",
        roles=("student",),
        status="active",
    )

    try:
        async with AsyncSession(engine, expire_on_commit=False) as setup:
            setup.add_all(
                [
                    User(
                        id=user_id,
                        email=principal.email,
                        email_verified_at=datetime.now(UTC),
                        status="active",
                    ),
                    UserIdentity(
                        id=uuid.uuid4(),
                        user_id=user_id,
                        issuer="https://example.supabase.co/auth/v1",
                        subject=str(identity_subject),
                        email=principal.email,
                    ),
                    UserProfile(user_id=user_id, display_name="Deletion lifecycle test"),
                    Conversation(
                        id=conversation_id,
                        user_id=user_id,
                        title="Private test conversation",
                    ),
                    Note(
                        id=note_id,
                        user_id=user_id,
                        title="Private test note",
                        storage_key=f"notes/{user_id}/{note_id}",
                    ),
                ]
            )
            setup.add(
                Message(
                    id=uuid.uuid4(),
                    conversation_id=conversation_id,
                    user_id=user_id,
                    role="user",
                    content="Private attachment test",
                    parts=[{"file_id": str(attachment_id)}],
                )
            )
            await setup.commit()

        async def override_db():
            async with AsyncSession(engine, expire_on_commit=False) as session:
                yield session

        app.dependency_overrides[get_current_principal] = lambda: principal
        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[get_redis] = lambda: redis

        with (
            patch("api.services.settings_service.secrets.randbelow", return_value=752963),
            patch("api.services.settings_service.EmailService") as email_service,
            patch(
                "api.services.settings_service.SupabaseAuthClient.delete_user",
                new_callable=AsyncMock,
                side_effect=[
                    RuntimeError("simulated auth-provider outage"),
                    None,
                    None,
                ],
            ) as delete_auth_user,
            patch(
                "api.storage.factory.get_storage_adapter",
                return_value=storage,
            ),
            patch("api.jobs.tasks.outbox_worker.EmailService"),
        ):
            email_service.return_value.send_email = AsyncMock(return_value=True)
            async with AsyncClient(
                transport=ASGITransport(app=app),
                base_url="http://test",
            ) as client:
                request_response = await client.post("/v1/settings/request-deletion")
                assert request_response.status_code == 200
                assert request_response.json()["status"] == "otp_sent"

                confirm_response = await client.post(
                    "/v1/settings/confirm-deletion",
                    json={"otp": "852963"},
                )
                assert confirm_response.status_code == 200
                confirmation = confirm_response.json()
                assert confirmation["deleted"] is False
                status_token = confirmation["status_token"]
                assert isinstance(status_token, str) and len(status_token) >= 32

            async with AsyncSession(engine, expire_on_commit=False) as db:
                user = await db.get(User, user_id)
                assert user is not None and user.status == "deletion_pending"
                event = await db.scalar(
                    select(OutboxEvent).where(
                        OutboxEvent.event_type == "account.deletion.execute",
                        OutboxEvent.payload["user_id"].astext == str(user_id),
                    )
                )
                assert event is not None
                event_id = event.id
                assert (
                    event.payload["status_token_hash"]
                    == hashlib.sha256(status_token.encode()).hexdigest()
                )
                assert status_token not in json.dumps(event.payload)

            # The ordinary learner context cannot read the deletion job.
            async with AsyncSession(engine, expire_on_commit=False) as rls_session:
                await rls_session.execute(text("SET LOCAL ROLE gilani_runtime"))
                await set_rls_user_context(rls_session, user_id)
                hidden_count = await rls_session.scalar(
                    select(func.count()).select_from(OutboxEvent).where(OutboxEvent.id == event_id)
                )
                assert hidden_count == 0

            # The narrowly-scoped deletion service context can read its own job.
            async with AsyncSession(engine, expire_on_commit=False) as rls_session:
                await rls_session.execute(text("SET LOCAL ROLE gilani_runtime"))
                await set_rls_service_context(rls_session, "account_deletion")
                visible = await rls_session.scalar(
                    select(OutboxEvent).where(OutboxEvent.id == event_id)
                )
                assert visible is not None and visible.id == event_id

            # A status token grants read-only access to the queue row, while the
            # admin context can explicitly expedite it. Neither context grants
            # broad account-table deletion privileges.
            async with AsyncSession(engine, expire_on_commit=False) as rls_session:
                await rls_session.execute(text("SET LOCAL ROLE gilani_runtime"))
                await set_rls_service_context(rls_session, "account_deletion_status")
                visible = await rls_session.scalar(
                    select(OutboxEvent).where(OutboxEvent.id == event_id)
                )
                assert visible is not None
                status_update = await rls_session.execute(
                    update(OutboxEvent)
                    .where(OutboxEvent.id == event_id)
                    .values(processing_stage="forbidden_status_write")
                    .returning(OutboxEvent.id)
                )
                assert status_update.scalar_one_or_none() is None
                await rls_session.rollback()

            async with AsyncSession(engine, expire_on_commit=False) as rls_session:
                await rls_session.execute(text("SET LOCAL ROLE gilani_runtime"))
                await set_rls_service_context(rls_session, "account_deletion_admin")
                admin_update = await rls_session.execute(
                    update(OutboxEvent)
                    .where(OutboxEvent.id == event_id)
                    .values(processing_stage="admin_test")
                    .returning(OutboxEvent.id)
                )
                assert admin_update.scalar_one_or_none() == event_id
                await rls_session.rollback()

            async with AsyncSession(engine, expire_on_commit=False) as rls_session:
                await rls_session.execute(text("SET LOCAL ROLE gilani_runtime"))
                await set_rls_service_context(rls_session, "outbox_worker")
                worker_visible = await rls_session.scalar(
                    select(OutboxEvent).where(OutboxEvent.id == event_id)
                )
                assert worker_visible is not None

            # First attempt: provider failure is persisted as retryable state.
            async with AsyncSession(engine, expire_on_commit=False) as worker_session:
                await worker_session.execute(text("SET LOCAL ROLE gilani_runtime"))
                assert await process_outbox_events(worker_session, limit=50) == 0
            async with AsyncSession(engine, expire_on_commit=False) as db:
                event = await db.get(OutboxEvent, event_id)
                assert event is not None
                assert event.status == "pending"
                assert event.attempts == 1
                assert event.processing_stage == "retry_wait"
                assert event.last_error_category == "RuntimeError"
                event.next_attempt_at = datetime.now(UTC) - timedelta(seconds=1)
                await db.commit()

            # Second attempt completes provider work, but a failed DB commit rolls
            # back the database deletion and leaves the durable job retryable.
            async with AsyncSession(engine, expire_on_commit=False) as worker_session:
                await worker_session.execute(text("SET LOCAL ROLE gilani_runtime"))
                with patch.object(
                    worker_session,
                    "commit",
                    new_callable=AsyncMock,
                    side_effect=RuntimeError("simulated database commit failure"),
                ):
                    with pytest.raises(RuntimeError, match="database commit failure"):
                        await process_outbox_events(worker_session, limit=50)
                await worker_session.rollback()

            async with AsyncSession(engine, expire_on_commit=False) as db:
                user = await db.get(User, user_id)
                event = await db.get(OutboxEvent, event_id)
                identity = await db.scalar(
                    select(UserIdentity).where(UserIdentity.user_id == user_id)
                )
                assert user is not None and user.status == "deletion_pending"
                assert identity is not None
                assert event is not None
                assert event.status == "pending"
                assert event.attempts == 1
                event.next_attempt_at = datetime.now(UTC) - timedelta(seconds=1)
                await db.commit()

            # Third attempt commits the erasure; retrying the worker afterwards is
            # a no-op and does not call external providers again.
            async with AsyncSession(engine, expire_on_commit=False) as worker_session:
                await worker_session.execute(text("SET LOCAL ROLE gilani_runtime"))
                assert await process_outbox_events(worker_session, limit=50) >= 1

            async with AsyncSession(engine, expire_on_commit=False) as db:
                user = await db.get(User, user_id)
                assert user is not None
                assert user.status == "deleted"
                assert user.email is None
                assert (
                    await db.scalar(select(UserIdentity).where(UserIdentity.user_id == user_id))
                    is None
                )
                assert (
                    await db.scalar(select(UserProfile).where(UserProfile.user_id == user_id))
                    is None
                )
                assert await db.scalar(select(Note).where(Note.user_id == user_id)) is None
                assert (
                    await db.scalar(select(Conversation).where(Conversation.user_id == user_id))
                    is None
                )
                assert await db.scalar(select(Message).where(Message.user_id == user_id)) is None
                event = await db.get(OutboxEvent, event_id)
                assert event is not None
                assert event.status == "processed"
                assert event.processing_stage == "completed"
                assert event.last_error_category is None
                assert event.processed_at is not None

            # The token remains usable after the user identity has been erased.
            async with AsyncClient(
                transport=ASGITransport(app=app),
                base_url="http://test",
            ) as client:
                status_response = await client.get(
                    "/v1/settings/deletion-status",
                    headers={"X-Deletion-Status-Token": status_token},
                )
                assert status_response.status_code == 200
                assert status_response.json()["status"] == "processed"
                assert status_response.json()["stage"] == "completed"

            assert delete_auth_user.await_count == 3
            assert storage.delete_prefix.await_count == 6
            assert storage.delete_object.await_count == 6

            # A duplicate durable job for an already-deleted user is safely
            # acknowledged without repeating provider cleanup.
            duplicate_id = uuid.uuid4()
            async with AsyncSession(engine, expire_on_commit=False) as db:
                db.add(
                    OutboxEvent(
                        id=duplicate_id,
                        event_type="account.deletion.execute",
                        payload={"user_id": str(user_id)},
                        status="pending",
                        attempts=0,
                        created_at=datetime.now(UTC),
                    )
                )
                await db.commit()
            async with AsyncSession(engine, expire_on_commit=False) as worker_session:
                await worker_session.execute(text("SET LOCAL ROLE gilani_runtime"))
                assert await process_outbox_events(worker_session, limit=50) >= 1
            assert delete_auth_user.await_count == 3
            async with AsyncSession(engine, expire_on_commit=False) as db:
                duplicate = await db.get(OutboxEvent, duplicate_id)
                assert duplicate is not None
                assert duplicate.status == "processed"
                assert duplicate.payload == {
                    "suppressed": True,
                    "reason": "account_already_deleted",
                }
    finally:
        from api.db.models.identity import AccountDeletionRequest

        app.dependency_overrides.clear()
        async with AsyncSession(engine, expire_on_commit=False) as cleanup:
            await cleanup.execute(
                delete(AccountDeletionRequest).where(AccountDeletionRequest.user_id == user_id)
            )
            await cleanup.execute(
                delete(OutboxEvent).where(OutboxEvent.payload["user_id"].astext == str(user_id))
            )
            if duplicate_id is not None:
                await cleanup.execute(delete(OutboxEvent).where(OutboxEvent.id == duplicate_id))
            await cleanup.execute(
                delete(AuditLog).where(
                    or_(AuditLog.actor_id == user_id, AuditLog.subject_id == user_id)
                )
            )
            await cleanup.execute(delete(User).where(User.id == user_id))
            await cleanup.commit()
        await engine.dispose()


@pytest.mark.asyncio
async def test_outbox_skip_locked_prevents_two_workers_claiming_same_deletion() -> None:
    database_url = _database_url()
    if not database_url:
        pytest.skip("INTEGRATION_DATABASE_URL is not configured.")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    event_id = uuid.uuid4()
    try:
        async with AsyncSession(engine, expire_on_commit=False) as setup:
            setup.add(
                OutboxEvent(
                    id=event_id,
                    event_type="account.deletion.execute",
                    payload={"user_id": str(uuid.uuid4())},
                    status="pending",
                    attempts=0,
                    created_at=datetime.now(UTC),
                )
            )
            await setup.commit()

        async with (
            AsyncSession(engine, expire_on_commit=False) as first_worker,
            AsyncSession(engine, expire_on_commit=False) as second_worker,
        ):
            await first_worker.execute(text("SET LOCAL ROLE gilani_outbox_worker"))
            await first_worker.execute(
                select(OutboxEvent).where(OutboxEvent.id == event_id).with_for_update()
            )
            # process_outbox_events uses FOR UPDATE SKIP LOCKED. A second worker
            # must not see or process the row while the first transaction owns it.
            await second_worker.execute(text("SET LOCAL ROLE gilani_outbox_worker"))
            assert await process_outbox_events(second_worker, limit=50) == 0
            await first_worker.rollback()

        async with AsyncSession(engine, expire_on_commit=False) as verify:
            event = await verify.get(OutboxEvent, event_id)
            assert event is not None
            assert event.status == "pending"
            assert event.attempts == 0
    finally:
        async with AsyncSession(engine, expire_on_commit=False) as cleanup:
            await cleanup.execute(delete(OutboxEvent).where(OutboxEvent.id == event_id))
            await cleanup.commit()
        await engine.dispose()


@pytest.mark.asyncio
async def test_runtime_role_cannot_forge_account_deletion_or_outbox_context() -> None:
    database_url = _database_url()
    if not database_url:
        pytest.skip("INTEGRATION_DATABASE_URL is not configured.")

    from api.db.models.identity import AccountDeletionRequest

    engine = create_async_engine(database_url)
    target_user_id = uuid.uuid4()
    attacker_id = uuid.uuid4()
    request_id = uuid.uuid4()
    try:
        async with AsyncSession(engine, expire_on_commit=False) as setup:
            setup.add_all(
                [
                    User(id=target_user_id, email=f"{target_user_id}@victim.test", status="active"),
                    User(id=attacker_id, email=f"{attacker_id}@attacker.test", status="active"),
                ]
            )
            await setup.flush()
            setup.add(
                AccountDeletionRequest(
                    id=request_id,
                    user_id=target_user_id,
                    status="queued",
                    processing_stage="queued",
                    idempotency_key=f"rls-test-{request_id}",
                )
            )
            await setup.commit()

        async with AsyncSession(engine, expire_on_commit=False) as runtime_session:
            await runtime_session.execute(text("SET LOCAL ROLE gilani_runtime"))
            await set_rls_user_context(runtime_session, attacker_id)
            # Attempt to forge the legacy GUC values; PostgreSQL must still deny access.
            await set_rls_service_context(runtime_session, "account_deletion")
            visible_req = await runtime_session.scalar(
                select(AccountDeletionRequest).where(AccountDeletionRequest.id == request_id)
            )
            assert visible_req is None

            await set_rls_service_context(runtime_session, "outbox_worker")
            visible_outbox = await runtime_session.scalar(select(OutboxEvent).limit(1))
            assert visible_outbox is None
    finally:
        async with AsyncSession(engine, expire_on_commit=False) as cleanup:
            await cleanup.execute(
                delete(AccountDeletionRequest).where(AccountDeletionRequest.id == request_id)
            )
            await cleanup.execute(delete(User).where(User.id.in_([target_user_id, attacker_id])))
            await cleanup.commit()
        await engine.dispose()
