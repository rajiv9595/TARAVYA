"""Opt-in private Supabase PDF round-trip smoke test; never runs on import.

Run from Backend with explicitly supplied server-side environment variables:
    uv run python scripts/smoke_test_supabase_storage.py --execute --bucket taravya-artifacts

Do not add this script to Render's start command or to CI with production credentials.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import sys
from pathlib import Path
from uuid import uuid4

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from src.core.config import get_settings  # noqa: E402
from src.services.storage import ArtifactStorage, create_artifact_storage  # noqa: E402


def minimal_pdf() -> bytes:
    """Construct a small, valid one-page PDF with correct cross-reference offsets."""
    stream = b"BT /F1 12 Tf 72 720 Td (TARAVYA storage smoke test) Tj ET\n"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length "
        + str(len(stream)).encode("ascii")
        + b" >>\nstream\n"
        + stream
        + b"endstream",
    ]
    pdf = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for index, obj in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf.extend(f"{index} 0 obj\n".encode("ascii"))
        pdf.extend(obj)
        pdf.extend(b"\nendobj\n")
    xref_offset = len(pdf)
    pdf.extend(f"xref\n0 {len(offsets)}\n".encode("ascii"))
    pdf.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        pdf.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    pdf.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF\n".encode("ascii")
    )
    return bytes(pdf)


async def run_smoke(storage: ArtifactStorage) -> None:
    """Round-trip one uniquely named test object and clean up even after failures."""
    key = f"smoke-tests/{uuid4().hex}.pdf"
    payload = minimal_pdf()
    checksum = hashlib.sha256(payload).hexdigest()
    try:
        metadata = await storage.save_bytes(key=key, data=payload, content_type="application/pdf")
        if metadata.sha256_hex != checksum or metadata.storage_key != key:
            raise RuntimeError("Uploaded artifact metadata mismatch")
        if not await storage.exists(key=key):
            raise RuntimeError("Uploaded test object is not visible")
        downloaded = await storage.read_bytes(key=key)
        if hashlib.sha256(downloaded).hexdigest() != checksum:
            raise RuntimeError("PDF checksum mismatch")
    finally:
        # This UUID-only key cannot point at an existing user artifact.
        await storage.delete(key=key)
        if await storage.exists(key=key):
            raise RuntimeError("Smoke-test object cleanup failed")


async def _execute() -> None:
    settings = get_settings()
    if settings.artifact_store != "supabase":
        raise RuntimeError("Refusing test: TARAVYA_ARTIFACT_STORE must be supabase")
    if settings.artifact_bucket != "taravya-artifacts":
        raise RuntimeError("Refusing test: unexpected bucket configuration")
    storage = create_artifact_storage(settings)
    try:
        await run_smoke(storage)
    finally:
        await storage.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Opt-in TARAVYA private Storage smoke test")
    parser.add_argument("--execute", action="store_true", help="Allow remote upload/read/delete")
    parser.add_argument("--bucket", help="Explicit confirmation of the target private bucket")
    args = parser.parse_args()
    if not args.execute or args.bucket != "taravya-artifacts":
        parser.error("No requests made. Supply --execute --bucket taravya-artifacts")
    try:
        asyncio.run(_execute())
    except Exception as exc:
        # Exception types only: upstream exceptions may embed sensitive endpoints.
        print(f"FAIL: {type(exc).__name__}", file=sys.stderr)
        return 1
    print("PASS: upload, exists, read, SHA-256, delete, absence verified")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
