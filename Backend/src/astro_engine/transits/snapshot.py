"""Gochar (Transit) snapshot evaluator overlaid on a native's Birth Chart."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Final, Literal

from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.exceptions import InvalidAstroConfigError
from src.astro_engine.core.julian import datetime_utc_to_jd_ut
from src.astro_engine.core.types import Ayanamsa, GeoLocation, NodeType, PlanetBody
from src.astro_engine.core.versioning import ENGINE_VERSION
from src.astro_engine.transits.constants import (
    GOCHAR_FAVORABLE_VEDHA,
    REVERSE_VEDHA_MAP,
    TARA_METADATA,
    is_vedha_exempt,
    kakshya_from_degree_in_sign,
)
from src.astro_engine.vedic.chart import VedicChartContext
from src.astro_engine.vedic.constants import (
    CLASSICAL_SEVEN_PLANETS,
    VEDIC_NINE_PLANETS,
    NakshatraMeta,
    Rashi,
    degree_in_sign,
    nakshatra_and_pada_from_longitude,
    planet_aspects_rashi,
    rashi_from_longitude,
    whole_sign_house,
)
from src.astro_engine.western.aspects import (
    AspectPoint,
    WesternAspect,
    calculate_cross_western_aspects,
)
from src.astro_engine.western.config import WesternAspectType

DEFAULT_TRANSIT_WESTERN_ORBS: Final[dict[WesternAspectType, float]] = {
    WesternAspectType.CONJUNCTION: 3.0,
    WesternAspectType.OPPOSITION: 3.0,
    WesternAspectType.TRINE: 3.0,
    WesternAspectType.SQUARE: 3.0,
    WesternAspectType.SEXTILE: 2.0,
}

_WESTERN_BODIES: Final[tuple[PlanetBody, ...]] = (
    PlanetBody.SUN,
    PlanetBody.MOON,
    PlanetBody.MERCURY,
    PlanetBody.VENUS,
    PlanetBody.MARS,
    PlanetBody.JUPITER,
    PlanetBody.SATURN,
    PlanetBody.URANUS,
    PlanetBody.NEPTUNE,
    PlanetBody.PLUTO,
)


@dataclass(frozen=True, slots=True)
class TransitPlanetAssessment:
    """Complete sidereal position, Kakshya, Gochar/Vedha & BAV score for one transiting body."""

    body: PlanetBody
    longitude: float
    speed_longitude: float
    is_retrograde: bool
    rashi: Rashi
    degree_in_sign: float
    nakshatra: NakshatraMeta
    pada: int
    kakshya_number: int
    kakshya_lord: str
    house_from_natal_moon: int
    house_from_natal_lagna: int
    gochar_favorable_from_moon: bool
    vedha_house: int | None
    is_vedha_obstructed: bool
    vedha_obstructed_by: tuple[PlanetBody, ...]
    is_vipareeta_vedha: bool
    vipareeta_vedha_by: tuple[PlanetBody, ...]
    net_favorable_from_moon: bool
    natal_bav_bindus: int | None
    kakshya_bindu: bool | None
    natal_sav_bindus: int


@dataclass(frozen=True, slots=True)
class SadeSatiStatus:
    """Saturn's 7.5-year Sade Sati cycle relative to Natal Moon."""

    is_active: bool
    phase: Literal["rising_12th", "peak_1st", "setting_2nd", "none"]
    saturn_house_from_moon: int


@dataclass(frozen=True, slots=True)
class DhaiyaStatus:
    """Saturn's Kantaka (4th) or Ashtama (8th) Dhaiya status from Natal Moon."""

    is_active: bool
    dhaiya_type: Literal["kantaka_4th", "ashtama_8th", "none"]
    saturn_house_from_moon: int


@dataclass(frozen=True, slots=True)
class TarabalaStatus:
    """Moon Nakshatra Tarabala against Natal Moon Nakshatra."""

    transit_moon_nakshatra: NakshatraMeta
    natal_moon_nakshatra: NakshatraMeta
    tara_number: int
    tara_name: str
    is_favorable: bool


