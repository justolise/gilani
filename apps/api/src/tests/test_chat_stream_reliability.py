from __future__ import annotations

import asyncio
import json
import uuid
from datetime import UTC, datetime
from typing import Any, cast
from unittest.mock import AsyncMock, MagicMock

import pytest
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from api.api.v1.chat import _sse_user_message_id, _stream_with_keepalives, send_message
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.errors import ConflictError
from api.db.repositories.learning_repository import LearningRepository
from api.schemas.learning import SendMessageRequest


def test_user_message_id_is_emitted_as_a_message_annotation() -> None:
    message_id = str(uuid.uuid4())
    frame = _sse_user_message_id(message_id)
    payload = json.loads(frame.removeprefix("data: ").strip())

    assert payload["type"] == "message-annotations"
    assert payload["annotations"][0]["userMessageId"] == message_id


@pytest.mark.asyncio
async def test_stream_with_keepalives_emits_frames_while_provider_is_idle() -> None:
    async def delayed_stream():
        await asyncio.sleep(0.04)
        yield {"text": "ready"}

    received = [
        chunk
        async for chunk in _stream_with_keepalives(
            delayed_stream(),
            interval_seconds=0.005,
        )
    ]

    assert received[-1] == {"text": "ready"}
    assert received.count(None) >= 2


@pytest.mark.asyncio
async def test_send_message_rejects_a_second_stream_for_the_same_thread() -> None:
    thread_id = uuid.uuid4()
    principal = AuthenticatedPrincipal(
        user_id=uuid.uuid4(),
        email="student@example.test",
        roles=("student",),
        status="active",
    )
    lock = MagicMock()
    lock.acquire = AsyncMock(return_value=False)
    redis_client = MagicMock()
    redis_client.lock.return_value = lock
    payload = SendMessageRequest.model_validate(
        {"messages": [{"role": "user", "content": "Explain photosynthesis."}]}
    )

    with pytest.raises(ConflictError, match="already being generated"):
        await send_message(
            thread_id=thread_id,
            payload=payload,
            principal=principal,
            db=cast(AsyncSession, MagicMock()),
            redis=cast(Redis, redis_client),
        )

    redis_client.lock.assert_called_once()
    assert str(principal.user_id) in redis_client.lock.call_args.args[0]
    assert str(thread_id) in redis_client.lock.call_args.args[0]


@pytest.mark.asyncio
async def test_message_pages_are_returned_in_chronological_order() -> None:
    older_message = MagicMock()
    newer_message = MagicMock()
    scalars = MagicMock()
    scalars.all.return_value = [newer_message, older_message]
    result = MagicMock()
    result.scalars.return_value = scalars
    session = MagicMock()
    session.execute = AsyncMock(return_value=result)
    repository = LearningRepository(session)

    messages = await repository.list_messages(uuid.uuid4(), limit=2, offset=0)

    assert messages == [older_message, newer_message]


@pytest.mark.asyncio
async def test_send_message_releases_owned_lock_after_stream_finishes(monkeypatch) -> None:
    thread_id = uuid.uuid4()
    principal = AuthenticatedPrincipal(
        user_id=uuid.uuid4(),
        email="student@example.test",
        roles=("student",),
        status="active",
    )
    lock = MagicMock()
    lock.acquire = AsyncMock(return_value=True)
    lock.owned = MagicMock(return_value=True)
    lock.release = AsyncMock()
    lock.extend = AsyncMock()
    redis_client = MagicMock()
    redis_client.lock.return_value = lock

    async def fake_stream(**_kwargs):
        yield 'data: {"type": "text-delta", "textDelta": "hello"}\n\n'

    monkeypatch.setattr(
        "api.api.v1.chat.resolve_user_plan_key",
        AsyncMock(return_value="free"),
    )
    monkeypatch.setattr(
        "api.api.v1.chat.RateLimiterService.check_and_consume",
        AsyncMock(return_value=None),
    )
    monkeypatch.setattr("api.api.v1.chat._stream_chat", fake_stream)

    payload = SendMessageRequest.model_validate(
        {"messages": [{"role": "user", "content": "Explain photosynthesis."}]}
    )
    response = await send_message(
        thread_id=thread_id,
        payload=payload,
        principal=principal,
        db=cast(AsyncSession, MagicMock()),
        redis=cast(Redis, redis_client),
    )
    chunks = [chunk async for chunk in response.body_iterator]

    assert chunks == ['data: {"type": "text-delta", "textDelta": "hello"}\n\n']
    lock.acquire.assert_awaited_once_with(blocking=False)
    lock.release.assert_awaited_once()


