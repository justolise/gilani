from __future__ import annotations

import io
import uuid
import zipfile
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from api.api.v1.resources import _validate_file
from api.core.errors import UnprocessableEntityError
from api.schemas.resources import ResourceResponse, ResourceSourceMetadata, ResourceUpdateRequest


def test_resource_response_exposes_qualification_metadata_from_jsonb():
    resource = SimpleNamespace(
        id=uuid.uuid4(),
        title="KCSE Mathematics Paper",
        description=None,
        topic="Algebra",
        module=None,
        curriculum="KCSE",
        subject="Mathematics",
        level="Form 4",
        resource_type="past_paper",
        academic_year=2026,
        language="en",
        publication_status="published",
        access_type="restricted",
        redistribution_allowed=False,
        license_name=None,
        license_url=None,
        source_attribution=None,
        file_name="paper.pdf",
        content_type="application/pdf",
        file_size_bytes=1024,
        created_at=datetime.now(UTC),
        metadata_={
            "jurisdiction": "Kenya",
            "awarding_body": "KNEC",
            "qualification": "KCSE",
            "assessment_type": "Written examination",
            "syllabus_edition": "2026",
            "source_class": "official_curriculum",
            "source_url": "https://knec.ac.ke/resources/kcse-mathematics",
            "_ingestion_status": "ready",
        },
    )

    response = ResourceResponse.model_validate(resource)

    assert response.source_metadata.jurisdiction == "Kenya"
    assert response.source_metadata.awarding_body == "KNEC"
    assert response.source_metadata.qualification == "KCSE"
    assert response.source_metadata.assessment_type == "Written examination"
    assert response.source_metadata.syllabus_edition == "2026"
    assert response.source_metadata.source_class == "official_curriculum"
    assert response.source_metadata.source_url == "https://knec.ac.ke/resources/kcse-mathematics"
    assert response.ingestion_status == "ready"


def test_resource_source_metadata_rejects_unknown_fields():
    with pytest.raises(ValidationError):
        ResourceSourceMetadata.model_validate(
            {"awarding_body": "KNEC", "invented_authority": "not verified"}
        )


def test_resource_update_accepts_structured_source_metadata():
    request = ResourceUpdateRequest(
        source_metadata=ResourceSourceMetadata(
            jurisdiction="Kenya",
            awarding_body="KNEC",
            qualification="KCSE",
            source_class="official_curriculum",
            source_url="https://knec.ac.ke/resources/kcse-mathematics",
        )
    )

    assert request.source_metadata is not None
    assert request.source_metadata.awarding_body == "KNEC"
    assert request.source_metadata.source_class == "official_curriculum"


def test_resource_source_metadata_rejects_non_https_source_url():
    with pytest.raises(ValidationError):
        ResourceSourceMetadata.model_validate({"source_url": "http://example.test/source"})


def test_docx_upload_rejects_suspicious_archive_compression_ratio():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", "A" * 2_000_000)
        archive.writestr("word/document.xml", "<document/>")

    with pytest.raises(UnprocessableEntityError, match="compression ratio"):
        _validate_file(
            "lesson.docx",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            buffer.getvalue(),
        )
