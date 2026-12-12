"""Unit tests for the private Supabase artifact-storage adapter."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from pydantic import ValidationError
from src.core.config import Settings
from src.core.exceptions import ArtifactNotFoundError, ExternalServiceError, ValidationDomainError
from src.services.storage import LocalArtifactStorage, create_artifact_storage
from src.services.supabase_storage import SupabaseArtifactStorage

PDF_BYTES = b"%PDF-1.7\nTARAVYA TEST\n%%EOF"


def _storage(
    handler: Callable[[httpx.Request], Any],
) -> SupabaseArtifactStorage:
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return SupabaseArtifactStorage(
        base_url="https://project.supabase.co",
        service_role_key="test-server-secret",
        bucket="taravya-artifacts",
        max_retries=0,
        http_client=client,
    )


@pytest.mark.unit
async def test_supabase_upload_download_exists_delete_signed_url() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST" and "/sign/" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "signedURL": "/storage/v1/object/sign/taravya-artifacts/reports/a.pdf?token=x"
                },
            )
        if request.method == "POST":
            return httpx.Response(201, json={"Key": "taravya-artifacts/reports/a.pdf"})
        if request.method == "GET":
            return httpx.Response(200, content=PDF_BYTES)
        if request.method == "HEAD":
            return httpx.Response(200)
        if request.method == "DELETE":
            return httpx.Response(200, json=[{"name": "reports/a.pdf"}])
        return httpx.Response(405)

    storage = _storage(handler)
    uploaded = await storage.save_bytes(
        key="reports/a.pdf",
        data=PDF_BYTES,
        content_type="application/pdf",
    )
    assert uploaded.storage_key == "reports/a.pdf"
    assert uploaded.size_bytes == len(PDF_BYTES)
    assert len(uploaded.sha256_hex) == 64
    assert await storage.read_bytes(key="reports/a.pdf") == PDF_BYTES
    assert await storage.exists(key="reports/a.pdf") is True
    assert await storage.delete(key="reports/a.pdf") is True
    signed = await storage.create_signed_url(key="reports/a.pdf", expires_seconds=300)
    assert signed is not None
    assert signed.startswith("https://project.supabase.co/")


@pytest.mark.unit
async def test_supabase_missing_object_and_delete_missing() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(404)
        if request.method == "HEAD":
            return httpx.Response(404)
        if request.method == "DELETE":
            return httpx.Response(404)
        return httpx.Response(405)

    storage = _storage(handler)
    with pytest.raises(ArtifactNotFoundError):
        await storage.read_bytes(key="reports/missing.pdf")
    assert await storage.exists(key="reports/missing.pdf") is False
    assert await storage.delete(key="reports/missing.pdf") is False


@pytest.mark.unit
async def test_supabase_redirect_is_not_followed() -> None:
    requested_urls: list[str] = []

    async def redirect_handler(request: httpx.Request) -> httpx.Response:
        requested_urls.append(str(request.url))
        return httpx.Response(
            302,
            headers={"Location": "https://untrusted.example/collect"},
        )

    storage = _storage(redirect_handler)
    with pytest.raises(ExternalServiceError):
        await storage.save_bytes(key="reports/a.pdf", data=PDF_BYTES)
    assert len(requested_urls) == 1
    assert requested_urls[0].startswith("https://project.supabase.co/")


@pytest.mark.unit
async def test_supabase_upload_and_permission_failures() -> None:
    async def upload_fail(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500)

    storage = _storage(upload_fail)
    with pytest.raises(ExternalServiceError) as exc:
        await storage.save_bytes(key="reports/a.pdf", data=PDF_BYTES)
    assert exc.value.code == "ARTIFACT_STORAGE_UPSTREAM_ERROR"

    async def forbidden(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403)

    forbidden_storage = _storage(forbidden)
    with pytest.raises(ExternalServiceError) as exc:
        await forbidden_storage.save_bytes(key="reports/a.pdf", data=PDF_BYTES)
    assert exc.value.code == "ARTIFACT_STORAGE_PERMISSION_DENIED"


@pytest.mark.unit
async def test_separate_worker_and_web_adapter_instances_share_object_store() -> None:
    objects: dict[str, bytes] = {}

    async def handler(request: httpx.Request) -> httpx.Response:
        object_key = str(request.url).rsplit("/taravya-artifacts/", 1)[-1]
        if request.method == "POST" and "/object/sign/" not in str(request.url):
            objects[object_key] = request.content
            return httpx.Response(201)
        if request.method == "HEAD":
            return httpx.Response(200 if object_key in objects else 404)
        if request.method == "GET":
            if object_key not in objects:
                return httpx.Response(404)
            return httpx.Response(200, content=objects[object_key])
        if request.method == "DELETE":
            objects.clear()
            return httpx.Response(204)
        return httpx.Response(405)

    worker_storage = _storage(handler)
    web_storage = _storage(handler)

    await worker_storage.save_bytes(
        key="kundli/profile-a/job-a.pdf",
        data=PDF_BYTES,
    )
    assert await web_storage.exists(key="kundli/profile-a/job-a.pdf") is True
    assert await web_storage.read_bytes(key="kundli/profile-a/job-a.pdf") == PDF_BYTES
    assert await web_storage.delete(key="kundli/profile-a/job-a.pdf") is True


@pytest.mark.unit
async def test_supabase_rejects_invalid_payload_path_and_timeout() -> None:
    async def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.TimeoutException("timeout", request=request)

    storage = _storage(timeout_handler)
    with pytest.raises(ExternalServiceError) as exc:
        await storage.read_bytes(key="reports/a.pdf")
    assert exc.value.code == "ARTIFACT_STORAGE_NETWORK_ERROR"

    with pytest.raises(ValidationDomainError):
        await storage.save_bytes(key="../reports/a.pdf", data=PDF_BYTES)
    with pytest.raises(ValidationDomainError):
        await storage.save_bytes(key="/reports/a.pdf", data=PDF_BYTES)
    with pytest.raises(ValidationDomainError):
        await storage.save_bytes(key="C:/reports/a.pdf", data=PDF_BYTES)
    with pytest.raises(ValidationDomainError):
        await storage.save_bytes(key="reports//a.pdf", data=PDF_BYTES)
    with pytest.raises(ValidationDomainError):
        await storage.save_bytes(key="reports/\x00a.pdf", data=PDF_BYTES)
    with pytest.raises(ValidationDomainError):
        await storage.save_bytes(key="reports/a.pdf", data=PDF_BYTES, content_type="text/plain")
    with pytest.raises(ValidationDomainError):
        await storage.save_bytes(
            key="reports/large.pdf",
            data=b"x" * (10 * 1024 * 1024 + 1),
        )


@pytest.mark.unit
def test_artifact_storage_factory_local_and_supabase(tmp_path: Path) -> None:
    local_settings = Settings(
        env="test",
        database_url="postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/test",
        redis_url="redis://127.0.0.1:6379/0",
        jwt_secret_key="test-only-secret-at-least-32-characters",
        artifacts_dir=tmp_path,
        artifact_store="local",
    )
    assert isinstance(create_artifact_storage(local_settings), LocalArtifactStorage)

    production_local_settings = Settings(
        env="production",
        database_url="postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/test",
        redis_url="redis://127.0.0.1:6379/0",
        jwt_secret_key="test-only-production-secret-at-least-32-characters",
        artifacts_dir=tmp_path,
        artifact_store="local",
    )
    assert isinstance(
        create_artifact_storage(production_local_settings),
        LocalArtifactStorage,
    )

    supabase_settings = Settings(
        env="test",
        database_url="postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/test",
        redis_url="redis://127.0.0.1:6379/0",
        jwt_secret_key="test-only-secret-at-least-32-characters",
        artifact_store="supabase",
        supabase_url="https://project.supabase.co",
        supabase_service_role_key="test-server-secret",
        artifact_bucket="taravya-artifacts",
    )
    assert isinstance(create_artifact_storage(supabase_settings), SupabaseArtifactStorage)

    with pytest.raises(ValidationError):
        Settings(
            env="test",
            database_url="postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/test",
            redis_url="redis://127.0.0.1:6379/0",
            artifact_store="supabase",
            supabase_url="https://project.supabase.co",
            artifact_bucket="taravya-artifacts",
        )
