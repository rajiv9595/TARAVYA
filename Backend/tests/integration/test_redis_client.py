"""Redis 7 async client health and lifecycle integration tests."""

from __future__ import annotations

from uuid import uuid4

import pytest
from src.core.config import Settings
from src.core.redis import check_redis_health, close_redis_client, create_redis_client


@pytest.mark.integration
async def test_redis_health_and_roundtrip(integration_settings: Settings) -> None:
    """Verify live Redis PING and bounded key set/get/delete."""
    client = create_redis_client(integration_settings)
    key = f"taravya:test:m1:{uuid4().hex}"
    try:
        assert await check_redis_health(client) is True
        await client.set(key, "ok", ex=30)
        assert await client.get(key) == "ok"
        await client.delete(key)
    finally:
        await close_redis_client(client)
