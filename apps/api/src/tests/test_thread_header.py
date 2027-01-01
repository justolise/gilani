"""
Unit tests for Thread Header Generation and Chat Stream merging.
"""

from __future__ import annotations

import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from api.ai.base import StreamChunk
from api.ai.title_generator import clean_generated_title, extract_fallback_title
from api.auth.dependencies import get_current_principal
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.dependencies import get_db, get_redis
from api.db.models.identity import UserProfile
from api.db.models.learning import Conversation, Message
from api.main import app


def _make_principal() -> AuthenticatedPrincipal:
    return AuthenticatedPrincipal(
        user_id=uuid.uuid4(),
        email="test@gilaniai.site",
        roles=("student",),
        status="active",
    )


def test_clean_and_fallback_title():
    prompt = "How do enzymes work in human digestion?"
    assert extract_fallback_title(prompt) == "How do enzymes work in"
    assert clean_generated_title('  "Enzyme Catalysis in Digestion"  ') == (
        "Enzyme Catalysis in Digestion"
    )
    assert clean_generated_title("Topic: Quadratic Equations Mastery.") == (
        "Quadratic Equations Mastery"
    )


@pytest.mark.asyncio
async def test_generate_title_endpoint():
    principal = _make_principal()
    thread_id = uuid.uuid4()
    mock_thread = Conversation(id=thread_id, user_id=principal.user_id, title=None)

    mock_db = AsyncMock()
    mock_db.execute = AsyncMock(
        return_value=MagicMock(scalar_one_or_none=MagicMock(return_value=mock_thread))
    )
    mock_db.commit = AsyncMock()

    app.dependency_overrides[get_current_principal] = lambda: principal
    app.dependency_overrides[get_db] = lambda: mock_db

    title_patch = patch(
        "api.ai.title_generator.generate_thread_title",
        new=AsyncMock(return_value="Calculus Derivatives"),
    )
    with title_patch:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.post(
                f"/v1/threads/{thread_id}/title",
                json={"text": "Can you explain derivatives of polynomial functions in calculus?"},
            )
            assert resp.status_code == 200
            data = resp.json()
            assert data["thread_id"] == str(thread_id)
            assert data["title"] == "Calculus Derivatives"


@pytest.mark.asyncio
async def test_chat_stream_auto_generates_and_merges_thread_header():
    principal = _make_principal()
    thread_id = uuid.uuid4()
    # Thread initially has generic title "Study Session"
    mock_thread = Conversation(
        id=thread_id,
        user_id=principal.user_id,
        title="Study Session",
        curriculum="KCSE",
    )
    mock_profile = UserProfile(user_id=principal.user_id, display_name="Student")
    mock_msg = Message(
        id=uuid.uuid4(),
        conversation_id=thread_id,
        user_id=principal.user_id,
        role="assistant",
        content="Enzymes are biological catalysts...",
    )

    mock_db = AsyncMock()
    mock_db.add = MagicMock()
    # 1. resolve_user_plan_key (None -> free), 2. get_thread, 3. profile, 4. get_thread update
    mock_db.execute = AsyncMock(
        return_value=MagicMock(
            scalar_one_or_none=MagicMock(side_effect=[None, mock_thread, mock_profile, mock_thread])
        )
    )
    mock_db.commit = AsyncMock()

    app.dependency_overrides[get_current_principal] = lambda: principal
    app.dependency_overrides[get_db] = lambda: mock_db
    mock_redis = MagicMock()
    mock_lock = MagicMock()
    mock_lock.acquire = AsyncMock(return_value=True)
    mock_lock.owned = MagicMock(return_value=True)
    mock_lock.release = AsyncMock()
    mock_lock.extend = AsyncMock()
    mock_redis.lock = MagicMock(return_value=mock_lock)
    mock_pipe = MagicMock()
    mock_pipe.__aenter__.return_value = mock_pipe
    mock_pipe.__aexit__.return_value = False
    mock_pipe.incrby = MagicMock()
    mock_pipe.expire = MagicMock()
    mock_pipe.execute = AsyncMock(return_value=[1, True])
    mock_redis.pipeline = MagicMock(return_value=mock_pipe)
    mock_redis.decrby = AsyncMock(return_value=1)
    app.dependency_overrides[get_redis] = lambda: mock_redis

    mock_knowledge = MagicMock()
    mock_knowledge.has_user_notes = AsyncMock(return_value=False)
    mock_knowledge.retrieve_context = AsyncMock(
        return_value=SimpleNamespace(formatted="", citations=[])
    )

    async def _mock_stream(*args, **kwargs):
        yield StreamChunk(text="Enzymes ")
        yield StreamChunk(text="are biological catalysts.", is_final=True, total_tokens=15)

    mock_provider = MagicMock()
    mock_provider.stream = _mock_stream

    insert_mock = "api.db.repositories.learning_repository.LearningRepository.insert_message"

    with (
        patch(
            "api.api.v1.chat.get_task_llm_provider",
            new=AsyncMock(return_value=mock_provider),
        ),
        patch("api.api.v1.chat.KnowledgeService", return_value=mock_knowledge),
        patch(
            "api.services.ai_credit_billing_service.AICreditBillingService.reserve",
            new=AsyncMock(return_value=None),
        ),
        patch(
            "api.api.v1.chat._enqueue_thread_title",
            new=AsyncMock(return_value="Enzymes in Human Digestion"),
        ),
        patch(insert_mock, return_value=mock_msg),
        patch(
            "api.api.v1.chat.LearningRepository.list_recent_messages",
            new=AsyncMock(return_value=[]),
        ),
        patch(
            "api.services.ai_usage_service.AIUsageService.record_provider_call",
            new=AsyncMock(),
        ),
        patch("api.db.session.set_rls_user_context", new=AsyncMock()),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.post(
                f"/v1/chat/{thread_id}/message",
                json={
                    "messages": [
                        {
                            "role": "user",
                            "content": "How do enzymes catalyze reactions in human digestion?",
                        }
                    ]
                },
            )
            assert resp.status_code == 200
            body = resp.text
            # Assert text streamed
            assert "Enzymes " in body
            # Assert annotations include messageId AND threadTitle merged into stream
            assert "threadTitle" in body
            assert "Enzymes in Human Digestion" in body
            assert "[DONE]" in body
