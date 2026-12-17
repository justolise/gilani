"""Public learning-resource catalogue and administrator resource management."""

from __future__ import annotations

import hashlib
import io
import json
import logging
import uuid
import zipfile
from datetime import UTC, datetime
from pathlib import PurePosixPath

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from redis.asyncio import Redis
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.ai.prompts.tutor import sanitize_curriculum
from api.auth.guards import get_current_principal, get_token_verifier, require_admin
from api.auth.provisioning import AuthenticatedPrincipal, provision_or_resolve_user
from api.core.config import settings
from api.core.dependencies import get_db, get_redis
from api.core.errors import BadRequestError, NotFoundError, RateLimitError, UnprocessableEntityError
from api.db.models.audit import AuditLog
from api.db.models.knowledge import GlobalNote
from api.schemas.resources import (
    ResourceListResponse,
    ResourceResponse,
    ResourceSourceMetadata,
    ResourceUpdateRequest,
    ResourceUploadResponse,
)

logger = logging.getLogger(__name__)

resources_router = APIRouter(prefix="/resources", tags=["resources"])
admin_resources_router = APIRouter(
    prefix="/admin/resources",
    tags=["admin-resources"],
    dependencies=[Depends(require_admin)],
)

_bearer = HTTPBearer(auto_error=False)
_ALLOWED_CONTENT_TYPES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
    ".md": "text/markdown",
}
_RESOURCE_TYPES = {
    "notes",
    "past_paper",
    "marking_scheme",
    "revision",
    "textbook",
    "worksheet",
    "other",
}


async def _optional_principal(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: AsyncSession = Depends(get_db),
) -> AuthenticatedPrincipal | None:
    if credentials is None:
        return None
    claims = get_token_verifier().verify(credentials.credentials)
    return await provision_or_resolve_user(db, claims, use_cache=False)


async def _enqueue_resource_ingestion(resource_id: uuid.UUID) -> None:
    from arq import create_pool
    from arq.connections import RedisSettings

    pool = None
    try:
        redis_url = settings.arq_redis_url or settings.redis_url
        pool = await create_pool(RedisSettings.from_dsn(redis_url))
        await pool.enqueue_job(
            "ingest_global_resource",
            {"resource_id": str(resource_id)},
            _job_id=f"global-resource-ingest-{resource_id}-{uuid.uuid4()}",
        )
    finally:
        if pool is not None:
            await pool.aclose()



def _resource_query():
    return select(GlobalNote).where(
        GlobalNote.file_name.is_not(None),
        GlobalNote.storage_key.is_not(None),
    )


def _public_resource_filter():
    return (
        GlobalNote.publication_status == "published",
        GlobalNote.access_type == "public",
        GlobalNote.redistribution_allowed.is_(True),
    )


def _restricted_resource_filter():
    """Only published restricted resources are visible in the signed-in catalogue."""
    return (
        GlobalNote.publication_status == "published",
        GlobalNote.access_type == "restricted",
    )


def _to_response(resource: GlobalNote) -> ResourceResponse:
    return ResourceResponse.model_validate(resource)


def _validate_file(filename: str, content_type: str, data: bytes) -> tuple[str, str]:
    safe_name = PurePosixPath(filename.replace(chr(92), "/")).name.strip()
    if not safe_name or len(safe_name) > 255 or any(ord(char) < 32 for char in safe_name):
        raise UnprocessableEntityError("Invalid file name.")

    extension = PurePosixPath(safe_name).suffix.lower()
    expected_type = _ALLOWED_CONTENT_TYPES.get(extension)
    if expected_type is None or content_type != expected_type:
        raise UnprocessableEntityError("Only PDF, DOCX, TXT and Markdown files are accepted.")
    if not data:
        raise UnprocessableEntityError("The uploaded file is empty.")

    if extension == ".pdf" and not data.startswith(b"%PDF-"):
        raise UnprocessableEntityError("The uploaded file is not a valid PDF.")
    if extension == ".docx":
        if not data.startswith(b"PK"):
            raise UnprocessableEntityError("The uploaded file is not a valid DOCX document.")
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                infos = archive.infolist()
                names = {info.filename for info in infos}
                total_uncompressed = sum(info.file_size for info in infos)
                if (
                    "[Content_Types].xml" not in names
                    or "word/document.xml" not in names
                    or len(infos) > 1000
                    or total_uncompressed > 50 * 1024 * 1024
                ):
                    raise UnprocessableEntityError(
                        "The uploaded file is not a valid or safely sized DOCX document."
                    )
                for info in infos:
                    path_parts = PurePosixPath(info.filename).parts
                    if PurePosixPath(info.filename).is_absolute() or ".." in path_parts:
                        raise UnprocessableEntityError("DOCX archive contains an unsafe path.")
                    if info.flag_bits & 0x1:
                        raise UnprocessableEntityError("Encrypted DOCX archives are not accepted.")
                    if info.file_size and (
                        not info.compress_size or info.file_size / info.compress_size > 200
                    ):
                        raise UnprocessableEntityError("DOCX archive compression ratio is unsafe.")
        except zipfile.BadZipFile as exc:
            raise UnprocessableEntityError(
                "The uploaded file is not a valid DOCX document."
            ) from exc
    if extension in {".txt", ".md"}:
        try:
            data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise UnprocessableEntityError("Text resources must use UTF-8 encoding.") from exc
        if bytes([0]) in data:
            raise UnprocessableEntityError("Text resources cannot contain binary data.")

    return safe_name, extension


