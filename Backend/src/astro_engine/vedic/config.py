"""Explicit Vedic Parashari configuration contracts (zero hidden defaults)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from src.astro_engine.core.types import (
    Ayanamsa,
    HouseSystem,
    NodeType,
    PlanetBody,
    SunriseConvention,
)
from src.astro_engine.core.versioning import canonical_vedic_fingerprint


class BhavaChalitSystem(StrEnum):
    """Bhava Chalit house cusp / midpoint boundary convention."""

    SRIPATI = "sripati"
    EQUAL_MIDPOINT = "equal_midpoint"
    PLACIDUS_CUSP_START = "placidus_cusp_start"


class HoraRule(StrEnum):
    """D2 Hora mapping convention."""

    PARASHARI = "parashari"
    PARIVRITTI_CYCLIC = "parivritti_cyclic"


class DashaYearLength(StrEnum):
    """Year length in days used for Dasha period spans."""

    GREGORIAN_365_2425 = "gregorian_365_2425"
    JULIAN_365_25 = "julian_365_25"
    SAVANA_360 = "savana_360"

    @property
    def days(self) -> float:
        """Exact number of days per year."""
        return _DASHA_YEAR_DAYS[self]


_DASHA_YEAR_DAYS: Final[dict[DashaYearLength, float]] = {
    DashaYearLength.GREGORIAN_365_2425: 365.2425,
    DashaYearLength.JULIAN_365_25: 365.25,
    DashaYearLength.SAVANA_360: 360.0,
}


class CheshtaBalaMethod(StrEnum):
    """Shadbala Cheshta Bala computation convention."""

    BPHS_SEEGROCHHA = "bphs_seegrochha"
    SPEED_RATIO = "speed_ratio"


class AbdaMasaRule(StrEnum):
    """Shadbala Abda (year) and Masa (month) Bala lordship rule."""

    SOLAR_SANKRANTI = "solar_sankranti"
    AHARGANA_360 = "ahargana_360"


class NodeDignityRule(StrEnum):
    """Exaltation/Debilitation/Moolatrikona convention for Rahu & Ketu."""

    TAURUS_SCORPIO_EXALTATION = "taurus_scorpio_exaltation"
    GEMINI_SAGITTARIUS_EXALTATION = "gemini_sagittarius_exaltation"
    NONE = "none"


class CombustionRule(StrEnum):
    """Combustion degree threshold convention."""

    PARASHARI_SURYA_SIDDHANTA = "parashari_surya_siddhanta"


class ShodhanaRule(StrEnum):
    """Ashtakavarga reduction rule."""

    BPHS_STRICT = "bphs_strict"


@dataclass(frozen=True, slots=True)
class CombustionOrbs:
    """Explicit combustion orbs from Sun in degrees."""

    moon_deg: float = 12.0
    mars_deg: float = 17.0
    mercury_direct_deg: float = 14.0
    mercury_retrograde_deg: float = 12.0
    jupiter_deg: float = 11.0
    venus_direct_deg: float = 10.0
    venus_retrograde_deg: float = 8.0
    saturn_deg: float = 15.0

    def orb_for(self, body: PlanetBody, *, is_retrograde: bool) -> float | None:
        """Return combustion orb in degrees for ``body``, or None if non-combustible."""
        if body == PlanetBody.MOON:
            return self.moon_deg
        if body == PlanetBody.MARS:
            return self.mars_deg
        if body == PlanetBody.MERCURY:
            return self.mercury_retrograde_deg if is_retrograde else self.mercury_direct_deg
        if body == PlanetBody.JUPITER:
            return self.jupiter_deg
        if body == PlanetBody.VENUS:
            return self.venus_retrograde_deg if is_retrograde else self.venus_direct_deg
        if body == PlanetBody.SATURN:
            return self.saturn_deg
        return None


@dataclass(frozen=True, slots=True)
class StationarySpeedThresholds:
    """Daily ecliptic speed (deg/day) below which a Tara Graha is deemed stationary."""

    mars_deg_per_day: float = 0.05
    mercury_deg_per_day: float = 0.10
    jupiter_deg_per_day: float = 0.02
    venus_deg_per_day: float = 0.10
    saturn_deg_per_day: float = 0.01

    def threshold_for(self, body: PlanetBody) -> float | None:
        """Return stationary speed threshold in deg/day, or None if not applicable."""
        return {
            PlanetBody.MARS: self.mars_deg_per_day,
            PlanetBody.MERCURY: self.mercury_deg_per_day,
            PlanetBody.JUPITER: self.jupiter_deg_per_day,
            PlanetBody.VENUS: self.venus_deg_per_day,
            PlanetBody.SATURN: self.saturn_deg_per_day,
        }.get(body)


@dataclass(frozen=True, slots=True)
class ManglikConfig:
    """Explicit Manglik (Kuja) Dosha evaluation parameters."""

    include_house_2: bool
    from_moon: bool
    from_venus: bool
    apply_cancellations: bool


@dataclass(frozen=True, slots=True)
class VedicConfig:
    """Complete, explicit configuration contract for Vedic Parashari calculations.

    No hidden defaults exist inside math functions; callers either supply every
    parameter explicitly or call ``VedicConfig.parashari_reference(...)``.
    """

    ayanamsa: Ayanamsa
    house_system: HouseSystem
    node_type: NodeType
    sunrise_convention: SunriseConvention
    bhava_system: BhavaChalitSystem
    hora_rule: HoraRule
    dasha_year_length: DashaYearLength
    cheshta_bala_method: CheshtaBalaMethod
    abda_masa_rule: AbdaMasaRule
    node_dignity_rule: NodeDignityRule
    combustion_rule: CombustionRule
    combustion_orbs: CombustionOrbs
    stationary_thresholds: StationarySpeedThresholds
    shodhana_rule: ShodhanaRule
    manglik_config: ManglikConfig
    graha_yuddha_orb_deg: float = 1.0

    @classmethod
    def parashari_reference(
        cls,
        *,
        ayanamsa: Ayanamsa = Ayanamsa.LAHIRI,
        house_system: HouseSystem = HouseSystem.WHOLE_SIGN,
        node_type: NodeType = NodeType.MEAN,
    ) -> VedicConfig:
        """Return the locked Milestone 2A Jagannatha Hora / Parashari reference config."""
        return cls(
            ayanamsa=ayanamsa,
            house_system=house_system,
            node_type=node_type,
            sunrise_convention=SunriseConvention.HINDU_GEOMETRIC,
            bhava_system=BhavaChalitSystem.SRIPATI,
            hora_rule=HoraRule.PARASHARI,
            dasha_year_length=DashaYearLength.GREGORIAN_365_2425,
            cheshta_bala_method=CheshtaBalaMethod.BPHS_SEEGROCHHA,
            abda_masa_rule=AbdaMasaRule.SOLAR_SANKRANTI,
            node_dignity_rule=NodeDignityRule.TAURUS_SCORPIO_EXALTATION,
            combustion_rule=CombustionRule.PARASHARI_SURYA_SIDDHANTA,
            combustion_orbs=CombustionOrbs(),
            stationary_thresholds=StationarySpeedThresholds(),
            shodhana_rule=ShodhanaRule.BPHS_STRICT,
            manglik_config=ManglikConfig(
                include_house_2=True,
                from_moon=True,
                from_venus=True,
                apply_cancellations=True,
            ),
            graha_yuddha_orb_deg=1.0,
        )

    def fingerprint(self) -> str:
        """Return a canonical SHA-256 fingerprint of all rule selections."""
        return canonical_vedic_fingerprint(
            {
                "ayanamsa": self.ayanamsa.value,
                "house_system": self.house_system.value,
                "node_type": self.node_type.value,
                "sunrise_convention": self.sunrise_convention.value,
                "bhava_system": self.bhava_system.value,
                "hora_rule": self.hora_rule.value,
                "dasha_year_length": self.dasha_year_length.value,
                "cheshta_bala_method": self.cheshta_bala_method.value,
                "abda_masa_rule": self.abda_masa_rule.value,
                "node_dignity_rule": self.node_dignity_rule.value,
                "combustion_rule": self.combustion_rule.value,
                "shodhana_rule": self.shodhana_rule.value,
                "manglik_h2": self.manglik_config.include_house_2,
                "manglik_moon": self.manglik_config.from_moon,
                "manglik_venus": self.manglik_config.from_venus,
                "manglik_cancel": self.manglik_config.apply_cancellations,
                "yuddha_orb": self.graha_yuddha_orb_deg,
            }
        )
