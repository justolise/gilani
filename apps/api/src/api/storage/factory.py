"""
Storage adapter factory.

Selects the concrete StorageAdapter implementation based on STORAGE_PROVIDER env var.
Swap providers by changing a single env var — zero application code changes.
"""

from __future__ import annotations

from functools import lru_cache

from api.core.config import settings
from api.storage.base import StorageAdapter


@lru_cache(maxsize=1)
def get_storage_adapter() -> StorageAdapter:
    """
    Return the configured StorageAdapter.

    STORAGE_PROVIDER env var selects the backend:
        s3        — S3-compatible (AWS S3, MinIO, Cloudflare R2)
        supabase  — Supabase Storage (initial beta default)

    Raises:
        ValueError: If STORAGE_PROVIDER is set to an unknown value.
    """
    provider = (settings.storage_provider or "supabase").lower().strip()

    if provider == "s3":
        from api.storage.adapters.s3 import S3StorageAdapter

        return S3StorageAdapter()  # type: ignore[return-value]

    if provider == "supabase":
        from api.storage.adapters.supabase import SupabaseStorageAdapter

        return SupabaseStorageAdapter()  # type: ignore[return-value]

    raise ValueError(f"Unknown STORAGE_PROVIDER={provider!r}. Supported values: 's3', 'supabase'.")
