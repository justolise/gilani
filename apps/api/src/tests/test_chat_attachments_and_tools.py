"""
Unit tests for signed chat attachment fetching (SSRF + cross-user guards)
and multi-step AI tool calling across GeminiProvider and /v1/chat/{id}/message.
"""

from __future__ import annotations

import json
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from api.ai.base import ChatMessage, StreamChunk, ToolDefinition
from api.api.v1.chat import (
    MAX_CHAT_ATTACHMENT_BYTES,
    _collect_chat_attachment_records,
    _collect_chat_attachment_refs,
    fetch_attachment,
)
from api.core.errors import PayloadTooLargeError, UnprocessableEntityError
from api.schemas.learning import ChatMessageInput, MessageAttachmentInput, SendMessageRequest

USER_ID = uuid.UUID("11111111-1111-1111-1111-111111111111")
OTHER_USER_ID = uuid.UUID("22222222-2222-2222-2222-222222222222")
THREAD_ID = uuid.UUID("33333333-3333-3333-3333-333333333333")
MSG_ID = uuid.UUID("44444444-4444-4444-4444-444444444444")


class _FakeStreamResponse:
    def __init__(self, *, content: bytes, content_type: str = "image/png"):
        self.status_code = 200
        self.headers = {"content-type": content_type, "content-length": str(len(content))}
        self._content = content

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return False

    async def aiter_bytes(self):
        yield self._content


class _FakeHTTPClient:
    def __init__(self, response):
        self.response = response

    def stream(self, *_args, **_kwargs):
        return self.response


class TestFetchAttachment:
    @pytest.mark.asyncio
    async def test_rejects_ssrf_foreign_host(self):
        with (
            patch("api.core.config.settings.supabase_url", "https://proj.supabase.co"),
            patch("api.core.config.settings.s3_bucket", "gilani"),
        ):
            with pytest.raises(UnprocessableEntityError, match="Invalid attachment URL"):
                await fetch_attachment(
                    f"https://evil.example.com/storage/v1/object/sign/gilani/chat-attachments/{USER_ID}/a.png",
                    USER_ID,
                )

    @pytest.mark.asyncio
    async def test_rejects_cross_user_path(self):
        with (
            patch("api.core.config.settings.supabase_url", "https://proj.supabase.co"),
            patch("api.core.config.settings.s3_bucket", "gilani"),
        ):
            with pytest.raises(UnprocessableEntityError, match="Invalid attachment URL"):
                await fetch_attachment(
                    f"https://proj.supabase.co/storage/v1/object/sign/gilani/chat-attachments/{OTHER_USER_ID}/a.png",
                    USER_ID,
                )

    @pytest.mark.asyncio
    async def test_rejects_oversized_attachment(self):
        mock_client = _FakeHTTPClient(
            _FakeStreamResponse(content=b"x" * (MAX_CHAT_ATTACHMENT_BYTES + 1))
        )

        with (
            patch("api.core.config.settings.supabase_url", "https://proj.supabase.co"),
            patch("api.core.config.settings.s3_bucket", "gilani"),
            patch("api.api.v1.chat.get_http_client", return_value=mock_client),
        ):
            with pytest.raises(PayloadTooLargeError, match="Attachment too large"):
                await fetch_attachment(
                    f"https://proj.supabase.co/storage/v1/object/sign/gilani/chat-attachments/{USER_ID}/a.png?token=abc",
                    USER_ID,
                )

    @pytest.mark.asyncio
    async def test_returns_bytes_and_mime_for_valid_url(self):
        png_data = bytes([137, 80, 78, 71, 13, 10, 26, 10]) + b"valid-test-payload"
        mock_client = _FakeHTTPClient(
            _FakeStreamResponse(
                content=png_data,
                content_type="image/png; charset=binary",
            )
        )

        with (
            patch("api.core.config.settings.supabase_url", "https://proj.supabase.co"),
            patch("api.core.config.settings.s3_bucket", "gilani"),
            patch("api.api.v1.chat.get_http_client", return_value=mock_client),
        ):
            data, mime = await fetch_attachment(
                f"https://proj.supabase.co/storage/v1/object/sign/gilani/chat-attachments/{USER_ID}/a.png?token=abc",
                USER_ID,
            )
        assert data == png_data
        assert mime == "image/png"


