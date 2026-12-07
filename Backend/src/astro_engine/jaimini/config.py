"""Explicit Jaimini Sutras calculation configuration contracts."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from src.astro_engine.core.exceptions import InvalidAstroConfigError
from src.astro_engine.core.types import Ayanamsa, NodeType
from src.astro_engine.core.versioning import canonical_rule_fingerprint
from src.astro_engine.vedic.config import DashaYearLength


class CharaKarakaScheme(StrEnum):
    """7-planet vs 8-planet (with Rahu inverse degree) Chara Karaka scheme."""

    SEVEN_KARAKA = "seven_karaka"
    EIGHT_KARAKA_WITH_RAHU = "eight_karaka_with_rahu"


class DualLordRule(StrEnum):
    """How Scorpio (Mars/Ketu) and Aquarius (Saturn/Rahu) co-lordship is resolved."""

    JAIMINI_SUTRA_STRONGER = "jaimini_sutra_stronger"
    MARS_SATURN_ONLY = "mars_saturn_only"


class ArudhaExceptionRule(StrEnum):
    """1st/7th Arudha Pada exception rule."""

    TENTH_FROM_BASE = "tenth_from_base"
    TENTH_FROM_RAW_POSITION = "tenth_from_raw_position"


class CharaDashaRule(StrEnum):
    """Chara Dasha lordship and exaltation/debilitation duration convention."""

    KN_RAO = "kn_rao"
    JAIMINI_SUTRA = "jaimini_sutra"


@dataclass(frozen=True, slots=True)
class JaiminiConfig:
    """Explicit Jaimini Sutras calculation configuration."""

    ayanamsa: Ayanamsa
    node_type: NodeType
    karaka_scheme: CharaKarakaScheme
    chara_dasha_rule: CharaDashaRule
    arudha_dual_lord_rule: DualLordRule
    arudha_exception_rule: ArudhaExceptionRule
    dasha_year_length: DashaYearLength

    def __post_init__(self) -> None:
        if not self.ayanamsa.is_sidereal:
            raise InvalidAstroConfigError("Jaimini calculations require a sidereal ayanamsa")

    @classmethod
    def kn_rao_reference(
        cls,
        *,
        ayanamsa: Ayanamsa = Ayanamsa.LAHIRI,
        node_type: NodeType = NodeType.MEAN,
    ) -> JaiminiConfig:
        """Return the locked Milestone 2B K.N. Rao / Jaimini reference preset."""
        return cls(
            ayanamsa=ayanamsa,
            node_type=node_type,
            karaka_scheme=CharaKarakaScheme.SEVEN_KARAKA,
            chara_dasha_rule=CharaDashaRule.KN_RAO,
            arudha_dual_lord_rule=DualLordRule.JAIMINI_SUTRA_STRONGER,
            arudha_exception_rule=ArudhaExceptionRule.TENTH_FROM_BASE,
            dasha_year_length=DashaYearLength.GREGORIAN_365_2425,
        )

    def fingerprint(self) -> str:
        """Return deterministic SHA-256 fingerprint of all Jaimini rule settings."""
        return canonical_rule_fingerprint(
            "jaimini",
            {
                "ayanamsa": self.ayanamsa.value,
                "node_type": self.node_type.value,
                "karaka_scheme": self.karaka_scheme.value,
                "chara_dasha_rule": self.chara_dasha_rule.value,
                "arudha_dual_lord": self.arudha_dual_lord_rule.value,
                "arudha_exception": self.arudha_exception_rule.value,
                "dasha_year": self.dasha_year_length.value,
            },
        )
