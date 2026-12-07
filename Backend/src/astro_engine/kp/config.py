"""Explicit Krishnamurti Paddhati (KP) configuration contracts."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from src.astro_engine.core.exceptions import InvalidAstroConfigError
from src.astro_engine.core.types import Ayanamsa, NodeType, SunriseConvention
from src.astro_engine.core.versioning import canonical_rule_fingerprint


class KPNodeAgentRule(StrEnum):
    """How Rahu and Ketu act as planetary agents in KP Significators."""

    ALL_FOUR_LEVELS = "all_four_levels"
    CONJUNCT_STAR_SIGN = "conjunct_star_sign"
    DISPOSITOR_ONLY = "dispositor_only"


@dataclass(frozen=True, slots=True)
class KPConfig:
    """Explicit KP calculation settings (zero hidden defaults inside math functions)."""

    ayanamsa: Ayanamsa
    node_type: NodeType
    node_agent_rule: KPNodeAgentRule
    sunrise_convention: SunriseConvention
    node_conjunction_orb_deg: float = 10.0 / 3.0  # 3 deg 20 min

    def __post_init__(self) -> None:
        if not self.ayanamsa.is_sidereal:
            raise InvalidAstroConfigError("KP calculations require a sidereal ayanamsa")
        if self.node_conjunction_orb_deg <= 0.0 or self.node_conjunction_orb_deg > 30.0:
            raise InvalidAstroConfigError(
                f"node_conjunction_orb_deg must be in (0, 30], got {self.node_conjunction_orb_deg}"
            )

    @classmethod
    def kp_reference(
        cls,
        *,
        ayanamsa: Ayanamsa = Ayanamsa.KRISHNAMURTI,
        node_type: NodeType = NodeType.MEAN,
    ) -> KPConfig:
        """Return the locked Milestone 2B KP reference preset."""
        return cls(
            ayanamsa=ayanamsa,
            node_type=node_type,
            node_agent_rule=KPNodeAgentRule.ALL_FOUR_LEVELS,
            sunrise_convention=SunriseConvention.HINDU_GEOMETRIC,
            node_conjunction_orb_deg=10.0 / 3.0,
        )

    def fingerprint(self) -> str:
        """Return deterministic SHA-256 fingerprint of all KP rule choices."""
        return canonical_rule_fingerprint(
            "kp",
            {
                "ayanamsa": self.ayanamsa.value,
                "node_type": self.node_type.value,
                "node_agent_rule": self.node_agent_rule.value,
                "sunrise_convention": self.sunrise_convention.value,
                "node_orb": round(self.node_conjunction_orb_deg, 6),
            },
        )
