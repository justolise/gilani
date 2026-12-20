from __future__ import annotations

import asyncio
import json
import uuid
from typing import cast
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
