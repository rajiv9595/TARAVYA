"""Pure 6-layer classical Muhurta Shastra evaluators and canonical lookup tables."""

from __future__ import annotations

from datetime import datetime
from typing import Final, Literal

from src.astro_engine.core.types import PlanetBody, normalize_degrees
from src.astro_engine.muhurta.events import (
    MUHURTA_EVENT_RULES,
    NAKSHATRA_NATURE_MAP,
    NATURAL_BENEFICS,
    NATURAL_MALEFICS,
    PANCHAKA_BANA_NAMES,
    VARA_DISPLAY_NAMES,
    VARA_TO_PANCHAKA_NUMBER,
    BalaTrayaSummary,
    DoshaBhangaEntry,
    EclipseBlackoutRecord,
    LagnaShuddhiAudit,
    MacroCalendarAudit,
    MahadoshaAudit,
    MicroTimingBoosters,
    MuhurtaEventRule,
    MuhurtaEventType,
    MuhurtaVerdict,
    NatalCompatibilityInput,
    PanchakaRahitaAudit,
    PanchangaShuddhiAudit,
    PartnerCompatibilityAudit,
    PushkaraBhagaInfo,
    PushkaraNavamshaInfo,
    TithiClass,
)
from src.astro_engine.transits.constants import TARA_METADATA
from src.astro_engine.vedic.almanac import (
    AbhijitMuhurtaWindow,
    ChoghadiyaWindow,
    HoraWindow,
    LunarCalendarInfo,
)
from src.astro_engine.vedic.config import CombustionOrbs, HoraRule
from src.astro_engine.vedic.constants import (
    DEBILITATION_SIGNS,
    SIGN_LORDS,
    VEDIC_NINE_PLANETS,
    NakshatraMeta,
    Rashi,
    circular_distance_deg,
    degree_in_sign,
    nakshatra_and_pada_from_longitude,
    rashi_from_longitude,
    rashi_modality,
    whole_sign_house,
)
from src.astro_engine.vedic.panchang import Paksha, Vara
from src.astro_engine.vedic.vargas import VargaDivision, calculate_varga_sign_and_degree

# Canonical Sarvartha Siddhi Yoga (weekday -> set of 1..27 Nakshatra numbers).
SARVARTHA_SIDDHI_TABLE: Final[dict[Vara, frozenset[int]]] = {
    Vara.RAVIVARA: frozenset({1, 8, 12, 13, 19, 21, 26}),
    Vara.SOMAVARA: frozenset({4, 5, 8, 17, 22}),
    Vara.MANGALAVARA: frozenset({1, 3, 9, 26}),
    Vara.BUDHAVARA: frozenset({3, 4, 5, 13, 17}),
    Vara.GURUVARA: frozenset({1, 7, 8, 17, 27}),
    Vara.SHUKRAVARA: frozenset({1, 7, 17, 22, 27}),
    Vara.SHANIVARA: frozenset({4, 15, 22}),
}

# Canonical Amrita Siddhi Yoga (weekday, nakshatra_number).
AMRITA_SIDDHI_PAIRS: Final[frozenset[tuple[Vara, int]]] = frozenset(
    {
        (Vara.RAVIVARA, 13),  # Hasta
        (Vara.SOMAVARA, 5),  # Mrigashira
        (Vara.MANGALAVARA, 1),  # Ashwini
        (Vara.BUDHAVARA, 17),  # Anuradha
        (Vara.GURUVARA, 8),  # Pushya
        (Vara.SHUKRAVARA, 27),  # Revati
        (Vara.SHANIVARA, 4),  # Rohini
    }
)

# Canonical 24 Pushkara Navamsha arcs: (deg_start, deg_end, resulting D9 sign).
_FIRE_PUSHKARA: Final[tuple[tuple[float, float, Rashi], ...]] = (
    (20.0, 23.0 + 1.0 / 3.0, Rashi.LIBRA),
    (26.0 + 2.0 / 3.0, 30.0, Rashi.SAGITTARIUS),
)
_EARTH_PUSHKARA: Final[tuple[tuple[float, float, Rashi], ...]] = (
    (6.0 + 2.0 / 3.0, 10.0, Rashi.PISCES),
    (13.0 + 1.0 / 3.0, 16.0 + 2.0 / 3.0, Rashi.TAURUS),
)
_AIR_PUSHKARA: Final[tuple[tuple[float, float, Rashi], ...]] = (
    (16.0 + 2.0 / 3.0, 20.0, Rashi.PISCES),
    (23.0 + 1.0 / 3.0, 26.0 + 2.0 / 3.0, Rashi.TAURUS),
)
_WATER_PUSHKARA: Final[tuple[tuple[float, float, Rashi], ...]] = (
    (0.0, 3.0 + 1.0 / 3.0, Rashi.CANCER),
    (6.0 + 2.0 / 3.0, 10.0, Rashi.VIRGO),
)

PUSHKARA_NAVAMSHA_ARCS: Final[dict[Rashi, tuple[tuple[float, float, Rashi], ...]]] = {
    Rashi.ARIES: _FIRE_PUSHKARA,
    Rashi.TAURUS: _EARTH_PUSHKARA,
    Rashi.GEMINI: _AIR_PUSHKARA,
    Rashi.CANCER: _WATER_PUSHKARA,
    Rashi.LEO: _FIRE_PUSHKARA,
    Rashi.VIRGO: _EARTH_PUSHKARA,
    Rashi.LIBRA: _AIR_PUSHKARA,
    Rashi.SCORPIO: _WATER_PUSHKARA,
    Rashi.SAGITTARIUS: _FIRE_PUSHKARA,
    Rashi.CAPRICORN: _EARTH_PUSHKARA,
    Rashi.AQUARIUS: _AIR_PUSHKARA,
    Rashi.PISCES: _WATER_PUSHKARA,
}

# Canonical 12 Pushkara Bhaga degrees (+/- 40 arcmin orb) per sign (Aries .. Pisces).
PUSHKARA_BHAGA_DEGREES: Final[dict[Rashi, float]] = {
    Rashi.ARIES: 21.0,
    Rashi.TAURUS: 14.0,
    Rashi.GEMINI: 18.0,
    Rashi.CANCER: 8.0,
    Rashi.LEO: 19.0,
    Rashi.VIRGO: 9.0,
    Rashi.LIBRA: 24.0,
    Rashi.SCORPIO: 11.0,
    Rashi.SAGITTARIUS: 23.0,
    Rashi.CAPRICORN: 14.0,
    Rashi.AQUARIUS: 19.0,
    Rashi.PISCES: 9.0,
}
PUSHKARA_BHAGA_ORB_DEG: Final[float] = 40.0 / 60.0

GANDANTA_ARC_DEG: Final[float] = 3.0 + 1.0 / 3.0  # 3°20' on either side of 0/120/240 deg
_SANKRANTI_ORB_DEG: Final[float] = 0.25  # Core ~15' (~6h? ~6h=0.25d; 16 ghatis = 6h24m = 16/60 d)
SIXTEEN_GHATI_DAYS: Final[float] = 16.0 / 60.0  # 6 hours 24 minutes (0.266667 days)
TITHI_GANDANTA_MINUTES: Final[float] = 48.0  # Last/first 2 Ghatis of Purna/Nanda Tithis
DHANISHTA_PANCHAKA_MIN_LON_DEG: Final[float] = 300.0  # 2nd half of Dhanishta (#23) through Revati

_BANNED_YOGAS: Final[frozenset[str]] = frozenset({"Vyatipata", "Vaidhriti"})
_OPENING_DEFECT_YOGA_MINUTES: Final[dict[str, float]] = {
    "Atiganda": 144.0,  # 6 Ghatis
    "Ganda": 144.0,  # 6 Ghatis
    "Shula": 120.0,  # 5 Ghatis
}
_EKARGALA_YOGAS: Final[frozenset[str]] = frozenset(
    {"Vishkambha", "Atiganda", "Shula", "Ganda", "Vyaghata", "Vajra", "Parigha"}
)
_HARSH_FIXED_KARANAS: Final[frozenset[str]] = frozenset({"Shakuni", "Chatushpada", "Naga"})
_DEFAULT_COMBUSTION_ORBS: Final[CombustionOrbs] = CombustionOrbs()

# Canonical Bhadra Vasa (Vishti Karana abode by transiting Moon sign).
_MRITYULOKA_BHADRA_RASHIS: Final[frozenset[Rashi]] = frozenset(
    {Rashi.CANCER, Rashi.LEO, Rashi.AQUARIUS, Rashi.PISCES}
)
_SWARGA_BHADRA_RASHIS: Final[frozenset[Rashi]] = frozenset(
    {Rashi.ARIES, Rashi.TAURUS, Rashi.GEMINI, Rashi.SCORPIO}
)
_PATALA_BHADRA_RASHIS: Final[frozenset[Rashi]] = frozenset(
    {Rashi.VIRGO, Rashi.LIBRA, Rashi.SAGITTARIUS, Rashi.CAPRICORN}
)

# Canonical Rasi Visha Ghatika (Lagna Tyajya - 3-degree poisoned bands across all 12 signs).
RASI_VISHA_GHATIKA_BANDS: Final[dict[Rashi, tuple[float, float]]] = {
    Rashi.ARIES: (0.0, 3.0),
    Rashi.TAURUS: (0.0, 3.0),
    Rashi.GEMINI: (13.5, 16.5),
    Rashi.CANCER: (27.0, 30.0),
    Rashi.LEO: (13.5, 16.5),
    Rashi.VIRGO: (0.0, 3.0),
    Rashi.LIBRA: (13.5, 16.5),
    Rashi.SCORPIO: (27.0, 30.0),
    Rashi.SAGITTARIUS: (0.0, 3.0),
    Rashi.CAPRICORN: (27.0, 30.0),
    Rashi.AQUARIUS: (13.5, 16.5),
    Rashi.PISCES: (27.0, 30.0),
}

# Canonical Dagdha Yoga (weekday -> Tithi 1..15 across Shukla & Krishna Pakshas).
DAGDHA_YOGA_TITHIS: Final[dict[Vara, int]] = {
    Vara.RAVIVARA: 12,
    Vara.SOMAVARA: 11,
    Vara.MANGALAVARA: 5,
    Vara.BUDHAVARA: 3,
    Vara.GURUVARA: 6,
    Vara.SHUKRAVARA: 8,
    Vara.SHANIVARA: 9,
}

# Explicit canonical Visha Yoga (weekday -> Tithi 1..15 across Pakshas).
VISHA_YOGA_TITHIS: Final[dict[Vara, int]] = {
    Vara.RAVIVARA: 4,
    Vara.SOMAVARA: 6,
    Vara.MANGALAVARA: 7,
    Vara.BUDHAVARA: 2,
    Vara.GURUVARA: 8,
    Vara.SHUKRAVARA: 9,
    Vara.SHANIVARA: 7,
}

# Complete 7-weekday Siddha Yoga (weekday -> auspicious Tithi 1..15 set, excluding Visha/Dagdha).
SIDDHA_YOGA_TITHIS: Final[dict[Vara, frozenset[int]]] = {
    Vara.RAVIVARA: frozenset({1, 6, 7, 10}),
    Vara.SOMAVARA: frozenset({2, 5, 10, 15}),
    Vara.MANGALAVARA: frozenset({3, 8, 13}),
    Vara.BUDHAVARA: frozenset({2, 7, 12}),
    Vara.GURUVARA: frozenset({5, 10, 15}),
    Vara.SHUKRAVARA: frozenset({1, 6, 11}),
    Vara.SHANIVARA: frozenset({4, 14}),
}

