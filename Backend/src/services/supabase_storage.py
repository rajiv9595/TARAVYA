"""Supabase Storage implementation for private TARAVYA PDF artifacts."""

from __future__ import annotations

import asyncio
import hashlib
import re
from typing import Any
from urllib.parse import quote, urlparse

import httpx

from src.core.exceptions import (
    ArtifactNotFoundError,
    ExternalServiceError,
    ValidationDomainError,
)
from src.services.storage import (
    DEFAULT_MAX_PDF_BYTES,
    PDF_MIME_TYPE,
    StoredArtifact,
    validate_artifact_key,
    validate_pdf_payload,
)

_BUCKET_RE = re.compile(r"^[A-Za-z0-9_-]{1,63}$")


class SupabaseArtifactStorage:
    """Private Supabase Storage adapter using server-side service credentials."""

    def __init__(
        self,
        *,
        base_url: str,
        service_role_key: str,
        bucket: str,
        timeout_seconds: float = 10.0,
        max_retries: int = 3,
        max_pdf_bytes: int = DEFAULT_MAX_PDF_BYTES,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        normalized_url = base_url.strip().rstrip("/")
        if not normalized_url.startswith(("http://", "https://")):
            raise ValidationDomainError(
                "Supabase URL must begin with http:// or https://.",
                code="ARTIFACT_STORAGE_CONFIG_INVALID",
            )
        parsed_url = urlparse(normalized_url)
        if parsed_url.username or parsed_url.password or parsed_url.query or parsed_url.fragment:
            raise ValidationDomainError(
                "Supabase URL must not contain credentials, query parameters, or fragments.",
                code="ARTIFACT_STORAGE_CONFIG_INVALID",
            )
        if not service_role_key.strip():
            raise ValidationDomainError(
                "Supabase service credential must not be empty.",
                code="ARTIFACT_STORAGE_CONFIG_INVALID",
            )
        if not _BUCKET_RE.fullmatch(bucket):
            raise ValidationDomainError(
                "Supabase bucket name is invalid.",
                code="ARTIFACT_STORAGE_CONFIG_INVALID",
            )

        self._base_url = normalized_url
        self._service_role_key = service_role_key
        self._bucket = bucket
        self._max_retries = max_retries
        self._max_pdf_bytes = max_pdf_bytes
        self._client = http_client or httpx.AsyncClient(
            timeout=httpx.Timeout(timeout_seconds),
            follow_redirects=False,
        )
        self._owns_client = http_client is None

    def _headers(self, *, content_type: str | None = None) -> dict[str, str]:
        headers = {
            "Authorization": f"Bearer {self._service_role_key}",
            "apikey": self._service_role_key,
        }
        if content_type is not None:
            headers["Content-Type"] = content_type
        return headers

    def _object_url(self, key: str) -> str:
        normalized = validate_artifact_key(key)
        encoded = "/".join(quote(segment, safe="") for segment in normalized.split("/"))
        return f"{self._base_url}/storage/v1/object/{quote(self._bucket, safe='')}/{encoded}"

    async def _request(
        self,
        method: str,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        content: bytes | None = None,
        json: dict[str, Any] | None = None,
    ) -> httpx.Response:
        for attempt in range(self._max_retries + 1):
            try:
                response = await self._client.request(
                    method,
                    url,
                    headers=headers,
                    content=content,
                    json=json,
                    follow_redirects=False,
                )
            except (httpx.TimeoutException, httpx.RequestError) as exc:
                if attempt < self._max_retries:
                    await asyncio.sleep(0.1 * (2**attempt))
                    continue
                raise ExternalServiceError(
                    "Supabase Storage request timed out or failed.",
                    code="ARTIFACT_STORAGE_NETWORK_ERROR",
                    status_code=502,
                    is_transient=True,
                ) from exc

            if response.status_code in (408, 429) or response.status_code >= 500:
                if attempt < self._max_retries:
                    await asyncio.sleep(0.1 * (2**attempt))
                    continue
                raise ExternalServiceError(
                    "Supabase Storage returned a transient upstream error.",
                    code="ARTIFACT_STORAGE_UPSTREAM_ERROR",
                    status_code=502,
                    is_transient=True,
                    details={"status": response.status_code},
                )

            if response.status_code in (401, 403):
                raise ExternalServiceError(
                    "Supabase Storage rejected the server credential.",
                    code="ARTIFACT_STORAGE_PERMISSION_DENIED",
                    status_code=502,
                    is_transient=False,
                )
            return response

        raise ExternalServiceError(
            "Supabase Storage request exhausted retries.",
            code="ARTIFACT_STORAGE_NETWORK_ERROR",
            status_code=502,
            is_transient=True,
        )

    async def save_bytes(
        self,
        *,
        key: str,
        data: bytes,
        content_type: str = PDF_MIME_TYPE,
    ) -> StoredArtifact:
        """Upload a private PDF without overwriting an existing object."""
        validate_pdf_payload(
            data=data,
            content_type=content_type,
            max_pdf_bytes=self._max_pdf_bytes,
        )
        normalized = validate_artifact_key(key)
        headers = self._headers(content_type=content_type)
        headers["x-upsert"] = "false"
        response = await self._request(
            "POST",
            self._object_url(normalized),
            headers=headers,
            content=data,
        )
        if response.status_code not in (200, 201):
            if response.status_code in (400, 413):
                raise ExternalServiceError(
                    "Supabase Storage rejected the artifact upload.",
                    code="ARTIFACT_STORAGE_REJECTED",
                    status_code=409 if response.status_code == 400 else 422,
                    is_transient=False,
                    details={"status": response.status_code},
                )
            raise ExternalServiceError(
                "Supabase Storage did not confirm the PDF upload.",
                code="ARTIFACT_STORAGE_UPLOAD_FAILED",
                status_code=502,
                is_transient=response.status_code >= 500,
                details={"status": response.status_code},
            )
        return StoredArtifact(
            storage_key=normalized,
            content_type=content_type,
            size_bytes=len(data),
            sha256_hex=hashlib.sha256(data).hexdigest(),
        )

    async def read_bytes(self, *, key: str) -> bytes:
        """Download private PDF bytes through a server-side credential."""
        normalized = validate_artifact_key(key)
        response = await self._request(
            "GET",
            self._object_url(normalized),
            headers=self._headers(),
        )
        if response.status_code == 404:
            raise ArtifactNotFoundError(
                "Report artifact not found in Supabase Storage.",
                code="ARTIFACT_NOT_FOUND",
            )
        if response.status_code != 200:
            raise ExternalServiceError(
                "Supabase Storage did not return the PDF.",
                code="ARTIFACT_STORAGE_READ_FAILED",
                status_code=502,
                is_transient=response.status_code >= 500,
                details={"status": response.status_code},
            )
        content_type = response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        if content_type and content_type != PDF_MIME_TYPE:
            raise ValidationDomainError(
                "Downloaded object is not application/pdf.",
                code="INVALID_ARTIFACT_MIME",
            )
        if len(response.content) > self._max_pdf_bytes:
            raise ValidationDomainError(
                "Downloaded PDF exceeds the configured maximum size.",
                code="ARTIFACT_TOO_LARGE",
            )
        return response.content

    async def exists(self, *, key: str) -> bool:
        """Check private object existence without exposing an object URL."""
        normalized = validate_artifact_key(key)
        response = await self._request(
            "HEAD",
            self._object_url(normalized),
            headers=self._headers(),
        )
        if response.status_code == 404:
            return False
        if response.status_code == 400:
            return False
        if response.status_code == 405:
            get_response = await self._request(
                "GET",
                self._object_url(normalized),
                headers={**self._headers(), "Range": "bytes=0-0"},
            )
            return get_response.status_code in (200, 206)
        return 200 <= response.status_code < 300

    async def delete(self, *, key: str) -> bool:
        """Delete a private object and report whether it existed."""
        normalized = validate_artifact_key(key)
        response = await self._request(
            "DELETE",
            f"{self._base_url}/storage/v1/object/{quote(self._bucket, safe='')}",
            headers=self._headers(),
            json={"prefixes": [normalized]},
        )
        if response.status_code == 404:
            return False
        if response.status_code not in (200, 204):
            raise ExternalServiceError(
                "Supabase Storage did not confirm object deletion.",
                code="ARTIFACT_STORAGE_DELETE_FAILED",
                status_code=502,
                is_transient=response.status_code >= 500,
                details={"status": response.status_code},
            )
        if response.status_code == 204:
            return True
        try:
            deleted = response.json()
        except ValueError:
            return False
        if not isinstance(deleted, list):
            return False
        for item in deleted:
            if isinstance(item, dict):
                name = item.get("name")
                if isinstance(name, str) and (
                    name == normalized
                    or name.endswith(f"/{normalized}")
                    or name == normalized.rsplit("/", 1)[-1]
                ):
                    return True
        return False

    async def create_signed_url(
        self,
        *,
        key: str,
        expires_seconds: int = 300,
    ) -> str | None:
        """Create a short-lived private Supabase signed download URL."""
        normalized = validate_artifact_key(key)
        if expires_seconds < 30 or expires_seconds > 3600:
            raise ValidationDomainError(
                "Signed URL lifetime must be between 30 and 3600 seconds.",
                code="INVALID_SIGNED_URL_TTL",
            )
        response = await self._request(
            "POST",
            f"{self._base_url}/storage/v1/object/sign/{quote(self._bucket, safe='')}/{'/'.join(quote(segment, safe='') for segment in normalized.split('/'))}",
            headers=self._headers(content_type="application/json"),
            json={"expiresIn": expires_seconds},
        )
        if response.status_code != 200:
            raise ExternalServiceError(
                "Supabase Storage could not create a private signed URL.",
                code="ARTIFACT_SIGNED_URL_FAILED",
                status_code=502,
                is_transient=response.status_code >= 500,
            )
        try:
            body = response.json()
        except ValueError as exc:
            raise ExternalServiceError(
                "Supabase Storage returned an invalid signed URL response.",
                code="ARTIFACT_SIGNED_URL_FAILED",
                status_code=502,
                is_transient=False,
            ) from exc

        signed_url = body.get("signedURL") or body.get("signedUrl")
        if not isinstance(signed_url, str) or not signed_url:
            signed_urls = body.get("signedURLs") or body.get("signed_urls")
            if isinstance(signed_urls, list) and signed_urls:
                signed_url = signed_urls[0]
        if not isinstance(signed_url, str) or not signed_url:
            raise ExternalServiceError(
                "Supabase Storage returned no signed URL.",
                code="ARTIFACT_SIGNED_URL_FAILED",
                status_code=502,
                is_transient=False,
            )
        if signed_url.startswith("/"):
            return f"{self._base_url}{signed_url}"
        if signed_url.startswith(("http://", "https://")):
            return signed_url
        raise ExternalServiceError(
            "Supabase Storage returned an invalid signed URL.",
            code="ARTIFACT_SIGNED_URL_FAILED",
            status_code=502,
            is_transient=False,
        )

    async def close(self) -> None:
        """Close only an HTTP client owned by this adapter."""
        if self._owns_client:
            await self._client.aclose()
