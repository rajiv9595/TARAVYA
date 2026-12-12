"""Pluggable artifact storage abstraction and safe local filesystem backend."""

from __future__ import annotations

import asyncio
import hashlib
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Protocol
from uuid import uuid4

from src.core.exceptions import ArtifactNotFoundError, ValidationDomainError

if TYPE_CHECKING:
    from httpx import AsyncClient

    from src.core.config import Settings

PDF_MIME_TYPE = "application/pdf"
DEFAULT_MAX_PDF_BYTES = 10 * 1024 * 1024


def validate_artifact_key(key: str) -> str:
    """Normalize and validate a server-generated storage object key."""
    if not isinstance(key, str):
        raise ValidationDomainError(
            "Artifact storage key must be text.", code="INVALID_ARTIFACT_KEY"
        )
    if "\\" in key or key.startswith("/") or key.startswith("\\"):
        raise ValidationDomainError(
            "Artifact storage key must be relative and must not contain backslashes.",
            code="INVALID_ARTIFACT_KEY",
        )
    if len(key) > 1024:
        raise ValidationDomainError(
            "Artifact storage key is empty or too long.", code="INVALID_ARTIFACT_KEY"
        )
    parts = key.split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise ValidationDomainError(
            "Artifact storage key contains unsafe path segments.", code="INVALID_ARTIFACT_KEY"
        )
    if any(ord(character) < 32 for character in key):
        raise ValidationDomainError(
            "Artifact storage key contains control characters.", code="INVALID_ARTIFACT_KEY"
        )
    if key[:1].isalpha() and key.startswith(f"{key[:1]}:"):
        raise ValidationDomainError(
            "Artifact storage key must not be an absolute drive path.",
            code="INVALID_ARTIFACT_KEY",
        )
    lowered = key.lower()
    if "%2f" in lowered or "%5c" in lowered or "%2e%2e" in lowered:
        raise ValidationDomainError(
            "Artifact storage key contains unsafe encoded path segments.",
            code="INVALID_ARTIFACT_KEY",
        )
    return key


def validate_pdf_payload(
    *,
    data: bytes,
    content_type: str,
    max_pdf_bytes: int = DEFAULT_MAX_PDF_BYTES,
) -> None:
    """Reject non-PDF or oversized artifact payloads before storage I/O."""
    if content_type != PDF_MIME_TYPE:
        raise ValidationDomainError(
            "Artifact content type must be application/pdf.",
            code="INVALID_ARTIFACT_MIME",
        )
    if len(data) > max_pdf_bytes:
        raise ValidationDomainError(
            "PDF artifact exceeds the configured maximum size.",
            code="ARTIFACT_TOO_LARGE",
        )


@dataclass(frozen=True, slots=True)
class StoredArtifact:
    """Metadata describing a persisted binary artifact."""

    storage_key: str
    content_type: str
    size_bytes: int
    sha256_hex: str


class ArtifactStorage(Protocol):
    """Storage abstraction allowing local filesystem in dev and S3/R2 in production."""

    async def save_bytes(
        self,
        *,
        key: str,
        data: bytes,
        content_type: str = "application/pdf",
    ) -> StoredArtifact:
        """Persist bytes atomically under ``key`` and return artifact metadata."""
        ...

    async def read_bytes(self, *, key: str) -> bytes:
        """Read persisted bytes for ``key`` or raise ``ArtifactNotFoundError``."""
        ...

    async def exists(self, *, key: str) -> bool:
        """Return True if artifact exists at ``key``."""
        ...

    async def delete(self, *, key: str) -> bool:
        """Delete artifact at ``key``, returning True if removed."""
        ...

    async def create_signed_url(
        self,
        *,
        key: str,
        expires_seconds: int = 300,
    ) -> str | None:
        """Create a short-lived private download URL when supported."""
        ...

    async def close(self) -> None:
        """Release resources owned by this storage implementation."""
        ...