@dataclass(frozen=True, slots=True)
class ChandrabalaStatus:
    """Transit Moon house placement relative to Natal Moon."""

    house_from_natal_moon: int
    is_ashtama_chandra: bool
    is_favorable: bool


@dataclass(frozen=True, slots=True)
class TransitGrahaAspect:
    """Vedic sign-based Graha Drishti cast by a transiting planet onto a natal point."""

    transiting_body: PlanetBody
    target_name: str
    aspect_house_distance: int
    transiting_rashi: Rashi
    target_rashi: Rashi


@dataclass(frozen=True, slots=True)
class TransitSnapshotResult:
    """Complete Gochar transit overlay snapshot against an immutable natal chart."""

    engine_version: str
    ayanamsa: Ayanamsa
    node_type: NodeType
    transit_utc: datetime
    transit_jd_ut: float
    transit_location: GeoLocation
    natal_lagna_rashi: Rashi
    natal_moon_rashi: Rashi
    planets: dict[PlanetBody, TransitPlanetAssessment]
    sade_sati: SadeSatiStatus
    dhaiya: DhaiyaStatus
    tarabala: TarabalaStatus
    chandrabala: ChandrabalaStatus
    vedic_aspects: tuple[TransitGrahaAspect, ...]
    western_aspects: tuple[WesternAspect, ...]


def evaluate_planet_gochar_vedha(
    body: PlanetBody,
    houses_from_moon: dict[PlanetBody, int],
) -> tuple[bool, int | None, tuple[PlanetBody, ...], tuple[PlanetBody, ...], bool]:
    """Return ``(gochar_fav, vedha_house, obstructed_by, vipareeta_by, net_fav)``."""
    h_moon = houses_from_moon[body]
    fav_map = GOCHAR_FAVORABLE_VEDHA[body]
    is_fav = h_moon in fav_map
    vedha_h = fav_map.get(h_moon)

    obstructed_by: list[PlanetBody] = []
    if is_fav and vedha_h is not None:
        for other, other_house in houses_from_moon.items():
            if other == body or is_vedha_exempt(body, other):
                continue
            if other_house == vedha_h:
                obstructed_by.append(other)

    vipareeta_by: list[PlanetBody] = []
    if not is_fav:
        counter_favs = REVERSE_VEDHA_MAP[body].get(h_moon, ())
        if counter_favs:
            counter_set = frozenset(counter_favs)
            for other, other_house in houses_from_moon.items():
                if other == body or is_vedha_exempt(body, other):
                    continue
                if other_house in counter_set:
                    vipareeta_by.append(other)

    net_fav = (is_fav and not obstructed_by) or bool(vipareeta_by)
    return is_fav, vedha_h, tuple(obstructed_by), tuple(vipareeta_by), net_fav


