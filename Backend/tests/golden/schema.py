"""Strict JSON fixture schema for TARAVYA Golden Test charts.

Fixtures must be backed by verified reference software (e.g., Jagannatha Hora / Astro.com)
and MUST NOT contain fabricated or estimated coordinates.
"""

from __future__ import annotations

from datetime import date, datetime, time
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from src.astro_engine.core.timezone import DstAmbiguityPolicy
from src.astro_engine.core.types import (
    Ayanamsa,
    HouseSystem,
    NodeType,
    PlanetBody,
    SunriseConvention,
)
from src.astro_engine.jaimini.config import (
    ArudhaExceptionRule,
    CharaDashaRule,
    CharaKarakaScheme,
    DualLordRule,
)
from src.astro_engine.kp.config import KPNodeAgentRule
from src.astro_engine.numerology.systems import NumerologySystem, VowelRule
from src.astro_engine.vedic.config import (
    AbdaMasaRule,
    BhavaChalitSystem,
    CheshtaBalaMethod,
    DashaYearLength,
    HoraRule,
    NodeDignityRule,
    ShodhanaRule,
)
from src.astro_engine.vedic.constants import Rashi
from src.astro_engine.vedic.panchang import Paksha, Vara
from src.astro_engine.vedic.vargas import VargaDivision
from src.astro_engine.western.chart import WesternSign


class GoldenBirthInput(BaseModel):
    """Raw birth event input for a golden reference chart."""

    model_config = ConfigDict(extra="forbid")

    local_date: date
    local_time: time
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    elevation_m: float = Field(default=0.0, ge=-500.0, le=10000.0)
    iana_timezone: str | None = Field(default=None, min_length=1)
    dst_ambiguity_policy: DstAmbiguityPolicy = DstAmbiguityPolicy.RAISE


class GoldenVedicRulesConfig(BaseModel):
    """Explicit Vedic Parashari convention settings matching reference software."""

    model_config = ConfigDict(extra="forbid")

    sunrise_convention: SunriseConvention = SunriseConvention.HINDU_GEOMETRIC
    bhava_system: BhavaChalitSystem = BhavaChalitSystem.SRIPATI
    hora_rule: HoraRule = HoraRule.PARASHARI
    dasha_year_length: DashaYearLength = DashaYearLength.GREGORIAN_365_2425
    cheshta_bala_method: CheshtaBalaMethod = CheshtaBalaMethod.BPHS_SEEGROCHHA
    abda_masa_rule: AbdaMasaRule = AbdaMasaRule.SOLAR_SANKRANTI
    node_dignity_rule: NodeDignityRule = NodeDignityRule.TAURUS_SCORPIO_EXALTATION
    shodhana_rule: ShodhanaRule = ShodhanaRule.BPHS_STRICT


class GoldenKPRulesConfig(BaseModel):
    """Explicit KP convention settings matching reference software."""

    model_config = ConfigDict(extra="forbid")

    ayanamsa: Ayanamsa = Ayanamsa.KRISHNAMURTI
    node_type: NodeType = NodeType.MEAN
    node_agent_rule: KPNodeAgentRule = KPNodeAgentRule.ALL_FOUR_LEVELS
    sunrise_convention: SunriseConvention = SunriseConvention.HINDU_GEOMETRIC


class GoldenJaiminiRulesConfig(BaseModel):
    """Explicit Jaimini convention settings."""

    model_config = ConfigDict(extra="forbid")

    karaka_scheme: CharaKarakaScheme = CharaKarakaScheme.SEVEN_KARAKA
    chara_dasha_rule: CharaDashaRule = CharaDashaRule.KN_RAO
    arudha_dual_lord_rule: DualLordRule = DualLordRule.JAIMINI_SUTRA_STRONGER
    arudha_exception_rule: ArudhaExceptionRule = ArudhaExceptionRule.TENTH_FROM_BASE
    dasha_year_length: DashaYearLength = DashaYearLength.GREGORIAN_365_2425


class GoldenWesternRulesConfig(BaseModel):
    """Explicit Western Tropical convention settings."""

    model_config = ConfigDict(extra="forbid")

    house_system: HouseSystem = HouseSystem.PLACIDUS
    node_type: NodeType = NodeType.TRUE
    include_minor_aspects: bool = False
    include_chiron: bool = True
    include_lunar_nodes: bool = True
    include_angles_in_aspects: bool = True


class GoldenNumerologyInput(BaseModel):
    """Explicit Numerology reference input."""

    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(min_length=1)
    birth_date: date
    target_date: date
    system: NumerologySystem = NumerologySystem.CHALDEAN
    vowel_rule: VowelRule = VowelRule.AEIOU_ONLY
    preserve_master_numbers: bool = True


class GoldenCalculationConfig(BaseModel):
    """Explicit calculation parameters matching the reference software configuration."""

    model_config = ConfigDict(extra="forbid")

    ayanamsa: Ayanamsa
    house_system: HouseSystem
    node_type: NodeType
    vedic_rules: GoldenVedicRulesConfig | None = None
    kp_rules: GoldenKPRulesConfig | None = None
    jaimini_rules: GoldenJaiminiRulesConfig | None = None
    western_rules: GoldenWesternRulesConfig | None = None
    numerology_input: GoldenNumerologyInput | None = None


class GoldenToleranceConfig(BaseModel):
    """Maximum allowed circular angular and numerical drift tolerances."""

    model_config = ConfigDict(extra="forbid")

    planet_longitude_arcsec: float = Field(default=1.0, gt=0.0, le=60.0)
    house_cusp_arcsec: float = Field(default=1.0, gt=0.0, le=60.0)
    ayanamsa_arcsec: float = Field(default=0.5, gt=0.0, le=60.0)
    jd_ut_tolerance_days: float = Field(default=1e-7, gt=0.0, le=1e-4)
    sunrise_tolerance_seconds: float = Field(default=10.0, gt=0.0, le=120.0)
    dasha_balance_tolerance_years: float = Field(default=1e-3, gt=0.0, le=0.1)
    shadbala_virupa_tolerance: float = Field(default=1.0, gt=0.0, le=10.0)