# Canonical Tripushkara & Dwipushkara Yogas (Sun/Tue/Sat + Bhadra Tithi {2, 7, 12}).
_PUSHKARA_WEEKDAYS: Final[frozenset[Vara]] = frozenset(
    {Vara.RAVIVARA, Vara.MANGALAVARA, Vara.SHANIVARA}
)
_BHADRA_TITHIS_15: Final[frozenset[int]] = frozenset({2, 7, 12})
TRIPUSHKARA_NAKSHATRAS: Final[frozenset[int]] = frozenset({3, 7, 12, 16, 21, 25})
DWIPUSHKARA_NAKSHATRAS: Final[frozenset[int]] = frozenset({5, 14, 23})

# Explicit Masa Shunya Tithis (1..30 Amanta resolved explicitly across Shukla & Krishna Pakshas).
MASA_SHUNYA_TITHIS: Final[dict[str, frozenset[int]]] = {
    "Chaitra": frozenset({8, 9, 23, 24}),
    "Vaishakha": frozenset({12, 27}),
    "Jyeshtha": frozenset({13, 29}),
    "Ashadha": frozenset({6, 22}),
    "Shravana": frozenset({2, 3, 17, 18}),
    "Bhadrapada": frozenset({1, 2, 16, 17}),
    "Ashwin": frozenset({10, 11, 25, 26}),
    "Kartika": frozenset({14, 20}),
    "Margashirsha": frozenset({7, 8, 22, 23}),
    "Pausha": frozenset({4, 5, 19, 20}),
    "Magha": frozenset({6, 20}),
    "Phalguna": frozenset({3, 19}),
}

MASA_SHUNYA_NAKSHATRAS: Final[dict[str, frozenset[int]]] = {
    "Chaitra": frozenset({1, 4}),
    "Vaishakha": frozenset({14, 15}),
    "Jyeshtha": frozenset({8, 21}),
    "Ashadha": frozenset({11, 23}),
    "Shravana": frozenset({20, 27}),
    "Bhadrapada": frozenset({24, 27}),
    "Ashwin": frozenset({25}),
    "Kartika": frozenset({3, 10}),
    "Margashirsha": frozenset({14, 16}),
    "Pausha": frozenset({1, 13}),
    "Magha": frozenset({6, 22}),
    "Phalguna": frozenset({2, 18}),
}

MASA_SHUNYA_LAGNAS: Final[dict[str, frozenset[Rashi]]] = {
    "Chaitra": frozenset({Rashi.LEO}),
    "Vaishakha": frozenset({Rashi.VIRGO}),
    "Jyeshtha": frozenset({Rashi.LIBRA}),
    "Ashadha": frozenset({Rashi.SCORPIO}),
    "Shravana": frozenset({Rashi.SAGITTARIUS}),
    "Bhadrapada": frozenset({Rashi.CAPRICORN}),
    "Ashwin": frozenset({Rashi.AQUARIUS}),
    "Kartika": frozenset({Rashi.PISCES}),
    "Margashirsha": frozenset({Rashi.ARIES}),
    "Pausha": frozenset({Rashi.TAURUS}),
    "Magha": frozenset({Rashi.GEMINI}),
    "Phalguna": frozenset({Rashi.CANCER}),
}

YUGADI_MASA_TITHIS: Final[frozenset[tuple[str, int]]] = frozenset(
    {
        ("Vaishakha", 3),
        ("Kartika", 9),
        ("Bhadrapada", 28),
        ("Magha", 30),
    }
)
MANVADI_MASA_TITHIS: Final[frozenset[tuple[str, int]]] = frozenset(
    {
        ("Chaitra", 3),
        ("Chaitra", 15),
        ("Jyeshtha", 15),
        ("Ashadha", 10),
        ("Ashadha", 15),
        ("Shravana", 23),
        ("Bhadrapada", 3),
        ("Ashwin", 9),
        ("Kartika", 12),
        ("Kartika", 15),
        ("Pausha", 11),
        ("Magha", 7),
        ("Phalguna", 15),
        ("Phalguna", 30),
    }
)

_TARABALA_GOOD: Final[frozenset[int]] = frozenset({2, 4, 6, 8, 9})
_TARABALA_REJECTED: Final[frozenset[int]] = frozenset({3, 5, 7})
_CHANDRABALA_GOOD: Final[frozenset[int]] = frozenset({1, 3, 6, 7, 10, 11})
_CHANDRABALA_CAUTION: Final[frozenset[int]] = frozenset({4, 12})

_GURU_BALA_GOOD: Final[frozenset[int]] = frozenset({2, 5, 7, 9, 11})
_GURU_BALA_MODERATE: Final[frozenset[int]] = frozenset({1, 3, 6, 10})
_SURYA_BALA_GOOD: Final[frozenset[int]] = frozenset({3, 6, 10, 11})
_SURYA_BALA_MODERATE: Final[frozenset[int]] = frozenset({1, 2, 5, 7, 9})
_BENEFIC_D9_RASHIS: Final[frozenset[Rashi]] = frozenset(
    {
        Rashi.TAURUS,
        Rashi.GEMINI,
        Rashi.CANCER,
        Rashi.VIRGO,
        Rashi.LIBRA,
        Rashi.SAGITTARIUS,
        Rashi.PISCES,
    }
)
_SHADVARGA_DIVISIONS: Final[tuple[VargaDivision, ...]] = (
    VargaDivision.D1,
    VargaDivision.D2,
    VargaDivision.D3,
    VargaDivision.D9,
    VargaDivision.D12,
    VargaDivision.D30,
)
_CONSTRUCTIVE_PUSHKARA_EVENTS: Final[frozenset[MuhurtaEventType]] = frozenset(
    {
        MuhurtaEventType.GOLD_JEWELRY,
        MuhurtaEventType.LAND_PROPERTY,
        MuhurtaEventType.NEW_VEHICLE,
        MuhurtaEventType.BUSINESS_OPENING,
        MuhurtaEventType.GENERAL_AUSPICIOUS,
    }
)


def tithi_class_from_number(tithi_number: int) -> TithiClass:
    """Classify Tithi (1..30) into Nanda/Bhadra/Jaya/Rikta/Purna/Amavasya."""
    if tithi_number == 30:
        return TithiClass.AMAVASYA
    rem = ((tithi_number - 1) % 15) % 5
    if rem == 0:
        return TithiClass.NANDA
    if rem == 1:
        return TithiClass.BHADRA
    if rem == 2:
        return TithiClass.JAYA
    if rem == 3:
        return TithiClass.RIKTA
    return TithiClass.PURNA


def is_gandanta_longitude(longitude: float) -> bool:
    """Return True if ``longitude`` falls within 3°20' of a Water-Fire Rashi junction."""
    norm = normalize_degrees(longitude)
    for junction in (0.0, 120.0, 240.0):
        if circular_distance_deg(norm, junction) <= GANDANTA_ARC_DEG + 1e-9:
            return True
    return False


def is_kharmas_sun(sun_rashi: Rashi) -> bool:
    """Return True during Dhanu or Meena Sankranti (Sun in Sagittarius or Pisces)."""
    return sun_rashi in (Rashi.SAGITTARIUS, Rashi.PISCES)


def is_chaturmas_period(amanta_masa: str, tithi_number: int) -> bool:
    """Return True from Ashadha Shukla 11 through Kartika Shukla 11 (Amanta lunar calendar)."""
    if amanta_masa == "Ashadha":
        return 11 <= tithi_number <= 30
    if amanta_masa in ("Shravana", "Bhadrapada", "Ashwin"):
        return True
    if amanta_masa == "Kartika":
        return 1 <= tithi_number <= 11
    return False


def is_pitru_paksha_period(amanta_masa: str, tithi_number: int) -> bool:
    """Return True during Bhadrapada Krishna Paksha (Tithis 16..30 under Amanta naming)."""
    return amanta_masa == "Bhadrapada" and 16 <= tithi_number <= 30


def classify_bhadra_vasa(moon_rashi: Rashi) -> Literal["swarga", "patala", "mrityuloka"]:
    """Classify Vishti (Bhadra) Karana abode from transiting Moon sign."""
    if moon_rashi in _MRITYULOKA_BHADRA_RASHIS:
        return "mrityuloka"
    if moon_rashi in _SWARGA_BHADRA_RASHIS:
        return "swarga"
    return "patala"


def find_lagna_tyajya_band(lagna_longitude: float) -> str | None:
    """Return poisoned Lagna degree band (Rasi Visha Ghatika) if active, else None."""
    rashi = rashi_from_longitude(lagna_longitude)
    deg = degree_in_sign(lagna_longitude)
    band_start, band_end = RASI_VISHA_GHATIKA_BANDS[rashi]
    if band_start - 1e-6 <= deg <= band_end + 1e-6:
        s_deg = int(band_start)
        s_min = round((band_start - s_deg) * 60.0)
        e_deg = int(band_end)
        e_min = round((band_end - e_deg) * 60.0)
        return f"{s_deg}°{s_min:02d}'-{e_deg}°{e_min:02d}'"
    return None


