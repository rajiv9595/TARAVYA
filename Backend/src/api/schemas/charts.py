"""Pydantic v2 request and response schemas for chart, Panchang, and matchmaking APIs."""

from __future__ import annotations

from datetime import UTC, date, datetime, time
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from src.astro_engine.core.timezone import DstAmbiguityPolicy
from src.astro_engine.core.types import Ayanamsa, HouseSystem, NodeType, SunriseConvention
from src.astro_engine.jaimini.config import (
    ArudhaExceptionRule,
    CharaDashaRule,
    CharaKarakaScheme,
    DualLordRule,
    JaiminiConfig,
)
from src.astro_engine.kp.config import KPConfig, KPNodeAgentRule
from src.astro_engine.numerology.calculator import NumerologyConfig
from src.astro_engine.numerology.systems import NumerologySystem, VowelRule
from src.astro_engine.vedic.config import (
    AbdaMasaRule,
    BhavaChalitSystem,
    CheshtaBalaMethod,
    CombustionOrbs,
    CombustionRule,
    DashaYearLength,
    HoraRule,
    ManglikConfig,
    NodeDignityRule,
    ShodhanaRule,
    StationarySpeedThresholds,
    VedicConfig,
)
from src.astro_engine.western.config import (
    DEFAULT_WESTERN_ASPECT_ORBS,
    WesternAspectType,
    WesternConfig,
)


class VedicChartRequest(BaseModel):
    """Explicit Vedic Parashari chart request keyed to a persisted BirthProfile."""

    model_config = ConfigDict(extra="forbid")

    profile_id: UUID
    ayanamsa: Ayanamsa = Ayanamsa.LAHIRI
    house_system: HouseSystem = HouseSystem.WHOLE_SIGN
    node_type: NodeType = NodeType.MEAN
    sunrise_convention: SunriseConvention = SunriseConvention.HINDU_GEOMETRIC
    bhava_system: BhavaChalitSystem = BhavaChalitSystem.SRIPATI
    hora_rule: HoraRule = HoraRule.PARASHARI
    dasha_year_length: DashaYearLength = DashaYearLength.GREGORIAN_365_2425
    cheshta_bala_method: CheshtaBalaMethod = CheshtaBalaMethod.BPHS_SEEGROCHHA
    abda_masa_rule: AbdaMasaRule = AbdaMasaRule.SOLAR_SANKRANTI
    node_dignity_rule: NodeDignityRule = NodeDignityRule.TAURUS_SCORPIO_EXALTATION
    combustion_rule: CombustionRule = CombustionRule.PARASHARI_SURYA_SIDDHANTA
    shodhana_rule: ShodhanaRule = ShodhanaRule.BPHS_STRICT
    vimshottari_max_level: int = Field(default=2, ge=1, le=4)
    include_house_2_manglik: bool = True
    manglik_from_moon: bool = True
    manglik_from_venus: bool = True
    manglik_apply_cancellations: bool = True
    graha_yuddha_orb_deg: float = Field(default=1.0, gt=0.0, le=10.0)

    def to_vedic_config(self) -> VedicConfig:
        """Convert API request into an explicit ``VedicConfig`` dataclass."""
        return VedicConfig(
            ayanamsa=self.ayanamsa,
            house_system=self.house_system,
            node_type=self.node_type,
            sunrise_convention=self.sunrise_convention,
            bhava_system=self.bhava_system,
            hora_rule=self.hora_rule,
            dasha_year_length=self.dasha_year_length,
            cheshta_bala_method=self.cheshta_bala_method,
            abda_masa_rule=self.abda_masa_rule,
            node_dignity_rule=self.node_dignity_rule,
            combustion_rule=self.combustion_rule,
            combustion_orbs=CombustionOrbs(),
            stationary_thresholds=StationarySpeedThresholds(),
            shodhana_rule=self.shodhana_rule,
            manglik_config=ManglikConfig(
                include_house_2=self.include_house_2_manglik,
                from_moon=self.manglik_from_moon,
                from_venus=self.manglik_from_venus,
                apply_cancellations=self.manglik_apply_cancellations,
            ),
            graha_yuddha_orb_deg=self.graha_yuddha_orb_deg,
        )