class TestGeminiToolSteps:
    @pytest.mark.asyncio
    async def test_multi_step_tool_call_and_final_text(self):
        from api.ai.providers.gemini import GeminiProvider

        step_calls = {"count": 0}

        async def _fake_generate_content_stream(*, model, contents, config):
            step_calls["count"] += 1
            if step_calls["count"] == 1:
                fc = SimpleNamespace(id="call_1", name="addNumbers", args={"a": 2, "b": 3})
                part = SimpleNamespace(function_call=fc, thought=False)
                chunk = SimpleNamespace(
                    text="",
                    usage_metadata=SimpleNamespace(
                        prompt_token_count=10,
                        cached_content_token_count=6,
                        candidates_token_count=2,
                        total_token_count=12,
                    ),
                    candidates=[SimpleNamespace(content=SimpleNamespace(parts=[part]))],
                )

                async def _gen1():
                    yield chunk

                return _gen1()

            text_part = SimpleNamespace(
                text="The sum is 5.",
                thought=False,
                function_call=None,
            )
            chunk = SimpleNamespace(
                text="The sum is 5.",
                usage_metadata=SimpleNamespace(
                    prompt_token_count=16,
                    cached_content_token_count=0,
                    candidates_token_count=4,
                    total_token_count=20,
                ),
                candidates=[SimpleNamespace(content=SimpleNamespace(parts=[text_part]))],
            )

            async def _gen2():
                yield chunk

            return _gen2()

        fake_client = SimpleNamespace(
            aio=SimpleNamespace(
                models=SimpleNamespace(generate_content_stream=_fake_generate_content_stream)
            )
        )

        async def _add_numbers(a: int, b: int) -> dict[str, int]:
            return {"sum": a + b}

        tools = {
            "addNumbers": ToolDefinition(
                name="addNumbers",
                description="Add two integers",
                parameters={
                    "type": "object",
                    "properties": {"a": {"type": "integer"}, "b": {"type": "integer"}},
                    "required": ["a", "b"],
                },
                handler=_add_numbers,
            )
        }

        provider = GeminiProvider(api_key="test-key", default_model="gemini-2.5-flash")
        with patch("google.genai.Client", return_value=fake_client):
            chunks = [
                c
                async for c in provider.stream(
                    [ChatMessage(role="user", content="Add 2 and 3")],
                    tools=tools,
                    max_steps=4,
                )
            ]

        assert step_calls["count"] == 2
        tool_chunks = [c for c in chunks if c.tool_calls]
        result_chunks = [c for c in chunks if c.tool_results]
        assert len(tool_chunks) == 1
        assert len(result_chunks) == 1
        assert tool_chunks[0].step == 1
        assert result_chunks[0].tool_results[0]["result"] == {"sum": 5}

        text_chunks = [c for c in chunks if c.text]
        assert text_chunks[0].text == "The sum is 5."
        assert text_chunks[0].step == 2
        assert chunks[-1].is_final is True
        assert chunks[-1].total_tokens == 32
        assert chunks[-1].usage == {
            "prompt_token_count": 26,
            "cached_content_token_count": 6,
            "candidates_token_count": 6,
            "total_token_count": 32,
        }


