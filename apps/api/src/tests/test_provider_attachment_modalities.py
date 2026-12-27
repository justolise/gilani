"""Provider-specific validation and conversion for inline chat attachments."""

from __future__ import annotations

import sys
from types import SimpleNamespace

import pytest

from api.ai.base import ChatMessage, validate_inline_attachment_mime
from api.ai.providers._openai_compat import _encode_messages, _extract_pdf_text
from api.ai.providers.anthropic import _encode_anthropic_messages
from api.ai.providers.gemini import _encode_gemini_attachment_parts
from api.core.errors import AppError


@pytest.mark.parametrize("mime", ["application/x-unknown", "", None])
def test_rejects_unsupported_inline_mime_types(mime: object) -> None:
    with pytest.raises(AppError) as exc_info:
        validate_inline_attachment_mime(mime)
    assert exc_info.value.code == "UNSUPPORTED_ATTACHMENT_TYPE"
    assert exc_info.value.status_code == 422


def test_openai_compatible_encoder_does_not_ignore_unknown_inline_types() -> None:
    message = ChatMessage(
        role="user",
        content="Read this file.",
        parts=[{"type": "inline_data", "mime_type": "application/x-unknown", "data": b"x"}],
    )
    with pytest.raises(AppError, match="cannot process"):
        _encode_messages([message], "")


def test_anthropic_encoder_does_not_ignore_unknown_inline_types() -> None:
    message = ChatMessage(
        role="user",
        content="Read this file.",
        parts=[{"type": "inline_data", "mime_type": "application/x-unknown", "data": b"x"}],
    )
    with pytest.raises(AppError, match="cannot process"):
        _encode_anthropic_messages([message])


def test_gemini_encoder_does_not_ignore_unknown_inline_types() -> None:
    fake_types = SimpleNamespace(Part=SimpleNamespace(from_bytes=lambda **kwargs: kwargs))
    with pytest.raises(AppError, match="cannot process"):
        _encode_gemini_attachment_parts(
            [{"type": "inline_data", "mime_type": "application/x-unknown", "data": b"x"}],
            fake_types,
        )


def test_gemini_encoder_rejects_missing_attachment_bytes() -> None:
    fake_types = SimpleNamespace(Part=SimpleNamespace(from_bytes=lambda **kwargs: kwargs))
    with pytest.raises(AppError) as exc_info:
        _encode_gemini_attachment_parts(
            [{"type": "inline_data", "mime_type": "image/png", "data": "not-bytes"}],
            fake_types,
        )
    assert exc_info.value.code == "INVALID_ATTACHMENT_DATA"


def test_openai_pdf_extraction_reports_scanned_pdf_instead_of_dropping_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakePixmap:
        def tobytes(self, _format: str) -> bytes:
            return b"rendered-page"

    class FakePage:
        rect = SimpleNamespace(width=612, height=792)

        def get_text(self) -> str:
            return ""

        def get_pixmap(self, **_kwargs: object) -> FakePixmap:
            return FakePixmap()

    class FakePdf:
        def __len__(self) -> int:
            return 1

        def __getitem__(self, _index: int) -> FakePage:
            return FakePage()

        def close(self) -> None:
            pass

    monkeypatch.setitem(
        sys.modules,
        "fitz",
        SimpleNamespace(open=lambda **_kwargs: FakePdf(), Matrix=lambda *_args: None),
    )
    monkeypatch.setattr(
        "api.services.document_extraction_service._ocr_image",
        lambda *_args, **_kwargs: "",
    )
    with pytest.raises(AppError) as exc_info:
        _extract_pdf_text(b"%PDF-test")
    assert exc_info.value.code == "PDF_TEXT_NOT_AVAILABLE"
    assert "scanned or image-only" in exc_info.value.message.lower()