@pytest.mark.asyncio
async def test_send_message_stops_stream_when_lock_renewal_fails(monkeypatch) -> None:
    import api.api.v1.chat as chat_module

    thread_id = uuid.uuid4()
    principal = AuthenticatedPrincipal(
        user_id=uuid.uuid4(),
        email="student@example.test",
        roles=("student",),
        status="active",
    )
    lock = MagicMock()
    lock.acquire = AsyncMock(return_value=True)
    lock.owned = MagicMock(return_value=False)
    lock.release = AsyncMock()
    lock.extend = AsyncMock(side_effect=RuntimeError("Redis lock ownership lost"))
    redis_client = MagicMock()
    redis_client.lock.return_value = lock
    stream_closed = asyncio.Event()

    async def fake_stream(**_kwargs):
        try:
            await asyncio.sleep(0.02)
            yield "data: should-not-be-sent\n\n"
        finally:
            stream_closed.set()

    monkeypatch.setattr(chat_module, "_CHAT_LOCK_RENEW_INTERVAL_SECONDS", 0)
    monkeypatch.setattr(
        chat_module,
        "resolve_user_plan_key",
        AsyncMock(return_value="free"),
    )
    monkeypatch.setattr(
        chat_module.RateLimiterService,
        "check_and_consume",
        AsyncMock(return_value=None),
    )
    monkeypatch.setattr(chat_module, "_stream_chat", fake_stream)

    payload = SendMessageRequest.model_validate(
        {"messages": [{"role": "user", "content": "Explain photosynthesis."}]}
    )
    response = await send_message(
        thread_id=thread_id,
        payload=payload,
        principal=principal,
        db=cast(AsyncSession, MagicMock()),
        redis=cast(Redis, redis_client),
    )
    chunks = [chunk async for chunk in response.body_iterator]
    body = "".join(chunk if isinstance(chunk, str) else bytes(chunk).decode() for chunk in chunks)

    assert "conversation lock was lost" in body
    assert "should-not-be-sent" not in body
    assert "data: [DONE]" in body
    assert lock.extend.await_count >= 1
    assert stream_closed.is_set()
    lock.release.assert_not_awaited()


@pytest.mark.asyncio
async def test_send_message_releases_lock_when_client_disconnects(monkeypatch) -> None:
    thread_id = uuid.uuid4()
    principal = AuthenticatedPrincipal(
        user_id=uuid.uuid4(),
        email="student@example.test",
        roles=("student",),
        status="active",
    )
    lock = MagicMock()
    lock.acquire = AsyncMock(return_value=True)
    lock.owned = MagicMock(return_value=True)
    lock.release = AsyncMock()
    lock.extend = AsyncMock()
    redis_client = MagicMock()
    redis_client.lock.return_value = lock
    stream_closed = asyncio.Event()

    async def fake_stream(**_kwargs):
        try:
            yield "data: first-chunk\n\n"
            await asyncio.Event().wait()
        finally:
            stream_closed.set()

    monkeypatch.setattr(
        "api.api.v1.chat.resolve_user_plan_key",
        AsyncMock(return_value="free"),
    )
    monkeypatch.setattr(
        "api.api.v1.chat.RateLimiterService.check_and_consume",
        AsyncMock(return_value=None),
    )
    monkeypatch.setattr("api.api.v1.chat._stream_chat", fake_stream)

    payload = SendMessageRequest.model_validate(
        {"messages": [{"role": "user", "content": "Explain photosynthesis."}]}
    )
    response = await send_message(
        thread_id=thread_id,
        payload=payload,
        principal=principal,
        db=cast(AsyncSession, MagicMock()),
        redis=cast(Redis, redis_client),
    )

    stream = cast(Any, response.body_iterator)
    first_chunk = await stream.__anext__()
    assert first_chunk == "data: first-chunk\n\n"
    await stream.aclose()

    assert stream_closed.is_set()
    lock.release.assert_awaited_once()


@pytest.mark.asyncio
async def test_message_cursor_returns_only_older_messages_in_chronological_order() -> None:
    thread_id = uuid.uuid4()
    cursor_id = uuid.uuid4()
    cursor = MagicMock(
        id=cursor_id,
        conversation_id=thread_id,
        created_at=datetime(2026, 12, 20, 12, 0, tzinfo=UTC),
    )
    older_message = MagicMock()
    oldest_message = MagicMock()
    cursor_result = MagicMock()
    cursor_result.scalar_one_or_none.return_value = cursor
    page_scalars = MagicMock()
    page_scalars.all.return_value = [older_message, oldest_message]
    page_result = MagicMock()
    page_result.scalars.return_value = page_scalars
    session = MagicMock()
    session.execute = AsyncMock(side_effect=[cursor_result, page_result])
    repository = LearningRepository(session)

    messages = await repository.list_messages(
        thread_id,
        limit=2,
        before_id=cursor_id,
    )

    assert messages == [oldest_message, older_message]
    assert session.execute.await_count == 2
    page_query = session.execute.await_args_list[1].args[0]
    assert "created_at" in str(page_query)
    assert "messages.id" in str(page_query)