class GoldenPanchangExpected(BaseModel):
    """Optional verified Panchang expectations."""

    model_config = ConfigDict(extra="forbid")

    sunrise_utc: datetime | None = None
    sunset_utc: datetime | None = None
    vara: Vara | None = None
    tithi_number: int | None = Field(default=None, ge=1, le=30)
    paksha: Paksha | None = None
    nakshatra_number: int | None = Field(default=None, ge=1, le=27)
    yoga_number: int | None = Field(default=None, ge=1, le=27)
    karana_name: str | None = None


class GoldenVedicExpected(BaseModel):
    """Optional verified Vedic Parashari expectations for a Golden chart."""

    model_config = ConfigDict(extra="forbid")

    varga_signs: dict[VargaDivision, dict[str, Rashi]] | None = None
    panchang: GoldenPanchangExpected | None = None
    vimshottari_birth_lord: PlanetBody | None = None
    vimshottari_balance_years: float | None = Field(default=None, ge=0.0, le=20.0)
    sav_by_sign: tuple[int, ...] | None = None
    shadbala_virupas: dict[PlanetBody, float] | None = None
    expected_yoga_codes: list[str] | None = None

    @model_validator(mode="after")
    def _validate_sav(self) -> GoldenVedicExpected:
        if self.sav_by_sign is not None:
            if len(self.sav_by_sign) != 12:
                raise ValueError("sav_by_sign must have exactly 12 sign totals")
            if sum(self.sav_by_sign) != 337:
                raise ValueError("sav_by_sign must sum strictly to 337")
        return self


class GoldenKPExpected(BaseModel):
    """Optional verified KP expectations."""

    model_config = ConfigDict(extra="forbid")

    cusp_sub_lords: dict[int, PlanetBody] | None = None
    planet_sub_lords: dict[PlanetBody, PlanetBody] | None = None
    ruling_day_lord: PlanetBody | None = None
    house_significators: dict[int, list[PlanetBody]] | None = None


class GoldenJaiminiExpected(BaseModel):
    """Optional verified Jaimini expectations."""

    model_config = ConfigDict(extra="forbid")

    atmakaraka: PlanetBody | None = None
    karakamsha_rashi: Rashi | None = None
    arudha_lagna_rashi: Rashi | None = None
    upapada_lagna_rashi: Rashi | None = None


class GoldenWesternExpected(BaseModel):
    """Optional verified Western Tropical expectations."""

    model_config = ConfigDict(extra="forbid")

    ascendant_sign: WesternSign | None = None
    midheaven_sign: WesternSign | None = None
    tropical_planets_deg: dict[PlanetBody, float] | None = None


class GoldenNumerologyExpected(BaseModel):
    """Optional verified Numerology expectations."""

    model_config = ConfigDict(extra="forbid")

    birth_number_reduced: int | None = Field(default=None, ge=1, le=33)
    life_path_reduced: int | None = Field(default=None, ge=1, le=33)
    expression_reduced: int | None = Field(default=None, ge=1, le=33)


class GoldenExpectedOutputs(BaseModel):
    """Reference outputs exported from trusted astrological software."""

    model_config = ConfigDict(extra="forbid")

    utc_datetime: datetime | None = None
    jd_ut: float | None = None
    ayanamsa_deg: float | None = Field(default=None, ge=0.0, lt=360.0)
    ascendant_deg: float | None = Field(default=None, ge=0.0, lt=360.0)
    midheaven_deg: float | None = Field(default=None, ge=0.0, lt=360.0)
    house_cusps_deg: tuple[float, ...] | None = None
    planets_deg: dict[PlanetBody, float] = Field(default_factory=dict)
    retrograde_planets: list[PlanetBody] | None = None
    vedic: GoldenVedicExpected | None = None
    kp: GoldenKPExpected | None = None
    jaimini: GoldenJaiminiExpected | None = None
    western: GoldenWesternExpected | None = None
    numerology: GoldenNumerologyExpected | None = None

    @model_validator(mode="after")
    def _validate_angles(self) -> GoldenExpectedOutputs:
        if self.house_cusps_deg is not None:
            if len(self.house_cusps_deg) != 12:
                raise ValueError("house_cusps_deg must contain exactly 12 cusps")
            for idx, cusp in enumerate(self.house_cusps_deg, start=1):
                if not (0.0 <= cusp < 360.0):
                    raise ValueError(f"house cusp {idx} out of [0, 360): {cusp}")
        for body, lon in self.planets_deg.items():
            if not (0.0 <= lon < 360.0):
                raise ValueError(f"planet {body.value} longitude out of [0, 360): {lon}")
        return self


class GoldenChartFixture(BaseModel):
    """Top-level schema for ``tests/golden/fixtures/*.json`` files."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["1.0"]
    status: Literal["verified", "template"] = "verified"
    fixture_id: str = Field(min_length=1, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    description: str = Field(min_length=5)
    source_reference: str = Field(min_length=3)
    birth: GoldenBirthInput
    config: GoldenCalculationConfig
    tolerances: GoldenToleranceConfig = Field(default_factory=GoldenToleranceConfig)
    expected: GoldenExpectedOutputs

    @model_validator(mode="after")
    def _validate_verified_has_planets(self) -> GoldenChartFixture:
        if self.status == "verified" and not self.expected.planets_deg:
            raise ValueError(
                "Verified golden fixtures must supply at least one planet in expected.planets_deg"
            )
        return self
