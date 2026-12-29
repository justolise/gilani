import uuid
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

    async def delete_prefix(self, *, prefix: str) -> int: ...



def validate_account_storage_prefix(prefix: str) -> str:
    """Accept only a complete user namespace for private account-owned uploads."""
    if not prefix.endswith("/"):
        raise ValueError("Account storage prefixes must end with a slash.")
    parts = prefix.split("/")
    if len(parts) != 3 or parts[0] not in {"notes", "chat-attachments"} or parts[2] != "":
        raise ValueError("Unsupported account storage namespace.")
    try:
        uuid.UUID(parts[1])
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValueError("Account storage namespace must contain a valid user UUID.") from exc
    return prefix
