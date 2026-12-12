"""Offline coverage for the opt-in Supabase Storage smoke utility."""

from __future__ import annotations

import hashlib
from io import BytesIO

import pytest
from pypdf import PdfReader
from src.services.storage import StoredArtifact

from scripts.smoke_test_supabase_storage import minimal_pdf, run_smoke


class FakeStorage:
    def __init__(self, *, corrupt: bool = False) -> None:
        self.objects: dict[str, bytes] = {}
        self.corrupt = corrupt
        self.saved_key: str | None = None

    async def save_bytes(
        self, *, key: str, data: bytes, content_type: str = "application/pdf"
    ) -> StoredArtifact:
        assert key.startswith("smoke-tests/")
        assert key.endswith(".pdf")
        assert content_type == "application/pdf"
        self.saved_key = key
        self.objects[key] = data
        return StoredArtifact(
            storage_key=key,
            content_type=content_type,
            size_bytes=len(data),
            sha256_hex=hashlib.sha256(data).hexdigest(),
        )

    async def read_bytes(self, *, key: str) -> bytes:
        data = self.objects[key]
        return b"corrupted content" if self.corrupt else data

    async def exists(self, *, key: str) -> bool:
        return key in self.objects

    async def delete(self, *, key: str) -> bool:
        return self.objects.pop(key, None) is not None

    async def create_signed_url(
        self, *, key: str, expires_seconds: int = 300
    ) -> str | None:
        _ = (key, expires_seconds)
        return None

    async def close(self) -> None:
        return None


@pytest.mark.unit
def test_generated_smoke_pdf_is_valid() -> None:
    pdf = minimal_pdf()
    assert pdf.startswith(b"%PDF-")
    reader = PdfReader(BytesIO(pdf))
    assert len(reader.pages) == 1
    assert "TARAVYA storage smoke test" in (reader.pages[0].extract_text() or "")


@pytest.mark.unit
async def test_smoke_round_trip_cleans_up() -> None:
    store = FakeStorage()
    await run_smoke(store)
    assert store.saved_key is not None
    assert store.objects == {}


@pytest.mark.unit
async def test_smoke_cleans_up_after_checksum_failure() -> None:
    store = FakeStorage(corrupt=True)
    with pytest.raises(RuntimeError, match="checksum mismatch"):
        await run_smoke(store)
    assert store.saved_key is not None
    assert store.objects == {}
