"""Tests for shared, bounded document extraction and OCR fallback."""

from __future__ import annotations

import subprocess
import sys
import zipfile
from io import BytesIO
from types import SimpleNamespace

import pytest

from api.services.document_extraction_service import (
    DocumentExtractionError,
    _ocr_image,
    extract_document_text,
)


def test_extracts_utf8_text_and_respects_character_limit() -> None:
    assert (
        extract_document_text(
            b"alpha beta gamma",
            filename="notes.txt",
            content_type="text/plain",
            max_chars=5,
        )
        == "alpha"
    )


def test_rejects_unsupported_document_type() -> None:
    with pytest.raises(DocumentExtractionError) as exc_info:
        extract_document_text(b"data", filename="file.exe")
    assert exc_info.value.code == "UNSUPPORTED_DOCUMENT_TYPE"


def test_ocr_reports_missing_tesseract(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("api.services.document_extraction_service.shutil.which", lambda _name: None)
    with pytest.raises(DocumentExtractionError) as exc_info:
        _ocr_image(b"image", languages="eng", timeout_seconds=1)
    assert exc_info.value.code == "DOCUMENT_OCR_UNAVAILABLE"


def test_ocr_uses_fixed_subprocess_arguments_and_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "api.services.document_extraction_service.shutil.which", lambda _name: "/usr/bin/tesseract"
    )
    calls: dict[str, object] = {}

    def fake_run(args: list[str], **kwargs: object) -> SimpleNamespace:
        calls["args"] = args
        calls.update(kwargs)
        return SimpleNamespace(returncode=0, stdout=b"Recognized text", stderr=b"")

    monkeypatch.setattr("api.services.document_extraction_service.subprocess.run", fake_run)
    assert _ocr_image(b"png-bytes", languages="eng", timeout_seconds=3) == "Recognized text"
    assert calls["args"] == ["/usr/bin/tesseract", "stdin", "stdout", "-l", "eng", "--psm", "3"]
    assert calls["timeout"] == 3
    assert calls["input"] == b"png-bytes"


def test_ocr_timeout_is_actionable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "api.services.document_extraction_service.shutil.which", lambda _name: "/usr/bin/tesseract"
    )

    def timeout(*_args: object, **_kwargs: object) -> None:
        raise subprocess.TimeoutExpired("tesseract", 1)

    monkeypatch.setattr("api.services.document_extraction_service.subprocess.run", timeout)
    with pytest.raises(DocumentExtractionError) as exc_info:
        _ocr_image(b"image", languages="eng", timeout_seconds=1)
    assert exc_info.value.code == "DOCUMENT_OCR_TIMEOUT"