def test_openai_pdf_extraction_returns_extracted_text(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakePdf:
        def __len__(self) -> int:
            return 1

        def __getitem__(self, _index: int) -> SimpleNamespace:
            return SimpleNamespace(get_text=lambda *_args: "The water cycle")

        def close(self) -> None:
            pass

    monkeypatch.setitem(sys.modules, "fitz", SimpleNamespace(open=lambda **_kwargs: FakePdf()))
    assert "The water cycle" in _extract_pdf_text(b"%PDF-test")



def test_openai_compatible_encoder_sends_scanned_pdf_pages_to_vision(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def unavailable(_raw_data: bytes) -> str:
        raise AppError(
            code="PDF_TEXT_NOT_AVAILABLE",
            message="No OCR text was found.",
            status_code=422,
        )

    monkeypatch.setattr("api.ai.providers._openai_compat._extract_pdf_text", unavailable)
    monkeypatch.setattr(
        "api.ai.providers._openai_compat._render_scanned_pdf_pages_for_vision",
        lambda _data: ("", [(2, b"rendered-handwriting-page")]),
    )
    message = ChatMessage(
        role="user",
        content="Please read my handwritten solution.",
        parts=[
            {
                "type": "inline_data",
                "mime_type": "application/pdf",
                "data": b"%PDF-test",
            }
        ],
    )

    encoded = _encode_messages([message], "")
    content = encoded[0]["content"]

    assert content[0]["type"] == "image_url"
    assert content[0]["image_url"]["url"].startswith("data:image/png;base64,")
    assert "Scanned PDF page 2 is attached as an image" in content[-1]["text"]


def test_openai_compatible_encoder_preserves_native_text_with_scanned_pdf_pages(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "api.ai.providers._openai_compat._extract_pdf_text",
        lambda _data: (_ for _ in ()).throw(
            AppError(
                code="DOCUMENT_OCR_UNAVAILABLE",
                message="OCR is unavailable.",
                status_code=422,
            )
        ),
    )
    monkeypatch.setattr(
        "api.ai.providers._openai_compat._render_scanned_pdf_pages_for_vision",
        lambda _data: ("[PDF page 1]\nNative heading", [(2, b"scanned-page")]),
    )
    message = ChatMessage(
        role="user",
        content="Summarise this handwritten PDF.",
        parts=[
            {
                "type": "inline_data",
                "mime_type": "application/pdf",
                "data": b"%PDF-test",
            }
        ],
    )

    encoded = _encode_messages([message], "")

    assert "[PDF page 1]\nNative heading" in encoded[0]["content"][-1]["text"]
    assert encoded[0]["content"][0]["type"] == "image_url"


def test_openai_compatible_encoder_maps_images_to_data_urls() -> None:
    message = ChatMessage(
        role="user",
        content="Describe this image.",
        parts=[{"type": "inline_data", "mime_type": "image/png", "data": b"png-bytes"}],
    )
    encoded = _encode_messages([message], "")
    assert encoded[0]["content"][0]["type"] == "image_url"
    assert encoded[0]["content"][0]["image_url"]["url"].startswith("data:image/png;base64,")


def test_anthropic_encoder_maps_pdf_to_document_block() -> None:
    message = ChatMessage(
        role="user",
        content="Summarise this PDF.",
        parts=[{"type": "inline_data", "mime_type": "application/pdf", "data": b"pdf-bytes"}],
    )
    encoded = _encode_anthropic_messages([message])
    assert encoded[0]["content"][0]["type"] == "document"
    assert encoded[0]["content"][0]["source"]["media_type"] == "application/pdf"


def test_gemini_encoder_preserves_inline_attachment_mime_types() -> None:
    fake_types = SimpleNamespace(Part=SimpleNamespace(from_bytes=lambda **kwargs: kwargs))
    encoded = _encode_gemini_attachment_parts(
        [
            {"type": "inline_data", "mime_type": "image/jpeg", "data": b"image"},
            {"type": "inline_data", "mime_type": "application/pdf", "data": b"pdf"},
        ],
        fake_types,
    )
    assert [part["mime_type"] for part in encoded] == ["image/jpeg", "application/pdf"]