class KPChartRequest(BaseModel):
    """Explicit Krishnamurti Paddhati (KP) chart request."""

    model_config = ConfigDict(extra="forbid")

    profile_id: UUID
    ayanamsa: Ayanamsa = Ayanamsa.KRISHNAMURTI
    node_type: NodeType = NodeType.MEAN
    node_agent_rule: KPNodeAgentRule = KPNodeAgentRule.ALL_FOUR_LEVELS
    sunrise_convention: SunriseConvention = SunriseConvention.HINDU_GEOMETRIC
    node_conjunction_orb_deg: float = Field(default=10.0 / 3.0, gt=0.0, le=30.0)

    def to_kp_config(self) -> KPConfig:
        """Convert API request into an explicit ``KPConfig`` dataclass."""
        return KPConfig(
            ayanamsa=self.ayanamsa,
            node_type=self.node_type,
            node_agent_rule=self.node_agent_rule,
            sunrise_convention=self.sunrise_convention,
            node_conjunction_orb_deg=self.node_conjunction_orb_deg,
        )


class JaiminiChartRequest(BaseModel):
    """Explicit Jaimini Sutras chart request."""

    model_config = ConfigDict(extra="forbid")

    profile_id: UUID
    ayanamsa: Ayanamsa = Ayanamsa.LAHIRI
    node_type: NodeType = NodeType.MEAN
    karaka_scheme: CharaKarakaScheme = CharaKarakaScheme.SEVEN_KARAKA
    chara_dasha_rule: CharaDashaRule = CharaDashaRule.KN_RAO
    arudha_dual_lord_rule: DualLordRule = DualLordRule.JAIMINI_SUTRA_STRONGER
    arudha_exception_rule: ArudhaExceptionRule = ArudhaExceptionRule.TENTH_FROM_BASE
    dasha_year_length: DashaYearLength = DashaYearLength.GREGORIAN_365_2425
    include_antardasha: bool = True

    def to_jaimini_config(self) -> JaiminiConfig:
        """Convert API request into an explicit ``JaiminiConfig`` dataclass."""
        return JaiminiConfig(
            ayanamsa=self.ayanamsa,
            node_type=self.node_type,
            karaka_scheme=self.karaka_scheme,
            chara_dasha_rule=self.chara_dasha_rule,
            arudha_dual_lord_rule=self.arudha_dual_lord_rule,
            arudha_exception_rule=self.arudha_exception_rule,
            dasha_year_length=self.dasha_year_length,
        )


class WesternChartRequest(BaseModel):
    """Explicit Western Tropical chart request."""

    model_config = ConfigDict(extra="forbid")

    profile_id: UUID
    house_system: HouseSystem = HouseSystem.PLACIDUS
    node_type: NodeType = NodeType.TRUE
    include_minor_aspects: bool = False
    include_chiron: bool = True
    include_lunar_nodes: bool = True
    include_angles_in_aspects: bool = True
    aspect_orbs: dict[WesternAspectType, float] | None = None

    def to_western_config(self) -> WesternConfig:
        """Convert API request into an explicit ``WesternConfig`` dataclass."""
        orbs = dict(DEFAULT_WESTERN_ASPECT_ORBS)
        if self.aspect_orbs:
            orbs.update(self.aspect_orbs)
        return WesternConfig(
            house_system=self.house_system,
            node_type=self.node_type,
            include_minor_aspects=self.include_minor_aspects,
            include_chiron=self.include_chiron,
            include_lunar_nodes=self.include_lunar_nodes,
            include_angles_in_aspects=self.include_angles_in_aspects,
            aspect_orbs=orbs,
        )