def _audit(
    *,
    actor_id: uuid.UUID,
    action: str,
    subject_id: uuid.UUID,
    metadata: dict,
) -> AuditLog:
    return AuditLog(
        id=uuid.uuid4(),
        actor_id=actor_id,
        action=action,
        subject_id=subject_id,
        request_id=None,
        metadata_=metadata,
        created_at=datetime.now(UTC),
    )


@resources_router.get(
    "",
    response_model=ResourceListResponse,
    summary="Browse public learning resources",
)
async def list_public_resources(
    curriculum: str | None = Query(default=None, max_length=32),
    subject: str | None = Query(default=None, max_length=64),
    topic: str | None = Query(default=None, max_length=120),
    module: str | None = Query(default=None, max_length=120),
    level: str | None = Query(default=None, max_length=32),
    resource_type: str | None = Query(default=None, max_length=32),
    academic_year: int | None = Query(default=None, ge=1900, le=2200),
    search: str | None = Query(default=None, min_length=2, max_length=100),
    limit: int = Query(default=24, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> ResourceListResponse:
    filters = [
        *_public_resource_filter(),
        GlobalNote.file_name.is_not(None),
        GlobalNote.storage_key.is_not(None),
    ]
    if curriculum:
        filters.append(GlobalNote.curriculum == (sanitize_curriculum(curriculum) or curriculum))
    if subject:
        filters.append(GlobalNote.subject == subject)
    if topic:
        filters.append(GlobalNote.topic == topic)
    if module:
        filters.append(GlobalNote.module == module)
    if level:
        filters.append(GlobalNote.level == level)
    if resource_type:
        if resource_type not in _RESOURCE_TYPES:
            raise BadRequestError("Invalid resource_type filter.")
        filters.append(GlobalNote.resource_type == resource_type)
    if academic_year:
        filters.append(GlobalNote.academic_year == academic_year)
    if search:
        filters.append(GlobalNote.title.ilike(f"%{search}%"))

    total = (await db.execute(select(func.count(GlobalNote.id)).where(*filters))).scalar() or 0
    rows = (
        (
            await db.execute(
                _resource_query()
                .where(*filters)
                .order_by(GlobalNote.created_at.desc())
                .limit(limit)
                .offset(offset)
            )
        )
        .scalars()
        .all()
    )

    return ResourceListResponse(
        items=[_to_response(resource) for resource in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@resources_router.get(
    "/restricted",
    response_model=ResourceListResponse,
    summary="Browse published restricted resources (authenticated)",
)
async def list_restricted_resources(
    curriculum: str | None = Query(default=None, max_length=32),
    subject: str | None = Query(default=None, max_length=64),
    topic: str | None = Query(default=None, max_length=120),
    module: str | None = Query(default=None, max_length=120),
    level: str | None = Query(default=None, max_length=32),
    resource_type: str | None = Query(default=None, max_length=32),
    academic_year: int | None = Query(default=None, ge=1900, le=2200),
    search: str | None = Query(default=None, min_length=2, max_length=100),
    limit: int = Query(default=24, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> ResourceListResponse:
    """Return published restricted resources to authenticated learners and staff."""
    del principal  # Authentication is required; the catalogue is shared across accounts.
    filters = [
        *_restricted_resource_filter(),
        GlobalNote.file_name.is_not(None),
        GlobalNote.storage_key.is_not(None),
    ]
    if curriculum:
        filters.append(GlobalNote.curriculum == curriculum)
    if subject:
        filters.append(GlobalNote.subject == subject)
    if topic:
        filters.append(GlobalNote.topic == topic)
    if module:
        filters.append(GlobalNote.module == module)
    if level:
        filters.append(GlobalNote.level == level)
    if resource_type:
        if resource_type not in _RESOURCE_TYPES:
            raise BadRequestError("Invalid resource_type filter.")
        filters.append(GlobalNote.resource_type == resource_type)
    if academic_year:
        filters.append(GlobalNote.academic_year == academic_year)
    if search:
        filters.append(GlobalNote.title.ilike(f"%{search}%"))

    total = (await db.execute(select(func.count(GlobalNote.id)).where(*filters))).scalar() or 0
    rows = (
        (
            await db.execute(
                _resource_query()
                .where(*filters)
                .order_by(GlobalNote.created_at.desc())
                .limit(limit)
                .offset(offset)
            )
        )
        .scalars()
        .all()
    )
    return ResourceListResponse(
        items=[_to_response(resource) for resource in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@resources_router.get(
    "/{resource_id}",
    response_model=ResourceResponse,
    summary="Get a learning resource",
)
async def get_resource(
    resource_id: uuid.UUID,
    principal: AuthenticatedPrincipal | None = Depends(_optional_principal),
    db: AsyncSession = Depends(get_db),
) -> ResourceResponse:
    resource = (
        await db.execute(_resource_query().where(GlobalNote.id == resource_id))
    ).scalar_one_or_none()
    if resource is None:
        raise NotFoundError("Resource not found.")

    is_admin = principal is not None and "admin" in principal.roles
    is_public = (
        resource.publication_status == "published"
        and resource.access_type == "public"
        and resource.redistribution_allowed
    )
    if not is_admin and not is_public:
        if principal is None or resource.publication_status != "published":
            raise NotFoundError("Resource not found.")
        if resource.access_type != "restricted":
            raise NotFoundError("Resource not found.")

    return _to_response(resource)


async def _enforce_download_limit(
    request: Request,
    principal: AuthenticatedPrincipal | None,
    redis: Redis | None,
) -> None:
    if redis is None:
        return
    if principal is not None:
        identity = f"user:{principal.user_id}"
    else:
        client_ip = request.client.host if request.client else "unknown"
        identity = f"ip:{client_ip}"
    identity_hash = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:24]
    hour = datetime.now(UTC).strftime("%Y%m%d%H")
    key = f"resource-download:{identity_hash}:{hour}"
    count = await redis.incr(key)
    if count == 1:
        await redis.expire(key, 3600)
    if count > 60:
        raise RateLimitError("Download limit reached. Try again in an hour.")


@resources_router.get(
    "/{resource_id}/download",
    summary="Get a short-lived learning-resource download link",
)
async def download_resource(
    resource_id: uuid.UUID,
    request: Request,
    principal: AuthenticatedPrincipal | None = Depends(_optional_principal),
    db: AsyncSession = Depends(get_db),
    redis: Redis | None = Depends(get_redis),
) -> dict[str, str | int]:
    resource = (
        await db.execute(_resource_query().where(GlobalNote.id == resource_id))
    ).scalar_one_or_none()
    if resource is None:
        raise NotFoundError("Resource not found.")

    is_admin = principal is not None and "admin" in principal.roles
    is_public = (
        resource.publication_status == "published"
        and resource.access_type == "public"
        and resource.redistribution_allowed
    )
    if not is_admin and not is_public:
        if principal is None or resource.publication_status != "published":
            raise NotFoundError("Resource not found.")
        if resource.access_type != "restricted":
            raise NotFoundError("Resource not found.")
    if not resource.storage_key:
        raise NotFoundError("Resource file not found.")
    await _enforce_download_limit(request, principal, redis)

    from api.storage.factory import get_storage_adapter

    url = await get_storage_adapter().get_signed_url(
        key=resource.storage_key,
        expires_in_seconds=300,
    )
    return {"download_url": url, "expires_in_seconds": 300}


@admin_resources_router.get(
    "",
    response_model=ResourceListResponse,
    summary="List all uploaded resources",
)
async def list_admin_resources(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> ResourceListResponse:
    query = _resource_query()
    total = (
        await db.execute(
            select(func.count(GlobalNote.id)).where(
                GlobalNote.file_name.is_not(None),
                GlobalNote.storage_key.is_not(None),
            )
        )
    ).scalar() or 0
    rows = (
        (await db.execute(query.order_by(GlobalNote.created_at.desc()).limit(limit).offset(offset)))
        .scalars()
        .all()
    )

    return ResourceListResponse(
        items=[_to_response(resource) for resource in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@admin_resources_router.post(
    "",
    response_model=ResourceUploadResponse,
    status_code=201,
    summary="Upload a learning resource",
)
async def upload_resource(
    file: UploadFile = File(...),
    title: str = Form(..., min_length=1, max_length=255),
    curriculum: str = Form(..., min_length=1, max_length=32),
    subject: str = Form(..., min_length=1, max_length=64),
    level: str = Form(default="Grade 1", max_length=32),
    resource_type: str = Form(default="notes"),
    description: str | None = Form(default=None),
    topic: str | None = Form(default=None, max_length=120),
    module: str | None = Form(default=None, max_length=120),
    academic_year: int | None = Form(default=None, ge=1900, le=2200),
    language: str = Form(default="en", min_length=2, max_length=12),
    access_type: str = Form(default="public"),
    license_name: str | None = Form(default=None, max_length=120),
    license_url: str | None = Form(default=None, max_length=1024),
    source_attribution: str | None = Form(default=None),
    source_metadata: str | None = Form(default=None),
    redistribution_allowed: bool = Form(default=False),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> ResourceUploadResponse:
    if resource_type not in _RESOURCE_TYPES:
        raise BadRequestError("Invalid resource_type.")
    if access_type not in {"public", "restricted"}:
        raise BadRequestError("access_type must be public or restricted.")
    if redistribution_allowed and (not license_name or not source_attribution):
        raise BadRequestError("Public redistribution requires a licence and source attribution.")
    if not redistribution_allowed:
        access_type = "restricted"

    metadata_values: dict[str, str] = {"_ingestion_status": "queued"}
    if source_metadata:
        try:
            parsed_metadata = json.loads(source_metadata)
            metadata_values.update(
                ResourceSourceMetadata.model_validate(parsed_metadata).model_dump(exclude_none=True)
            )
        except (ValueError, TypeError) as exc:
            raise BadRequestError("source_metadata must be a valid metadata JSON object.") from exc

    data = await file.read(settings.note_max_upload_bytes + 1)
    if len(data) > settings.note_max_upload_bytes:
        raise UnprocessableEntityError(
            "File exceeds the maximum upload size of "
            f"{settings.note_max_upload_bytes // (1024 * 1024)} MB."
        )

    filename, extension = _validate_file(
        file.filename or "",
        file.content_type or "application/octet-stream",
        data,
    )
    resource_id = uuid.uuid4()
    storage_key = f"global-resources/{resource_id}/{uuid.uuid4()}{extension}"

    from api.storage.factory import get_storage_adapter

    storage = get_storage_adapter()
    await storage.put_object(
        key=storage_key,
        data=data,
        content_type=_ALLOWED_CONTENT_TYPES[extension],
    )

    resource = GlobalNote(
        id=resource_id,
        title=title.strip(),
        curriculum=sanitize_curriculum(curriculum) or curriculum.strip(),
        subject=subject.strip(),
        level=level.strip() if level else None,
        storage_key=storage_key,
        description=description,
        topic=topic,
        module=module,
        resource_type=resource_type,
        publication_status="draft",
        access_type=access_type,
        file_name=filename,
        content_type=_ALLOWED_CONTENT_TYPES[extension],
        file_size_bytes=len(data),
        academic_year=academic_year,
        language=language,
        license_name=license_name,
        license_url=license_url,
        source_attribution=source_attribution,
        metadata_=metadata_values,
        redistribution_allowed=redistribution_allowed,
        uploaded_by=principal.user_id,
    )
    db.add(resource)
    db.add(
        _audit(
            actor_id=principal.user_id,
            action="admin.resource.upload",
            subject_id=resource_id,
            metadata={
                "file_name": filename,
                "size_bytes": len(data),
                "resource_type": resource_type,
            },
        )
    )
    try:
        await db.commit()
    except Exception:
        await db.rollback()
        await storage.delete_object(key=storage_key)
        raise

    ingestion_status = "queued"
    message = "Resource uploaded as a draft and queued for indexing."
    try:
        await _enqueue_resource_ingestion(resource_id)
    except Exception as exc:
        logger.exception("Could not enqueue global resource ingestion id=%s", resource_id)
        metadata = dict(resource.metadata_ or {})
        metadata["_ingestion_status"] = "failed"
        metadata["_ingestion_error"] = str(exc)[:500]
        resource.metadata_ = metadata
        await db.commit()
        ingestion_status = "failed"
        message = "Resource saved as a draft, but indexing could not be queued. Use Retry indexing."

    return ResourceUploadResponse(
        id=resource.id,
        title=resource.title,
        publication_status=resource.publication_status,
        ingestion_status=ingestion_status,
        message=message,
    )


@admin_resources_router.patch(
    "/{resource_id}",
    response_model=ResourceResponse,
    summary="Update or publish a resource",
)
async def update_resource(
    resource_id: uuid.UUID,
    payload: ResourceUpdateRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> ResourceResponse:
    resource = (
        await db.execute(_resource_query().where(GlobalNote.id == resource_id))
    ).scalar_one_or_none()
    if resource is None:
        raise NotFoundError("Resource not found.")

    updates = payload.model_dump(exclude_unset=True)
    source_metadata = updates.pop("source_metadata", None)
    if source_metadata is not None:
        resource.metadata_ = {
            **(resource.metadata_ or {}),
            **source_metadata,
        }
    for required_field in ("title", "curriculum", "subject"):
        if required_field in updates and updates[required_field] is None:
            raise BadRequestError(f"{required_field} cannot be null.")
    if isinstance(updates.get("curriculum"), str):
        updates["curriculum"] = sanitize_curriculum(updates["curriculum"]) or updates["curriculum"]
    for key, value in updates.items():
        setattr(resource, key, value)

    if (
        resource.publication_status == "published"
        and resource.file_name
        and (resource.metadata_ or {}).get("_ingestion_status") != "ready"
    ):
        raise BadRequestError("A resource must finish indexing before it can be published.")

    if resource.publication_status == "published" and resource.access_type == "public":
        if (
            not resource.redistribution_allowed
            or not resource.license_name
            or not resource.source_attribution
        ):
            raise BadRequestError(
                "Publishing a public resource requires verified redistribution rights, "
                "licence and attribution."
            )

    if (
        resource.publication_status == "published"
        and resource.access_type == "public"
        and not (resource.metadata_ or {}).get("source_class")
    ):
        raise BadRequestError("Public resources require a verified source classification.")

    db.add(
        _audit(
            actor_id=principal.user_id,
            action="admin.resource.update",
            subject_id=resource_id,
            metadata={"changed_fields": sorted(updates)},
        )
    )
    await db.commit()
    await db.refresh(resource)
    return _to_response(resource)


@admin_resources_router.post(
    "/{resource_id}/retry-ingestion",
    response_model=ResourceResponse,
    summary="Retry indexing a failed resource",
)
async def retry_resource_ingestion(
    resource_id: uuid.UUID,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> ResourceResponse:
    resource = (
        await db.execute(_resource_query().where(GlobalNote.id == resource_id))
    ).scalar_one_or_none()
    if resource is None:
        raise NotFoundError("Resource not found.")
    if not resource.storage_key or not resource.file_name:
        raise BadRequestError("Only uploaded file resources can be indexed.")

    metadata = dict(resource.metadata_ or {})
    status = metadata.get("_ingestion_status")
    if status in {"queued", "processing"}:
        raise BadRequestError("Resource indexing is already in progress.")
    metadata["_ingestion_status"] = "queued"
    metadata.pop("_ingestion_error", None)
    resource.metadata_ = metadata
    db.add(
        _audit(
            actor_id=principal.user_id,
            action="admin.resource.retry_ingestion",
            subject_id=resource_id,
            metadata={"previous_status": status},
        )
    )
    await db.commit()

    try:
        await _enqueue_resource_ingestion(resource_id)
    except Exception as exc:
        logger.exception("Could not re-enqueue global resource ingestion id=%s", resource_id)
        metadata = dict(resource.metadata_ or {})
        metadata["_ingestion_status"] = "failed"
        metadata["_ingestion_error"] = str(exc)[:500]
        resource.metadata_ = metadata
        await db.commit()

    await db.refresh(resource)
    return _to_response(resource)


@admin_resources_router.delete(
    "/{resource_id}",
    status_code=204,
    summary="Archive a learning resource",
)
async def archive_resource(
    resource_id: uuid.UUID,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> None:
    resource = (
        await db.execute(_resource_query().where(GlobalNote.id == resource_id))
    ).scalar_one_or_none()
    if resource is None:
        raise NotFoundError("Resource not found.")

    resource.publication_status = "archived"
    db.add(
        _audit(
            actor_id=principal.user_id,
            action="admin.resource.archive",
            subject_id=resource_id,
            metadata={"file_name": resource.file_name},
        )
    )
    await db.commit()
