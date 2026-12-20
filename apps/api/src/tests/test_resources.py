"""Validation tests for downloadable learning-resource files and metadata."""

import io
import zipfile

import pytest
from sqlalchemy import select
from starlette.requests import Request

from api.api.v1.resources import (
    _enforce_download_limit,
    _restricted_resource_filter,
    _validate_file,
)
from api.core.errors import RateLimitError, UnprocessableEntityError
from api.db.models.knowledge import GlobalNote
from api.main import app
from api.schemas.resources import ResourceUpdateRequest


def test_restricted_catalogue_filter_only_includes_published_restricted_resources() -> None:
    statement = select(GlobalNote).where(*_restricted_resource_filter())
    sql = str(statement.compile(compile_kwargs={"literal_binds": True}))
    assert "publication_status = 'published'" in sql
    assert "access_type = 'restricted'" in sql
    assert "access_type = 'public'" not in sql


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
    assert _validate_file("revision.md", "text/markdown", b"# Biology\nCell structure") == (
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


class FakeRedis:
    def __init__(self, count: int) -> None:
        self.count = count
        self.expiry: int | None = None

    async def incr(self, key: str) -> int:
        return self.count

    async def expire(self, key: str, seconds: int) -> bool:
        self.expiry = seconds
        return True


def make_request() -> Request:
    return Request(
        {
            "type": "http",
            "headers": [],
            "client": ("192.0.2.10", 12345),
            "server": ("testserver", 80),
            "scheme": "http",
            "method": "GET",
            "path": "/v1/resources/test/download",
            "query_string": b"",
        }
    )


@pytest.mark.asyncio
async def test_resource_download_limit_allows_requests_under_quota() -> None:
    redis = FakeRedis(count=1)
    await _enforce_download_limit(make_request(), None, redis)  # type: ignore[arg-type]
    assert redis.expiry == 3600


@pytest.mark.asyncio
async def test_resource_download_limit_rejects_requests_over_quota() -> None:
    redis = FakeRedis(count=61)
    with pytest.raises(RateLimitError, match="Download limit reached"):
        await _enforce_download_limit(make_request(), None, redis)  # type: ignore[arg-type]


def test_admin_resource_management_routes_are_registered() -> None:
    paths = app.openapi()["paths"]
    assert "/v1/admin/resources" in paths
    assert {"get", "post"}.issubset(paths["/v1/admin/resources"])
    assert "/v1/admin/resources/{resource_id}" in paths
    assert {"patch", "delete"}.issubset(paths["/v1/admin/resources/{resource_id}"])
    assert "/v1/admin/resources/{resource_id}/retry-ingestion" in paths
    assert "post" in paths["/v1/admin/resources/{resource_id}/retry-ingestion"]
    assert "/v1/admin/resources/upload" not in paths
