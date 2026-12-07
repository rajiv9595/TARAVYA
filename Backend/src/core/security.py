"""Cryptographic signature primitives (constant-time HMAC-SHA256)."""

from __future__ import annotations

import hashlib
import hmac

from src.core.exceptions import SecurityError


def compute_hmac_sha256_hex(secret: bytes, payload: bytes) -> str:
    """Return lowercase hexadecimal HMAC-SHA256 digest."""
    if not secret:
        raise SecurityError("HMAC secret must not be empty", code="EMPTY_HMAC_SECRET")
    return hmac.new(secret, payload, hashlib.sha256).hexdigest()


def verify_hmac_sha256(secret: bytes, payload: bytes, expected_hex: str) -> bool:
    """Verify HMAC-SHA256 digest in constant time."""
    if not expected_hex:
        return False
    computed = compute_hmac_sha256_hex(secret, payload)
    return hmac.compare_digest(computed, expected_hex.lower())
