"""Engine semantic versioning and canonical chart snapshot version keys."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Final

from src.astro_engine.core.exceptions import InvalidAstroConfigError
from src.astro_engine.core.types import Ayanamsa, HouseSystem, NodeType

ENGINE_VERSION: Final[str] = "1.6.0"
EPHEMERIS_SERIES: Final[str] = "se18_de431_1800_2399"


@dataclass(frozen=True, slots=True)
class ChartVersionKey:
    """Canonical version identifier for cached/persisted chart snapshots.

    Matches the database snapshot versioning rule:
    ``(profile_id, engine_version, ayanamsa, house_system, node_type)``.
    """

    profile_id: str
    engine_version: str
    ayanamsa: Ayanamsa
    house_system: HouseSystem
    node_type: NodeType

    def __post_init__(self) -> None:
        if not self.profile_id.strip():
            raise InvalidAstroConfigError("profile_id must be a non-empty string")
        if not self.engine_version.strip():
            raise InvalidAstroConfigError("engine_version must be a non-empty string")
        if any(sep in self.profile_id for sep in (":", "\n", "\r", " ")):
            raise InvalidAstroConfigError(
                "profile_id must not contain ':', whitespace, or newline characters"
            )

    def as_tuple(self) -> tuple[str, str, str, str, str]:
        """Return the canonical 5-tuple used for DB uniqueness & snapshot checks."""
        return (
            self.profile_id,
            self.engine_version,
            self.ayanamsa.value,
            self.house_system.value,
            self.node_type.value,
        )

    def canonical_key(self) -> str:
        """Return a human-readable, deterministic Redis/snapshot key string."""
        return (
            f"taravya:chart:v1:"
            f"profile={self.profile_id}:"
            f"engine={self.engine_version}:"
            f"ayanamsa={self.ayanamsa.value}:"
            f"houses={self.house_system.value}:"
            f"node={self.node_type.value}"
        )

    def cache_digest(self) -> str:
        """Return a fixed-length SHA-256 hex digest of ``canonical_key()``."""
        return hashlib.sha256(self.canonical_key().encode("utf-8")).hexdigest()


def build_snapshot_version_key(
    *,
    profile_id: str,
    ayanamsa: Ayanamsa,
    house_system: HouseSystem,
    node_type: NodeType,
    engine_version: str = ENGINE_VERSION,
) -> ChartVersionKey:
    """Construct a validated ``ChartVersionKey`` for DB and Redis versioning."""
    return ChartVersionKey(
        profile_id=profile_id,
        engine_version=engine_version,
        ayanamsa=ayanamsa,
        house_system=house_system,
        node_type=node_type,
    )


def canonical_rule_fingerprint(
    namespace: str,
    rules: dict[str, str | bool | float | int],
) -> str:
    """Produce a deterministic SHA-256 fingerprint for explicit calculation rule selections."""
    canonical_pairs = "|".join(f"{k}={rules[k]}" for k in sorted(rules))
    return hashlib.sha256(f"{ENGINE_VERSION}:{namespace}:{canonical_pairs}".encode()).hexdigest()


def canonical_vedic_fingerprint(rules: dict[str, str | bool | float | int]) -> str:
    """Produce a deterministic SHA-256 fingerprint for explicit Vedic rule selections."""
    return canonical_rule_fingerprint("vedic", rules)
