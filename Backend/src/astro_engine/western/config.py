"""Explicit Western Tropical astrology configuration contracts."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from src.astro_engine.core.exceptions import InvalidAstroConfigError
from src.astro_engine.core.types import HouseSystem, NodeType
from src.astro_engine.core.versioning import canonical_rule_fingerprint


class WesternAspectType(StrEnum):
    """Supported Western Ptolemaic major and minor harmonic aspects."""

    CONJUNCTION = "conjunction"
    SEXTILE = "sextile"
    SQUARE = "square"
    TRINE = "trine"
    OPPOSITION = "opposition"
    SEMI_SEXTILE = "semi_sextile"
    SEMI_SQUARE = "semi_square"
    SESQUIQUADRATE = "sesquiquadrate"
    QUINCUNX = "quincunx"

    @property
    def exact_angle_deg(self) -> float:
        """Exact geometric separation angle in degrees."""
        return _ASPECT_ANGLES[self]

    @property
    def is_major(self) -> bool:
        """Return True for the 5 Ptolemaic major aspects."""
        return self in _MAJOR_ASPECTS


_ASPECT_ANGLES: Final[dict[WesternAspectType, float]] = {
    WesternAspectType.CONJUNCTION: 0.0,
    WesternAspectType.SEXTILE: 60.0,
    WesternAspectType.SQUARE: 90.0,
    WesternAspectType.TRINE: 120.0,
    WesternAspectType.OPPOSITION: 180.0,
    WesternAspectType.SEMI_SEXTILE: 30.0,
    WesternAspectType.SEMI_SQUARE: 45.0,
    WesternAspectType.SESQUIQUADRATE: 135.0,
    WesternAspectType.QUINCUNX: 150.0,
}

_MAJOR_ASPECTS: Final[frozenset[WesternAspectType]] = frozenset(
    {
        WesternAspectType.CONJUNCTION,
        WesternAspectType.SEXTILE,
        WesternAspectType.SQUARE,
        WesternAspectType.TRINE,
        WesternAspectType.OPPOSITION,
    }
)

DEFAULT_WESTERN_ASPECT_ORBS: Final[MappingProxyType[WesternAspectType, float]] = MappingProxyType(
    {
        WesternAspectType.CONJUNCTION: 8.0,
        WesternAspectType.OPPOSITION: 8.0,
        WesternAspectType.TRINE: 8.0,
        WesternAspectType.SQUARE: 7.0,
        WesternAspectType.SEXTILE: 6.0,
        WesternAspectType.QUINCUNX: 3.0,
        WesternAspectType.SEMI_SQUARE: 2.0,
        WesternAspectType.SESQUIQUADRATE: 2.0,
        WesternAspectType.SEMI_SEXTILE: 2.0,
    }
)


@dataclass(frozen=True, slots=True)
class WesternConfig:
    """Explicit Western Tropical chart calculation configuration."""

    house_system: HouseSystem
    node_type: NodeType
    include_minor_aspects: bool
    include_chiron: bool
    include_lunar_nodes: bool
    include_angles_in_aspects: bool
    aspect_orbs: dict[WesternAspectType, float]

    def __post_init__(self) -> None:
        for aspect_type, orb in self.aspect_orbs.items():
            if orb <= 0.0 or orb > 15.0:
                raise InvalidAstroConfigError(
                    f"Aspect orb for {aspect_type.value} must be in (0, 15], got {orb}"
                )

    @classmethod
    def tropical_reference(
        cls,
        *,
        house_system: HouseSystem = HouseSystem.PLACIDUS,
        node_type: NodeType = NodeType.TRUE,
        include_minor_aspects: bool = False,
        include_chiron: bool = True,
        include_lunar_nodes: bool = True,
        include_angles_in_aspects: bool = True,
    ) -> WesternConfig:
        """Return explicit Western Tropical reference preset."""
        return cls(
            house_system=house_system,
            node_type=node_type,
            include_minor_aspects=include_minor_aspects,
            include_chiron=include_chiron,
            include_lunar_nodes=include_lunar_nodes,
            include_angles_in_aspects=include_angles_in_aspects,
            aspect_orbs=dict(DEFAULT_WESTERN_ASPECT_ORBS),
        )

    def fingerprint(self) -> str:
        """Return deterministic SHA-256 fingerprint of all Western settings."""
        orbs_str = ",".join(
            f"{k.value}:{self.aspect_orbs[k]}"
            for k in sorted(self.aspect_orbs, key=lambda a: a.value)
        )
        return canonical_rule_fingerprint(
            "western",
            {
                "house_system": self.house_system.value,
                "node_type": self.node_type.value,
                "minor": self.include_minor_aspects,
                "chiron": self.include_chiron,
                "nodes": self.include_lunar_nodes,
                "angles": self.include_angles_in_aspects,
                "orbs": orbs_str,
            },
        )
