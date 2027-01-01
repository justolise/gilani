"""Security regression tests for the chat attachment lifecycle."""

from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from api.api.v1.chat import MAX_CHAT_ATTACHMENT_BYTES, fetch_attachment
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.errors import UnprocessableEntityError

USER_ID = uuid.UUID("11111111-1111-1111-1111-111111111111")
OTHER_USER_ID = uuid.UUID("22222222-2222-2222-2222-222222222222")
FILE_ID = uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")


def _client_for(user_id: uuid.UUID = USER_ID, *, raise_server_exceptions: bool = True):
    from api.auth.dependencies import get_current_principal
    from api.main import app

    principal = AuthenticatedPrincipal(
        user_id=user_id,
        email="student@example.com",
        roles=("student",),
        status="active",
    )
    app.dependency_overrides[get_current_principal] = lambda: principal
    return TestClient(app, raise_server_exceptions=raise_server_exceptions)


def _valid_pdf() -> bytes:
    return b"%PDF-1.7\nGilaniAI attachment test"


def _valid_wav() -> bytes:
    return b"RIFF" + (36).to_bytes(4, "little") + b"WAVE" + b"fmt " + b"\x00" * 20


class TestChatAttachmentUpload:
    def test_upload_accepts_audio_and_keeps_it_in_private_chat_storage(self):
        client = _client_for()
        storage = MagicMock()
        storage.put_object = AsyncMock()
        storage.get_signed_url = AsyncMock(return_value="https://storage.example/audio")
        with patch("api.storage.factory.get_storage_adapter", return_value=storage):
            response = client.post(
                "/v1/chat/attachments/upload",
                files={"file": ("voice.wav", _valid_wav(), "audio/wav")},
            )

        assert response.status_code == 201
        body = response.json()
        assert body["content_type"] == "audio/wav"
        assert body["filename"] == "voice.wav"
        assert storage.put_object.await_args.kwargs["data"] == _valid_wav()
        assert storage.put_object.await_args.kwargs["content_type"] == "audio/wav"

    def test_stored_audio_attachment_requires_a_matching_signature(self):
        from api.api.v1.chat import _validate_stored_attachment

        _validate_stored_attachment(_valid_wav(), "audio/wav")
        with pytest.raises(UnprocessableEntityError, match="Audio contents"):
            _validate_stored_attachment(b"not audio", "audio/wav")

    def test_upload_returns_durable_user_scoped_reference(self):
        client = _client_for()
        storage = MagicMock()
        storage.put_object = AsyncMock()
        storage.get_signed_url = AsyncMock(return_value="https://storage.example/signed")
        with patch("api.storage.factory.get_storage_adapter", return_value=storage):
            response = client.post(
                "/v1/chat/attachments/upload",
                files={"file": ("../../lesson.pdf", _valid_pdf(), "application/pdf")},
            )

        assert response.status_code == 201
        body = response.json()
        assert uuid.UUID(body["file_id"])
        assert body["storage_key"] == f"chat-attachments/{USER_ID}/{body['file_id']}"
        assert body["filename"] == "lesson.pdf"
        assert body["content_type"] == "application/pdf"
        assert body["expires_in_seconds"] == 7 * 24 * 60 * 60
        storage.put_object.assert_awaited_once()
        storage.get_signed_url.assert_awaited_once_with(
            key=body["storage_key"],
            expires_in_seconds=7 * 24 * 60 * 60,
        )

    @pytest.mark.parametrize(
        ("filename", "content", "content_type"),
        [
            ("lesson.pdf", b"not a PDF", "application/pdf"),
            ("voice.wav", b"not audio", "audio/wav"),
            ("lesson.exe", _valid_pdf(), "application/pdf"),
        ],
    )
    def test_upload_rejects_mismatched_file_before_storage(
        self, filename: str, content: bytes, content_type: str
    ):
        client = _client_for()
        storage = MagicMock()
        storage.put_object = AsyncMock()
        with patch("api.storage.factory.get_storage_adapter", return_value=storage):
            response = client.post(
                "/v1/chat/attachments/upload",
                files={"file": (filename, content, content_type)},
            )

        assert response.status_code == 422
        storage.put_object.assert_not_awaited()

    def test_upload_rejects_oversized_file_before_storage(self):
        client = _client_for()
        storage = MagicMock()
        storage.put_object = AsyncMock()
        with patch("api.storage.factory.get_storage_adapter", return_value=storage):
            response = client.post(
                "/v1/chat/attachments/upload",
                files={
                    "file": (
                        "large.pdf",
                        b"%PDF-" + b"x" * MAX_CHAT_ATTACHMENT_BYTES,
                        "application/pdf",
                    )
                },
            )

        assert response.status_code == 413
        storage.put_object.assert_not_awaited()

    def test_upload_removes_object_if_signed_url_creation_fails(self):
        client = _client_for(raise_server_exceptions=False)
        storage = MagicMock()
        storage.put_object = AsyncMock()
        storage.get_signed_url = AsyncMock(side_effect=RuntimeError("storage unavailable"))
        storage.delete_object = AsyncMock()
        with patch("api.storage.factory.get_storage_adapter", return_value=storage):
            response = client.post(
                "/v1/chat/attachments/upload",
                files={"file": ("lesson.pdf", _valid_pdf(), "application/pdf")},
            )

        assert response.status_code == 500
        storage.put_object.assert_awaited_once()
        storage.delete_object.assert_awaited_once()
        stored_key = storage.put_object.await_args.kwargs["key"]
        assert storage.delete_object.await_args.kwargs["key"] == stored_key


