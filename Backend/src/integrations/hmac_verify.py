"""Constant-time Meta webhook ``X-Hub-Signature-256`` verification."""

from __future__ import annotations

import re

from src.core.exceptions import WebhookAuthError
from src.core.security import verify_hmac_sha256

_SHA256_HEADER_RE = re.compile(r"^sha256=([0-9a-fA-F]{64})$")


def verify_meta_signature(
    *,
    raw_body: bytes,
    signature_header: str | None,
    app_secret: str | None,
) -> None:
    """Verify Meta's ``X-Hub-Signature-256`` header against raw unparsed request bytes.

    Status codes enforced:
      - ``503`` if ``TARAVYA_META_APP_SECRET`` is unconfigured.
      - ``401`` if header is missing or malformed (must match ``sha256=<64 hex>``).
      - ``403`` if HMAC-SHA256 digest does not match in constant time.
    """
    if app_secret is None or not app_secret.strip():
        raise WebhookAuthError(
            "Meta webhook app secret is not configured.",
            status_code=503,
            code="META_APP_SECRET_UNCONFIGURED",
        )

    if signature_header is None or not signature_header.strip():
        raise WebhookAuthError(
            "Missing X-Hub-Signature-256 header.",
            status_code=401,
            code="MISSING_WEBHOOK_SIGNATURE",
        )

    match = _SHA256_HEADER_RE.match(signature_header.strip())
    if match is None:
        raise WebhookAuthError(
            "Malformed X-Hub-Signature-256 header; expected 'sha256=<64-char hex>'.",
            status_code=401,
            code="MALFORMED_WEBHOOK_SIGNATURE",
        )

    expected_hex = match.group(1)
    if not verify_hmac_sha256(app_secret.encode("utf-8"), raw_body, expected_hex):
        raise WebhookAuthError(
            "Invalid X-Hub-Signature-256 digest.",
            status_code=403,
            code="INVALID_WEBHOOK_SIGNATURE",
        )
