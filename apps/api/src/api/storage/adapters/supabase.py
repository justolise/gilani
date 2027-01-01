"""
Supabase Storage adapter.

Initial Beta implementation using the supabase-py SDK.
Swap to S3StorageAdapter (or any other) by changing STORAGE_PROVIDER env var.
"""

from __future__ import annotations

import asyncio
import logging
import mimetypes
from collections.abc import Callable
from pathlib import PurePosixPath
from typing import Any, TypeVar

from api.core.config import settings
from api.core.errors import ServiceUnavailableError
from api.storage.base import StorageAdapter, StoredObject, validate_account_storage_prefix

logger = logging.getLogger(__name__)

_T = TypeVar("_T")


class SupabaseStorageAdapter:
    """
    Provider-neutral wrapper around Supabase Storage.

    Configuration (all from env — never hardcoded):
        SUPABASE_URL           — project URL
        SUPABASE_SERVICE_KEY   — service-role secret key
        S3_BUCKET              — Supabase storage bucket name (reuses same var)
    """

    def __init__(self) -> None:
        self._url = settings.supabase_url
        self._key = settings.supabase_service_key
        self._bucket = settings.s3_bucket  # reuse bucket name env var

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
        """Upload bytes to Supabase Storage under *key*."""
        client = self._get_client()
        await self._run_storage_op(
            f"upload bucket={self._bucket} key={key}",
            lambda: client.storage.from_(self._bucket).upload(
                path=key,
                file=data,
                file_options={"content-type": content_type, "upsert": "true"},
            ),
        )
        logger.debug(
            "supabase_storage.upload bucket=%s key=%s bytes=%d",
            self._bucket,
            key,
            len(data),
        )
        return StoredObject(key=key, content_type=content_type, size_bytes=len(data))

    async def get_object(self, *, key: str) -> bytes:
        """Read an object by its private storage key."""
        client = self._get_client()
        result = await self._run_storage_op(
            f"download bucket={self._bucket} key={key}",
            lambda: client.storage.from_(self._bucket).download(path=key),
        )
        return bytes(result)

    async def get_signed_url(
        self,
        *,
        key: str,
        expires_in_seconds: int = 300,
    ) -> str:
        """Generate a signed URL for the given key."""
        client = self._get_client()
        response: dict[str, object] = await self._run_storage_op(
            f"create_signed_url bucket={self._bucket} key={key}",
            lambda: client.storage.from_(self._bucket).create_signed_url(
                path=key,
                expires_in=expires_in_seconds,
            ),
        )
        url = response.get("signedURL") or response.get("signedUrl", "")
        if not url:
            raise ServiceUnavailableError(
                "Could not prepare a download link for this file. Please try again."
            )
        return str(url)

    async def delete_object(self, *, key: str) -> None:
        """Remove an object from Supabase Storage."""
        import anyio

        client = self._get_client()
        await anyio.to_thread.run_sync(lambda: client.storage.from_(self._bucket).remove([key]))
        logger.debug("supabase_storage.remove bucket=%s key=%s", self._bucket, key)

    async def delete_prefix(self, *, prefix: str) -> int:
        """Recursively remove every object in one validated account namespace."""
        safe_prefix = validate_account_storage_prefix(prefix)
        client = self._get_client()
        object_keys: list[str] = []

        async def collect(folder: str) -> None:
            offset = 0
            while True:
                entries = await self._run_storage_op(
                    f"list bucket={self._bucket} prefix={folder}",
                    lambda offset=offset: client.storage.from_(self._bucket).list(
                        path=folder,
                        options={"limit": 100, "offset": offset},
                    ),
                )
                if not entries:
                    return
                for entry in entries:
                    name = entry.get("name")
                    if (
                        not isinstance(name, str)
                        or not name
                        or name in {".", ".."}
                        or PurePosixPath(name).name != name
                    ):
                        continue
                    child = f"{folder}/{name}"
                    if entry.get("id") is None and entry.get("metadata") is None:
                        await collect(child)
                    else:
                        object_keys.append(child)
                if len(entries) < 100:
                    return
                offset += len(entries)

        await collect(safe_prefix.rstrip("/"))
        storage = client.storage.from_(self._bucket)
        for start in range(0, len(object_keys), 100):
            batch = object_keys[start : start + 100]
            await self._run_storage_op(
                f"remove bucket={self._bucket} prefix={safe_prefix}",
                lambda batch=batch: storage.remove(batch),
            )
        logger.info(
            "supabase_storage.delete_prefix bucket=%s prefix=%s deleted=%d",
            self._bucket,
            safe_prefix,
            len(object_keys),
        )
        return len(object_keys)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    async def _run_storage_op(self, op_name: str, fn: Callable[[], _T]) -> _T:
        """Run a synchronous Supabase Storage call with one transient retry."""
        import anyio

        last_exc: Exception | None = None
        for attempt in range(2):
            try:
                return await anyio.to_thread.run_sync(fn)
            except Exception as exc:
                last_exc = exc
                logger.warning(
                    "supabase_storage.transient_error op=%s attempt=%d err=%s",
                    op_name,
                    attempt + 1,
                    type(exc).__name__,
                )
                if attempt == 0:
                    await asyncio.sleep(0.6)

        logger.error("supabase_storage.failed op=%s err=%s", op_name, last_exc)
        raise ServiceUnavailableError(
            "File storage is temporarily unavailable. Please try again in a moment."
        ) from last_exc

    def _get_client(self) -> Any:
        """Lazily construct the Supabase client."""
        try:
            from supabase import create_client  # type: ignore[import-untyped]
        except ModuleNotFoundError as exc:  # pragma: no cover
            raise ImportError(
                "supabase is required for STORAGE_PROVIDER=supabase. Add it with: uv add supabase"
            ) from exc
        return create_client(self._url, self._key)

    @staticmethod
    def _guess_content_type(key: str) -> str:
        mime, _ = mimetypes.guess_type(PurePosixPath(key).name)
        return mime or "application/octet-stream"


# Satisfy the Protocol at import time (structural subtyping — no inheritance needed).
_: StorageAdapter = SupabaseStorageAdapter()  # type: ignore[assignment]
