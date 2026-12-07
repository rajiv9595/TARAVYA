"""Extended Vedic Panchang Almanac: limb timings, Kalams, Muhurtas, Choghadiya, Horas, Samvat."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Final, Literal
from zoneinfo import ZoneInfo

from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.julian import jd_ut_to_datetime_utc
from src.astro_engine.core.root_finding import bisect_root, wrap_signed_degrees
from src.astro_engine.core.types import (
    Ayanamsa,
    GeoLocation,
    NodeType,
    PlanetBody,
    RiseSetEvent,
    SunriseConvention,
    normalize_degrees,
)
from src.astro_engine.vedic.constants import (
    NAKSHATRAS,
    Rashi,
    rashi_from_longitude,
    sign_index_from_longitude,
)

# 8-part daytime Kalam segments (1..8 of Dinamana), indexed Sun (0) .. Sat (6).
_RAHU_KALAM_SEGMENT: Final[tuple[int, ...]] = (8, 2, 7, 5, 6, 4, 3)
_YAMAGANDAM_SEGMENT: Final[tuple[int, ...]] = (5, 4, 3, 2, 1, 7, 6)
_GULIKA_KALAM_SEGMENT: Final[tuple[int, ...]] = (7, 6, 5, 4, 3, 2, 1)

# Durmuhurtam Muhurta slots (1..15 within period), indexed Sun (0) .. Sat (6).
# Tuesday includes Day 4 and Night 7.
_DURMUHURTAM_SLOTS: Final[tuple[tuple[tuple[Literal["day", "night"], int], ...], ...]] = (
    (("day", 14),),  # Sunday
    (("day", 9), ("day", 12)),  # Monday
    (("day", 4), ("night", 7)),  # Tuesday
    (("day", 8),),  # Wednesday
    (("day", 6), ("day", 12)),  # Thursday
    (("day", 4), ("day", 9)),  # Friday
    (("day", 1), ("day", 2)),  # Saturday
)

_CHALDEAN_HORA_ORDER: Final[tuple[PlanetBody, ...]] = (
    PlanetBody.SUN,
    PlanetBody.VENUS,
    PlanetBody.MERCURY,
    PlanetBody.MOON,
    PlanetBody.SATURN,
    PlanetBody.JUPITER,
    PlanetBody.MARS,
)

# Choghadiya base cycles (index shifts per weekday).
_DAY_CHOGHADIYA_CYCLE: Final[tuple[str, ...]] = (
    "Udveg",
    "Char",
    "Labh",
    "Amrit",
    "Kaal",
    "Shubh",
    "Rog",
)
# Starting index in _DAY_CHOGHADIYA_CYCLE for Sun (0) .. Sat (6).
_DAY_CHOGHADIYA_START: Final[tuple[int, ...]] = (0, 3, 6, 2, 5, 1, 4)

_NIGHT_CHOGHADIYA_CYCLE: Final[tuple[str, ...]] = (
    "Shubh",
    "Amrit",
    "Char",
    "Rog",
    "Kaal",
    "Labh",
    "Udveg",
)
# Starting index in _NIGHT_CHOGHADIYA_CYCLE for Sun (0) .. Sat (6).
_NIGHT_CHOGHADIYA_START: Final[tuple[int, ...]] = (0, 2, 4, 6, 1, 3, 5)

_CHOGHADIYA_QUALITY: Final[dict[str, Literal["auspicious", "neutral", "inauspicious"]]] = {
    "Amrit": "auspicious",
    "Shubh": "auspicious",
    "Labh": "auspicious",
    "Char": "neutral",
    "Udveg": "inauspicious",
    "Kaal": "inauspicious",
    "Rog": "inauspicious",
}

# Classical Nakshatra Thyajya (Varjyam) starting Ghatikas (0..60) per Ashwini (1) .. Revati (27).
# Each Varjyam span lasts 4 Ghatikas (4/60 = 1/15 of Nakshatra duration).
_VARJYAM_START_GHATIKAS: Final[tuple[tuple[int, ...], ...]] = (
    (50,),  # 1 Ashwini
    (24,),  # 2 Bharani
    (30,),  # 3 Krittika
    (40,),  # 4 Rohini
    (14,),  # 5 Mrigashira
    (21,),  # 6 Ardra
    (30,),  # 7 Punarvasu
    (20,),  # 8 Pushya
    (32,),  # 9 Ashlesha
    (30,),  # 10 Magha
    (20,),  # 11 Purva Phalguni
    (18,),  # 12 Uttara Phalguni
    (21,),  # 13 Hasta
    (20,),  # 14 Chitra
    (14,),  # 15 Swati
    (14,),  # 16 Vishakha
    (10,),  # 17 Anuradha
    (14,),  # 18 Jyeshtha
    (20, 56),  # 19 Mula
    (24,),  # 20 Purva Ashadha
    (20,),  # 21 Uttara Ashadha
    (10,),  # 22 Shravana
    (10,),  # 23 Dhanishta
    (18,),  # 24 Shatabhisha
    (16,),  # 25 Purva Bhadrapada
    (24,),  # 26 Uttara Bhadrapada
    (30,),  # 27 Revati
)

# South Indian Drik Amrit Kalam starting Ghatikas (0..60), 4 Ghatikas duration.
_AMRIT_KALAM_START_GHATIKAS: Final[tuple[int, ...]] = (
    42,  # 1 Ashwini
    48,  # 2 Bharani
    54,  # 3 Krittika
    52,  # 4 Rohini
    38,  # 5 Mrigashira
    45,  # 6 Ardra
    54,  # 7 Punarvasu
    44,  # 8 Pushya
    56,  # 9 Ashlesha
    54,  # 10 Magha
    44,  # 11 Purva Phalguni
    42,  # 12 Uttara Phalguni
    45,  # 13 Hasta
    44,  # 14 Chitra
    38,  # 15 Swati
    38,  # 16 Vishakha
    34,  # 17 Anuradha
    38,  # 18 Jyeshtha
    44,  # 19 Mula
    48,  # 20 Purva Ashadha
    44,  # 21 Uttara Ashadha
    34,  # 22 Shravana
    34,  # 23 Dhanishta
    42,  # 24 Shatabhisha
    40,  # 25 Purva Bhadrapada
    48,  # 26 Uttara Bhadrapada
    54,  # 27 Revati
)

_LUNAR_MASA_NAMES: Final[tuple[str, ...]] = (
    "Chaitra",
    "Vaishakha",
    "Jyeshtha",
    "Ashadha",
    "Shravana",
    "Bhadrapada",
    "Ashwin",
    "Kartika",
    "Margashirsha",
    "Pausha",
    "Magha",
    "Phalguna",
)

_RITUS: Final[tuple[str, ...]] = (
    "Vasanta",
    "Grishma",
    "Varsha",
    "Sharad",
    "Hemanta",
    "Shishira",
)

_SAMVATSARA_NAMES: Final[tuple[str, ...]] = (
    "Prabhava",
    "Vibhava",
    "Shukla",
    "Pramoda",
    "Prajapati",
    "Angirasa",
    "Shrimukha",
    "Bhava",
    "Yuva",
    "Dhatri",
    "Ishvara",
    "Bahudhanya",
    "Pramathi",
    "Vikrama",
    "Vrisha",
    "Chitrabhanu",
    "Subhanu",
    "Tarana",
    "Parthiva",
    "Vyaya",
    "Sarvajit",
    "Sarvadhari",
    "Virodhi",
    "Vikruti",
    "Khara",
    "Nandana",
    "Vijaya",
    "Jaya",
    "Manmatha",
    "Durmukhi",
    "Hevilambi",
    "Vilambi",
    "Vikari",
    "Sharvari",
    "Plava",
    "Shubhakrit",
    "Shobhakrit",
    "Krodhi",
    "Vishvavasu",
    "Parabhava",
    "Plavanga",
    "Kilaka",
    "Saumya",
    "Sadharana",
    "Virodhikrit",
    "Paridhavi",
    "Pramadicha",
    "Ananda",
    "Rakshasa",
    "Nala",
    "Pingala",
    "Kalayukti",
    "Siddharthi",
    "Raudra",
    "Durmati",
    "Dundubhi",
    "Rudhirodgari",
    "Raktakshi",
    "Krodhana",
    "Akshaya",
)


@dataclass(frozen=True, slots=True)
class TimeWindow:
    """Bounded time interval expressed in Julian Day (UT) and ISO-8601 UTC."""

    start_jd_ut: float
    end_jd_ut: float
    start_utc: datetime
    end_utc: datetime


@dataclass(frozen=True, slots=True)
class AbhijitMuhurtaWindow:
    """Midday Abhijit Muhurta (8th of 15 daytime Muhurtas) with Wednesday advisory flag."""

    start_jd_ut: float
    end_jd_ut: float
    start_utc: datetime
    end_utc: datetime
    is_avoided_on_wednesday: bool


@dataclass(frozen=True, slots=True)
class DurmuhurtaWindow:
    """Inauspicious weekday Muhurta slot tagged by day/night period."""

    period: Literal["day", "night"]
    muhurta_index: int
    start_jd_ut: float
    end_jd_ut: float
    start_utc: datetime
    end_utc: datetime


@dataclass(frozen=True, slots=True)
class NakshatraMuhurtaWindow:
    """Varjyam or Amrit Kalam interval derived from Nakshatra span & Ghatika offset."""

    nakshatra_number: int
    nakshatra_name: str
    ghatika_start: int
    ghatika_end: int
    start_jd_ut: float
    end_jd_ut: float
    start_utc: datetime
    end_utc: datetime


@dataclass(frozen=True, slots=True)
class PanchangLimbSpan:
    """Exact bracketed start/end interval for a Panchang limb."""

    index_number: int
    name: str
    start_jd_ut: float
    end_jd_ut: float
    start_utc: datetime
    end_utc: datetime
    subtitle: str | None = None


@dataclass(frozen=True, slots=True)
class ChoghadiyaWindow:
    """Single daytime or nighttime Choghadiya slot."""

    index: int
    period: Literal["day", "night"]
    name: str
    quality: Literal["auspicious", "neutral", "inauspicious"]
    start_jd_ut: float
    end_jd_ut: float
    start_utc: datetime
    end_utc: datetime


@dataclass(frozen=True, slots=True)
class HoraWindow:
    """Single Chaldean Planetary Hora (1..24) from active sunrise to next sunrise."""

    hora_index: int
    period: Literal["day", "night"]
    lord: PlanetBody
    start_jd_ut: float
    end_jd_ut: float
    start_utc: datetime
    end_utc: datetime


@dataclass(frozen=True, slots=True)
class LunarCalendarInfo:
    """Lunar month, Adhika status, Sayana Ayana, Ritu, Samvat, and 60-year Samvatsara."""

    amanta_masa: str
    purnimanta_masa: str
    is_adhika_masa: bool
    ayana: Literal["Uttarayana", "Dakshinayana"]
    ritu: str
    sun_rashi: Rashi
    moon_rashi: Rashi
    shaka_samvat: int
    vikram_samvat: int
    samvatsara: str


@dataclass(frozen=True, slots=True)
class PanchangAlmanac:
    """Full astronomical Panchang Almanac computed strictly without clock-hour shortcuts."""

    next_sunrise_utc: datetime
    moonrise_utc: datetime | None
    moonset_utc: datetime | None
    dinamana_seconds: float
    ratrimana_seconds: float
    tithi_window: PanchangLimbSpan
    next_tithi_window: PanchangLimbSpan | None
    nakshatra_window: PanchangLimbSpan
    next_nakshatra_window: PanchangLimbSpan | None
    yoga_window: PanchangLimbSpan
    next_yoga_window: PanchangLimbSpan | None
    karana_window: PanchangLimbSpan
    next_karana_window: PanchangLimbSpan | None
    rahu_kalam: TimeWindow
    yamagandam: TimeWindow
    gulika_kalam: TimeWindow
    abhijit_muhurta: AbhijitMuhurtaWindow
    durmuhurtam: tuple[DurmuhurtaWindow, ...]
    brahma_muhurta: TimeWindow
    pradosh_kalam: TimeWindow
    nishita_muhurta: TimeWindow
    godhuli_muhurta: TimeWindow
    varjyam: tuple[NakshatraMuhurtaWindow, ...]
    amrit_kalam: tuple[NakshatraMuhurtaWindow, ...]
    choghadiyas: tuple[ChoghadiyaWindow, ...]
    horas: tuple[HoraWindow, ...]
    lunar_calendar: LunarCalendarInfo


def _make_window(start_jd: float, end_jd: float) -> TimeWindow:
    return TimeWindow(
        start_jd_ut=start_jd,
        end_jd_ut=end_jd,
        start_utc=jd_ut_to_datetime_utc(start_jd),
        end_utc=jd_ut_to_datetime_utc(end_jd),
    )


def _find_prev_sunset(
    sunrise_jd: float,
    location: GeoLocation,
    *,
    sunrise_convention: SunriseConvention,
    engine: EphemerisEngine,
) -> float:
    probe = sunrise_jd - 0.90
    candidate = engine.calculate_rise_trans_ut(
        probe,
        PlanetBody.SUN,
        location,
        event=RiseSetEvent.SET,
        sunrise_convention=sunrise_convention,
    )
    if candidate >= sunrise_jd:
        candidate = engine.calculate_rise_trans_ut(
            sunrise_jd - 1.35,
            PlanetBody.SUN,
            location,
            event=RiseSetEvent.SET,
            sunrise_convention=sunrise_convention,
        )
    return candidate


def _find_boundary_backward(
    angle_fn: Callable[[float], float],
    ref_jd: float,
    target_deg: float,
    *,
    step_days: float = 2.0 / 24.0,
    max_steps: int = 24,
) -> float:
    cur = ref_jd
    d_cur = wrap_signed_degrees(angle_fn(cur) - target_deg)
    if abs(d_cur) < 1e-11:
        return cur
    for _ in range(max_steps):
        prev = cur - step_days
        d_prev = wrap_signed_degrees(angle_fn(prev) - target_deg)
        if abs(d_prev) < 90.0 and abs(d_cur) < 90.0 and d_prev <= 0.0 <= d_cur:
            return bisect_root(
                lambda t: wrap_signed_degrees(angle_fn(t) - target_deg),
                prev,
                cur,
                tol_x=1e-7,
            )
        cur, d_cur = prev, d_prev
    return bisect_root(
        lambda t: wrap_signed_degrees(angle_fn(t) - target_deg),
        ref_jd - 2.0,
        ref_jd,
        tol_x=1e-7,
    )


def _find_boundary_forward(
    angle_fn: Callable[[float], float],
    ref_jd: float,
    target_deg: float,
    *,
    step_days: float = 2.0 / 24.0,
    max_steps: int = 24,
) -> float:
    cur = ref_jd
    d_cur = wrap_signed_degrees(angle_fn(cur) - target_deg)
    if abs(d_cur) < 1e-11:
        return cur
    for _ in range(max_steps):
        nxt = cur + step_days
        d_nxt = wrap_signed_degrees(angle_fn(nxt) - target_deg)
        if abs(d_cur) < 90.0 and abs(d_nxt) < 90.0 and d_cur <= 0.0 <= d_nxt:
            return bisect_root(
                lambda t: wrap_signed_degrees(angle_fn(t) - target_deg),
                cur,
                nxt,
                tol_x=1e-7,
            )
        cur, d_cur = nxt, d_nxt
    return bisect_root(
        lambda t: wrap_signed_degrees(angle_fn(t) - target_deg),
        ref_jd,
        ref_jd + 2.0,
        tol_x=1e-7,
    )


def _karana_meta_for_idx(idx: int) -> tuple[str, str]:
    if idx == 0:
        return "Kimstughna", "Fixed"
    if idx <= 56:
        movable = ("Bava", "Balava", "Kaulava", "Taitila", "Garaja", "Vanija", "Vishti")
        return movable[(idx - 1) % 7], "Movable"
    if idx == 57:
        return "Shakuni", "Fixed"
    if idx == 58:
        return "Chatushpada", "Fixed"
    return "Naga", "Fixed"


def _compute_limb_window_by_index(
    angle_fn: Callable[[float], float],
    ref_jd: float,
    *,
    total_divisions: int,
    label_fn: Callable[[int], tuple[str, str | None]],
) -> tuple[PanchangLimbSpan, PanchangLimbSpan, int]:
    span_deg = 360.0 / total_divisions
    cur_angle = angle_fn(ref_jd)
    idx = min(int(cur_angle // span_deg), total_divisions - 1)
    start_deg = idx * span_deg
    end_deg = ((idx + 1) % total_divisions) * span_deg

    start_jd = _find_boundary_backward(angle_fn, ref_jd, start_deg)
    end_jd = _find_boundary_forward(angle_fn, ref_jd, end_deg)
    name, subtitle = label_fn(idx)
    active = PanchangLimbSpan(
        index_number=idx + 1,
        name=name,
        start_jd_ut=start_jd,
        end_jd_ut=end_jd,
        start_utc=jd_ut_to_datetime_utc(start_jd),
        end_utc=jd_ut_to_datetime_utc(end_jd),
        subtitle=subtitle,
    )

    # Next sequential limb starts exactly at active.end_jd_ut.
    next_idx = (idx + 1) % total_divisions
    next_end_deg = ((next_idx + 1) % total_divisions) * span_deg
    next_end_jd = _find_boundary_forward(angle_fn, end_jd + 1e-4, next_end_deg)
    next_name, next_sub = label_fn(next_idx)
    nxt = PanchangLimbSpan(
        index_number=next_idx + 1,
        name=next_name,
        start_jd_ut=end_jd,
        end_jd_ut=next_end_jd,
        start_utc=jd_ut_to_datetime_utc(end_jd),
        end_utc=jd_ut_to_datetime_utc(next_end_jd),
        subtitle=next_sub,
    )
    return active, nxt, idx


def _find_amavasya_near(diff_fn: Callable[[float], float], approx_jd: float) -> float:
    return bisect_root(
        lambda t: wrap_signed_degrees(diff_fn(t)),
        approx_jd - 2.5,
        approx_jd + 2.5,
        tol_x=1e-7,
    )


def _compute_lunar_calendar(
    jd_ut: float,
    *,
    local_sunrise_year: int,
    local_sunrise_month: int,
    tithi_idx: int,
    tithi_start_jd: float,
    tithi_end_jd: float,
    sun_sid_fn: Callable[[float], float],
    moon_sid_fn: Callable[[float], float],
    engine: EphemerisEngine,
    node_type: NodeType,
) -> LunarCalendarInfo:
    diff_fn = lambda t: normalize_degrees(moon_sid_fn(t) - sun_sid_fn(t))  # noqa: E731
    # Mean synodic month = 29.530588 days; Tithi elapsed fraction gives initial Amavasya estimates.
    if tithi_idx == 0:
        prev_amavasya_jd = tithi_start_jd
    else:
        approx_prev = tithi_start_jd - (tithi_idx * (29.530588 / 30.0))
        prev_amavasya_jd = _find_amavasya_near(diff_fn, approx_prev)

    if tithi_idx == 29:
        next_amavasya_jd = tithi_end_jd
    else:
        approx_next = tithi_end_jd + ((29 - tithi_idx) * (29.530588 / 30.0))
        next_amavasya_jd = _find_amavasya_near(diff_fn, approx_next)

    sun_prev_sign = sign_index_from_longitude(sun_sid_fn(prev_amavasya_jd + 1e-4))
    sun_next_sign = sign_index_from_longitude(sun_sid_fn(next_amavasya_jd + 1e-4))

    is_adhika = sun_prev_sign == sun_next_sign
    amanta_idx = (sun_prev_sign + 1) % 12
    amanta_masa = _LUNAR_MASA_NAMES[amanta_idx]

    if tithi_idx < 15:
        purnimanta_masa = amanta_masa
    else:
        purnimanta_masa = _LUNAR_MASA_NAMES[(amanta_idx + 1) % 12]

    sun_trop_lon = engine.calculate_planet_position(
        jd_ut,
        PlanetBody.SUN,
        ayanamsa=Ayanamsa.TROPICAL,
        node_type=node_type,
    ).longitude
    ayana: Literal["Uttarayana", "Dakshinayana"] = (
        "Uttarayana" if (sun_trop_lon >= 270.0 or sun_trop_lon < 90.0) else "Dakshinayana"
    )
    ritu = _RITUS[amanta_idx // 2]

    if local_sunrise_month <= 2 or (local_sunrise_month <= 4 and amanta_idx >= 9):
        chaitra_year = local_sunrise_year - 1
    else:
        chaitra_year = local_sunrise_year

    shaka_samvat = chaitra_year - 78
    vikram_samvat = shaka_samvat + 135
    samvatsara = _SAMVATSARA_NAMES[(shaka_samvat + 11) % 60]

    return LunarCalendarInfo(
        amanta_masa=amanta_masa,
        purnimanta_masa=purnimanta_masa,
        is_adhika_masa=is_adhika,
        ayana=ayana,
        ritu=ritu,
        sun_rashi=rashi_from_longitude(sun_sid_fn(jd_ut)),
        moon_rashi=rashi_from_longitude(moon_sid_fn(jd_ut)),
        shaka_samvat=shaka_samvat,
        vikram_samvat=vikram_samvat,
        samvatsara=samvatsara,
    )


def compute_panchang_almanac(
    jd_ut: float,
    location: GeoLocation,
    *,
    sunrise_jd: float,
    sunset_jd: float,
    next_sunrise_jd: float,
    iana_timezone: str,
    sun_weekday_idx: int,
    vara_lord: PlanetBody,
    ayanamsa: Ayanamsa,
    node_type: NodeType,
    sunrise_convention: SunriseConvention,
    engine: EphemerisEngine,
    tithi_names: tuple[str, ...],
    yoga_names: tuple[str, ...],
) -> PanchangAlmanac:
    """Compute complete astronomical Panchang Almanac for ``[sunrise_jd, next_sunrise_jd)``."""

    def sun_sid(t: float) -> float:
        return engine.calculate_planet_position(
            t, PlanetBody.SUN, ayanamsa=ayanamsa, node_type=node_type
        ).longitude

    def moon_sid(t: float) -> float:
        return engine.calculate_planet_position(
            t, PlanetBody.MOON, ayanamsa=ayanamsa, node_type=node_type
        ).longitude

    tithi_angle = lambda t: normalize_degrees(moon_sid(t) - sun_sid(t))  # noqa: E731
    yoga_angle = lambda t: normalize_degrees(sun_sid(t) + moon_sid(t))  # noqa: E731

    tithi_win, next_tithi_cand, tithi_idx = _compute_limb_window_by_index(
        tithi_angle,
        jd_ut,
        total_divisions=30,
        label_fn=lambda i: (tithi_names[i], "Shukla" if i < 15 else "Krishna"),
    )
    next_tithi = next_tithi_cand if tithi_win.end_jd_ut < next_sunrise_jd else None

    nak_win, next_nak_cand, _nak_idx = _compute_limb_window_by_index(
        moon_sid,
        jd_ut,
        total_divisions=27,
        label_fn=lambda i: (NAKSHATRAS[i].name, NAKSHATRAS[i].lord.value),
    )
    next_nak = next_nak_cand if nak_win.end_jd_ut < next_sunrise_jd else None

    yoga_win, next_yoga_cand, _yoga_idx = _compute_limb_window_by_index(
        yoga_angle,
        jd_ut,
        total_divisions=27,
        label_fn=lambda i: (yoga_names[i], None),
    )
    next_yoga = next_yoga_cand if yoga_win.end_jd_ut < next_sunrise_jd else None

    karana_win, next_karana_cand, _kar_idx = _compute_limb_window_by_index(
        tithi_angle,
        jd_ut,
        total_divisions=60,
        label_fn=_karana_meta_for_idx,
    )
    next_karana = next_karana_cand if karana_win.end_jd_ut < next_sunrise_jd else None

    dinamana = sunset_jd - sunrise_jd
    ratrimana = next_sunrise_jd - sunset_jd
    prev_sunset_jd = _find_prev_sunset(
        sunrise_jd,
        location,
        sunrise_convention=sunrise_convention,
        engine=engine,
    )
    prev_ratrimana = sunrise_jd - prev_sunset_jd

    # 8-part daytime Kalams.
    seg_day = dinamana / 8.0
    rahu_s = _RAHU_KALAM_SEGMENT[sun_weekday_idx] - 1
    yama_s = _YAMAGANDAM_SEGMENT[sun_weekday_idx] - 1
    guli_s = _GULIKA_KALAM_SEGMENT[sun_weekday_idx] - 1

    rahu_kalam = _make_window(sunrise_jd + rahu_s * seg_day, sunrise_jd + (rahu_s + 1) * seg_day)
    yamagandam = _make_window(sunrise_jd + yama_s * seg_day, sunrise_jd + (yama_s + 1) * seg_day)
    gulika_kalam = _make_window(sunrise_jd + guli_s * seg_day, sunrise_jd + (guli_s + 1) * seg_day)

    # 15-part daytime & nighttime Muhurtas.
    muhurta_day = dinamana / 15.0
    muhurta_night = ratrimana / 15.0
    muhurta_prev_night = prev_ratrimana / 15.0

    abhijit_start = sunrise_jd + 7.0 * muhurta_day
    abhijit_end = sunrise_jd + 8.0 * muhurta_day
    abhijit_muhurta = AbhijitMuhurtaWindow(
        start_jd_ut=abhijit_start,
        end_jd_ut=abhijit_end,
        start_utc=jd_ut_to_datetime_utc(abhijit_start),
        end_utc=jd_ut_to_datetime_utc(abhijit_end),
        is_avoided_on_wednesday=(sun_weekday_idx == 3),
    )

    durmuhurtam_list: list[DurmuhurtaWindow] = []
    for period, m_idx in _DURMUHURTAM_SLOTS[sun_weekday_idx]:
        if period == "day":
            s_jd = sunrise_jd + (m_idx - 1) * muhurta_day
            e_jd = sunrise_jd + m_idx * muhurta_day
        else:
            s_jd = sunset_jd + (m_idx - 1) * muhurta_night
            e_jd = sunset_jd + m_idx * muhurta_night
        durmuhurtam_list.append(
            DurmuhurtaWindow(
                period=period,
                muhurta_index=m_idx,
                start_jd_ut=s_jd,
                end_jd_ut=e_jd,
                start_utc=jd_ut_to_datetime_utc(s_jd),
                end_utc=jd_ut_to_datetime_utc(e_jd),
            )
        )

    brahma_muhurta = _make_window(
        sunrise_jd - 2.0 * muhurta_prev_night,
        sunrise_jd - 1.0 * muhurta_prev_night,
    )
    pradosh_kalam = _make_window(sunset_jd, sunset_jd + (ratrimana / 5.0))
    nishita_muhurta = _make_window(
        sunset_jd + 7.0 * muhurta_night,
        sunset_jd + 8.0 * muhurta_night,
    )
    godhuli_muhurta = _make_window(
        sunset_jd - (dinamana / 60.0),
        sunset_jd + (dinamana / 60.0),
    )

    # Varjyam & Amrit Kalam across all Nakshatras overlapping [sunrise_jd, next_sunrise_jd).
    nak_spans: list[PanchangLimbSpan] = []
    first_nak, _, _ = _compute_limb_window_by_index(
        moon_sid,
        sunrise_jd + 1e-5,
        total_divisions=27,
        label_fn=lambda i: (NAKSHATRAS[i].name, NAKSHATRAS[i].lord.value),
    )
    nak_spans.append(first_nak)
    probe_jd = first_nak.end_jd_ut + 1e-5
    while probe_jd < next_sunrise_jd and len(nak_spans) < 3:
        nxt_span, _, _ = _compute_limb_window_by_index(
            moon_sid,
            probe_jd,
            total_divisions=27,
            label_fn=lambda i: (NAKSHATRAS[i].name, NAKSHATRAS[i].lord.value),
        )
        nak_spans.append(nxt_span)
        probe_jd = nxt_span.end_jd_ut + 1e-5

    varjyam_windows: list[NakshatraMuhurtaWindow] = []
    amrit_windows: list[NakshatraMuhurtaWindow] = []
    for n_span in nak_spans:
        n_idx0 = n_span.index_number - 1
        n_dur = n_span.end_jd_ut - n_span.start_jd_ut
        for g_start in _VARJYAM_START_GHATIKAS[n_idx0]:
            g_end = g_start + 4
            vs_jd = n_span.start_jd_ut + (g_start / 60.0) * n_dur
            ve_jd = n_span.start_jd_ut + (g_end / 60.0) * n_dur
            if ve_jd > sunrise_jd and vs_jd < next_sunrise_jd:
                varjyam_windows.append(
                    NakshatraMuhurtaWindow(
                        nakshatra_number=n_span.index_number,
                        nakshatra_name=n_span.name,
                        ghatika_start=g_start,
                        ghatika_end=g_end,
                        start_jd_ut=vs_jd,
                        end_jd_ut=ve_jd,
                        start_utc=jd_ut_to_datetime_utc(vs_jd),
                        end_utc=jd_ut_to_datetime_utc(ve_jd),
                    )
                )
        amrit_start_gh = _AMRIT_KALAM_START_GHATIKAS[n_idx0]
        amrit_end_gh = amrit_start_gh + 4
        as_jd = n_span.start_jd_ut + (amrit_start_gh / 60.0) * n_dur
        ae_jd = n_span.start_jd_ut + (amrit_end_gh / 60.0) * n_dur
        if ae_jd > sunrise_jd and as_jd < next_sunrise_jd:
            amrit_windows.append(
                NakshatraMuhurtaWindow(
                    nakshatra_number=n_span.index_number,
                    nakshatra_name=n_span.name,
                    ghatika_start=amrit_start_gh,
                    ghatika_end=amrit_end_gh,
                    start_jd_ut=as_jd,
                    end_jd_ut=ae_jd,
                    start_utc=jd_ut_to_datetime_utc(as_jd),
                    end_utc=jd_ut_to_datetime_utc(ae_jd),
                )
            )

    # 16 Choghadiya windows (8 day + 8 night).
    choghadiyas: list[ChoghadiyaWindow] = []
    day_start_offset = _DAY_CHOGHADIYA_START[sun_weekday_idx]
    for i in range(8):
        cname = _DAY_CHOGHADIYA_CYCLE[(day_start_offset + i) % 7]
        cs_jd = sunrise_jd + i * seg_day
        ce_jd = sunrise_jd + (i + 1) * seg_day
        choghadiyas.append(
            ChoghadiyaWindow(
                index=i + 1,
                period="day",
                name=cname,
                quality=_CHOGHADIYA_QUALITY[cname],
                start_jd_ut=cs_jd,
                end_jd_ut=ce_jd,
                start_utc=jd_ut_to_datetime_utc(cs_jd),
                end_utc=jd_ut_to_datetime_utc(ce_jd),
            )
        )
    seg_night = ratrimana / 8.0
    night_start_offset = _NIGHT_CHOGHADIYA_START[sun_weekday_idx]
    for i in range(8):
        cname = _NIGHT_CHOGHADIYA_CYCLE[(night_start_offset + i) % 7]
        cs_jd = sunset_jd + i * seg_night
        ce_jd = sunset_jd + (i + 1) * seg_night
        choghadiyas.append(
            ChoghadiyaWindow(
                index=i + 9,
                period="night",
                name=cname,
                quality=_CHOGHADIYA_QUALITY[cname],
                start_jd_ut=cs_jd,
                end_jd_ut=ce_jd,
                start_utc=jd_ut_to_datetime_utc(cs_jd),
                end_utc=jd_ut_to_datetime_utc(ce_jd),
            )
        )

    # 24 Chaldean Planetary Horas.
    horas: list[HoraWindow] = []
    lord_idx0 = _CHALDEAN_HORA_ORDER.index(vara_lord)
    hora_day_step = dinamana / 12.0
    hora_night_step = ratrimana / 12.0
    for h in range(24):
        if h < 12:
            period_tag: Literal["day", "night"] = "day"
            hs_jd = sunrise_jd + h * hora_day_step
            he_jd = sunrise_jd + (h + 1) * hora_day_step
        else:
            period_tag = "night"
            hs_jd = sunset_jd + (h - 12) * hora_night_step
            he_jd = sunset_jd + (h - 11) * hora_night_step
        horas.append(
            HoraWindow(
                hora_index=h + 1,
                period=period_tag,
                lord=_CHALDEAN_HORA_ORDER[(lord_idx0 + h) % 7],
                start_jd_ut=hs_jd,
                end_jd_ut=he_jd,
                start_utc=jd_ut_to_datetime_utc(hs_jd),
                end_utc=jd_ut_to_datetime_utc(he_jd),
            )
        )

    # Moonrise & Moonset inside the Vedic solar day [sunrise_jd, next_sunrise_jd).
    moonrise_jd = engine.calculate_optional_rise_trans_ut(
        sunrise_jd,
        next_sunrise_jd,
        PlanetBody.MOON,
        location,
        event=RiseSetEvent.RISE,
        sunrise_convention=SunriseConvention.APPARENT_UPPER_LIMB,
    )
    moonset_jd = engine.calculate_optional_rise_trans_ut(
        sunrise_jd,
        next_sunrise_jd,
        PlanetBody.MOON,
        location,
        event=RiseSetEvent.SET,
        sunrise_convention=SunriseConvention.APPARENT_UPPER_LIMB,
    )

    local_sunrise_date = jd_ut_to_datetime_utc(sunrise_jd).astimezone(ZoneInfo(iana_timezone)).date()
    lunar_calendar = _compute_lunar_calendar(
        jd_ut,
        local_sunrise_year=local_sunrise_date.year,
        local_sunrise_month=local_sunrise_date.month,
        tithi_idx=tithi_idx,
        tithi_start_jd=tithi_win.start_jd_ut,
        tithi_end_jd=tithi_win.end_jd_ut,
        sun_sid_fn=sun_sid,
        moon_sid_fn=moon_sid,
        engine=engine,
        node_type=node_type,
    )

    return PanchangAlmanac(
        next_sunrise_utc=jd_ut_to_datetime_utc(next_sunrise_jd),
        moonrise_utc=jd_ut_to_datetime_utc(moonrise_jd) if moonrise_jd is not None else None,
        moonset_utc=jd_ut_to_datetime_utc(moonset_jd) if moonset_jd is not None else None,
        dinamana_seconds=dinamana * 86400.0,
        ratrimana_seconds=ratrimana * 86400.0,
        tithi_window=tithi_win,
        next_tithi_window=next_tithi,
        nakshatra_window=nak_win,
        next_nakshatra_window=next_nak,
        yoga_window=yoga_win,
        next_yoga_window=next_yoga,
        karana_window=karana_win,
        next_karana_window=next_karana,
        rahu_kalam=rahu_kalam,
        yamagandam=yamagandam,
        gulika_kalam=gulika_kalam,
        abhijit_muhurta=abhijit_muhurta,
        durmuhurtam=tuple(durmuhurtam_list),
        brahma_muhurta=brahma_muhurta,
        pradosh_kalam=pradosh_kalam,
        nishita_muhurta=nishita_muhurta,
        godhuli_muhurta=godhuli_muhurta,
        varjyam=tuple(varjyam_windows),
        amrit_kalam=tuple(amrit_windows),
        choghadiyas=tuple(choghadiyas),
        horas=tuple(horas),
        lunar_calendar=lunar_calendar,
    )