def compute_transit_snapshot(
    *,
    natal_chart: VedicChartContext,
    transit_utc: datetime,
    transit_location: GeoLocation,
    ayanamsa: Ayanamsa,
    node_type: NodeType,
    engine: EphemerisEngine,
    include_western_aspects: bool = True,
    western_orbs: dict[WesternAspectType, float] | None = None,
) -> TransitSnapshotResult:
    """Evaluate full Gochar snapshot at ``transit_utc`` overlaid onto ``natal_chart``."""
    if not ayanamsa.is_sidereal:
        raise InvalidAstroConfigError("Vedic Gochar transits require a sidereal ayanamsa")

    transit_jd = datetime_utc_to_jd_ut(transit_utc)
    raw_positions = {
        body: engine.calculate_planet_position(
            transit_jd,
            body,
            ayanamsa=ayanamsa,
            node_type=node_type,
        )
        for body in VEDIC_NINE_PLANETS
    }

    natal_moon = natal_chart.planets[PlanetBody.MOON]
    natal_moon_rashi = natal_moon.rashi
    natal_lagna_rashi = natal_chart.lagna_rashi

    houses_from_moon: dict[PlanetBody, int] = {}
    rashis_by_body: dict[PlanetBody, Rashi] = {}
    for body, pos in raw_positions.items():
        rashi = rashi_from_longitude(pos.longitude)
        rashis_by_body[body] = rashi
        houses_from_moon[body] = whole_sign_house(rashi, natal_moon_rashi)

    assessments: dict[PlanetBody, TransitPlanetAssessment] = {}
    classical_set = frozenset(CLASSICAL_SEVEN_PLANETS)
    bav_map = natal_chart.ashtakavarga.planet_bavs
    sav_by_sign = natal_chart.ashtakavarga.sav_by_sign

    for body in VEDIC_NINE_PLANETS:
        pos = raw_positions[body]
        rashi = rashis_by_body[body]
        sign_idx = int(rashi) - 1
        deg_sign = degree_in_sign(pos.longitude)
        nak, pada, _ = nakshatra_and_pada_from_longitude(pos.longitude)
        kak_num, kak_lord = kakshya_from_degree_in_sign(deg_sign)

        h_moon = houses_from_moon[body]
        h_lagna = whole_sign_house(rashi, natal_lagna_rashi)

        is_fav, vedha_h, obstructed_by, vipareeta_by, net_fav = evaluate_planet_gochar_vedha(
            body, houses_from_moon
        )
        is_obstructed = bool(obstructed_by)
        is_vipareeta = bool(vipareeta_by)

        if body in classical_set:
            bav = bav_map[body]
            bav_bindus: int | None = bav.bindus_by_sign[sign_idx]
            kak_bindu: bool | None = bool(bav.matrix_8x12[kak_lord][sign_idx])
        else:
            bav_bindus = None
            kak_bindu = None

        assessments[body] = TransitPlanetAssessment(
            body=body,
            longitude=pos.longitude,
            speed_longitude=pos.speed_longitude,
            is_retrograde=pos.is_retrograde,
            rashi=rashi,
            degree_in_sign=deg_sign,
            nakshatra=nak,
            pada=pada,
            kakshya_number=kak_num,
            kakshya_lord=kak_lord,
            house_from_natal_moon=h_moon,
            house_from_natal_lagna=h_lagna,
            gochar_favorable_from_moon=is_fav,
            vedha_house=vedha_h,
            is_vedha_obstructed=is_obstructed,
            vedha_obstructed_by=tuple(obstructed_by),
            is_vipareeta_vedha=is_vipareeta,
            vipareeta_vedha_by=tuple(vipareeta_by),
            net_favorable_from_moon=net_fav,
            natal_bav_bindus=bav_bindus,
            kakshya_bindu=kak_bindu,
            natal_sav_bindus=sav_by_sign[sign_idx],
        )

    sat_h = houses_from_moon[PlanetBody.SATURN]
    if sat_h == 12:
        sade_phase: Literal["rising_12th", "peak_1st", "setting_2nd", "none"] = "rising_12th"
    elif sat_h == 1:
        sade_phase = "peak_1st"
    elif sat_h == 2:
        sade_phase = "setting_2nd"
    else:
        sade_phase = "none"
    sade_sati = SadeSatiStatus(
        is_active=(sade_phase != "none"),
        phase=sade_phase,
        saturn_house_from_moon=sat_h,
    )

    if sat_h == 4:
        dhaiya_type: Literal["kantaka_4th", "ashtama_8th", "none"] = "kantaka_4th"
    elif sat_h == 8:
        dhaiya_type = "ashtama_8th"
    else:
        dhaiya_type = "none"
    dhaiya = DhaiyaStatus(
        is_active=(dhaiya_type != "none"),
        dhaiya_type=dhaiya_type,
        saturn_house_from_moon=sat_h,
    )

    transit_moon_nak = assessments[PlanetBody.MOON].nakshatra
    natal_moon_nak = natal_moon.nakshatra
    tara_num = (((transit_moon_nak.number - natal_moon_nak.number) % 27) + 1) % 9 or 9
    tara_name, tara_fav = TARA_METADATA[tara_num]
    tarabala = TarabalaStatus(
        transit_moon_nakshatra=transit_moon_nak,
        natal_moon_nakshatra=natal_moon_nak,
        tara_number=tara_num,
        tara_name=tara_name,
        is_favorable=tara_fav,
    )

    moon_h = houses_from_moon[PlanetBody.MOON]
    chandrabala = ChandrabalaStatus(
        house_from_natal_moon=moon_h,
        is_ashtama_chandra=(moon_h == 8),
        is_favorable=moon_h in {1, 3, 6, 7, 10, 11},
    )

    # Vedic Graha Drishti from transiting planets to natal planets + Natal Lagna.
    vedic_aspects: list[TransitGrahaAspect] = []
    natal_targets: list[tuple[str, Rashi]] = [("natal_lagna", natal_lagna_rashi)] + [
        (f"natal_{nb.value}", natal_chart.planets[nb].rashi) for nb in VEDIC_NINE_PLANETS
    ]
    for tr_body in VEDIC_NINE_PLANETS:
        tr_rashi = rashis_by_body[tr_body]
        for tgt_name, tgt_rashi in natal_targets:
            if planet_aspects_rashi(tr_body, tr_rashi, tgt_rashi):
                vedic_aspects.append(
                    TransitGrahaAspect(
                        transiting_body=tr_body,
                        target_name=tgt_name,
                        aspect_house_distance=whole_sign_house(tgt_rashi, tr_rashi),
                        transiting_rashi=tr_rashi,
                        target_rashi=tgt_rashi,
                    )
                )

    western_aspects: tuple[WesternAspect, ...] = ()
    if include_western_aspects:
        orbs = western_orbs or DEFAULT_TRANSIT_WESTERN_ORBS
        natal_jd = natal_chart.julian_day.jd_ut
        natal_aya_offset = engine.calculate_ayanamsa_ut(natal_jd, ayanamsa)
        natal_trop_lagna = (natal_chart.lagna_longitude + natal_aya_offset) % 360.0

        transit_points = tuple(
            AspectPoint(
                name=f"transit_{b.value}",
                longitude=engine.calculate_planet_position(
                    transit_jd,
                    b,
                    ayanamsa=Ayanamsa.TROPICAL,
                    node_type=node_type,
                ).longitude,
                speed_longitude=engine.calculate_planet_position(
                    transit_jd,
                    b,
                    ayanamsa=Ayanamsa.TROPICAL,
                    node_type=node_type,
                ).speed_longitude,
            )
            for b in _WESTERN_BODIES
        )
        natal_points = (
            AspectPoint(name="natal_ascendant", longitude=natal_trop_lagna, speed_longitude=0.0),
            *(
                AspectPoint(
                    name=f"natal_{b.value}",
                    longitude=engine.calculate_planet_position(
                        natal_jd,
                        b,
                        ayanamsa=Ayanamsa.TROPICAL,
                        node_type=node_type,
                    ).longitude,
                    speed_longitude=0.0,
                )
                for b in _WESTERN_BODIES
            ),
        )
        western_aspects = calculate_cross_western_aspects(
            transit_points,
            natal_points,
            aspect_orbs=orbs,
            include_minor_aspects=False,
        )

    return TransitSnapshotResult(
        engine_version=ENGINE_VERSION,
        ayanamsa=ayanamsa,
        node_type=node_type,
        transit_utc=transit_utc,
        transit_jd_ut=transit_jd,
        transit_location=transit_location,
        natal_lagna_rashi=natal_lagna_rashi,
        natal_moon_rashi=natal_moon_rashi,
        planets=assessments,
        sade_sati=sade_sati,
        dhaiya=dhaiya,
        tarabala=tarabala,
        chandrabala=chandrabala,
        vedic_aspects=tuple(vedic_aspects),
        western_aspects=western_aspects,
    )
