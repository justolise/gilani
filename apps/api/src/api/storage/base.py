from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class StoredObject:
    """Canonical provider-neutral object reference stored in PostgreSQL."""

    key: str
    content_type: str
    size_bytes: int


class StorageAdapter(Protocol):
    """
    Provider-neutral object storage interface.
    Initial Beta: Supabase Storage (or MinIO locally).
    Future scale-out: AWS S3 / Cloudflare R2 via env/adapter swap only.
    """

    async def put_object(self, *, key: str, data: bytes, content_type: str) -> StoredObject: ...

    async def get_object(self, *, key: str) -> bytes: ...

    async def get_signed_url(self, *, key: str, expires_in_seconds: int = 300) -> str: ...

    async def delete_object(self, *, key: str) -> None: ...
