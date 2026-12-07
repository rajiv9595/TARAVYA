"""Lightweight async Circuit Breaker (CLOSED -> OPEN -> HALF_OPEN)."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from enum import StrEnum
from typing import TypeVar

from src.core.exceptions import CircuitBreakerOpenError, ExternalServiceError

T = TypeVar("T")


class CircuitState(StrEnum):
    """Explicit operational states for ``AsyncCircuitBreaker``."""

    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class AsyncCircuitBreaker:
    """Asyncio-safe circuit breaker isolating downstream outages cleanly."""

    def __init__(
        self,
        *,
        name: str = "external_service",
        failure_threshold: int = 5,
        recovery_timeout_seconds: float = 30.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if failure_threshold < 1:
            raise ValueError("failure_threshold must be >= 1")
        if recovery_timeout_seconds <= 0.0:
            raise ValueError("recovery_timeout_seconds must be > 0.0")

        self.name = name
        self._failure_threshold = failure_threshold
        self._recovery_timeout_seconds = recovery_timeout_seconds
        self._clock = clock
        self._lock = asyncio.Lock()
        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._opened_at: float | None = None
        self._half_open_probe_in_flight = False

    @property
    def state(self) -> CircuitState:
        """Current circuit breaker state (transitions OPEN -> HALF_OPEN when elapsed)."""
        if (
            self._state == CircuitState.OPEN
            and self._opened_at is not None
            and (self._clock() - self._opened_at) >= self._recovery_timeout_seconds
        ):
            return CircuitState.HALF_OPEN
        return self._state

    @property
    def failure_count(self) -> int:
        """Current consecutive transient failure counter."""
        return self._failure_count

    async def _before_call(self) -> bool:
        """Return True if this invocation is a HALF_OPEN recovery probe."""
        async with self._lock:
            now = self._clock()
            if self._state == CircuitState.OPEN:
                if (
                    self._opened_at is not None
                    and (now - self._opened_at) >= self._recovery_timeout_seconds
                ):
                    self._state = CircuitState.HALF_OPEN
                    self._half_open_probe_in_flight = True
                    return True
                raise CircuitBreakerOpenError(
                    f"Circuit breaker '{self.name}' is OPEN",
                    details={"circuit": self.name},
                )

            if self._state == CircuitState.HALF_OPEN:
                if self._half_open_probe_in_flight:
                    raise CircuitBreakerOpenError(
                        f"Circuit breaker '{self.name}' HALF_OPEN probe already in progress",
                        details={"circuit": self.name},
                    )
                self._half_open_probe_in_flight = True
                return True

            return False

    async def _on_success(self) -> None:
        async with self._lock:
            self._state = CircuitState.CLOSED
            self._failure_count = 0
            self._opened_at = None
            self._half_open_probe_in_flight = False

    async def _on_failure(self, *, is_transient: bool, was_probe: bool) -> None:
        async with self._lock:
            if was_probe:
                self._half_open_probe_in_flight = False

            if not is_transient:
                # Non-transient 4xx business error proves downstream endpoint is reachable.
                if was_probe:
                    self._state = CircuitState.CLOSED
                    self._failure_count = 0
                    self._opened_at = None
                return

            if was_probe or self._state == CircuitState.HALF_OPEN:
                self._state = CircuitState.OPEN
                self._opened_at = self._clock()
                self._failure_count = self._failure_threshold
                return

            self._failure_count += 1
            if self._failure_count >= self._failure_threshold:
                self._state = CircuitState.OPEN
                self._opened_at = self._clock()

    async def call(self, fn: Callable[[], Awaitable[T]]) -> T:
        """Execute ``fn()`` protected by the circuit breaker."""
        was_probe = await self._before_call()
        try:
            result = await fn()
        except ExternalServiceError as exc:
            await self._on_failure(is_transient=exc.is_transient, was_probe=was_probe)
            raise
        except Exception:
            await self._on_failure(is_transient=True, was_probe=was_probe)
            raise

        await self._on_success()
        return result