class TestChatSseAttachmentsAndTools:
    def test_chat_attaches_inline_image_and_emits_tool_step_sse(self):
        from api.auth.dependencies import AuthenticatedPrincipal, get_current_principal
        from api.core.dependencies import get_db, get_redis
        from api.main import app

        captured_messages: list[ChatMessage] = []

        async def _mock_stream(messages, **kwargs):
            captured_messages.extend(messages)
            assert kwargs.get("max_steps") == 8
            assert "searchCurriculumNotes" in (kwargs.get("tools") or {})
            yield StreamChunk(
                text="",
                is_final=False,
                finish_reason="tool_calls",
                step=1,
                tool_calls=[{"toolCallId": "tc1", "toolName": "searchWeb", "args": {"query": "q"}}],
                tool_results=[
                    {
                        "toolCallId": "tc1",
                        "toolName": "searchWeb",
                        "result": {
                            "content": "verified",
                            "sources": [{"title": "KNEC", "url": "https://knec.ac.ke"}],
                        },
                    }
                ],
            )
            yield StreamChunk(text="Answer here.", is_final=False, step=2)
            yield StreamChunk(text="", is_final=True, finish_reason="stop", total_tokens=40, step=2)

        async def _stub_db():
            db = AsyncMock()
            db.add = MagicMock()
            db.commit = AsyncMock()
            db.execute = AsyncMock(
                return_value=MagicMock(scalar_one_or_none=MagicMock(return_value=None))
            )
            yield db

        redis_client = MagicMock()
        lock = MagicMock()
        lock.acquire = AsyncMock(return_value=True)
        lock.owned = MagicMock(return_value=True)
        lock.release = AsyncMock()
        lock.extend = AsyncMock()
        redis_client.lock = MagicMock(return_value=lock)
        pipe = MagicMock()
        pipe.__aenter__.return_value = pipe
        pipe.__aexit__.return_value = False
        pipe.incrby = MagicMock()
        pipe.expire = MagicMock()
        pipe.execute = AsyncMock(return_value=[1, True])
        redis_client.pipeline = MagicMock(return_value=pipe)
        redis_client.decrby = AsyncMock(return_value=1)

        app.dependency_overrides = {
            get_redis: lambda: redis_client,
            get_current_principal: lambda: AuthenticatedPrincipal(
                user_id=USER_ID,
                email="student@example.com",
                roles=("student",),
                status="active",
            ),
            get_db: _stub_db,
        }
        client = TestClient(app)

        mock_provider = MagicMock()
        mock_provider.stream = _mock_stream

        mock_repo = MagicMock()
        mock_repo.get_thread = AsyncMock(
            return_value=MagicMock(curriculum="KCSE", subject="Mathematics", title="Math")
        )
        mock_repo.insert_message = AsyncMock(return_value=MagicMock(id=MSG_ID))
        mock_repo.update_message_state = AsyncMock(return_value=MagicMock(id=MSG_ID))
        mock_repo.list_recent_messages = AsyncMock(
            return_value=[
                SimpleNamespace(role="user", content="Solve this diagram", status="complete")
            ]
        )

        mock_fetch = AsyncMock(return_value=(b"imgdata", "image/png"))
        with (
            patch("api.api.v1.chat.fetch_attachment", mock_fetch),
            patch(
                "api.api.v1.chat.get_task_llm_provider",
                new=AsyncMock(return_value=mock_provider),
            ),
            patch("api.api.v1.chat.LearningRepository", return_value=mock_repo),
            patch(
                "api.api.v1.chat.IdentityRepository.get_profile",
                AsyncMock(return_value=MagicMock(display_name="Elly")),
            ),
            patch(
                "api.api.v1.chat.KnowledgeService.has_user_notes",
                AsyncMock(return_value=True),
            ),
            patch(
                "api.api.v1.chat.KnowledgeService.retrieve_context",
                AsyncMock(return_value=MagicMock(formatted="", chunks=[])),
            ),
            patch(
                "api.services.ai_usage_service.AIUsageService.record_provider_call",
                new=AsyncMock(),
            ),
            patch("api.db.session.set_rls_user_context", new=AsyncMock()),
        ):
            resp = client.post(
                f"/v1/chat/{THREAD_ID}/message",
                headers={"Authorization": "Bearer tok"},
                json={
                    "messages": [{"role": "user", "content": "Solve this diagram"}],
                    "attachment_url": f"https://proj.supabase.co/storage/v1/object/sign/gilani/chat-attachments/{USER_ID}/img.png?token=x",
                },
            )

        app.dependency_overrides = {}
        assert resp.status_code == 200
        assert captured_messages[-1].parts == [
            {"type": "inline_data", "mime_type": "image/png", "data": b"imgdata"}
        ]

        events = [
            json.loads(line[6:].strip())
            for line in resp.text.splitlines()
            if line.startswith("data: ") and line[6:].strip() not in {"", "[DONE]"}
        ]
        event_types = [e.get("type") for e in events]
        assert "step-start" in event_types
        assert "tool-call" in event_types
        assert "tool-result" in event_types
        assert "step-finish" in event_types
        assert "text-delta" in event_types
        assert any(
            e.get("type") == "message-annotations"
            and e["annotations"][0].get("sources")
            == [
                {
                    "id": "W1",
                    "title": "KNEC",
                    "sourceType": "public_web_source",
                    "url": "https://knec.ac.ke",
                }
            ]
            for e in events
        )
        assert any(
            e.get("type") == "message-annotations"
            and e["annotations"][0].get("citationAudit")
            == {
                "available_ids": ["W1"],
                "cited_ids": [],
                "unknown_ids": [],
                "uncited_ids": ["W1"],
                "has_unknown_ids": False,
            }
            for e in events
        )


