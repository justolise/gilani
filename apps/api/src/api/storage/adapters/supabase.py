"""
Supabase Storage adapter.

Initial Beta implementation using the supabase-py SDK.
Swap to S3StorageAdapter (or any other) by changing STORAGE_PROVIDER env var.
"""

from __future__ import annotations

import logging
import mimetypes
from pathlib import PurePosixPath
from typing import Any

from api.core.config import settings
from api.storage.base import StorageAdapter, StoredObject

logger = logging.getLogger(__name__)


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
        # supabase-py storage upload is synchronous; run via anyio
        import anyio

        await anyio.to_thread.run_sync(
            lambda: client.storage.from_(self._bucket).upload(
                path=key,
                file=data,
                file_options={"content-type": content_type, "upsert": "true"},
            )
        )
        logger.debug(
            "supabase_storage.upload bucket=%s key=%s bytes=%d",
            self._bucket,
            key,
            len(data),
        )
        return StoredObject(key=key, content_type=content_type, size_bytes=len(data))

    async def get_signed_url(
        self,
        *,
        key: str,
        expires_in_seconds: int = 300,
    ) -> str:
        """Generate a signed URL for the given key."""
        import anyio

        client = self._get_client()
        response: dict[str, object] = await anyio.to_thread.run_sync(
            lambda: client.storage.from_(self._bucket).create_signed_url(
                path=key,
                expires_in=expires_in_seconds,
            )
        )
        url = response.get("signedURL") or response.get("signedUrl", "")
        if not url:
            raise RuntimeError(f"Supabase Storage did not return a signed URL for key={key!r}")
        return str(url)

    async def delete_object(self, *, key: str) -> None:
        """Remove an object from Supabase Storage."""
        import anyio

        client = self._get_client()
        await anyio.to_thread.run_sync(lambda: client.storage.from_(self._bucket).remove([key]))
        logger.debug("supabase_storage.remove bucket=%s key=%s", self._bucket, key)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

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