class NumerologyChartRequest(BaseModel):
    """Explicit Numerology profile request keyed to a persisted BirthProfile."""

    model_config = ConfigDict(extra="forbid")

    profile_id: UUID
    system: NumerologySystem = NumerologySystem.CHALDEAN
    vowel_rule: VowelRule = VowelRule.AEIOU_ONLY
    preserve_master_numbers: bool = True
    target_date: date = Field(default_factory=lambda: datetime.now(UTC).date())
    full_name: str | None = Field(default=None, min_length=1, max_length=160)

    def to_numerology_config(self) -> NumerologyConfig:
        """Convert API request into an explicit ``NumerologyConfig`` dataclass."""
        return NumerologyConfig(
            system=self.system,
            vowel_rule=self.vowel_rule,
            preserve_master_numbers=self.preserve_master_numbers,
        )


class PanchangRequest(BaseModel):
    """Panchang query accepting either ``profile_id`` OR explicit date/location coordinates."""

    model_config = ConfigDict(extra="forbid")

    profile_id: UUID | None = None
    local_date: date | None = None
    local_time: time | None = None
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    iana_timezone: str | None = Field(default=None, min_length=1, max_length=64)
    dst_ambiguity_policy: DstAmbiguityPolicy = DstAmbiguityPolicy.RAISE
    ayanamsa: Ayanamsa = Ayanamsa.LAHIRI
    node_type: NodeType = NodeType.MEAN
    sunrise_convention: SunriseConvention = SunriseConvention.HINDU_GEOMETRIC
    include_almanac: bool = True

    @field_validator("local_time")
    @classmethod
    def _validate_naive_local_time(cls, value: time | None) -> time | None:
        if value is not None and value.tzinfo is not None:
            raise ValueError("local_time must be timezone-naive wall-clock local time")
        return value

    @model_validator(mode="after")
    def _validate_profile_xor_coordinates(self) -> PanchangRequest:
        coord_fields = (self.local_date, self.local_time, self.latitude, self.longitude)
        has_any_coord = any(v is not None for v in coord_fields)
        has_all_coords = all(v is not None for v in coord_fields)

        if self.profile_id is not None and (has_any_coord or self.iana_timezone is not None):
            raise ValueError("Provide either 'profile_id' OR explicit birth coordinates, not both.")
        if self.profile_id is None and not has_all_coords:
            raise ValueError(
                "Must provide either 'profile_id' or all of local_date, local_time, latitude, longitude."
            )
        return self


class MatchmakingRequest(BaseModel):
    """Vedic Ashtakoota + Manglik compatibility request between two BirthProfiles."""

    model_config = ConfigDict(extra="forbid")

    bride_profile_id: UUID
    groom_profile_id: UUID
    ayanamsa: Ayanamsa = Ayanamsa.LAHIRI
    node_type: NodeType = NodeType.MEAN
    include_house_2_manglik: bool = True
    manglik_from_moon: bool = True
    manglik_from_venus: bool = True
    manglik_apply_cancellations: bool = True

    def to_manglik_config(self) -> ManglikConfig:
        """Construct ``ManglikConfig`` dataclass."""
        return ManglikConfig(
            include_house_2=self.include_house_2_manglik,
            from_moon=self.manglik_from_moon,
            from_venus=self.manglik_from_venus,
            apply_cancellations=self.manglik_apply_cancellations,
        )


class ChartResponse(BaseModel):
    """Unified versioned response envelope for chart, Panchang, and matchmaking outputs."""

    model_config = ConfigDict(extra="forbid")

    chart_type: str
    engine_version: str
    ayanamsa: str
    house_system: str
    node_type: str
    rule_fingerprint: str
    cache_status: Literal["redis_hit", "postgres_hit", "computed"]
    etag: str
    computed_at: datetime
    snapshot_id: UUID | None = None
    birth_profile_id: UUID | None = None
    payload: dict[str, Any]
