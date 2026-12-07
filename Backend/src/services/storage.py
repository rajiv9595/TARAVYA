"""Pluggable artifact storage abstraction and safe local filesystem backend."""

from __future__ import annotations

import asyncio
import hashlib
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
from uuid import uuid4

from src.core.exceptions import ArtifactNotFoundError, ValidationDomainError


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
        normalized = key.replace("\\", "/").lstrip("/")
        if not normalized or ".." in Path(normalized).parts:
            raise ValidationDomainError(
                f"Invalid artifact storage key: {key!r}",
                code="INVALID_ARTIFACT_KEY",
            )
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