def test_pdf_extracts_text_without_invoking_ocr(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakePage:
        rect = SimpleNamespace(width=612, height=792)

        def get_text(self) -> str:
            return "A water cycle is the continuous movement of water."

    class FakeDocument:
        def __len__(self) -> int:
            return 1

        def __getitem__(self, _index: int) -> FakePage:
            return FakePage()

        def close(self) -> None:
            pass

    fake_fitz = SimpleNamespace(open=lambda **_kwargs: FakeDocument(), Matrix=lambda *_args: None)
    monkeypatch.setitem(sys.modules, "fitz", fake_fitz)
    monkeypatch.setattr(
        "api.services.document_extraction_service._ocr_image",
        lambda *_args, **_kwargs: pytest.fail("OCR should not run for a text PDF"),
    )
    result = extract_document_text(b"%PDF-test", filename="lesson.pdf")
    assert "water cycle" in result


def test_scanned_pdf_page_uses_ocr(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakePixmap:
        def tobytes(self, _format: str) -> bytes:
            return b"rendered-page"

    class FakePage:
        rect = SimpleNamespace(width=612, height=792)

        def get_text(self) -> str:
            return ""

        def get_pixmap(self, **_kwargs: object) -> FakePixmap:
            return FakePixmap()

    class FakeDocument:
        def __len__(self) -> int:
            return 1

        def __getitem__(self, _index: int) -> FakePage:
            return FakePage()

        def close(self) -> None:
            pass

    fake_fitz = SimpleNamespace(open=lambda **_kwargs: FakeDocument(), Matrix=lambda *_args: None)
    monkeypatch.setitem(sys.modules, "fitz", fake_fitz)
    monkeypatch.setattr(
        "api.services.document_extraction_service._ocr_image",
        lambda data, **_kwargs: (
            "OCR extracted equation: 2 + 2 = 4" if data == b"rendered-page" else ""
        ),
    )
    result = extract_document_text(b"%PDF-test", filename="scan.pdf")
    assert "OCR extracted equation" in result


def test_docx_extracts_paragraphs_tables_and_embedded_images(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from docx import Document

    document = Document()
    document.add_paragraph("Lesson: Photosynthesis")
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Input"
    table.cell(0, 1).text = "Output"
    buffer = BytesIO()
    document.save(buffer)

    archive_buffer = BytesIO()
    with (
        zipfile.ZipFile(BytesIO(buffer.getvalue())) as source,
        zipfile.ZipFile(archive_buffer, "w") as target,
    ):
        for item in source.infolist():
            target.writestr(item, source.read(item.filename))
        target.writestr("word/media/image1.png", b"fake-image")

    monkeypatch.setattr(
        "api.services.document_extraction_service._ocr_image",
        lambda *_args, **_kwargs: "OCR from embedded diagram",
    )
    result = extract_document_text(
        archive_buffer.getvalue(),
        filename="lesson.docx",
        content_type=("application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
    )
    assert "Lesson: Photosynthesis" in result
    assert "Input | Output" in result
    assert "OCR from embedded diagram" in result


def test_docx_archive_expansion_is_bounded() -> None:
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("word/document.xml", "<document/>")
        archive.writestr("word/media/large.png", b"x" * 100)
    with pytest.raises(DocumentExtractionError) as exc_info:
        extract_document_text(
            buffer.getvalue(),
            filename="large.docx",
            max_archive_bytes=50,
        )
    assert exc_info.value.code == "DOCUMENT_EXTRACTION_FAILED"


def test_scanned_pdf_ocr_page_count_is_bounded(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakePixmap:
        def tobytes(self, _format: str) -> bytes:
            return b"rendered-page"

    class FakePage:
        rect = SimpleNamespace(width=612, height=792)

        def get_text(self) -> str:
            return ""

        def get_pixmap(self, **_kwargs: object) -> FakePixmap:
            return FakePixmap()

    class FakeDocument:
        def __len__(self) -> int:
            return 11

        def __getitem__(self, _index: int) -> FakePage:
            return FakePage()

        def close(self) -> None:
            pass

    fake_fitz = SimpleNamespace(open=lambda **_kwargs: FakeDocument(), Matrix=lambda *_args: None)
    monkeypatch.setitem(sys.modules, "fitz", fake_fitz)
    monkeypatch.setattr(
        "api.services.document_extraction_service._ocr_image",
        lambda *_args, **_kwargs: "recognized page",
    )
    with pytest.raises(DocumentExtractionError) as exc_info:
        extract_document_text(b"%PDF-test", filename="long-scan.pdf")
    assert exc_info.value.code == "DOCUMENT_OCR_PAGE_LIMIT"


def test_docx_skips_embedded_image_when_ocr_unavailable_and_text_present(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import io
    import zipfile

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("word/document.xml", "<w:document/>")
        zf.writestr("word/media/image1.png", b"\x89PNG\r\n\x1a\n")

    fake_doc = SimpleNamespace(
        paragraphs=[SimpleNamespace(text="Chapter 1: Chemical Bonding")],
        tables=[],
    )
    monkeypatch.setitem(sys.modules, "docx", SimpleNamespace(Document=lambda _bio: fake_doc))
    monkeypatch.setattr("api.services.document_extraction_service.shutil.which", lambda _name: None)
    monkeypatch.setattr(
        "api.services.document_extraction_service._recognize_image_with_gemini",
        lambda *_args, **_kwargs: "",
    )

    text = extract_document_text(buf.getvalue(), filename="notes.docx")
    assert "Chapter 1: Chemical Bonding" in text


def test_extracts_odt_ods_csv_md_and_txt_formats() -> None:
    import io
    import zipfile

    odt_buf = io.BytesIO()
    with zipfile.ZipFile(odt_buf, "w") as zf:
        zf.writestr(
            "content.xml",
            (
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<office:document-content '
                'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
                'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0">'
                "<office:body><office:text>"
                "<text:h>Biology Summary</text:h>"
                "<text:p>Mitochondria generate ATP.</text:p>"
                "</office:text></office:body></office:document-content>"
            ),
        )
    assert "Biology Summary" in extract_document_text(odt_buf.getvalue(), filename="bio.odt")
    assert "Mitochondria generate ATP." in extract_document_text(
        odt_buf.getvalue(), filename="bio.odt"
    )

    ods_buf = io.BytesIO()
    with zipfile.ZipFile(ods_buf, "w") as zf:
        zf.writestr(
            "content.xml",
            (
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<office:document-content '
                'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
                'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" '
                'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0">'
                "<office:body><office:spreadsheet>"
                '<table:table table:name="Scores">'
                "<table:table-row>"
                "<table:table-cell><text:p>Subject</text:p></table:table-cell>"
                "<table:table-cell><text:p>Score</text:p></table:table-cell>"
                "</table:table-row>"
                "<table:table-row>"
                "<table:table-cell><text:p>Math</text:p></table:table-cell>"
                "<table:table-cell><text:p>95</text:p></table:table-cell>"
                "</table:table-row>"
                "</table:table>"
                "</office:spreadsheet></office:body></office:document-content>"
            ),
        )
    ods_text = extract_document_text(ods_buf.getvalue(), filename="scores.ods")
    assert "Scores" in ods_text and "Math" in ods_text and "95" in ods_text

    csv_text = extract_document_text(b"Element,Symbol\nHydrogen,H\n", filename="elements.csv")
    assert "Element" in csv_text and "Hydrogen" in csv_text

    assert "# Notes\nFormula" == extract_document_text(b"# Notes\nFormula", filename="study.md")
    assert "Plain note" == extract_document_text(b"Plain note", filename="study.txt")
