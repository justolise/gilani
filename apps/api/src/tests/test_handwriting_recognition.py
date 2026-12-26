"""Handwriting recognition tests for shared document and chat attachment paths."""

from __future__ import annotations

import sys
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID

import pytest

from api.core.config import settings
from api.services import document_extraction_service as extraction


PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 24


def test_image_extraction_prefers_vision_recognition_before_tesseract(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recognize = MagicMock(return_value="  Handwritten algebra notes  ")
    ocr = MagicMock(side_effect=AssertionError("Tesseract should not run after vision succeeds"))
    monkeypatch.setattr(extraction, "_recognize_image_with_gemini", recognize)
    monkeypatch.setattr(extraction, "_ocr_image", ocr)

    result = extraction.extract_document_text(
        PNG_BYTES,
        filename="class-notes.png",
        content_type="image/png",
    )

    assert result == "Handwritten algebra notes"
    recognize.assert_called_once_with(PNG_BYTES, mime_type="image/png", max_chars=40_000)
    ocr.assert_not_called()


def test_image_extraction_falls_back_to_tesseract_when_vision_returns_no_text(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(extraction, "_recognize_image_with_gemini", MagicMock(return_value=""))
    monkeypatch.setattr(extraction, "_ocr_image", MagicMock(return_value="Printed worksheet text"))

    result = extraction.extract_document_text(
        PNG_BYTES,
        filename="worksheet.png",
        content_type="image/png",
    )

    assert result == "Printed worksheet text"


def test_gemini_image_prompt_explicitly_handles_handwriting_and_unclear_words(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}

    class FakePart:
        @staticmethod
        def from_bytes(*, data: bytes, mime_type: str) -> object:
            captured["image"] = (data, mime_type)
            return object()

    class FakeModels:
        def generate_content(self, **kwargs: object) -> object:
            captured.update(kwargs)
            return SimpleNamespace(text="  x² + 2x + 1  ")

    class FakeClient:
        def __init__(self, *, api_key: str) -> None:
            captured["api_key"] = api_key
            self.models = FakeModels()

    fake_genai = ModuleType("google.genai")
    fake_genai.Client = FakeClient  # type: ignore[attr-defined]
    fake_types = ModuleType("google.genai.types")
    fake_types.Part = FakePart  # type: ignore[attr-defined]
    fake_types.GenerateContentConfig = lambda **kwargs: kwargs  # type: ignore[attr-defined]
    fake_genai.types = fake_types  # type: ignore[attr-defined]
    google_package = sys.modules.get("google") or ModuleType("google")
    google_package.genai = fake_genai  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "google", google_package)
    monkeypatch.setitem(sys.modules, "google.genai", fake_genai)
    monkeypatch.setitem(sys.modules, "google.genai.types", fake_types)
    monkeypatch.setattr(settings, "gemini_api_key", "test-gemini-key")
    monkeypatch.setattr(settings, "gemini_model", "gemini-2.5-flash")

    result = extraction._recognize_image_with_gemini(
        PNG_BYTES,
        mime_type="image/png",
        max_chars=100,
    )

    prompt = str(captured["contents"][1])  # type: ignore[index]
    assert result == "x² + 2x + 1"
    assert captured["api_key"] == "test-gemini-key"
    assert captured["image"] == (PNG_BYTES, "image/png")
    assert "handwritten" in prompt.lower()
    assert "[unclear]" in prompt


def test_notes_ingestion_uses_the_shared_image_extraction_pipeline(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    expected = "Handwritten chemistry notes"
    extractor = MagicMock(return_value=expected)
    monkeypatch.setattr(extraction, "extract_document_text", extractor)

    from api.jobs.tasks.document_ingest import _parse_text

    result = _parse_text(PNG_BYTES, storage_key="notes/chemistry.png")

    assert result == expected
    assert extractor.call_args.kwargs["filename"] == "notes/chemistry.png"


@pytest.mark.asyncio
async def test_chat_image_recognition_uses_user_scoped_storage(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from api.api.v1.chat import _recognize_chat_image_attachments

    storage = MagicMock()
    storage.get_object = AsyncMock(return_value=PNG_BYTES)
    monkeypatch.setattr("api.storage.factory.get_storage_adapter", lambda: storage)
    extractor = MagicMock(return_value="Handwritten geometry notes")
    monkeypatch.setattr("api.api.v1.chat.extract_document_text", extractor)

    records = [
        {
            "file_id": "11111111-1111-4111-8111-111111111111",
            "filename": "geometry.png",
            "content_type": "image/png",
        }
    ]
    user_id = UUID("22222222-2222-4222-8222-222222222222")
    transcripts = await _recognize_chat_image_attachments(records, user_id)

    assert transcripts == {
        "11111111-1111-4111-8111-111111111111": "Handwritten geometry notes"
    }
    storage.get_object.assert_awaited_once_with(
        key=f"chat-attachments/{user_id}/11111111-1111-4111-8111-111111111111"
    )
    assert extractor.call_args.kwargs["content_type"] == "image/png"


@pytest.mark.asyncio
async def test_chat_retry_reuses_hidden_image_transcript_without_ocr(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from api.api.v1.chat import _recognize_chat_image_attachments

    storage = MagicMock()
    storage.get_object = AsyncMock()
    monkeypatch.setattr("api.storage.factory.get_storage_adapter", lambda: storage)
    records = [
        {
            "file_id": "11111111-1111-4111-8111-111111111111",
            "filename": "geometry.png",
            "content_type": "image/png",
        }
    ]
    transcripts = await _recognize_chat_image_attachments(
        records,
        __import__("uuid").UUID("22222222-2222-4222-8222-222222222222"),
        {"11111111-1111-4111-8111-111111111111": "Handwritten geometry notes"},
    )

    assert transcripts == {
        "11111111-1111-4111-8111-111111111111": "Handwritten geometry notes"
    }
    storage.get_object.assert_not_awaited()


def test_stored_image_transcript_is_available_to_follow_up_turns() -> None:
    from api.api.v1.chat import _collect_stored_chat_image_transcripts

    stored_user_message = MagicMock(
        role="user",
        parts=[
            {
                "type": "attachment",
                "file_id": "11111111-1111-4111-8111-111111111111",
                "filename": "geometry.png",
                "content_type": "image/png",
            },
            {
                "type": "image_transcript",
                "file_id": "11111111-1111-4111-8111-111111111111",
                "filename": "geometry.png",
                "content_type": "image/png",
                "text": "Handwritten geometry notes",
            },
        ],
    )

    assert _collect_stored_chat_image_transcripts([stored_user_message]) == {
        "11111111-1111-4111-8111-111111111111": "Handwritten geometry notes"
    }