class LocalArtifactStorage:
    """Path-traversal-safe local filesystem implementation of ``ArtifactStorage``."""

    def __init__(self, base_dir: Path | str) -> None:
        self._base_dir = Path(base_dir).resolve()
        self._base_dir.mkdir(parents=True, exist_ok=True)

    @property
    def base_dir(self) -> Path:
        """Resolved root directory for artifact storage."""
        return self._base_dir

    def _resolve_safe_path(self, key: str) -> Path:
        normalized = validate_artifact_key(key)
        candidate = (self._base_dir / normalized).resolve()
        try:
            candidate.relative_to(self._base_dir)
        except ValueError as exc:
            raise ValidationDomainError(
                f"Artifact path escapes configured root directory: {key!r}",
                code="INVALID_ARTIFACT_KEY",
            ) from exc
        return candidate

    def _write_sync(self, target: Path, data: bytes) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix=f".tmp_{uuid4().hex}_", dir=str(target.parent))
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
            os.replace(tmp_name, target)
        finally:
            if os.path.exists(tmp_name):
                os.remove(tmp_name)

    async def save_bytes(
        self,
        *,
        key: str,
        data: bytes,
        content_type: str = "application/pdf",
    ) -> StoredArtifact:
        """Atomically persist bytes under ``base_dir / key``."""
        validate_pdf_payload(data=data, content_type=content_type)
        target = self._resolve_safe_path(key)
        await asyncio.to_thread(self._write_sync, target, data)
        return StoredArtifact(
            storage_key=key.replace("\\", "/").lstrip("/"),
            content_type=content_type,
            size_bytes=len(data),
            sha256_hex=hashlib.sha256(data).hexdigest(),
        )

    async def read_bytes(self, *, key: str) -> bytes:
        """Read artifact bytes or raise ``ArtifactNotFoundError``."""
        target = self._resolve_safe_path(key)
        if not target.is_file():
            raise ArtifactNotFoundError(
                f"Report artifact not found for key '{key}'",
                code="ARTIFACT_NOT_FOUND",
            )
        return await asyncio.to_thread(target.read_bytes)

    async def exists(self, *, key: str) -> bool:
        """Return True if artifact exists on disk."""
        target = self._resolve_safe_path(key)
        return target.is_file()

    async def delete(self, *, key: str) -> bool:
        """Remove artifact file if present."""
        target = self._resolve_safe_path(key)
        if not target.is_file():
            return False
        await asyncio.to_thread(target.unlink)
        return True

    async def create_signed_url(
        self,
        *,
        key: str,
        expires_seconds: int = 300,
    ) -> str | None:
        """Local storage has no private remote URL."""
        _ = validate_artifact_key(key)
        _ = expires_seconds
        return None

    async def close(self) -> None:
        """Local filesystem storage owns no persistent resources."""
        return None


def create_artifact_storage(
    settings: Settings,
    *,
    http_client: AsyncClient | None = None,
) -> ArtifactStorage:
    """Select local or Supabase Storage consistently for API and worker processes."""
    if settings.artifact_store == "local":
        return LocalArtifactStorage(settings.artifacts_dir)

    if not settings.supabase_url:
        raise ValidationDomainError(
            "TARAVYA_SUPABASE_URL is required for Supabase Storage.",
            code="ARTIFACT_STORAGE_CONFIG_INVALID",
        )
    if settings.supabase_service_role_key is None:
        raise ValidationDomainError(
            "TARAVYA_SUPABASE_SERVICE_ROLE_KEY is required for Supabase Storage.",
            code="ARTIFACT_STORAGE_CONFIG_INVALID",
        )

    from src.services.supabase_storage import SupabaseArtifactStorage

    return SupabaseArtifactStorage(
        base_url=settings.supabase_url,
        service_role_key=settings.supabase_service_role_key.get_secret_value(),
        bucket=settings.artifact_bucket,
        timeout_seconds=settings.supabase_storage_timeout_seconds,
        max_retries=settings.supabase_storage_max_retries,
        max_pdf_bytes=settings.artifact_max_pdf_bytes,
        http_client=http_client,
    )
