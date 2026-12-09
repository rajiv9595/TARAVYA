"""Pure electional event registry and data contracts for Muhurta Shastra (M1)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum
from typing import Final, Literal

from src.astro_engine.core.types import Ayanamsa, NodeType, PlanetBody, SunriseConvention
from src.astro_engine.vedic.constants import Rashi, RashiModality
from src.astro_engine.vedic.panchang import Paksha, Vara


class MuhurtaEventType(StrEnum):
    """Supported classical electional astrology (Sumuhurtam) event categories."""

    NEW_VEHICLE = "new_vehicle"
    GRIHA_PRAVESH = "griha_pravesh"
    LAND_PROPERTY = "land_property"
    BUSINESS_OPENING = "business_opening"
    GOLD_JEWELRY = "gold_jewelry"
    MARRIAGE = "marriage"
    GENERAL_AUSPICIOUS = "general_auspicious"


class MuhurtaVerdict(StrEnum):
    """Strict 4-tier classical suitability classification."""

    MOST_FAVOURABLE = "most_favourable"
    FAVOURABLE = "favourable"
    CAUTION = "caution"
    NOT_CONSIDERABLE = "not_considerable"


class NakshatraNature(StrEnum):
    """Classical 7-fold Muhurta Chintamani Nakshatra classification."""

    DHRUVA = "dhruva"  # Fixed / Stable
    CHARA = "chara"  # Movable / Dynamic
    KSHIPRA = "kshipra"  # Swift / Light
    MRIDU = "mridu"  # Soft / Gentle
    MISHRA = "mishra"  # Mixed / Ordinary
    UGRA = "ugra"  # Fierce / Severe
    TIKSHNA = "tikshna"  # Sharp / Dreadful


class TithiClass(StrEnum):
    """Classical Nanda-Bhadra-Jaya-Rikta-Purna-Amavasya Tithi grouping."""

    NANDA = "nanda"  # 1, 6, 11
    BHADRA = "bhadra"  # 2, 7, 12
    JAYA = "jaya"  # 3, 8, 13
    RIKTA = "rikta"  # 4, 9, 14
    PURNA = "purna"  # 5, 10, 15 (Purnima)
    AMAVASYA = "amavasya"  # 30


MuhurtaStrictnessMode = Literal["standard", "strict_purohita"]
MethodologyId = Literal[
    "legacy_v1_7",
    "telugu_amanta_purohita_v1",
    "telugu_amanta_conservative_v1",
]
HouseEntryType = Literal["nutan", "jeerna"]
DoorFacingDirection = Literal["east", "south", "west", "north"]
PriestTier = Literal["uttama", "shubha"]
MuhurtaSearchMode = Literal["find_best", "check_date"]
MuhurtaDateVerdict = Literal["good_date", "avoid_date"]


# Weekday number (Sunday=1 .. Saturday=7) used by Panchaka Rahita.
VARA_TO_PANCHAKA_NUMBER: Final[dict[Vara, int]] = {
    Vara.RAVIVARA: 1,
    Vara.SOMAVARA: 2,
    Vara.MANGALAVARA: 3,
    Vara.BUDHAVARA: 4,
    Vara.GURUVARA: 5,
    Vara.SHUKRAVARA: 6,
    Vara.SHANIVARA: 7,
}

VARA_DISPLAY_NAMES: Final[dict[Vara, str]] = {
    Vara.RAVIVARA: "Sunday",
    Vara.SOMAVARA: "Monday",
    Vara.MANGALAVARA: "Tuesday",
    Vara.BUDHAVARA: "Wednesday",
    Vara.GURUVARA: "Thursday",
    Vara.SHUKRAVARA: "Friday",
    Vara.SHANIVARA: "Saturday",
}

PANCHAKA_BANA_NAMES: Final[dict[int, str]] = {
    0: "Shuddha",
    1: "Mrityu",
    2: "Agni",
    3: "Shuddha",
    4: "Raja",
    5: "Shuddha",
    6: "Chora",
    7: "Shuddha",
    8: "Roga",
}

# Partition of all 27 Nakshatras (1..27) by classical Muhurta temperament.
NAKSHATRA_NATURE_MAP: Final[dict[int, NakshatraNature]] = {
    1: NakshatraNature.KSHIPRA,  # Ashwini
    2: NakshatraNature.UGRA,  # Bharani
    3: NakshatraNature.MISHRA,  # Krittika
    4: NakshatraNature.DHRUVA,  # Rohini
    5: NakshatraNature.MRIDU,  # Mrigashira
    6: NakshatraNature.TIKSHNA,  # Ardra
    7: NakshatraNature.CHARA,  # Punarvasu
    8: NakshatraNature.KSHIPRA,  # Pushya
    9: NakshatraNature.TIKSHNA,  # Ashlesha
    10: NakshatraNature.UGRA,  # Magha
    11: NakshatraNature.UGRA,  # Purva Phalguni
    12: NakshatraNature.DHRUVA,  # Uttara Phalguni
    13: NakshatraNature.KSHIPRA,  # Hasta
    14: NakshatraNature.MRIDU,  # Chitra
    15: NakshatraNature.CHARA,  # Swati
    16: NakshatraNature.MISHRA,  # Vishakha
    17: NakshatraNature.MRIDU,  # Anuradha
    18: NakshatraNature.TIKSHNA,  # Jyeshtha
    19: NakshatraNature.TIKSHNA,  # Mula
    20: NakshatraNature.UGRA,  # Purva Ashadha
    21: NakshatraNature.DHRUVA,  # Uttara Ashadha
    22: NakshatraNature.CHARA,  # Shravana
    23: NakshatraNature.CHARA,  # Dhanishta
    24: NakshatraNature.CHARA,  # Shatabhisha
    25: NakshatraNature.UGRA,  # Purva Bhadrapada
    26: NakshatraNature.DHRUVA,  # Uttara Bhadrapada
    27: NakshatraNature.MRIDU,  # Revati
}

NATURAL_BENEFICS: Final[frozenset[PlanetBody]] = frozenset(
    {PlanetBody.JUPITER, PlanetBody.VENUS, PlanetBody.MERCURY, PlanetBody.MOON}
)

NATURAL_MALEFICS: Final[frozenset[PlanetBody]] = frozenset(
    {
        PlanetBody.SUN,
        PlanetBody.MARS,
        PlanetBody.SATURN,
        PlanetBody.RAHU,
        PlanetBody.KETU,
    }
)


@dataclass(frozen=True, slots=True)
class NatalCompatibilityInput:
    """Pure natal anchor coordinates for Layer-3 Tarabala, Chandrabala, and Ashtama Lagna."""

    natal_moon_longitude: float
    natal_lagna_rashi: Rashi
    label: str = "Primary"


@dataclass(frozen=True, slots=True)
class MuhurtaEventRule:
    """Declarative classical rule profile for one Sumuhurtam event type."""

    event_type: MuhurtaEventType
    title: str
    sanskrit_name: str
    focus_houses: tuple[int, ...]
    karaka_planets: tuple[PlanetBody, ...]
    preferred_nakshatra_natures: tuple[NakshatraNature, ...]
    allowed_nakshatras: frozenset[int]
    boost_nakshatras: frozenset[int]
    blocked_varas: frozenset[Vara]
    preferred_varas: frozenset[Vara]
    blocked_tithi_classes: frozenset[TithiClass]
    blocked_tithis: frozenset[int]
    preferred_lagna_modalities: tuple[RashiModality, ...]
    banned_panchakas: frozenset[int]
    aligned_hora_lords: frozenset[PlanetBody]
    require_shuddha_saptama: bool = False
    require_11th_over_12th: bool = False
    block_chaturmas: bool = False
    block_kharmas: bool = False
    block_moudhya: bool = False
    block_pitru_paksha: bool = True
    block_adhika_masa: bool = True
    reject_abhijit_wednesday_only: bool = True
    allowed_lagna_rashis: frozenset[Rashi] | None = None
    rejected_lagna_rashis: frozenset[Rashi] = frozenset()
    require_pure_4th_house: bool = False
    require_pure_2nd_house: bool = False
    require_pure_7th_moon: bool = False
    caution_7th_house: bool = False
    allow_janma_tara: bool = False
    reject_janma_tara: bool = False
    allow_krishna_ashtami_caution: bool = False
    allow_abhijit_fallback: bool = False


MUHURTA_EVENT_RULES: Final[dict[MuhurtaEventType, MuhurtaEventRule]] = {
    MuhurtaEventType.NEW_VEHICLE: MuhurtaEventRule(
        event_type=MuhurtaEventType.NEW_VEHICLE,
        title="New Vehicle Purchase",
        sanskrit_name="Vahana Kraya",
        focus_houses=(4,),
        karaka_planets=(PlanetBody.VENUS,),
        preferred_nakshatra_natures=(
            NakshatraNature.CHARA,
            NakshatraNature.KSHIPRA,
            NakshatraNature.MRIDU,
        ),
        allowed_nakshatras=frozenset({1, 4, 5, 7, 8, 13, 14, 15, 17, 22, 23, 24, 27}),
        boost_nakshatras=frozenset({1, 7, 8, 13, 15, 22, 23, 24, 27}),
        blocked_varas=frozenset({Vara.MANGALAVARA, Vara.SHANIVARA}),
        preferred_varas=frozenset({Vara.SOMAVARA, Vara.BUDHAVARA, Vara.GURUVARA, Vara.SHUKRAVARA}),
        blocked_tithi_classes=frozenset({TithiClass.RIKTA, TithiClass.AMAVASYA}),
        blocked_tithis=frozenset({1, 8, 16, 30}),
        preferred_lagna_modalities=(RashiModality.MOVABLE, RashiModality.DUAL),
        banned_panchakas=frozenset({1, 2, 6}),  # Mrityu, Agni, Chora
        aligned_hora_lords=frozenset({PlanetBody.VENUS, PlanetBody.MOON, PlanetBody.MERCURY}),
        allowed_lagna_rashis=frozenset(
            {
                Rashi.TAURUS,
                Rashi.GEMINI,
                Rashi.CANCER,
                Rashi.VIRGO,
                Rashi.LIBRA,
                Rashi.SAGITTARIUS,
                Rashi.PISCES,
            }
        ),
        require_pure_4th_house=True,
        caution_7th_house=True,
        allow_janma_tara=True,
        allow_krishna_ashtami_caution=True,
        allow_abhijit_fallback=True,
    ),
    MuhurtaEventType.GRIHA_PRAVESH: MuhurtaEventRule(
        event_type=MuhurtaEventType.GRIHA_PRAVESH,
        title="Housewarming Ceremony",
        sanskrit_name="Griha Pravesh",
        focus_houses=(4,),
        karaka_planets=(PlanetBody.MARS, PlanetBody.VENUS, PlanetBody.MOON),
        preferred_nakshatra_natures=(NakshatraNature.DHRUVA, NakshatraNature.MRIDU),
        allowed_nakshatras=frozenset({4, 5, 8, 12, 13, 14, 17, 21, 22, 23, 26, 27}),
        boost_nakshatras=frozenset({4, 5, 12, 17, 21, 26, 27}),
        blocked_varas=frozenset({Vara.RAVIVARA, Vara.MANGALAVARA}),
        preferred_varas=frozenset({Vara.SOMAVARA, Vara.BUDHAVARA, Vara.GURUVARA, Vara.SHUKRAVARA}),
        blocked_tithi_classes=frozenset({TithiClass.RIKTA, TithiClass.AMAVASYA}),
        blocked_tithis=frozenset({1, 8, 16, 23, 30}),
        preferred_lagna_modalities=(RashiModality.FIXED, RashiModality.DUAL),
        banned_panchakas=frozenset({1, 2, 8}),  # Strictly bans Agni, Mrityu, Roga
        aligned_hora_lords=frozenset(
            {PlanetBody.JUPITER, PlanetBody.VENUS, PlanetBody.MOON, PlanetBody.MARS}
        ),
        block_chaturmas=True,
        block_kharmas=True,
        block_moudhya=True,
        rejected_lagna_rashis=frozenset({Rashi.ARIES, Rashi.CANCER, Rashi.LIBRA, Rashi.CAPRICORN}),
        require_pure_4th_house=True,
        reject_janma_tara=True,
    ),
    MuhurtaEventType.LAND_PROPERTY: MuhurtaEventRule(
        event_type=MuhurtaEventType.LAND_PROPERTY,
        title="Land & Property Purchase",
        sanskrit_name="Bhumi Kraya",
        focus_houses=(4, 11),
        karaka_planets=(PlanetBody.MARS,),
        preferred_nakshatra_natures=(
            NakshatraNature.DHRUVA,
            NakshatraNature.MRIDU,
            NakshatraNature.MISHRA,
        ),
        allowed_nakshatras=frozenset({4, 5, 7, 8, 11, 12, 13, 14, 16, 17, 19, 21, 22, 26, 27}),
        boost_nakshatras=frozenset({4, 5, 12, 17, 21, 26}),
        blocked_varas=frozenset({Vara.SHANIVARA}),
        preferred_varas=frozenset(
            {Vara.MANGALAVARA, Vara.GURUVARA, Vara.SHUKRAVARA, Vara.BUDHAVARA}
        ),
        blocked_tithi_classes=frozenset({TithiClass.RIKTA, TithiClass.AMAVASYA}),
        blocked_tithis=frozenset({1, 8, 16, 23, 30}),
        preferred_lagna_modalities=(RashiModality.FIXED,),
        banned_panchakas=frozenset({1, 2, 4}),  # Raja, Agni, Mrityu banned
        aligned_hora_lords=frozenset({PlanetBody.MARS, PlanetBody.JUPITER, PlanetBody.VENUS}),
        block_pitru_paksha=True,
        block_adhika_masa=True,
        require_pure_4th_house=True,
        allow_abhijit_fallback=True,
    ),
    MuhurtaEventType.BUSINESS_OPENING: MuhurtaEventRule(
        event_type=MuhurtaEventType.BUSINESS_OPENING,
        title="Business Opening & Trade",
        sanskrit_name="Vyapara Arambha",
        focus_houses=(10, 11),
        karaka_planets=(PlanetBody.MERCURY, PlanetBody.JUPITER),
        preferred_nakshatra_natures=(
            NakshatraNature.KSHIPRA,
            NakshatraNature.MRIDU,
            NakshatraNature.DHRUVA,
        ),
        allowed_nakshatras=frozenset({1, 4, 5, 7, 8, 12, 13, 14, 15, 17, 21, 22, 23, 26, 27}),
        boost_nakshatras=frozenset({1, 8, 13, 14, 17, 27}),
        blocked_varas=frozenset({Vara.MANGALAVARA}),
        preferred_varas=frozenset({Vara.BUDHAVARA, Vara.GURUVARA, Vara.SHUKRAVARA, Vara.RAVIVARA}),
        blocked_tithi_classes=frozenset({TithiClass.RIKTA, TithiClass.AMAVASYA}),
        blocked_tithis=frozenset({1, 8, 16, 23, 30}),
        preferred_lagna_modalities=(RashiModality.FIXED, RashiModality.MOVABLE, RashiModality.DUAL),
        banned_panchakas=frozenset({1, 4, 6}),  # Chora, Raja, Mrityu banned
        aligned_hora_lords=frozenset({PlanetBody.MERCURY, PlanetBody.JUPITER, PlanetBody.SUN}),
        require_11th_over_12th=True,
        allow_abhijit_fallback=True,
    ),
    MuhurtaEventType.GOLD_JEWELRY: MuhurtaEventRule(
        event_type=MuhurtaEventType.GOLD_JEWELRY,
        title="Gold & Precious Acquisition",
        sanskrit_name="Suvarna Kraya",
        focus_houses=(2, 11),
        karaka_planets=(PlanetBody.JUPITER, PlanetBody.VENUS),
        preferred_nakshatra_natures=(
            NakshatraNature.KSHIPRA,
            NakshatraNature.DHRUVA,
            NakshatraNature.MRIDU,
        ),
        allowed_nakshatras=frozenset({1, 4, 5, 7, 8, 12, 13, 15, 17, 21, 22, 23, 26, 27}),
        boost_nakshatras=frozenset({4, 8, 13}),  # Rohini, Pushya, Hasta (plus Guru/Ravi Pushya)
        blocked_varas=frozenset({Vara.MANGALAVARA, Vara.SHANIVARA}),
        preferred_varas=frozenset({Vara.GURUVARA, Vara.SHUKRAVARA, Vara.RAVIVARA, Vara.SOMAVARA}),
        blocked_tithi_classes=frozenset({TithiClass.RIKTA, TithiClass.AMAVASYA}),
        blocked_tithis=frozenset({1, 8, 16, 23, 30}),
        preferred_lagna_modalities=(RashiModality.FIXED, RashiModality.DUAL),
        banned_panchakas=frozenset({1, 6}),
        aligned_hora_lords=frozenset({PlanetBody.JUPITER, PlanetBody.VENUS, PlanetBody.SUN}),
        require_pure_2nd_house=True,
        allow_abhijit_fallback=True,
    ),
    MuhurtaEventType.MARRIAGE: MuhurtaEventRule(
        event_type=MuhurtaEventType.MARRIAGE,
        title="Sacred Marriage Union",
        sanskrit_name="Vivaha",
        focus_houses=(7,),
        karaka_planets=(PlanetBody.VENUS, PlanetBody.JUPITER),
        preferred_nakshatra_natures=(
            NakshatraNature.DHRUVA,
            NakshatraNature.MRIDU,
            NakshatraNature.CHARA,
        ),
        allowed_nakshatras=frozenset({4, 5, 10, 12, 13, 15, 17, 19, 21, 26, 27}),
        boost_nakshatras=frozenset({4, 5, 12, 13, 15, 17, 21, 26, 27}),
        blocked_varas=frozenset({Vara.MANGALAVARA, Vara.SHANIVARA}),
        preferred_varas=frozenset({Vara.SOMAVARA, Vara.BUDHAVARA, Vara.GURUVARA, Vara.SHUKRAVARA}),
        blocked_tithi_classes=frozenset({TithiClass.RIKTA, TithiClass.AMAVASYA}),
        blocked_tithis=frozenset({1, 8, 16, 23, 30}),
        preferred_lagna_modalities=(RashiModality.DUAL, RashiModality.FIXED, RashiModality.MOVABLE),
        banned_panchakas=frozenset({1}),  # Mrityu Panchaka strictly banned
        aligned_hora_lords=frozenset({PlanetBody.VENUS, PlanetBody.JUPITER, PlanetBody.MOON}),
        require_shuddha_saptama=True,
        block_chaturmas=True,
        block_kharmas=True,
        block_moudhya=True,
        require_pure_7th_moon=True,
        reject_janma_tara=True,
    ),
    MuhurtaEventType.GENERAL_AUSPICIOUS: MuhurtaEventRule(
        event_type=MuhurtaEventType.GENERAL_AUSPICIOUS,
        title="General Auspicious Start",
        sanskrit_name="Shubha Karya",
        focus_houses=(1, 9, 10, 11),
        karaka_planets=(PlanetBody.JUPITER, PlanetBody.MERCURY),
        preferred_nakshatra_natures=(
            NakshatraNature.KSHIPRA,
            NakshatraNature.MRIDU,
            NakshatraNature.DHRUVA,
            NakshatraNature.CHARA,
        ),
        allowed_nakshatras=frozenset({1, 4, 5, 7, 8, 12, 13, 14, 15, 17, 21, 22, 23, 24, 26, 27}),
        boost_nakshatras=frozenset({1, 4, 8, 13, 17, 22, 27}),
        blocked_varas=frozenset({Vara.MANGALAVARA}),
        preferred_varas=frozenset({Vara.SOMAVARA, Vara.BUDHAVARA, Vara.GURUVARA, Vara.SHUKRAVARA}),
        blocked_tithi_classes=frozenset({TithiClass.RIKTA, TithiClass.AMAVASYA}),
        blocked_tithis=frozenset({1, 8, 16, 30}),
        preferred_lagna_modalities=(RashiModality.FIXED, RashiModality.MOVABLE, RashiModality.DUAL),
        banned_panchakas=frozenset({1}),
        aligned_hora_lords=frozenset({PlanetBody.JUPITER, PlanetBody.VENUS, PlanetBody.MERCURY}),
        allow_krishna_ashtami_caution=True,
        allow_abhijit_fallback=True,
    ),
}


def get_event_rule(event_type: MuhurtaEventType) -> MuhurtaEventRule:
    """Return the validated rule definition for ``event_type``."""
    return MUHURTA_EVENT_RULES[event_type]


@dataclass(frozen=True, slots=True)
class EclipseBlackoutRecord:
    """Single Solar/Lunar eclipse occurrence with Moon/Sun sidereal Nakshatra."""

    kind: Literal["solar", "lunar"]
    max_jd_ut: float
    nakshatra_number: int
    nakshatra_name: str


@dataclass(frozen=True, slots=True)
class BalaTrayaSummary:
    """Marriage Bala Traya (Chandra + Guru for Bride + Surya for Groom) summary."""

    guru_bala_partner: str | None = None
    guru_bala_house: int | None = None
    guru_bala_status: Literal["good", "moderate", "weak"] | None = None
    surya_bala_partner: str | None = None
    surya_bala_house: int | None = None
    surya_bala_status: Literal["good", "moderate", "weak"] | None = None
    chandra_bala_ok: bool = True
    notes: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class DoshaBhangaEntry:
    """Transparent classical Dosha neutralization (Dosha Bhanga) rule record."""

    code: str
    rule_name: str
    mitigated_issue: str
    reason: str


@dataclass(frozen=True, slots=True)
class MacroCalendarAudit:
    """Layer-1 Macro-Calendar status across Adhika Masa, Kharmas, Chaturmas, Pitru, Moudhya & Eclipses."""

    amanta_masa: str
    purnimanta_masa: str
    sun_rashi: Rashi
    is_adhika_masa: bool
    is_kharmas: bool
    is_chaturmas: bool
    is_pitru_paksha: bool
    guru_moudhya: bool
    shukra_moudhya: bool
    guru_sun_distance_deg: float
    shukra_sun_distance_deg: float
    active_flags: tuple[str, ...]
    fatal_reasons: tuple[str, ...]
    caution_reasons: tuple[str, ...]
    guru_balatva: bool = False
    guru_vriddhatva: bool = False
    shukra_balatva: bool = False
    shukra_vriddhatva: bool = False
    eclipse_blackout: bool = False
    eclipse_nakshatra_taint: bool = False
    masa_shunya_tithi: bool = False
    masa_shunya_nakshatra: bool = False
    simhastha_guru: bool = False
    vivaha_masa_tier: Literal["uttama", "madhyama", "prohibited", "not_applicable"] = (
        "not_applicable"
    )
    griha_pravesh_masa_ok: bool | None = None
    uttara_dakshinayana_ok: bool | None = None
    karaka_health_ok: bool = True
    karaka_health_notes: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class PanchangaShuddhiAudit:
    """Layer-2 5-limb Panchanga Shuddhi + Kalasha, Bhumi Shayana, Latta, Abujha & Agnivasa."""

    vara: Vara
    vara_name: str
    vara_number: int
    tithi_number: int
    tithi_name: str
    paksha: Paksha
    tithi_class: TithiClass
    nakshatra_number: int
    nakshatra_name: str
    nakshatra_nature: NakshatraNature
    yoga_number: int
    yoga_name: str
    karana_name: str
    special_yogas: tuple[str, ...]
    fatal_reasons: tuple[str, ...]
    caution_reasons: tuple[str, ...]
    bhadra_vasa: Literal["none", "swarga", "patala", "mrityuloka"] = "none"
    is_dagdha_yoga: bool = False
    is_visha_yoga: bool = False
    is_avama_tithi: bool = False
    is_yugadi_manvadi: bool = False
    is_dhanishta_panchaka: bool = False
    kalasha_chakra_count: int | None = None
    kalasha_chakra_ok: bool | None = None
    bhumi_shayana_active: bool = False
    bhumi_shayana_sankranti_caution: bool = False
    latta_planets: tuple[str, ...] = ()
    has_malefic_latta: bool = False
    abujha_muhurta: str | None = None
    agnivasa: Literal["prithvi", "akasha", "patala"] = "prithvi"
    agnivasa_exempted_by_shastra: bool = False


@dataclass(frozen=True, slots=True)
class PartnerCompatibilityAudit:
    """Layer-3 Tarabala (with 3-cycle Paryaya), Bala Traya & Ashtama Lagna result."""

    label: str
    natal_moon_nakshatra_number: int
    natal_moon_rashi: Rashi
    natal_lagna_rashi: Rashi
    tara_number: int
    tara_name: str
    tara_status: Literal["good", "caution", "rejected"]
    moon_house_from_natal_moon: int
    chandrabala_status: Literal["good", "neutral", "caution", "rejected"]
    is_ashtama_lagna_from_natal_lagna: bool
    is_ashtama_lagna_from_natal_moon: bool
    fatal_reasons: tuple[str, ...]
    caution_reasons: tuple[str, ...]
    tarabala_paryaya: int = 1
    guru_bala_house: int | None = None
    guru_bala_status: Literal["good", "moderate", "weak"] | None = None
    surya_bala_house: int | None = None
    surya_bala_status: Literal["good", "moderate", "weak"] | None = None


@dataclass(frozen=True, slots=True)
class PanchakaRahitaAudit:
    """Layer-4 Panchaka Rahita remainder computation with explicit formula inputs."""

    tithi_number: int
    weekday_number: int
    nakshatra_number: int
    lagna_rashi_number: int
    total: int
    remainder: int
    label: str
    is_clean: bool
    is_banned_for_event: bool


@dataclass(frozen=True, slots=True)
class LagnaShuddhiAudit:
    """Layer-4 Lagna house purity, Udayasta Shuddhi, Masa Shunya & Panchaka Rahita audit."""

    lagna_rashi: Rashi
    lagna_modality: RashiModality
    d9_lagna_rashi: Rashi
    eighth_house_planets: tuple[PlanetBody, ...]
    seventh_house_planets: tuple[PlanetBody, ...]
    kendra_benefics: tuple[PlanetBody, ...]
    trikona_benefics: tuple[PlanetBody, ...]
    house_11_count: int
    house_12_count: int
    panchaka_rahita: PanchakaRahitaAudit
    fatal_reasons: tuple[str, ...]
    caution_reasons: tuple[str, ...]
    strength_notes: tuple[str, ...]
    masa_shunya_lagna: bool = False
    lagna_tyajya_band: str | None = None
    udayasta_shuddhi_ok: bool = True
    udayasta_note: str | None = None
    lagna_lord: PlanetBody | None = None
    lagna_lord_house: int | None = None
    lagna_lord_weak: bool = False
    lagna_lord_neecha_bhanga: bool = False
    fourth_house_malefics: tuple[PlanetBody, ...] = ()
    seventh_house_moon_malefics: tuple[PlanetBody, ...] = ()
    twelfth_house_malefics: tuple[PlanetBody, ...] = ()
    tenth_house_malefics: tuple[PlanetBody, ...] = ()
    second_house_malefics: tuple[PlanetBody, ...] = ()
    door_facing_alignment: Literal["aligned", "mismatch", "not_applicable"] = "not_applicable"
    door_facing_note: str | None = None
    h8_malefic_aspect_planets: tuple[PlanetBody, ...] = ()
    h8_malefic_aspect_unprotected: bool = False
    h8_benefic_caution_applied: bool = False


@dataclass(frozen=True, slots=True)
class MahadoshaAudit:
    """Layer-5 Ekavimshati Mahadosha checks evaluated on a candidate window.

    Note: Classical Mahadosha #19 (Akalagarjita Vrishti - unseasonal thunder/rain) is
    documented as a non-astronomical real-time weather observation and not modeled mathematically.
    """

    kartari_dosha: bool
    kuja_ashtama: bool
    bhrigu_shatka: bool
    shad_ashta_chandra: bool
    sagraha_chandra: bool
    moon_gandanta: bool
    lagna_gandanta: bool
    sankranti_overlap: bool
    kunavamsha: bool
    detected_doshas: tuple[str, ...]
    grahanotpata_dosha: bool = False
    krura_samyuta: bool = False
    papashadvarga: bool = False
    papashadvarga_count: int = 0
    mahapata_dosha: bool = False
    ekargala_dosha: bool = False
    udayasta_dosha: bool = False
    sankranti_16_ghati: bool = False
    tithi_gandanta: bool = False
    lagna_tyajya: bool = False
    mahadosha_flags: tuple[str, ...] = ()
    advisory_doshas: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class PushkaraNavamshaInfo:
    """Canonical Pushkara Navamsha (24 x 3°20' arcs) match metadata."""

    is_active: bool
    d1_sign: Rashi
    d9_sign: Rashi | None
    arc_start_deg: float | None
    arc_end_deg: float | None


@dataclass(frozen=True, slots=True)
class PushkaraBhagaInfo:
    """Exact Pushkara Bhaga (12 canonical degrees +/- 40') proximity metadata."""

    is_active: bool
    exact_deg: float | None
    start_utc: datetime | None = None
    end_utc: datetime | None = None


@dataclass(frozen=True, slots=True)
class MicroTimingBoosters:
    """Layer-6 micro-window enhancers inside a surviving Lagna interval."""

    pushkara_navamsha: PushkaraNavamshaInfo
    pushkara_bhaga: PushkaraBhagaInfo
    abhijit_overlap: bool
    abhijit_avoided_wednesday: bool
    choghadiya_name: str
    choghadiya_quality: Literal["auspicious", "neutral", "inauspicious"]
    hora_lord: PlanetBody
    hora_aligned: bool
    booster_labels: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class MuhurtaPlanetSnapshot:
    """Compact planet placement snapshot at a window midpoint for Patrika Kundli rendering."""

    body: PlanetBody
    rashi: Rashi
    whole_sign_house: int
    degree_in_sign: float
    nakshatra_name: str
    pada: int
    is_retrograde: bool
    is_combust: bool


@dataclass(frozen=True, slots=True)
class MuhurtaKundliSnapshot:
    """Compact D1 & D9 snapshot for rendering the electional Muhurta chart."""

    midpoint_utc: datetime
    ayanamsa_deg: float
    d1_lagna_rashi: Rashi
    d1_lagna_longitude: float
    d9_lagna_rashi: Rashi
    planets: tuple[MuhurtaPlanetSnapshot, ...]


@dataclass(frozen=True, slots=True)
class MuhurtaScorecard:
    """Full 6-layer structured scorecard explaining why a window earned its verdict."""

    layer_1_macro: MacroCalendarAudit
    layer_2_panchanga: PanchangaShuddhiAudit
    layer_3_compatibility: tuple[PartnerCompatibilityAudit, ...]
    layer_4_lagna: LagnaShuddhiAudit
    layer_5_mahadosha: MahadoshaAudit
    layer_6_boosters: MicroTimingBoosters
    bala_traya: BalaTrayaSummary | None = None
    dosha_bhangas: tuple[DoshaBhangaEntry, ...] = ()


@dataclass(frozen=True, slots=True)
class MuhurtaWindow:
    """Exact electional Sumuhurtam window with full 6-layer audit & Kundli snapshot."""

    start_utc: datetime
    end_utc: datetime
    start_local_iso: str
    end_local_iso: str
    local_date: date
    duration_minutes: float
    period: Literal["day", "night"]
    verdict: MuhurtaVerdict
    lagna_rashi: Rashi
    lagna_start_deg_in_sign: float
    lagna_end_deg_in_sign: float
    d9_lagna_rashi: Rashi
    panchaka_rahita: PanchakaRahitaAudit
    pushkara_navamsha: PushkaraNavamshaInfo
    pushkara_bhaga: PushkaraBhagaInfo
    cautions: tuple[str, ...]
    disqualifiers: tuple[str, ...]
    boosters: tuple[str, ...]
    scorecard: MuhurtaScorecard
    kundli_snapshot: MuhurtaKundliSnapshot
    tarabala_paryaya: int | None = None
    bala_traya: BalaTrayaSummary | None = None
    bhadra_vasa: Literal["none", "swarga", "patala", "mrityuloka"] = "none"
    special_yogas: tuple[str, ...] = ()
    mahadosha_flags: tuple[str, ...] = ()
    dosha_bhangas: tuple[DoshaBhangaEntry, ...] = ()
    is_abhijit_fallback: bool = False
    gulika_kalam_overlap: bool = False
    applied_rule_provenance_ids: tuple[str, ...] = ()
    conflict_resolutions: tuple[str, ...] = ()
    priest_tier: PriestTier | None = None
    auspicious_highlights: tuple[str, ...] = ()
    curated_rank: int | None = None


@dataclass(frozen=True, slots=True)
class MuhurtaDailyOverview:
    """Calendar-day summary across all requested dates for calendar heatmap rendering."""

    local_date: date
    best_verdict: MuhurtaVerdict
    window_count: int
    most_favourable_count: int
    favourable_count: int
    caution_count: int
    vara: Vara
    vara_name: str
    tithi_number: int
    tithi_name: str
    paksha: Paksha
    nakshatra_number: int
    nakshatra_name: str
    yoga_name: str
    karana_name: str
    macro_flags: tuple[str, ...]
    top_reasons: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class MuhurtaSearchSummary:
    """Aggregate verdict counts across the full search range."""

    total_days: int
    total_windows: int
    most_favourable_windows: int
    favourable_windows: int
    caution_windows: int
    not_considerable_windows: int
    most_favourable_days: int
    favourable_days: int
    caution_days: int
    not_considerable_days: int


@dataclass(frozen=True, slots=True)
class MuhurtaSearchConfig:
    """Explicit calculation configuration for deterministic Muhurta computation."""

    ayanamsa: Ayanamsa = Ayanamsa.LAHIRI
    node_type: NodeType = NodeType.TRUE
    sunrise_convention: SunriseConvention = SunriseConvention.APPARENT_UPPER_LIMB
    min_window_minutes: int = 10
    daytime_only: bool = False
    include_caution_windows: bool = True
    include_rejected_windows: bool = False
    primary_partner_role: Literal["bride", "groom"] = "bride"
    strictness_mode: MuhurtaStrictnessMode = "standard"
    methodology_id: MethodologyId = "telugu_amanta_purohita_v1"
    house_entry_type: HouseEntryType = "nutan"
    door_facing: DoorFacingDirection | None = None
    mode: MuhurtaSearchMode = "find_best"


@dataclass(frozen=True, slots=True)
class MuhurtaSearchResult:
    """Complete deterministic output of ``find_sumuhurtam``."""

    engine_version: str
    event_type: MuhurtaEventType
    event_rule: MuhurtaEventRule
    from_date: date
    to_date: date
    iana_timezone: str
    config: MuhurtaSearchConfig
    summary: MuhurtaSearchSummary
    daily_overview: tuple[MuhurtaDailyOverview, ...]
    windows: tuple[MuhurtaWindow, ...]
    methodology_id: MethodologyId = "telugu_amanta_purohita_v1"
    methodology_version: str = "1.0.0"
    calendar_system: str = "amanta"
    observer_latitude: float | None = None
    observer_longitude: float | None = None
    mode: MuhurtaSearchMode = "find_best"
    date_verdict: MuhurtaDateVerdict | None = None
    avoid_reasons_plain: tuple[str, ...] = ()
    nearest_good_window: MuhurtaWindow | None = None
    curated_windows: tuple[MuhurtaWindow, ...] = ()
