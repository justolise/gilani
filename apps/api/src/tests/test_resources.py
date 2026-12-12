"""Validation tests for downloadable learning-resource files and metadata."""

import io
import zipfile

import pytest

from api.api.v1.resources import _validate_file
from api.core.errors import UnprocessableEntityError
from api.schemas.resources import ResourceUpdateRequest


def test_accepts_pdf_with_pdf_signature() -> None:
    assert _validate_file("form-1.pdf", "application/pdf", b"%PDF-1.7 content") == (
        "form-1.pdf",
        ".pdf",
    )


def test_rejects_pdf_with_invalid_signature() -> None:
    with pytest.raises(UnprocessableEntityError, match="valid PDF"):
        _validate_file("form-1.pdf", "application/pdf", b"not a pdf")


def test_accepts_docx_with_required_package_parts() -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/document.xml", "<document/>")

    assert _validate_file(
        "lesson.docx",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        buffer.getvalue(),
    ) == ("lesson.docx", ".docx")


def test_rejects_invalid_docx_archive() -> None:
    with pytest.raises(UnprocessableEntityError, match="valid DOCX"):
        _validate_file(
            "lesson.docx",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            b"PKnot-a-zip",
        )


def test_accepts_utf8_markdown() -> None:
    assert _validate_file("revision.md", "text/markdown", "# Biology\nCell structure".encode()) == (
        "revision.md",
        ".md",
    )


def test_rejects_non_utf8_text() -> None:
    with pytest.raises(UnprocessableEntityError, match="UTF-8"):
        _validate_file("revision.txt", "text/plain", b"\xff\xfe")


def test_rejects_file_extension_and_content_type_mismatch() -> None:
    with pytest.raises(UnprocessableEntityError, match="Only PDF"):
        _validate_file("lesson.pdf", "text/plain", b"%PDF-1.7")


def test_publication_cannot_claim_public_without_redistribution_rights() -> None:
    with pytest.raises(ValueError, match="redistribution permission"):
        ResourceUpdateRequest(
            publication_status="published",
            access_type="public",
            redistribution_allowed=False,
        )