class TestCollectChatAttachmentRefs:
    def test_uses_attachments_from_current_request(self):
        payload = SendMessageRequest(
            messages=[ChatMessageInput(role="user", content="Review this document.")],
            attachments=[
                MessageAttachmentInput(
                    file_id=uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"),
                    filename="current.pdf",
                    content_type="application/pdf",
                ),
                MessageAttachmentInput(
                    file_id=uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"),
                    filename="duplicate.pdf",
                    content_type="application/pdf",
                ),
            ],
        )
        assert _collect_chat_attachment_refs([], payload) == []
        assert _collect_chat_attachment_records([], payload) == [
            {
                "type": "attachment",
                "file_id": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
                "filename": "current.pdf",
                "content_type": "application/pdf",
            }
        ]

    def test_accepts_legacy_signed_url_attachment(self):
        payload = SendMessageRequest(
            messages=[ChatMessageInput(role="user", content="Review the PDF.")],
            attachments=[
                MessageAttachmentInput(
                    url="https://proj.supabase.co/storage/v1/object/sign/gilani/chat-attachments/file.pdf?token=old",
                    filename="file.pdf",
                    content_type="application/pdf",
                )
            ],
        )
        assert _collect_chat_attachment_records([], payload) == [
            {
                "type": "attachment",
                "filename": "file.pdf",
                "url": "https://proj.supabase.co/storage/v1/object/sign/gilani/chat-attachments/file.pdf?token=old",
                "content_type": "application/pdf",
            }
        ]

    def test_reuses_latest_persisted_user_attachments_for_follow_up(self):
        earlier = SimpleNamespace(
            role="user",
            parts=[
                {
                    "type": "attachment",
                    "url": "https://storage.example/older.pdf",
                    "filename": "older.pdf",
                }
            ],
        )
        latest = SimpleNamespace(
            role="user",
            parts=[{"type": "text", "text": "Please solve question 2."}],
        )
        payload = SendMessageRequest(
            messages=[ChatMessageInput(role="user", content="Please solve question 2.")]
        )
        assert _collect_chat_attachment_refs([earlier, latest], payload) == [
            ("https://storage.example/older.pdf", "older.pdf")
        ]

    def test_newest_attachment_turn_replaces_older_attachment_context(self):
        earlier = SimpleNamespace(
            role="user",
            parts=[
                {
                    "type": "attachment",
                    "url": "https://storage.example/older.pdf",
                    "filename": "older.pdf",
                }
            ],
        )
        latest = SimpleNamespace(
            role="user",
            parts=[
                {
                    "type": "attachment",
                    "url": "https://storage.example/newer.docx",
                    "filename": "newer.docx",
                }
            ],
        )
        payload = SendMessageRequest(
            messages=[ChatMessageInput(role="user", content="Use the newer document.")]
        )
        assert _collect_chat_attachment_refs([earlier, latest], payload) == [
            ("https://storage.example/newer.docx", "newer.docx")
        ]

    def test_reuses_latest_persisted_durable_file_id_for_follow_up(self):
        file_id = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
        attached_turn = SimpleNamespace(
            role="user",
            parts=[
                {
                    "type": "attachment",
                    "file_id": file_id,
                    "filename": "lesson.pdf",
                    "content_type": "application/pdf",
                }
            ],
        )
        follow_up = SimpleNamespace(
            role="user",
            parts=[{"type": "text", "text": "Explain page 3."}],
        )
        payload = SendMessageRequest(
            messages=[ChatMessageInput(role="user", content="Explain page 3.")]
        )
        assert _collect_chat_attachment_records([attached_turn, follow_up], payload) == [
            {
                "type": "attachment",
                "file_id": file_id,
                "filename": "lesson.pdf",
                "content_type": "application/pdf",
            }
        ]

    def test_rejects_attachment_without_reference(self):
        from pydantic import ValidationError

        with pytest.raises(ValidationError, match="file_id or url"):
            MessageAttachmentInput(filename="missing.pdf")

    def test_rejects_mime_mismatch_for_private_storage_bytes(self):
        from api.api.v1.chat import _validate_stored_attachment

        with pytest.raises(UnprocessableEntityError, match="do not match"):
            _validate_stored_attachment(b"not-a-png", "image/png")

    def test_rejects_oversized_private_storage_object(self):
        from api.api.v1.chat import _validate_stored_attachment

        with pytest.raises(PayloadTooLargeError, match="too large"):
            _validate_stored_attachment(
                b"x" * (MAX_CHAT_ATTACHMENT_BYTES + 1),
                "text/plain",
            )

    def test_ignores_untrusted_non_attachment_parts(self):
        message = SimpleNamespace(
            role="user",
            parts=[
                {"type": "text", "url": "https://storage.example/not-an-attachment.pdf"},
                {"type": "attachment", "url": " ", "filename": "empty.pdf"},
            ],
        )
        payload = SendMessageRequest(
            messages=[ChatMessageInput(role="user", content="What is in this file?")]
        )
        assert _collect_chat_attachment_refs([message], payload) == []