def evaluate_macro_calendar_layer(
    *,
    rule: MuhurtaEventRule,
    lunar_info: LunarCalendarInfo,
    tithi_number: int,
    sun_longitude: float,
    jupiter_longitude: float,
    venus_longitude: float,
    venus_is_retrograde: bool,
    moon_nakshatra_number: int | None = None,
    jd_ut: float | None = None,
    eclipses: tuple[EclipseBlackoutRecord, ...] = (),
    guru_balatva: bool = False,
    guru_vriddhatva: bool = False,
    shukra_balatva: bool = False,
    shukra_vriddhatva: bool = False,
) -> MacroCalendarAudit:
    """Evaluate Layer 1: Macro blackouts, Balatva/Vriddhatva, Eclipses & Masa Shunya."""
    kharmas = is_kharmas_sun(lunar_info.sun_rashi)
    chaturmas = is_chaturmas_period(lunar_info.amanta_masa, tithi_number)
    pitru = is_pitru_paksha_period(lunar_info.amanta_masa, tithi_number)

    guru_orb = _DEFAULT_COMBUSTION_ORBS.orb_for(PlanetBody.JUPITER, is_retrograde=False) or 11.0
    shukra_orb = (
        _DEFAULT_COMBUSTION_ORBS.orb_for(PlanetBody.VENUS, is_retrograde=venus_is_retrograde)
        or 10.0
    )
    guru_dist = circular_distance_deg(jupiter_longitude, sun_longitude)
    shukra_dist = circular_distance_deg(venus_longitude, sun_longitude)
    guru_moudhya = guru_dist <= guru_orb
    shukra_moudhya = shukra_dist <= shukra_orb

    eclipse_blackout = False
    eclipse_nakshatra_taint = False
    eclipse_labels: list[str] = []
    if jd_ut is not None and eclipses:
        for ecl in eclipses:
            if abs(jd_ut - ecl.max_jd_ut) <= 3.0 + 1e-6:
                eclipse_blackout = True
                eclipse_labels.append(f"{ecl.kind.title()} Eclipse Window (±3d)")
            if (
                moon_nakshatra_number is not None
                and 0.0 <= (jd_ut - ecl.max_jd_ut) <= 183.0
                and ecl.nakshatra_number == moon_nakshatra_number
            ):
                eclipse_nakshatra_taint = True
                eclipse_labels.append(
                    f"Grahanotpata Taint ({ecl.nakshatra_name} {ecl.kind} eclipse <6m)"
                )

    shunya_tithis = MASA_SHUNYA_TITHIS.get(lunar_info.amanta_masa, frozenset())
    masa_shunya_tithi = (not lunar_info.is_adhika_masa) and (tithi_number in shunya_tithis)
    shunya_naks = MASA_SHUNYA_NAKSHATRAS.get(lunar_info.amanta_masa, frozenset())
    masa_shunya_nak = (
        moon_nakshatra_number is not None
        and (not lunar_info.is_adhika_masa)
        and (moon_nakshatra_number in shunya_naks)
    )

    active_flags: list[str] = []
    fatal: list[str] = []
    caution: list[str] = []

    if lunar_info.is_adhika_masa:
        active_flags.append("Adhika Masa")
        if rule.block_adhika_masa:
            fatal.append("Adhika Masa (intercalary lunar month)")
    if kharmas:
        active_flags.append("Kharmas")
        if rule.block_kharmas:
            fatal.append("Kharmas (Sun transiting Sagittarius/Pisces)")
    if chaturmas:
        active_flags.append("Chaturmas")
        if rule.block_chaturmas:
            fatal.append("Chaturmas (Ashadha Shukla 11 to Kartika Shukla 11)")
    if pitru:
        active_flags.append("Pitru Paksha")
        if rule.block_pitru_paksha:
            fatal.append("Pitru Paksha (Bhadrapada Krishna Paksha)")
    if guru_moudhya:
        active_flags.append("Guru Moudhya")
        msg = f"Guru Moudhya (Jupiter combust {guru_dist:.2f}° from Sun, orb {guru_orb:.0f}°)"
        if rule.block_moudhya:
            fatal.append(msg)
        elif PlanetBody.JUPITER in rule.karaka_planets:
            caution.append(msg)
    if shukra_moudhya:
        active_flags.append("Shukra Moudhya")
        msg = f"Shukra Moudhya (Venus combust {shukra_dist:.2f}° from Sun, orb {shukra_orb:.0f}°)"
        if rule.block_moudhya:
            fatal.append(msg)
        elif PlanetBody.VENUS in rule.karaka_planets:
            caution.append(msg)

    strict_balatva_event = rule.event_type in (
        MuhurtaEventType.MARRIAGE,
        MuhurtaEventType.GRIHA_PRAVESH,
    )
    for flag, label, msg in (
        (
            guru_vriddhatva,
            "Guru Vriddhatva",
            "Guru Vriddhatva (3d pre-combustion decline)",
        ),
        (guru_balatva, "Guru Balatva", "Guru Balatva (3d post-rising infancy)"),
        (
            shukra_vriddhatva,
            "Shukra Vriddhatva",
            "Shukra Vriddhatva (3d pre-combustion decline)",
        ),
        (shukra_balatva, "Shukra Balatva", "Shukra Balatva (3d post-rising infancy)"),
    ):
        if flag:
            active_flags.append(label)
            if strict_balatva_event:
                fatal.append(msg)
            else:
                caution.append(msg)

    if eclipse_blackout:
        active_flags.append("Eclipse Blackout (±3d)")
        fatal.append(f"Eclipse Blackout (±3d around {' / '.join(dict.fromkeys(eclipse_labels))})")
    if eclipse_nakshatra_taint:
        active_flags.append("Eclipse-Tainted Nakshatra")
        if rule.event_type == MuhurtaEventType.MARRIAGE:
            fatal.append("Grahanotpata Dosha: Nakshatra tainted by eclipse within 6 months")
        else:
            caution.append("Grahanotpata advisory: Nakshatra eclipsed within past 6 months")

    if masa_shunya_tithi:
        active_flags.append("Masa Shunya Tithi")
        caution.append(f"Masa Shunya Tithi (#{tithi_number} in {lunar_info.amanta_masa})")
    if masa_shunya_nak:
        active_flags.append("Masa Shunya Nakshatra")
        caution.append(
            f"Masa Shunya Nakshatra (#{moon_nakshatra_number} in {lunar_info.amanta_masa})"
        )
    if masa_shunya_tithi and masa_shunya_nak and strict_balatva_event:
        fatal.append(f"Dual Masa Shunya (Tithi & Star) in {lunar_info.amanta_masa}")

    return MacroCalendarAudit(
        amanta_masa=lunar_info.amanta_masa,
        purnimanta_masa=lunar_info.purnimanta_masa,
        sun_rashi=lunar_info.sun_rashi,
        is_adhika_masa=lunar_info.is_adhika_masa,
        is_kharmas=kharmas,
        is_chaturmas=chaturmas,
        is_pitru_paksha=pitru,
        guru_moudhya=guru_moudhya,
        shukra_moudhya=shukra_moudhya,
        guru_sun_distance_deg=round(guru_dist, 4),
        shukra_sun_distance_deg=round(shukra_dist, 4),
        active_flags=tuple(dict.fromkeys(active_flags)),
        fatal_reasons=tuple(dict.fromkeys(fatal)),
        caution_reasons=tuple(dict.fromkeys(caution)),
        guru_balatva=guru_balatva,
        guru_vriddhatva=guru_vriddhatva,
        shukra_balatva=shukra_balatva,
        shukra_vriddhatva=shukra_vriddhatva,
        eclipse_blackout=eclipse_blackout,
        eclipse_nakshatra_taint=eclipse_nakshatra_taint,
        masa_shunya_tithi=masa_shunya_tithi,
        masa_shunya_nakshatra=masa_shunya_nak,
    )


def detect_special_panchang_yogas(
    *,
    vara: Vara,
    tithi_number: int | None = None,
    nakshatra_number: int,
    rule: MuhurtaEventRule,
) -> tuple[str, ...]:
    """Detect Sarvartha Siddhi, Amrita Siddhi, Tripushkara, Dwipushkara, Siddha & Pushya yogas."""
    yogas: list[str] = []
    if vara == Vara.GURUVARA and nakshatra_number == 8:
        if rule.event_type != MuhurtaEventType.MARRIAGE:
            yogas.append("Guru Pushya Amrita Siddhi Yoga")
    elif vara == Vara.RAVIVARA and nakshatra_number == 8 and vara not in rule.blocked_varas:
        yogas.append("Ravi Pushya Yoga")

    if nakshatra_number in SARVARTHA_SIDDHI_TABLE[vara]:
        yogas.append("Sarvartha Siddhi Yoga")
    if (vara, nakshatra_number) in AMRITA_SIDDHI_PAIRS and (
        rule.event_type != MuhurtaEventType.MARRIAGE or nakshatra_number != 8
    ):
        yogas.append("Amrita Siddhi Yoga")

    if tithi_number is not None:
        t15 = ((tithi_number - 1) % 15) + 1
        t_class = tithi_class_from_number(tithi_number)
        if (
            vara in _PUSHKARA_WEEKDAYS
            and t15 in _BHADRA_TITHIS_15
            and vara not in rule.blocked_varas
            and rule.event_type in _CONSTRUCTIVE_PUSHKARA_EVENTS
        ):
            if nakshatra_number in TRIPUSHKARA_NAKSHATRAS:
                yogas.append("Tripushkara Yoga (3x Prosperity)")
            elif nakshatra_number in DWIPUSHKARA_NAKSHATRAS:
                yogas.append("Dwipushkara Yoga (2x Prosperity)")

        if (
            t15 in SIDDHA_YOGA_TITHIS.get(vara, frozenset())
            and t15 != DAGDHA_YOGA_TITHIS[vara]
            and t15 != VISHA_YOGA_TITHIS[vara]
            and vara not in rule.blocked_varas
            and t_class not in rule.blocked_tithi_classes
            and tithi_number not in rule.blocked_tithis
        ):
            yogas.append("Siddha Yoga")

    if nakshatra_number in rule.boost_nakshatras and vara in rule.preferred_varas:
        yogas.append("Vara-Nakshatra Alignment")
    return tuple(dict.fromkeys(yogas))


