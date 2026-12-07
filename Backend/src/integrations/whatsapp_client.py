"""Resilient async Meta Graph API client for WhatsApp Cloud API template messages."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

import httpx

from src.core.config import Settings
from src.core.exceptions import ExternalServiceError
from src.integrations.circuit_breaker import AsyncCircuitBreaker


@dataclass(frozen=True, slots=True)
class WhatsAppSendResult:
    """Normalized confirmation from Meta Graph WhatsApp template send."""

    message_id: str | None
    recipient: str
    template_name: str
    raw_response: dict[str, Any]


def _parse_retry_after(header_val: str | None, *, fallback: float) -> float:
    if not header_val:
        return fallback
    try:
        parsed = float(header_val.strip())
        if 0.0 < parsed <= 30.0:
            return parsed
    except ValueError:
        pass
    return fallback


class WhatsAppClient:
    """Async Meta WhatsApp Graph API client with timeouts, backoff, and circuit breaker."""

    def __init__(
        self,
        *,
        settings: Settings,
        http_client: httpx.AsyncClient | None = None,
        circuit_breaker: AsyncCircuitBreaker | None = None,
        sleep_fn: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._settings = settings
        self._external_client = http_client
        self._circuit_breaker = circuit_breaker or AsyncCircuitBreaker(
            name="meta_whatsapp_graph",
            failure_threshold=settings.meta_circuit_failure_threshold,
            recovery_timeout_seconds=settings.meta_circuit_recovery_timeout_seconds,
        )
        self._sleep_fn = sleep_fn

    @property
    def circuit_breaker(self) -> AsyncCircuitBreaker:
        """Expose underlying circuit breaker for health checks/tests."""
        return self._circuit_breaker

    def _build_timeout(self) -> httpx.Timeout:
        return httpx.Timeout(
            connect=self._settings.meta_http_connect_timeout_seconds,
            read=self._settings.meta_http_read_timeout_seconds,
            write=self._settings.meta_http_read_timeout_seconds,
            pool=self._settings.meta_http_connect_timeout_seconds,
        )

    async def send_template_message(
        self,
        *,
        to_phone: str,
        template_name: str,
        language_code: str = "en",
        components: list[dict[str, Any]] | None = None,
    ) -> WhatsAppSendResult:
        """Send a WhatsApp Cloud API template message with bounded retries & circuit breaker."""
        token = self._settings.meta_access_token
        phone_id = self._settings.meta_phone_number_id
        if not token or not token.strip() or not phone_id or not phone_id.strip():
            raise ExternalServiceError(
                "Meta WhatsApp API credentials are not configured.",
                code="META_WHATSAPP_UNCONFIGURED",
                status_code=503,
                is_transient=False,
            )

        url = (
            f"{self._settings.meta_graph_api_base_url}/"
            f"{self._settings.meta_api_version}/{phone_id.strip()}/messages"
        )
        headers = {
            "Authorization": f"Bearer {token.strip()}",
            "Content-Type": "application/json",
        }
        template_obj: dict[str, Any] = {
            "name": template_name,
            "language": {"code": language_code},
        }
        if components:
            template_obj["components"] = components

        body: dict[str, Any] = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": to_phone.strip(),
            "type": "template",
            "template": template_obj,
        }

        async def _execute_with_retries() -> WhatsAppSendResult:
            max_attempts = self._settings.meta_retry_max_attempts
            last_exc: ExternalServiceError | None = None

            owns_client = self._external_client is None
            client = self._external_client or httpx.AsyncClient(timeout=self._build_timeout())
            try:
                for attempt in range(1, max_attempts + 1):
                    backoff = min(0.25 * (2 ** (attempt - 1)), 8.0)
                    try:
                        resp = await client.post(url, headers=headers, json=body)
                    except (httpx.TimeoutException, httpx.TransportError) as exc:
                        last_exc = ExternalServiceError(
                            f"Meta Graph API transport failure: {exc}",
                            code="META_GRAPH_TRANSPORT_ERROR",
                            status_code=503,
                            is_transient=True,
                        )
                        if attempt < max_attempts:
                            await self._sleep_fn(backoff)
                            continue
                        raise last_exc from exc

                    if 200 <= resp.status_code < 300:
                        data = resp.json()
                        msgs = data.get("messages") if isinstance(data, dict) else None
                        msg_id = (
                            str(msgs[0]["id"])
                            if isinstance(msgs, list)
                            and msgs
                            and isinstance(msgs[0], dict)
                            and "id" in msgs[0]
                            else None
                        )
                        return WhatsAppSendResult(
                            message_id=msg_id,
                            recipient=to_phone.strip(),
                            template_name=template_name,
                            raw_response=data if isinstance(data, dict) else {"raw": data},
                        )

                    if resp.status_code == 429 or resp.status_code >= 500:
                        retry_delay = _parse_retry_after(
                            resp.headers.get("Retry-After"),
                            fallback=backoff,
                        )
                        last_exc = ExternalServiceError(
                            f"Meta Graph API transient HTTP {resp.status_code}",
                            code="META_GRAPH_TRANSIENT_ERROR",
                            status_code=502 if resp.status_code >= 500 else 429,
                            is_transient=True,
                            details={"upstream_status": resp.status_code},
                        )
                        if attempt < max_attempts:
                            await self._sleep_fn(retry_delay)
                            continue
                        raise last_exc

                    raise ExternalServiceError(
                        f"Meta Graph API rejected request with HTTP {resp.status_code}",
                        code="META_GRAPH_CLIENT_ERROR",
                        status_code=502,
                        is_transient=False,
                        details={"upstream_status": resp.status_code},
                    )
            finally:
                if owns_client:
                    await client.aclose()

            if last_exc is not None:
                raise last_exc
            raise ExternalServiceError("Meta Graph API retry loop exited unexpectedly")

        return await self._circuit_breaker.call(_execute_with_retries)