@pytest.mark.asyncio
async def test_audio_transcription_uses_authenticated_storage_namespace(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from api.api.v1.chat import _transcribe_chat_audio_attachments

    storage = MagicMock()
    storage.get_object = AsyncMock(return_value=_valid_wav())
    monkeypatch.setattr("api.storage.factory.get_storage_adapter", lambda: storage)
    transcribe = AsyncMock(return_value="The water cycle")
    monkeypatch.setattr("api.api.v1.chat.transcribe_audio_attachment", transcribe)
    db = AsyncMock()

    records = [
        {
            "file_id": str(FILE_ID),
            "filename": "voice.wav",
            "content_type": "audio/wav",
        }
    ]
    db = MagicMock()
    transcripts = await _transcribe_chat_audio_attachments(records, USER_ID, db)

    assert transcripts == {str(FILE_ID): "The water cycle"}
    storage.get_object.assert_awaited_once_with(key=f"chat-attachments/{USER_ID}/{FILE_ID}")
    transcribe.assert_awaited_once_with(
        _valid_wav(), "audio/wav", "voice.wav", db=db, user_id=USER_ID
    )


def test_hidden_audio_transcript_is_reused_for_chat_retry() -> None:
    from api.api.v1.chat import _collect_stored_chat_audio_transcripts

    stored_user_message = MagicMock(
        role="user",
        parts=[
            {
                "type": "attachment",
                "file_id": str(FILE_ID),
                "filename": "voice.wav",
                "content_type": "audio/wav",
            },
            {
                "type": "audio_transcript",
                "file_id": str(FILE_ID),
                "filename": "voice.wav",
                "content_type": "audio/wav",
                "text": "The water cycle",
            },
        ],
    )

    assert _collect_stored_chat_audio_transcripts([stored_user_message]) == {
        str(FILE_ID): "The water cycle"
    }


@pytest.mark.asyncio
async def test_chat_retry_reuses_transcript_without_reading_audio_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from api.api.v1.chat import _transcribe_chat_audio_attachments

    storage = MagicMock()
    storage.get_object = AsyncMock()
    monkeypatch.setattr("api.storage.factory.get_storage_adapter", lambda: storage)
    records = [
        {
            "file_id": str(FILE_ID),
            "filename": "voice.wav",
            "content_type": "audio/wav",
        }
    ]
    db = MagicMock()
    transcripts = await _transcribe_chat_audio_attachments(
        records,
        USER_ID,
        db,
        {str(FILE_ID): "The water cycle"},
    )

    assert transcripts == {str(FILE_ID): "The water cycle"}
    storage.get_object.assert_not_awaited()


class TestChatAttachmentUrlRenewal:
    def test_renewal_uses_authenticated_users_storage_namespace(self):
        client = _client_for()
        storage = MagicMock()
        storage.get_signed_url = AsyncMock(return_value="https://storage.example/renewed")
        with patch("api.storage.factory.get_storage_adapter", return_value=storage):
            response = client.get(f"/v1/chat/attachments/{FILE_ID}/url")

        assert response.status_code == 200
        assert response.json() == {
            "url": "https://storage.example/renewed",
            "expires_in_seconds": 300,
        }
        storage.get_signed_url.assert_awaited_once_with(
            key=f"chat-attachments/{USER_ID}/{FILE_ID}",
            expires_in_seconds=300,
        )

    def test_another_user_cannot_request_the_original_users_storage_key(self):
        client = _client_for(OTHER_USER_ID)
        storage = MagicMock()
        storage.get_signed_url = AsyncMock(return_value="https://storage.example/renewed")
        with patch("api.storage.factory.get_storage_adapter", return_value=storage):
            response = client.get(f"/v1/chat/attachments/{FILE_ID}/url")

        assert response.status_code == 200
        storage.get_signed_url.assert_awaited_once_with(
            key=f"chat-attachments/{OTHER_USER_ID}/{FILE_ID}",
            expires_in_seconds=300,
        )


class TestLegacyAttachmentUrlValidation:
    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "unsafe_suffix",
        [
            "../22222222-2222-2222-2222-222222222222/secret.pdf",
            "%2e%2e%2f22222222-2222-2222-2222-222222222222%2fsecret.pdf",
            "%2e%2e/secret.pdf",
        ],
    )
    async def test_rejects_path_traversal_before_network_request(self, unsafe_suffix: str):
        with (
            patch("api.core.config.settings.supabase_url", "https://proj.supabase.co"),
            patch("api.core.config.settings.s3_bucket", "gilani"),
            patch("api.api.v1.chat.get_http_client") as get_client,
        ):
            with pytest.raises(UnprocessableEntityError, match="Invalid attachment URL"):
                await fetch_attachment(
                    "https://proj.supabase.co/storage/v1/object/sign/gilani/"
                    f"chat-attachments/{USER_ID}/{unsafe_suffix}",
                    USER_ID,
                )

        get_client.assert_not_called()

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "url",
        [
            "https://attacker@proj.supabase.co/storage/v1/object/sign/gilani/"
            f"chat-attachments/{USER_ID}/file.pdf",
            "https://proj.supabase.co:444/storage/v1/object/sign/gilani/"
            f"chat-attachments/{USER_ID}/file.pdf",
        ],
    )
    async def test_rejects_userinfo_and_nonstandard_port(self, url: str):
        with (
            patch("api.core.config.settings.supabase_url", "https://proj.supabase.co"),
            patch("api.core.config.settings.s3_bucket", "gilani"),
            patch("api.api.v1.chat.get_http_client") as get_client,
        ):
            with pytest.raises(UnprocessableEntityError, match="Invalid attachment URL"):
                await fetch_attachment(url, USER_ID)

        get_client.assert_not_called()