def evaluate_panchanga_shuddhi_layer(
    *,
    rule: MuhurtaEventRule,
    vara: Vara,
    tithi_number: int,
    tithi_name: str,
    paksha: Paksha,
    nakshatra: NakshatraMeta,
    yoga_number: int,
    yoga_name: str,
    karana_name: str,
    moon_rashi: Rashi = Rashi.CANCER,
    moon_longitude: float | None = None,
    amanta_masa: str | None = None,
    yoga_elapsed_minutes: float | None = None,
    is_avama_tithi: bool = False,
) -> PanchangaShuddhiAudit:
    """Evaluate Layer 2: 5-limb Panchanga Shuddhi, Bhadra Vasa, Blemishes & Siddhi Yogas."""
    t_class = tithi_class_from_number(tithi_number)
    nak_nature = NAKSHATRA_NATURE_MAP[nakshatra.number]
    vara_num = VARA_TO_PANCHAKA_NUMBER[vara]
    vara_name = VARA_DISPLAY_NAMES[vara]
    t15 = ((tithi_number - 1) % 15) + 1

    fatal: list[str] = []
    caution: list[str] = []

    if vara in rule.blocked_varas:
        fatal.append(f"Inauspicious weekday ({vara_name}) blocked for {rule.sanskrit_name}")
    if t_class in rule.blocked_tithi_classes or tithi_number in rule.blocked_tithis:
        fatal.append(f"Blocked Tithi: {paksha.value.title()} {tithi_name} ({t_class.value})")
    if nakshatra.number not in rule.allowed_nakshatras:
        fatal.append(
            f"Nakshatra {nakshatra.name} ({nak_nature.value}) unsuitable for {rule.sanskrit_name}"
        )

    if yoga_name in _BANNED_YOGAS:
        fatal.append(f"Excluded Nitya Yoga: {yoga_name}")
    elif yoga_name in _OPENING_DEFECT_YOGA_MINUTES:
        cutoff = _OPENING_DEFECT_YOGA_MINUTES[yoga_name]
        if yoga_elapsed_minutes is None or yoga_elapsed_minutes <= cutoff + 1e-6:
            ghatis = 5 if yoga_name == "Shula" else 6
            fatal.append(f"{yoga_name} Yoga initial {ghatis} Ghatis ({cutoff:.0f}m) excluded")
        else:
            caution.append(f"Post-opening-Ghati {yoga_name} Yoga advisory")

    bhadra_vasa: Literal["none", "swarga", "patala", "mrityuloka"] = "none"
    if karana_name == "Vishti":
        bhadra_vasa = classify_bhadra_vasa(moon_rashi)
        if bhadra_vasa == "mrityuloka":
            fatal.append(f"Vishti (Bhadra) Karana in Mrityuloka ({moon_rashi.name.title()} Moon)")
        elif rule.event_type == MuhurtaEventType.MARRIAGE:
            fatal.append(
                f"Vishti (Bhadra) Karana ({bhadra_vasa.title()} abode) avoided in Marriage"
            )
        else:
            caution.append(
                f"Vishti (Bhadra) Karana resides in {bhadra_vasa.title()} (non-Earth abode)"
            )
    elif karana_name in _HARSH_FIXED_KARANAS:
        fatal.append(f"Inauspicious fixed Karana: {karana_name}")
    elif karana_name == "Kimstughna" and rule.event_type in (
        MuhurtaEventType.MARRIAGE,
        MuhurtaEventType.GRIHA_PRAVESH,
    ):
        caution.append("Kimstughna fixed Karana (Shukla Pratipada initial half)")

    is_dagdha = t15 == DAGDHA_YOGA_TITHIS[vara]
    is_visha = t15 == VISHA_YOGA_TITHIS[vara]
    is_yugadi_manvadi = amanta_masa is not None and (
        (amanta_masa, tithi_number) in YUGADI_MASA_TITHIS
        or (amanta_masa, tithi_number) in MANVADI_MASA_TITHIS
    )
    is_dhanishta_panchaka = (
        moon_longitude is not None
        and normalize_degrees(moon_longitude) >= DHANISHTA_PANCHAKA_MIN_LON_DEG - 1e-6
    )

    if is_dagdha:
        if rule.event_type == MuhurtaEventType.MARRIAGE:
            fatal.append(f"Dagdha Yoga ({vara_name} + {tithi_name} burnt combination)")
        else:
            caution.append(f"Dagdha Yoga ({vara_name} + {tithi_name}) advisory")
    if is_visha:
        caution.append(f"Visha Yoga ({vara_name} + {tithi_name}) weekday-tithi friction")
    if is_avama_tithi:
        caution.append("Avama Tithi (Kshaya lunar transition day)")
    if is_yugadi_manvadi and rule.event_type in (
        MuhurtaEventType.MARRIAGE,
        MuhurtaEventType.GRIHA_PRAVESH,
    ):
        caution.append(f"Yugadi/Manvadi Tithi ({amanta_masa} #{tithi_number}) Shradha observance")
    if is_dhanishta_panchaka and rule.event_type in (
        MuhurtaEventType.GRIHA_PRAVESH,
        MuhurtaEventType.LAND_PROPERTY,
    ):
        caution.append(
            "Dhanishta Panchaka (Moon in 2nd half Dhanishta-Revati) construction caution"
        )

    special_yogas = detect_special_panchang_yogas(
        vara=vara,
        tithi_number=tithi_number,
        nakshatra_number=nakshatra.number,
        rule=rule,
    )

    return PanchangaShuddhiAudit(
        vara=vara,
        vara_name=vara_name,
        vara_number=vara_num,
        tithi_number=tithi_number,
        tithi_name=tithi_name,
        paksha=paksha,
        tithi_class=t_class,
        nakshatra_number=nakshatra.number,
        nakshatra_name=nakshatra.name,
        nakshatra_nature=nak_nature,
        yoga_number=yoga_number,
        yoga_name=yoga_name,
        karana_name=karana_name,
        special_yogas=special_yogas,
        fatal_reasons=tuple(dict.fromkeys(fatal)),
        caution_reasons=tuple(dict.fromkeys(caution)),
        bhadra_vasa=bhadra_vasa,
        is_dagdha_yoga=is_dagdha,
        is_visha_yoga=is_visha,
        is_avama_tithi=is_avama_tithi,
        is_yugadi_manvadi=is_yugadi_manvadi,
        is_dhanishta_panchaka=is_dhanishta_panchaka,
    )


