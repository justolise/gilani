"""
S3-compatible object storage adapter.

Works with:
- MinIO (local dev) — configure S3_ENDPOINT_URL to point at MinIO
- AWS S3 (prod) — leave S3_ENDPOINT_URL empty
- Cloudflare R2 — set S3_ENDPOINT_URL to your R2 endpoint
Swap is a pure env-var change; zero application code changes.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Any

from api.core.config import settings
from api.core.errors import ServiceUnavailableError
from api.storage.base import StorageAdapter, StoredObject, validate_account_storage_prefix

if TYPE_CHECKING:
    pass

logger = logging.getLogger(__name__)

_PRESIGN_SCHEME = "presign"


class S3StorageAdapter:
    """
    Provider-neutral S3-compatible object storage adapter.

    Configuration (all from env — never hardcoded):
        S3_ENDPOINT_URL  — blank = AWS S3; set for MinIO / R2
        S3_REGION        — AWS region (or MinIO dummy region)
        S3_BUCKET        — target bucket name
        S3_ACCESS_KEY    — access key / key ID
        S3_SECRET_KEY    — secret access key
    """

    def __init__(self) -> None:
        self._endpoint_url: str | None = settings.s3_endpoint_url or None
        self._region = settings.s3_region
        self._bucket = settings.s3_bucket
        self._access_key = settings.s3_access_key
        self._secret_key = settings.s3_secret_key

    # ------------------------------------------------------------------
    # Protocol implementation
    # ------------------------------------------------------------------

    async def put_object(
        self,
        *,
        key: str,
        data: bytes,
        content_type: str,
    ) -> StoredObject:
        """Upload bytes to the configured bucket under *key*."""
        async with self._client() as s3:
            await s3.put_object(
                Bucket=self._bucket,
                Key=key,
                Body=data,
                ContentType=content_type,
            )
        logger.debug("s3.put_object bucket=%s key=%s bytes=%d", self._bucket, key, len(data))
        return StoredObject(key=key, content_type=content_type, size_bytes=len(data))

    async def get_object(self, *, key: str) -> bytes:
        """Read an object by its private storage key."""
        async with self._client() as s3:
            response = await s3.get_object(Bucket=self._bucket, Key=key)
            body = response["Body"]
            return bytes(await body.read())

    async def get_signed_url(
        self,
        *,
        key: str,
        expires_in_seconds: int = 300,
    ) -> str:
        """Generate a pre-signed GET URL valid for *expires_in_seconds*."""
        async with self._client() as s3:
            url: str = await s3.generate_presigned_url(
                "get_object",
                Params={"Bucket": self._bucket, "Key": key},
                ExpiresIn=expires_in_seconds,
            )
        return url

    async def delete_object(self, *, key: str) -> None:
        """Delete an object from the bucket."""
        async with self._client() as s3:
            await s3.delete_object(Bucket=self._bucket, Key=key)
        logger.debug("s3.delete_object bucket=%s key=%s", self._bucket, key)

    async def delete_prefix(self, *, prefix: str) -> int:
        """Delete every object in one validated account-owned namespace."""
        safe_prefix = validate_account_storage_prefix(prefix)
        deleted = 0
        async with self._client() as s3:
            paginator = s3.get_paginator("list_objects_v2")
            async for page in paginator.paginate(Bucket=self._bucket, Prefix=safe_prefix):
                objects = [
                    {"Key": item["Key"]}
                    for item in page.get("Contents", [])
                    if item.get("Key")
                ]
                for start in range(0, len(objects), 1000):
                    batch = objects[start : start + 1000]
                    if not batch:
                        continue
                    response = await s3.delete_objects(
                        Bucket=self._bucket,
                        Delete={"Objects": batch, "Quiet": True},
                    )
                    errors = response.get("Errors", [])
                    if errors:
                        raise ServiceUnavailableError(
                            "Some account uploads could not be removed from file storage."
                        )
                    deleted += len(batch)
        logger.info(
            "s3.delete_prefix bucket=%s prefix=%s deleted=%d",
            self._bucket,
            safe_prefix,
            deleted,
        )
        return deleted

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @asynccontextmanager
    async def _client(self) -> AsyncGenerator[Any, None]:
        """
        Lazily import aiobotocore so the module loads even when the package
        is absent (the factory guards this via STORAGE_PROVIDER env var).
        """
        try:
            import aiobotocore.session  # type: ignore[import-untyped]
        except ModuleNotFoundError as exc:  # pragma: no cover
            raise ImportError(
                "aiobotocore is required for STORAGE_PROVIDER=s3. Add it with: uv add aiobotocore"
            ) from exc

        session = aiobotocore.session.get_session()
        kwargs: dict[str, object] = {
            "region_name": self._region or "us-east-1",
            "aws_access_key_id": self._access_key,
            "aws_secret_access_key": self._secret_key,
        }
        if self._endpoint_url:
            kwargs["endpoint_url"] = self._endpoint_url

        async with session.create_client("s3", **kwargs) as client:  # type: ignore[call-overload]
            yield client


# Satisfy the Protocol at import time (structural subtyping — no inheritance needed).
_: StorageAdapter = S3StorageAdapter()  # type: ignore[assignment]