def evaluate_partner_compatibility(
    *,
    natal: NatalCompatibilityInput,
    muhurta_moon_longitude: float,
    muhurta_lagna_rashi: Rashi | None = None,
    jupiter_longitude: float | None = None,
    sun_longitude: float | None = None,
) -> PartnerCompatibilityAudit:
    """Evaluate Layer 3: Tarabala (3-cycle Paryaya), Chandrabala, Guru/Surya Bala & Ashtama Lagna."""
    natal_nak, _, _ = nakshatra_and_pada_from_longitude(natal.natal_moon_longitude)
    natal_moon_rashi = rashi_from_longitude(natal.natal_moon_longitude)

    muhurta_nak, _, _ = nakshatra_and_pada_from_longitude(muhurta_moon_longitude)
    muhurta_moon_rashi = rashi_from_longitude(muhurta_moon_longitude)

    step_27 = (muhurta_nak.number - natal_nak.number) % 27
    paryaya = (step_27 // 9) + 1
    tara_num = (step_27 % 9) + 1
    tara_name, _ = TARA_METADATA[tara_num]

    fatal: list[str] = []
    caution: list[str] = []

    tara_status: Literal["good", "caution", "rejected"]
    if tara_num in _TARABALA_REJECTED:
        if paryaya == 1:
            tara_status = "rejected"
            fatal.append(
                f"Adverse 1st-Paryaya Tarabala for {natal.label}: {tara_name} ({tara_num}, cycle 1)"
            )
        elif paryaya == 2:
            tara_status = "caution"
            caution.append(
                f"2nd-Paryaya Tarabala caution for {natal.label}: {tara_name} ({tara_num}, cycle 2)"
            )
        else:
            tara_status = "caution"
            caution.append(
                f"3rd-Paryaya Tarabala mild advisory for {natal.label}: {tara_name} ({tara_num}, cycle 3)"
            )
    elif tara_num == 1:
        tara_status = "caution"
        caution.append(f"Janma Tara (1) caution for {natal.label}")
    else:
        tara_status = "good"

    moon_house = whole_sign_house(muhurta_moon_rashi, natal_moon_rashi)
    chandra_status: Literal["good", "neutral", "caution", "rejected"]
    if moon_house == 8:
        chandra_status = "rejected"
        fatal.append(f"Chandrashtama (Moon in 8th from natal Moon) for {natal.label}")
    elif moon_house in _CHANDRABALA_GOOD:
        chandra_status = "good"
    elif moon_house in _CHANDRABALA_CAUTION:
        chandra_status = "caution"
        caution.append(f"Chandrabala caution (Moon in {moon_house}th house) for {natal.label}")
    else:
        chandra_status = "neutral"

    guru_house: int | None = None
    guru_status: Literal["good", "moderate", "weak"] | None = None
    if jupiter_longitude is not None:
        jup_rashi = rashi_from_longitude(jupiter_longitude)
        guru_house = whole_sign_house(jup_rashi, natal_moon_rashi)
        if guru_house in _GURU_BALA_GOOD:
            guru_status = "good"
        elif guru_house in _GURU_BALA_MODERATE:
            guru_status = "moderate"
        else:
            guru_status = "weak"

    surya_house: int | None = None
    surya_status: Literal["good", "moderate", "weak"] | None = None
    if sun_longitude is not None:
        sun_rashi = rashi_from_longitude(sun_longitude)
        surya_house = whole_sign_house(sun_rashi, natal_moon_rashi)
        if surya_house in _SURYA_BALA_GOOD:
            surya_status = "good"
        elif surya_house in _SURYA_BALA_MODERATE:
            surya_status = "moderate"
        else:
            surya_status = "weak"

    ashtama_from_lagna = False
    ashtama_from_moon = False
    if muhurta_lagna_rashi is not None:
        ashtama_from_lagna = whole_sign_house(muhurta_lagna_rashi, natal.natal_lagna_rashi) == 8
        ashtama_from_moon = whole_sign_house(muhurta_lagna_rashi, natal_moon_rashi) == 8
        if ashtama_from_lagna:
            fatal.append(f"Ashtama Lagna Dosha (rising in 8th from {natal.label} natal Lagna)")
        if ashtama_from_moon:
            fatal.append(f"Ashtama Lagna Dosha (rising in 8th from {natal.label} natal Moon)")

    return PartnerCompatibilityAudit(
        label=natal.label,
        natal_moon_nakshatra_number=natal_nak.number,
        natal_moon_rashi=natal_moon_rashi,
        natal_lagna_rashi=natal.natal_lagna_rashi,
        tara_number=tara_num,
        tara_name=tara_name,
        tara_status=tara_status,
        moon_house_from_natal_moon=moon_house,
        chandrabala_status=chandra_status,
        is_ashtama_lagna_from_natal_lagna=ashtama_from_lagna,
        is_ashtama_lagna_from_natal_moon=ashtama_from_moon,
        fatal_reasons=tuple(fatal),
        caution_reasons=tuple(caution),
        tarabala_paryaya=paryaya,
        guru_bala_house=guru_house,
        guru_bala_status=guru_status,
        surya_bala_house=surya_house,
        surya_bala_status=surya_status,
    )


def evaluate_bala_traya(
    *,
    rule: MuhurtaEventRule,
    compatibilities: tuple[PartnerCompatibilityAudit, ...],
    primary_partner_role: Literal["bride", "groom"] = "bride",
) -> tuple[BalaTrayaSummary | None, tuple[str, ...], tuple[str, ...]]:
    """Evaluate classical Marriage Bala Traya (Chandra + Guru for Bride + Surya for Groom)."""
    if not compatibilities:
        return None, (), ()

    if len(compatibilities) >= 2:
        bride_audit = compatibilities[0] if primary_partner_role == "bride" else compatibilities[1]
        groom_audit = compatibilities[1] if primary_partner_role == "bride" else compatibilities[0]
    else:
        bride_audit = compatibilities[0]
        groom_audit = compatibilities[0]

    chandra_ok = all(item.chandrabala_status != "rejected" for item in compatibilities)
    notes: list[str] = []
    fatal: list[str] = []
    caution: list[str] = []

    if bride_audit.guru_bala_house is not None and bride_audit.guru_bala_status is not None:
        notes.append(
            f"Guru Bala ({bride_audit.label}): H{bride_audit.guru_bala_house} ({bride_audit.guru_bala_status})"
        )
        if rule.event_type == MuhurtaEventType.MARRIAGE and bride_audit.guru_bala_status == "weak":
            msg = (
                f"Adhama Guru Bala for {bride_audit.label} "
                f"(Jupiter in H{bride_audit.guru_bala_house}) - Guru Shanti recommended"
            )
            if bride_audit.chandrabala_status == "rejected":
                fatal.append(msg)
            else:
                caution.append(msg)

    if groom_audit.surya_bala_house is not None and groom_audit.surya_bala_status is not None:
        notes.append(
            f"Surya Bala ({groom_audit.label}): H{groom_audit.surya_bala_house} ({groom_audit.surya_bala_status})"
        )
        if rule.event_type == MuhurtaEventType.MARRIAGE and groom_audit.surya_bala_status == "weak":
            msg = (
                f"Adhama Surya Bala for {groom_audit.label} "
                f"(Sun in H{groom_audit.surya_bala_house}) - Surya Shanti recommended"
            )
            if groom_audit.chandrabala_status == "rejected":
                fatal.append(msg)
            else:
                caution.append(msg)

    summary = BalaTrayaSummary(
        guru_bala_partner=bride_audit.label,
        guru_bala_house=bride_audit.guru_bala_house,
        guru_bala_status=bride_audit.guru_bala_status,
        surya_bala_partner=groom_audit.label,
        surya_bala_house=groom_audit.surya_bala_house,
        surya_bala_status=groom_audit.surya_bala_status,
        chandra_bala_ok=chandra_ok,
        notes=tuple(notes),
    )
    return summary, tuple(fatal), tuple(caution)


def compute_panchaka_rahita(
    *,
    tithi_number: int,
    vara: Vara,
    nakshatra_number: int,
    lagna_rashi: Rashi,
    rule: MuhurtaEventRule,
) -> PanchakaRahitaAudit:
    """Compute Panchaka Rahita: ``(tithi_1_30 + weekday_1_7 + nakshatra_1_27 + lagna_1_12) % 9``."""
    weekday_num = VARA_TO_PANCHAKA_NUMBER[vara]
    lagna_num = int(lagna_rashi)
    total = tithi_number + weekday_num + nakshatra_number + lagna_num
    rem = total % 9
    label = PANCHAKA_BANA_NAMES[rem]
    is_clean = rem in (0, 3, 5, 7)
    is_banned = rem in rule.banned_panchakas
    return PanchakaRahitaAudit(
        tithi_number=tithi_number,
        weekday_number=weekday_num,
        nakshatra_number=nakshatra_number,
        lagna_rashi_number=lagna_num,
        total=total,
        remainder=rem,
        label=label,
        is_clean=is_clean,
        is_banned_for_event=is_banned,
    )


def _planet_aspects_house(body: PlanetBody, planet_house: int, target_house: int) -> bool:
    """Return True if ``body`` in ``planet_house`` casts a Parashari whole-sign aspect on ``target_house``."""
    distance = ((target_house - planet_house) % 12) + 1
    if distance == 7:
        return True
    if body == PlanetBody.JUPITER:
        return distance in (5, 9)
    if body == PlanetBody.MARS:
        return distance in (4, 8)
    if body == PlanetBody.SATURN:
        return distance in (3, 10)
    return False


def evaluate_udayasta_shuddhi(
    *,
    rule: MuhurtaEventRule,
    lagna_rashi: Rashi,
    d1_rashis: dict[PlanetBody, Rashi],
    d1_houses: dict[PlanetBody, int],
    houses: dict[int, list[PlanetBody]],
    planet_combust_map: dict[PlanetBody, bool] | None = None,
) -> tuple[bool, str, tuple[str, ...], tuple[str, ...]]:
    """Evaluate classical Udayasta Shuddhi (#6): strength & protection of Lagna (1st) and 7th."""
    lagna_lord = SIGN_LORDS[lagna_rashi]
    seventh_rashi = Rashi(((int(lagna_rashi) - 1 + 6) % 12) + 1)
    seventh_lord = SIGN_LORDS[seventh_rashi]

    l_house = d1_houses[lagna_lord]
    s_house = d1_houses[seventh_lord]
    l_deb = d1_rashis[lagna_lord] == DEBILITATION_SIGNS.get(lagna_lord)
    s_deb = d1_rashis[seventh_lord] == DEBILITATION_SIGNS.get(seventh_lord)
    l_combust = bool(planet_combust_map and planet_combust_map.get(lagna_lord, False))
    s_combust = bool(planet_combust_map and planet_combust_map.get(seventh_lord, False))

    h1_benefic_support = any(
        d1_houses[b] == 1 or _planet_aspects_house(b, d1_houses[b], 1)
        for b in (PlanetBody.JUPITER, PlanetBody.VENUS, PlanetBody.MERCURY)
    )
    h7_benefic_support = any(
        d1_houses[b] == 7 or _planet_aspects_house(b, d1_houses[b], 7)
        for b in (PlanetBody.JUPITER, PlanetBody.VENUS, PlanetBody.MERCURY)
    )
    h1_malefics = [b for b in houses[1] if b in NATURAL_MALEFICS]

    fatal: list[str] = []
    caution: list[str] = []
    udayasta_ok = True

    if l_house in (6, 8, 12) and (l_deb or l_combust):
        udayasta_ok = False
        fatal.append(
            f"Udayasta Shuddhi failed: Lagna lord {lagna_lord.value.title()} weakened in H{l_house}"
        )
    elif l_house in (6, 8, 12) and not h1_benefic_support:
        caution.append(
            f"Moderate Udayasta friction: Lagna lord {lagna_lord.value.title()} in H{l_house}"
        )

    if s_house in (6, 8, 12) and (
        s_deb or s_combust or (rule.require_shuddha_saptama and not h7_benefic_support)
    ):
        udayasta_ok = False
        fatal.append(
            f"Udayasta Shuddhi failed: 7th lord {seventh_lord.value.title()} weakened in H{s_house}"
        )
    elif s_house in (6, 8, 12) and not h7_benefic_support:
        caution.append(
            f"Moderate Udayasta friction: 7th lord {seventh_lord.value.title()} in H{s_house}"
        )
    elif s_deb and rule.require_shuddha_saptama and not h7_benefic_support:
        caution.append(
            f"Moderate Udayasta friction: 7th lord {seventh_lord.value.title()} debilitated"
        )

    if h1_malefics and not h1_benefic_support:
        names = ", ".join(b.value.title() for b in h1_malefics)
        caution.append(f"Unmitigated malefic in Lagna ({names}) without benefic aspect")

    if not udayasta_ok:
        note = fatal[0]
    elif caution:
        note = caution[0]
    else:
        note = (
            f"Udayasta Shuddhi intact (Lagna lord {lagna_lord.value.title()} H{l_house}, "
            f"7th lord {seventh_lord.value.title()} H{s_house})"
        )
    return udayasta_ok, note, tuple(fatal), tuple(caution)


def evaluate_lagna_shuddhi_layer(
    *,
    rule: MuhurtaEventRule,
    lagna_longitude: float,
    planet_longitudes: dict[PlanetBody, float],
    vara: Vara,
    tithi_number: int,
    nakshatra_number: int,
    amanta_masa: str | None = None,
    sun_longitude: float | None = None,
    moon_longitude: float | None = None,
    planet_combust_map: dict[PlanetBody, bool] | None = None,
) -> LagnaShuddhiAudit:
    """Evaluate Layer 4: Ashtama Shuddhi, Shuddha Saptama, Udayasta, Lagna Tyajya & Panchaka."""
    lagna_rashi = rashi_from_longitude(lagna_longitude)
    lagna_modality = rashi_modality(lagna_rashi)
    d9_lagna_rashi, _, _, _ = calculate_varga_sign_and_degree(
        lagna_longitude,
        VargaDivision.D9,
        hora_rule=HoraRule.PARASHARI,
    )

    longitudes_with_defaults = dict(planet_longitudes)
    if sun_longitude is not None:
        longitudes_with_defaults[PlanetBody.SUN] = sun_longitude
    if moon_longitude is not None:
        longitudes_with_defaults[PlanetBody.MOON] = moon_longitude

    houses: dict[int, list[PlanetBody]] = {h: [] for h in range(1, 13)}
    d1_rashis: dict[PlanetBody, Rashi] = {}
    d1_houses: dict[PlanetBody, int] = {}
    for body in VEDIC_NINE_PLANETS:
        p_sign = rashi_from_longitude(longitudes_with_defaults[body])
        h_num = whole_sign_house(p_sign, lagna_rashi)
        d1_rashis[body] = p_sign
        d1_houses[body] = h_num
        houses[h_num].append(body)

    eighth_planets = tuple(houses[8])
    seventh_planets = tuple(houses[7])
    kendra_benefics = tuple(
        body
        for h in (1, 4, 7, 10)
        for body in houses[h]
        if body in NATURAL_BENEFICS and body != PlanetBody.MOON
    )
    trikona_benefics = tuple(
        body
        for h in (1, 5, 9)
        for body in houses[h]
        if body in NATURAL_BENEFICS and body != PlanetBody.MOON
    )
    h11_count = len(houses[11])
    h12_count = len(houses[12])
    h12_malefics = [b for b in houses[12] if b in NATURAL_MALEFICS]

    panchaka = compute_panchaka_rahita(
        tithi_number=tithi_number,
        vara=vara,
        nakshatra_number=nakshatra_number,
        lagna_rashi=lagna_rashi,
        rule=rule,
    )

    fatal: list[str] = []
    caution: list[str] = []
    strength_notes: list[str] = []

    if eighth_planets:
        names = ", ".join(b.value.title() for b in eighth_planets)
        fatal.append(f"Ashtama Shuddhi failed: 8th house occupied by {names}")
    if rule.require_shuddha_saptama and seventh_planets:
        names = ", ".join(b.value.title() for b in seventh_planets)
        fatal.append(f"Shuddha Saptama failed (Marriage): 7th house occupied by {names}")

    if rule.require_11th_over_12th:
        if len(h12_malefics) > h11_count and h12_count > h11_count:
            fatal.append(
                f"Business rule: 12th house expenditure pressure ({h12_count}) exceeds 11th gains ({h11_count})"
            )
        elif h12_count > h11_count:
            caution.append(
                f"12th house planet count ({h12_count}) exceeds 11th house ({h11_count})"
            )

    if panchaka.is_banned_for_event:
        fatal.append(
            f"{panchaka.label} Panchaka (remainder {panchaka.remainder}) banned for {rule.sanskrit_name}"
        )
    elif not panchaka.is_clean:
        caution.append(
            f"Non-fatal {panchaka.label} Panchaka (remainder {panchaka.remainder}) advisory"
        )

    masa_shunya_lagna = bool(
        amanta_masa and lagna_rashi in MASA_SHUNYA_LAGNAS.get(amanta_masa, frozenset())
    )
    if masa_shunya_lagna and amanta_masa is not None:
        caution.append(f"Masa Shunya Lagna ({lagna_rashi.name.title()} rising in {amanta_masa})")

    lagna_tyajya_band = find_lagna_tyajya_band(lagna_longitude)
    if lagna_tyajya_band is not None:
        fatal.append(
            f"Rasi Visha Ghatika / Lagna Tyajya ({lagna_rashi.name.title()} {lagna_tyajya_band})"
        )

    udayasta_ok, udayasta_note, udayasta_fatal, udayasta_caution = evaluate_udayasta_shuddhi(
        rule=rule,
        lagna_rashi=lagna_rashi,
        d1_rashis=d1_rashis,
        d1_houses=d1_houses,
        houses=houses,
        planet_combust_map=planet_combust_map,
    )
    fatal.extend(udayasta_fatal)
    caution.extend(udayasta_caution)

    if kendra_benefics:
        strength_notes.append(
            f"Benefic Kendra support ({', '.join(b.value.title() for b in kendra_benefics)})"
        )
    if trikona_benefics:
        strength_notes.append(
            f"Benefic Trikona support ({', '.join(b.value.title() for b in trikona_benefics)})"
        )
    if lagna_modality in rule.preferred_lagna_modalities:
        strength_notes.append(f"{lagna_modality.value.title()} Lagna aligns with event rule")
    if udayasta_ok:
        strength_notes.append(udayasta_note)

    return LagnaShuddhiAudit(
        lagna_rashi=lagna_rashi,
        lagna_modality=lagna_modality,
        d9_lagna_rashi=d9_lagna_rashi,
        eighth_house_planets=eighth_planets,
        seventh_house_planets=seventh_planets,
        kendra_benefics=kendra_benefics,
        trikona_benefics=trikona_benefics,
        house_11_count=h11_count,
        house_12_count=h12_count,
        panchaka_rahita=panchaka,
        fatal_reasons=tuple(dict.fromkeys(fatal)),
        caution_reasons=tuple(dict.fromkeys(caution)),
        strength_notes=tuple(dict.fromkeys(strength_notes)),
        masa_shunya_lagna=masa_shunya_lagna,
        lagna_tyajya_band=lagna_tyajya_band,
        udayasta_shuddhi_ok=udayasta_ok,
        udayasta_note=udayasta_note,
    )


def evaluate_mahadosha_layer(
    *,
    lagna_longitude: float,
    planet_longitudes: dict[PlanetBody, float],
    eclipse_nakshatra_taint: bool = False,
    eclipse_blackout: bool = False,
    vara: Vara | None = None,
    yoga_name: str | None = None,
    period: Literal["day", "night"] = "day",
    equatorial_declinations: dict[PlanetBody, float] | None = None,
    udayasta_shuddhi_ok: bool = True,
    sankranti_min_dist_days: float | None = None,
    in_tithi_gandanta: bool = False,
    lagna_tyajya_band: str | None = None,
) -> MahadoshaAudit:
    """Evaluate Layer 5: Ekavimshati Mahadosha audit (including #6, #9, #16, #17, #18, #20)."""
    del vara  # Reserved for weekday-coupled Mahadosha audits
    d1_lagna_rashi = rashi_from_longitude(lagna_longitude)
    d9_lagna_rashi, _, _, _ = calculate_varga_sign_and_degree(
        lagna_longitude,
        VargaDivision.D9,
        hora_rule=HoraRule.PARASHARI,
    )

    d1_rashis = {body: rashi_from_longitude(planet_longitudes[body]) for body in VEDIC_NINE_PLANETS}
    d1_houses = {
        body: whole_sign_house(d1_rashis[body], d1_lagna_rashi) for body in VEDIC_NINE_PLANETS
    }

    malefics_2nd = [b for b in NATURAL_MALEFICS if d1_houses[b] == 2]
    malefics_12th = [b for b in NATURAL_MALEFICS if d1_houses[b] == 12]
    kartari = bool(malefics_2nd and malefics_12th)
    kuja_ashtama = d1_houses[PlanetBody.MARS] == 8
    bhrigu_shatka = d1_houses[PlanetBody.VENUS] == 6
    shad_ashta_chandra = d1_houses[PlanetBody.MOON] in (6, 8, 12)

    moon_rashi = d1_rashis[PlanetBody.MOON]
    sagraha_malefics = [b for b in NATURAL_MALEFICS if d1_rashis[b] == moon_rashi]
    sagraha_chandra = bool(sagraha_malefics)

    moon_gandanta = is_gandanta_longitude(planet_longitudes[PlanetBody.MOON])
    lagna_gandanta = is_gandanta_longitude(lagna_longitude)

    sun_deg = degree_in_sign(planet_longitudes[PlanetBody.SUN])
    raw_sankranti_overlap = sun_deg < _SANKRANTI_ORB_DEG or sun_deg >= (30.0 - _SANKRANTI_ORB_DEG)
    sankranti_16_ghati = (
        sankranti_min_dist_days <= SIXTEEN_GHATI_DAYS + 1e-6
        if sankranti_min_dist_days is not None
        else raw_sankranti_overlap
    )
    sankranti_overlap = raw_sankranti_overlap or sankranti_16_ghati

    d9_malefics_in_lagna: list[PlanetBody] = []
    for body in (PlanetBody.MARS, PlanetBody.SATURN, PlanetBody.RAHU, PlanetBody.KETU):
        p_d9_sign, _, _, _ = calculate_varga_sign_and_degree(
            planet_longitudes[body],
            VargaDivision.D9,
            hora_rule=HoraRule.PARASHARI,
        )
        if p_d9_sign == d9_lagna_rashi:
            d9_malefics_in_lagna.append(body)
    kunavamsha = (whole_sign_house(d9_lagna_rashi, d1_lagna_rashi) == 8) or bool(
        d9_malefics_in_lagna
    )

    # #16 Grahanotpata
    grahanotpata_dosha = bool(eclipse_blackout or eclipse_nakshatra_taint)

    # #18 Krura Samyuta (Moon within +/-1 Nakshatra of Sun)
    sun_nak = nakshatra_and_pada_from_longitude(planet_longitudes[PlanetBody.SUN])[0].number
    moon_nak = nakshatra_and_pada_from_longitude(planet_longitudes[PlanetBody.MOON])[0].number
    nak_diff = abs(moon_nak - sun_nak)
    krura_samyuta = min(nak_diff, 27 - nak_diff) <= 1

    # #9 Papashadvarga (malefics occupying Lagna sign across D1, D2, D3, D9, D12, D30)
    papashadvarga_count = 0
    for div in _SHADVARGA_DIVISIONS:
        lagna_v_sign, _, _, _ = calculate_varga_sign_and_degree(
            lagna_longitude,
            div,
            hora_rule=HoraRule.PARASHARI,
        )
        has_malefic = False
        for malefic in NATURAL_MALEFICS:
            p_v_sign, _, _, _ = calculate_varga_sign_and_degree(
                planet_longitudes[malefic],
                div,
                hora_rule=HoraRule.PARASHARI,
            )
            if p_v_sign == lagna_v_sign:
                has_malefic = True
                break
        if has_malefic:
            papashadvarga_count += 1
    papashadvarga = papashadvarga_count >= 4

    # #20 Mahapata (Sun & Moon equatorial declination same polarity within 1.0 deg)
    mahapata_dosha = False
    sun_dec = 0.0
    moon_dec = 0.0
    if (
        equatorial_declinations is not None
        and PlanetBody.SUN in equatorial_declinations
        and PlanetBody.MOON in equatorial_declinations
    ):
        sun_dec = equatorial_declinations[PlanetBody.SUN]
        moon_dec = equatorial_declinations[PlanetBody.MOON]
        same_polarity = (sun_dec * moon_dec > 0.0) or (abs(sun_dec) < 1e-6 and abs(moon_dec) < 1e-6)
        mahapata_dosha = same_polarity and abs(sun_dec - moon_dec) <= 1.0 + 1e-9

    # #17 Ekargala (daytime Vishkambha/Atiganda/Shula/Ganda/Vyaghata/Vajra/Parigha)
    ekargala_dosha = period == "day" and yoga_name in _EKARGALA_YOGAS

    # #6 Udayasta & Rasi Visha Ghatika
    udayasta_dosha = not udayasta_shuddhi_ok
    detected_band = (
        lagna_tyajya_band
        if lagna_tyajya_band is not None
        else find_lagna_tyajya_band(lagna_longitude)
    )
    lagna_tyajya = detected_band is not None

    doshas: list[str] = []
    flags: list[str] = []

    if kartari:
        flags.append("#1 Kartari")
        doshas.append("Kartari Dosha (malefics hemming 2nd & 12th houses from Lagna)")
    if kuja_ashtama:
        flags.append("#11 Kuja Ashtama")
        doshas.append("Kuja Ashtama (Mars placed in 8th house)")
    if bhrigu_shatka:
        flags.append("#10 Bhrigu Shatka")
        doshas.append("Bhrigu Shatka (Venus placed in 6th house)")
    if shad_ashta_chandra:
        flags.append("#12 Shad-Ashta Chandra")
        doshas.append(f"Shad-Ashta Chandra (Moon in {d1_houses[PlanetBody.MOON]}th house)")
    if sagraha_chandra:
        flags.append("#14 Sagraha Chandra")
        joined = ", ".join(b.value.title() for b in sagraha_malefics)
        doshas.append(f"Sagraha Chandra (Moon conjoined with {joined})")
    if moon_gandanta:
        flags.append("#8 Moon Gandanta")
        doshas.append("Moon Gandanta (water-fire junction within 3°20')")
    if lagna_gandanta:
        flags.append("#8 Lagna Gandanta")
        doshas.append("Lagna Gandanta (water-fire junction within 3°20')")
    if sankranti_16_ghati:
        flags.append("#15 Surya Sankramana (16-Ghati)")
        doshas.append("16-Ghati Surya Sankramana Dosha (Sun ingress +/-6h24m)")
    elif sankranti_overlap:
        flags.append("#15 Sankranti")
        doshas.append("Sankranti Dosha (Sun within 15' of sign ingress boundary)")
    if in_tithi_gandanta:
        flags.append("Tithi Gandanta")
        doshas.append("Tithi Gandanta (48m Purna-Nanda junction)")
    if lagna_tyajya:
        flags.append("Rasi Visha Ghatika")
    if kunavamsha:
        flags.append("#13 Kunavamsha")
        doshas.append("Kunavamsha Dosha (8th D9 Lagna or malefic occupying D9 Lagna)")
    if grahanotpata_dosha:
        flags.append("#16 Grahanotpata")
        if eclipse_blackout:
            doshas.append("Grahanotpata Dosha (Solar/Lunar Eclipse blackout)")
    if krura_samyuta:
        flags.append("#18 Krura Samyuta")
        doshas.append("Krura Samyuta Dosha (Moon within +/-1 Nakshatra of Sun)")
    if papashadvarga:
        flags.append(f"#9 Papashadvarga ({papashadvarga_count}/6)")
        doshas.append(
            f"Papashadvarga Dosha ({papashadvarga_count}/6 Shadvarga Lagnas occupied by malefics)"
        )
    if mahapata_dosha:
        flags.append("#20 Mahapata")
        doshas.append(
            f"Mahapata Dosha (Sun & Moon equal declination {sun_dec:+.2f}° / {moon_dec:+.2f}°)"
        )
    if ekargala_dosha and yoga_name is not None:
        flags.append("#17 Ekargala")
        doshas.append(f"Ekargala Dosha (daytime {yoga_name} Yoga)")
    if udayasta_dosha:
        flags.append("#6 Udayasta")

    return MahadoshaAudit(
        kartari_dosha=kartari,
        kuja_ashtama=kuja_ashtama,
        bhrigu_shatka=bhrigu_shatka,
        shad_ashta_chandra=shad_ashta_chandra,
        sagraha_chandra=sagraha_chandra,
        moon_gandanta=moon_gandanta,
        lagna_gandanta=lagna_gandanta,
        sankranti_overlap=sankranti_overlap,
        kunavamsha=kunavamsha,
        detected_doshas=tuple(dict.fromkeys(doshas)),
        grahanotpata_dosha=grahanotpata_dosha,
        krura_samyuta=krura_samyuta,
        papashadvarga=papashadvarga,
        papashadvarga_count=papashadvarga_count,
        mahapata_dosha=mahapata_dosha,
        ekargala_dosha=ekargala_dosha,
        udayasta_dosha=udayasta_dosha,
        sankranti_16_ghati=sankranti_16_ghati,
        tithi_gandanta=in_tithi_gandanta,
        lagna_tyajya=lagna_tyajya,
        mahadosha_flags=tuple(dict.fromkeys(flags)),
    )


def evaluate_pushkara_navamsha(lagna_longitude: float) -> PushkaraNavamshaInfo:
    """Check whether ``lagna_longitude`` falls inside one of the 24 Pushkara Navamshas."""
    d1_sign = rashi_from_longitude(lagna_longitude)
    deg = degree_in_sign(lagna_longitude)
    for start_deg, end_deg, d9_sign in PUSHKARA_NAVAMSHA_ARCS[d1_sign]:
        if start_deg - 1e-6 <= deg < end_deg + 1e-6:
            return PushkaraNavamshaInfo(
                is_active=True,
                d1_sign=d1_sign,
                d9_sign=d9_sign,
                arc_start_deg=round(start_deg, 4),
                arc_end_deg=round(end_deg, 4),
            )
    return PushkaraNavamshaInfo(
        is_active=False,
        d1_sign=d1_sign,
        d9_sign=None,
        arc_start_deg=None,
        arc_end_deg=None,
    )


def evaluate_pushkara_bhaga(
    lagna_longitude: float,
    *,
    peak_start_utc: datetime | None = None,
    peak_end_utc: datetime | None = None,
) -> PushkaraBhagaInfo:
    """Check proximity to the sign's canonical Pushkara Bhaga degree (+/- 40')."""
    d1_sign = rashi_from_longitude(lagna_longitude)
    target = PUSHKARA_BHAGA_DEGREES[d1_sign]
    deg = degree_in_sign(lagna_longitude)
    if abs(deg - target) <= PUSHKARA_BHAGA_ORB_DEG + 1e-6:
        return PushkaraBhagaInfo(
            is_active=True,
            exact_deg=target,
            start_utc=peak_start_utc,
            end_utc=peak_end_utc,
        )
    return PushkaraBhagaInfo(is_active=False, exact_deg=None)


def _select_covering_choghadiya(
    midpoint_jd: float,
    choghadiyas: tuple[ChoghadiyaWindow, ...],
) -> ChoghadiyaWindow:
    for item in choghadiyas:
        if item.start_jd_ut <= midpoint_jd < item.end_jd_ut:
            return item
    return choghadiyas[-1]


def _select_covering_hora(
    midpoint_jd: float,
    horas: tuple[HoraWindow, ...],
) -> HoraWindow:
    for item in horas:
        if item.start_jd_ut <= midpoint_jd < item.end_jd_ut:
            return item
    return horas[-1]


def evaluate_micro_boosters_layer(
    *,
    rule: MuhurtaEventRule,
    start_jd: float,
    end_jd: float,
    midpoint_jd: float,
    lagna_longitude: float,
    abhijit_muhurta: AbhijitMuhurtaWindow,
    choghadiyas: tuple[ChoghadiyaWindow, ...],
    horas: tuple[HoraWindow, ...],
    pushkara_bhaga_window: tuple[datetime, datetime] | None = None,
) -> MicroTimingBoosters:
    """Evaluate Layer 6: Pushkara Navamsha/Bhaga, Abhijit, Choghadiya, and Planetary Hora."""
    pushkara_nav = evaluate_pushkara_navamsha(lagna_longitude)
    bhaga_start, bhaga_end = pushkara_bhaga_window if pushkara_bhaga_window else (None, None)
    pushkara_bhaga = (
        evaluate_pushkara_bhaga(
            lagna_longitude,
            peak_start_utc=bhaga_start,
            peak_end_utc=bhaga_end,
        )
        if pushkara_bhaga_window is not None
        else evaluate_pushkara_bhaga(lagna_longitude)
    )
    if pushkara_bhaga_window is not None and not pushkara_bhaga.is_active:
        d1_sign = rashi_from_longitude(lagna_longitude)
        pushkara_bhaga = PushkaraBhagaInfo(
            is_active=True,
            exact_deg=PUSHKARA_BHAGA_DEGREES[d1_sign],
            start_utc=bhaga_start,
            end_utc=bhaga_end,
        )

    overlap_sec = (
        min(end_jd, abhijit_muhurta.end_jd_ut) - max(start_jd, abhijit_muhurta.start_jd_ut)
    ) * 86400.0
    abhijit_overlap = overlap_sec >= 60.0 and (
        not (rule.reject_abhijit_wednesday_only and abhijit_muhurta.is_avoided_on_wednesday)
    )

    chogh = _select_covering_choghadiya(midpoint_jd, choghadiyas)
    hora = _select_covering_hora(midpoint_jd, horas)
    hora_aligned = hora.lord in rule.aligned_hora_lords

    boosters: list[str] = []
    if pushkara_nav.is_active and pushkara_nav.d9_sign is not None:
        boosters.append(
            f"Pushkara Navamsha ({pushkara_nav.d1_sign.name.title()} -> {pushkara_nav.d9_sign.name.title()} D9)"
        )
    if pushkara_bhaga.is_active and pushkara_bhaga.exact_deg is not None:
        boosters.append(f"Pushkara Bhaga ({pushkara_bhaga.exact_deg:.0f}° peak)")
    if abhijit_overlap:
        boosters.append("Abhijit Muhurta")
    if chogh.quality == "auspicious":
        boosters.append(f"{chogh.name} Choghadiya")
    if hora_aligned:
        boosters.append(f"{hora.lord.value.title()} Hora")

    return MicroTimingBoosters(
        pushkara_navamsha=pushkara_nav,
        pushkara_bhaga=pushkara_bhaga,
        abhijit_overlap=abhijit_overlap,
        abhijit_avoided_wednesday=abhijit_muhurta.is_avoided_on_wednesday,
        choghadiya_name=chogh.name,
        choghadiya_quality=chogh.quality,
        hora_lord=hora.lord,
        hora_aligned=hora_aligned,
        booster_labels=tuple(boosters),
    )


def _has_hard_ceiling_blocker(
    *,
    rule: MuhurtaEventRule | None,
    macro: MacroCalendarAudit,
    panchanga: PanchangaShuddhiAudit,
    compatibilities: tuple[PartnerCompatibilityAudit, ...],
    lagna: LagnaShuddhiAudit,
    mahadosha: MahadoshaAudit,
    timing_blockers: tuple[str, ...],
) -> bool:
    """Return True when any unmitigable classical hard-ceiling blackout is present."""
    if timing_blockers:
        return True
    if (
        macro.eclipse_blackout
        or macro.guru_moudhya
        or macro.shukra_moudhya
        or macro.guru_balatva
        or macro.guru_vriddhatva
        or macro.shukra_balatva
        or macro.shukra_vriddhatva
    ) and macro.fatal_reasons:
        return True
    if macro.is_chaturmas and (rule is None or rule.block_chaturmas):
        return True
    if macro.is_kharmas and (rule is None or rule.block_kharmas):
        return True
    if macro.is_pitru_paksha:
        return True
    if macro.is_adhika_masa and (rule is None or rule.block_adhika_masa):
        return True
    if (
        macro.eclipse_nakshatra_taint
        and rule is not None
        and rule.event_type == MuhurtaEventType.MARRIAGE
    ):
        return True

    if panchanga.fatal_reasons:
        return True
    if panchanga.bhadra_vasa == "mrityuloka":
        return True

    for item in compatibilities:
        if item.tara_status == "rejected" and item.tarabala_paryaya == 1:
            return True
        if item.is_ashtama_lagna_from_natal_lagna or item.is_ashtama_lagna_from_natal_moon:
            return True
        if (
            item.chandrabala_status == "rejected"
            and rule is not None
            and rule.event_type == MuhurtaEventType.MARRIAGE
        ):
            return True

    if lagna.eighth_house_planets:
        return True
    if lagna.seventh_house_planets and (rule is None or rule.require_shuddha_saptama):
        return True
    if lagna.fatal_reasons:
        return True

    return bool(
        mahadosha.kartari_dosha
        or mahadosha.kuja_ashtama
        or mahadosha.bhrigu_shatka
        or mahadosha.shad_ashta_chandra
        or mahadosha.sagraha_chandra
        or mahadosha.moon_gandanta
        or mahadosha.lagna_gandanta
        or mahadosha.sankranti_16_ghati
        or mahadosha.tithi_gandanta
        or mahadosha.lagna_tyajya
        or mahadosha.kunavamsha
        or mahadosha.krura_samyuta
        or mahadosha.mahapata_dosha
        or mahadosha.ekargala_dosha
        or mahadosha.udayasta_dosha
        or mahadosha.papashadvarga_count >= 5
    )


def evaluate_dosha_bhangas(
    *,
    rule: MuhurtaEventRule | None,
    macro: MacroCalendarAudit,
    panchanga: PanchangaShuddhiAudit,
    compatibilities: tuple[PartnerCompatibilityAudit, ...],
    lagna: LagnaShuddhiAudit,
    mahadosha: MahadoshaAudit,
    boosters: MicroTimingBoosters,
    cautions: list[str],
    disqualifiers: list[str],
    planet_longitudes: dict[PlanetBody, float] | None = None,
    midpoint_jd: float | None = None,
    solar_midday_jd: float | None = None,
) -> tuple[tuple[DoshaBhangaEntry, ...], list[str], list[str]]:
    """Apply strict bounded Dosha Bhanga neutralizations without bypassing hard blackouts."""
    if _has_hard_ceiling_blocker(
        rule=rule,
        macro=macro,
        panchanga=panchanga,
        compatibilities=compatibilities,
        lagna=lagna,
        mahadosha=mahadosha,
        timing_blockers=(),
    ):
        return (), cautions, disqualifiers

    # Check whether remaining disqualifiers exceed what bounded Dosha Bhanga can soften.
    has_other_blocking_disq = False
    is_marriage = rule is not None and rule.event_type == MuhurtaEventType.MARRIAGE
    moon_d9_rashi: Rashi | None = None
    h1_benefic_planets: tuple[PlanetBody, ...] = ()
    has_luminary_in_11 = False
    has_upachaya_strength = lagna.house_11_count >= 1
    if planet_longitudes is not None:
        h1_benefic_planets = tuple(
            b
            for b in (PlanetBody.JUPITER, PlanetBody.VENUS, PlanetBody.MERCURY)
            if whole_sign_house(rashi_from_longitude(planet_longitudes[b]), lagna.lagna_rashi) == 1
        )
        has_luminary_in_11 = any(
            whole_sign_house(rashi_from_longitude(planet_longitudes[b]), lagna.lagna_rashi) == 11
            for b in (PlanetBody.SUN, PlanetBody.MOON)
        )
        has_upachaya_strength = has_upachaya_strength or any(
            whole_sign_house(rashi_from_longitude(planet_longitudes[b]), lagna.lagna_rashi)
            in (3, 6, 10, 11)
            for b in NATURAL_MALEFICS
        )
        moon_d9_rashi, _, _, _ = calculate_varga_sign_and_degree(
            planet_longitudes[PlanetBody.MOON],
            VargaDivision.D9,
            hora_rule=HoraRule.PARASHARI,
        )

    all_clean_tara = bool(compatibilities) and all(
        item.tara_status == "good" for item in compatibilities
    )
    can_soften_chandrashtama = (
        not is_marriage
        and panchanga.paksha == Paksha.SHUKLA
        and moon_d9_rashi in _BENEFIC_D9_RASHIS
        and all_clean_tara
        and any(item.chandrabala_status == "rejected" for item in compatibilities)
    )
    can_soften_papashadvarga = (
        not is_marriage
        and mahadosha.papashadvarga
        and mahadosha.papashadvarga_count == 4
        and bool(lagna.kendra_benefics)
        and has_upachaya_strength
    )

    for reason in disqualifiers:
        is_chandra_disq = reason.startswith("Chandrashtama (")
        is_papa_disq = reason.startswith("Papashadvarga Dosha (4/6")
        if is_chandra_disq and can_soften_chandrashtama:
            continue
        if is_papa_disq and can_soften_papashadvarga:
            continue
        has_other_blocking_disq = True
        break

    if has_other_blocking_disq:
        return (), cautions, disqualifiers

    entries: list[DoshaBhangaEntry] = []
    updated_disq: list[str] = []
    updated_cautions = list(cautions)

    for reason in disqualifiers:
        if reason.startswith("Chandrashtama (") and can_soften_chandrashtama:
            softened_note = (
                f"{reason} (softened to Caution by Shukla + Benefic D9 + clean Tarabala Parihara)"
            )
            updated_cautions.append(softened_note)
            entries.append(
                DoshaBhangaEntry(
                    code="DB_WAXING_BENEFIC_D9_CHANDRASHTAMA",
                    rule_name="Waxing Benefic-D9 Chandrashtama Parihara",
                    mitigated_issue=reason,
                    reason=(
                        "Shukla Paksha Moon in benefic Navamsha with clean Tarabala "
                        "softens non-Marriage Chandrashtama from rejection to Caution."
                    ),
                )
            )
        elif reason.startswith("Papashadvarga Dosha (4/6") and can_soften_papashadvarga:
            softened_note = "Papashadvarga (4/6) moderated to Caution by Kendra-Upachaya Shield"
            updated_cautions.append(softened_note)
            entries.append(
                DoshaBhangaEntry(
                    code="DB_KENDRA_UPACHAYA_SHIELD",
                    rule_name="Kendra-Upachaya Shield",
                    mitigated_issue=reason,
                    reason=(
                        "Benefic in Kendra paired with Upachaya strength softens non-Marriage "
                        "4/6 Papashadvarga to Caution."
                    ),
                )
            )
        else:
            updated_disq.append(reason)

    if updated_disq:
        return tuple(entries), list(dict.fromkeys(updated_cautions)), updated_disq

    # Caution mitigation (strictly excluding Marriage Bala Traya Shanti & softened fatal notes)
    def _pop_matching_caution(prefixes: tuple[str, ...]) -> str | None:
        for idx, msg in enumerate(updated_cautions):
            if (
                msg.startswith("Adhama ")
                or "softened to Caution" in msg
                or "moderated to Caution" in msg
            ):
                continue
            if any(msg.startswith(pref) or pref in msg for pref in prefixes):
                return updated_cautions.pop(idx)
        return None

    if h1_benefic_planets:
        target = _pop_matching_caution(
            (
                "Non-fatal ",
                "Visha Yoga",
                "Avama Tithi",
                "Dhanishta Panchaka",
                "Masa Shunya ",
                "Kimstughna",
            )
        )
        if target is not None:
            names = ", ".join(b.value.title() for b in h1_benefic_planets)
            entries.append(
                DoshaBhangaEntry(
                    code="DB_BENEFIC_LAGNA",
                    rule_name="Benefic in Lagna (Shubha-Lagna Dosha Bhanga)",
                    mitigated_issue=target,
                    reason=f"Natural benefic ({names}) in rising Lagna neutralizes minor Muhurta blemish.",
                )
            )

    if midpoint_jd is not None and solar_midday_jd is not None and midpoint_jd >= solar_midday_jd:
        target = _pop_matching_caution(
            (
                "2nd/3rd-Paryaya ",
                "Vishti (Bhadra) Karana resides in ",
                "Moderate Udayasta friction",
            )
        )
        if target is not None:
            entries.append(
                DoshaBhangaEntry(
                    code="DB_POST_MIDDAY_RELAXATION",
                    rule_name="Post-Midday Relaxation (Madhyahnottara Parihara)",
                    mitigated_issue=target,
                    reason="Post-solar-midday window softens secondary Tarabala/Bhadra/Udayasta caution.",
                )
            )

    if has_luminary_in_11:
        target = _pop_matching_caution(
            (
                "Minor timing friction",
                "12th house planet count",
                "Non-fatal ",
                "Dagdha Yoga",
            )
        )
        if target is not None:
            entries.append(
                DoshaBhangaEntry(
                    code="DB_11TH_LUMINARY",
                    rule_name="11th-House Luminary (Ekadasha Bhaskara/Chandra)",
                    mitigated_issue=target,
                    reason="Sun or Moon in 11th house (gains/fulfillment) neutralizes minor timing friction.",
                )
            )

    if lagna.kendra_benefics and has_upachaya_strength and not can_soften_papashadvarga:
        target = _pop_matching_caution(
            (
                "Dhanishta Panchaka",
                "Yugadi/Manvadi",
                "Masa Shunya ",
                "Minor timing friction",
                "Grahanotpata advisory",
                "12th house planet count",
                "Chandrabala caution",
            )
        )
        if target is not None:
            entries.append(
                DoshaBhangaEntry(
                    code="DB_KENDRA_UPACHAYA_SHIELD",
                    rule_name="Kendra-Upachaya Shield",
                    mitigated_issue=target,
                    reason="Benefic Kendra + Upachaya support absorbs moderate calendar/transit caution.",
                )
            )

    return (
        tuple(entries),
        list(dict.fromkeys(updated_cautions)),
        list(dict.fromkeys(updated_disq)),
    )


def classify_window_verdict(
    *,
    macro: MacroCalendarAudit,
    panchanga: PanchangaShuddhiAudit,
    compatibilities: tuple[PartnerCompatibilityAudit, ...],
    lagna: LagnaShuddhiAudit,
    mahadosha: MahadoshaAudit,
    boosters: MicroTimingBoosters,
    timing_blockers: tuple[str, ...] = (),
    rule: MuhurtaEventRule | None = None,
    bala_traya_fatal: tuple[str, ...] = (),
    bala_traya_caution: tuple[str, ...] = (),
    planet_longitudes: dict[PlanetBody, float] | None = None,
    midpoint_jd: float | None = None,
    solar_midday_jd: float | None = None,
) -> tuple[MuhurtaVerdict, tuple[str, ...], tuple[str, ...], tuple[str, ...]]:
    """Classify a candidate window cleanly into the strict 4-tier Sumuhurtam verdict."""
    verdict, cautions, disqualifiers, all_boosters, _ = classify_window_verdict_with_bhanga(
        macro=macro,
        panchanga=panchanga,
        compatibilities=compatibilities,
        lagna=lagna,
        mahadosha=mahadosha,
        boosters=boosters,
        timing_blockers=timing_blockers,
        rule=rule,
        bala_traya_fatal=bala_traya_fatal,
        bala_traya_caution=bala_traya_caution,
        planet_longitudes=planet_longitudes,
        midpoint_jd=midpoint_jd,
        solar_midday_jd=solar_midday_jd,
    )
    return verdict, cautions, disqualifiers, all_boosters


def classify_window_verdict_with_bhanga(
    *,
    macro: MacroCalendarAudit,
    panchanga: PanchangaShuddhiAudit,
    compatibilities: tuple[PartnerCompatibilityAudit, ...],
    lagna: LagnaShuddhiAudit,
    mahadosha: MahadoshaAudit,
    boosters: MicroTimingBoosters,
    timing_blockers: tuple[str, ...] = (),
    rule: MuhurtaEventRule | None = None,
    bala_traya_fatal: tuple[str, ...] = (),
    bala_traya_caution: tuple[str, ...] = (),
    planet_longitudes: dict[PlanetBody, float] | None = None,
    midpoint_jd: float | None = None,
    solar_midday_jd: float | None = None,
) -> tuple[
    MuhurtaVerdict,
    tuple[str, ...],
    tuple[str, ...],
    tuple[str, ...],
    tuple[DoshaBhangaEntry, ...],
]:
    """Classify candidate window verdict while returning explicit bounded Dosha Bhanga records."""
    disqualifiers: list[str] = [
        *timing_blockers,
        *macro.fatal_reasons,
        *panchanga.fatal_reasons,
        *(reason for item in compatibilities for reason in item.fatal_reasons),
        *bala_traya_fatal,
        *lagna.fatal_reasons,
        *mahadosha.detected_doshas,
    ]
    cautions: list[str] = [
        *macro.caution_reasons,
        *panchanga.caution_reasons,
        *(reason for item in compatibilities for reason in item.caution_reasons),
        *bala_traya_caution,
        *lagna.caution_reasons,
    ]

    if (
        boosters.choghadiya_quality == "inauspicious"
        and not boosters.hora_aligned
        and boosters.hora_lord in (PlanetBody.SATURN, PlanetBody.MARS)
    ):
        cautions.append(
            f"Minor timing friction ({boosters.choghadiya_name} Choghadiya in {boosters.hora_lord.value.title()} Hora)"
        )

    dedup_disq = list(dict.fromkeys(disqualifiers))
    dedup_cautions = list(dict.fromkeys(cautions))

    dosha_bhangas, dedup_cautions, dedup_disq = evaluate_dosha_bhangas(
        rule=rule,
        macro=macro,
        panchanga=panchanga,
        compatibilities=compatibilities,
        lagna=lagna,
        mahadosha=mahadosha,
        boosters=boosters,
        cautions=dedup_cautions,
        disqualifiers=dedup_disq,
        planet_longitudes=planet_longitudes,
        midpoint_jd=midpoint_jd,
        solar_midday_jd=solar_midday_jd,
    )

    dedup_disqualifiers = tuple(dict.fromkeys(dedup_disq))
    final_cautions = tuple(dict.fromkeys(dedup_cautions))
    all_boosters = tuple(dict.fromkeys((*panchanga.special_yogas, *boosters.booster_labels)))

    if dedup_disqualifiers:
        return (
            MuhurtaVerdict.NOT_CONSIDERABLE,
            final_cautions,
            dedup_disqualifiers,
            all_boosters,
            dosha_bhangas,
        )

    if len(final_cautions) >= 3:
        stacked_disq = (
            *dedup_disqualifiers,
            f"Compounding classical cautions ({len(final_cautions)})",
        )
        return (
            MuhurtaVerdict.NOT_CONSIDERABLE,
            final_cautions,
            stacked_disq,
            all_boosters,
            dosha_bhangas,
        )

    if final_cautions:
        return (
            MuhurtaVerdict.CAUTION,
            final_cautions,
            dedup_disqualifiers,
            all_boosters,
            dosha_bhangas,
        )

    has_strong_l6_booster = (
        boosters.pushkara_navamsha.is_active
        or boosters.pushkara_bhaga.is_active
        or boosters.abhijit_overlap
        or any(
            yoga in panchanga.special_yogas
            for yoga in (
                "Sarvartha Siddhi Yoga",
                "Amrita Siddhi Yoga",
                "Guru Pushya Amrita Siddhi Yoga",
                "Ravi Pushya Yoga",
                "Tripushkara Yoga (3x Prosperity)",
                "Dwipushkara Yoga (2x Prosperity)",
                "Siddha Yoga",
            )
        )
        or (boosters.choghadiya_quality == "auspicious" and boosters.hora_aligned)
    )
    if has_strong_l6_booster:
        return (
            MuhurtaVerdict.MOST_FAVOURABLE,
            final_cautions,
            dedup_disqualifiers,
            all_boosters,
            dosha_bhangas,
        )

    return (
        MuhurtaVerdict.FAVOURABLE,
        final_cautions,
        dedup_disqualifiers,
        all_boosters,
        dosha_bhangas,
    )


def build_event_rule_summary(event_type: MuhurtaEventType) -> MuhurtaEventRule:
    """Convenience accessor mirroring ``get_event_rule``."""
    return MUHURTA_EVENT_RULES[event_type]
