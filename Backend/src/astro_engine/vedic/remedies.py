"""Functional Nature, Special Points (Yogi/Avayogi, Bhrigu Bindu, Indu) & Safe Remedy Matrix."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Final, Literal

from src.astro_engine.core.types import PlanetBody, normalize_degrees
from src.astro_engine.vedic.chart import VedicChartContext
from src.astro_engine.vedic.constants import (
    CLASSICAL_SEVEN_PLANETS,
    NAKSHATRAS,
    OWN_SIGNS,
    SIGN_LORDS,
    VEDIC_NINE_PLANETS,
    Rashi,
    RashiModality,
    nakshatra_and_pada_from_longitude,
    rashi_from_longitude,
    rashi_modality,
    whole_sign_house,
)
from src.astro_engine.vedic.dashas import VIMSHOTTARI_CYCLE
from src.astro_engine.vedic.dignities import PlanetDignity
from src.astro_engine.vedic.doshas import detect_neecha_bhanga_reasons
from src.astro_engine.vedic.planets import VedicPlanetState

# Classical Kalidasa Uttara Kalamrita Indu Lagna Kala units per planet.
_INDU_KALA_VALUES: Final[dict[PlanetBody, int]] = {
    PlanetBody.SUN: 30,
    PlanetBody.MOON: 16,
    PlanetBody.MARS: 6,
    PlanetBody.MERCURY: 8,
    PlanetBody.JUPITER: 10,
    PlanetBody.VENUS: 12,
    PlanetBody.SATURN: 1,
}

_VIMSHOTTARI_ORDER: Final[tuple[PlanetBody, ...]] = tuple(lord for lord, _ in VIMSHOTTARI_CYCLE)
_VIMSHOTTARI_IDX: Final[dict[PlanetBody, int]] = {
    lord: idx for idx, lord in enumerate(_VIMSHOTTARI_ORDER)
}


class FunctionalNature(StrEnum):
    """Lagna-specific functional role of a classical planet."""

    YOGAKARAKA = "yogakaraka"
    FUNCTIONAL_BENEFIC = "functional_benefic"
    NEUTRAL = "neutral"
    FUNCTIONAL_MALEFIC = "functional_malefic"
    MARAKA = "maraka"
    BADHAKA = "badhaka"


# Explicit BPHS functional benefic/malefic classification per Ascendant (1=Aries..12=Pisces).
# Note: is_maraka and is_badhaka flags are ALSO tracked orthogonally from exact house ownership.
_LAGNA_FUNCTIONAL_ROLE: Final[dict[Rashi, dict[PlanetBody, FunctionalNature]]] = {
    Rashi.ARIES: {
        PlanetBody.SUN: FunctionalNature.FUNCTIONAL_BENEFIC,
        PlanetBody.MOON: FunctionalNature.NEUTRAL,
        PlanetBody.MARS: FunctionalNature.FUNCTIONAL_BENEFIC,
        PlanetBody.MERCURY: FunctionalNature.FUNCTIONAL_MALEFIC,
        PlanetBody.JUPITER: FunctionalNature.FUNCTIONAL_BENEFIC,
        PlanetBody.VENUS: FunctionalNature.MARAKA,
        PlanetBody.SATURN: FunctionalNature.BADHAKA,
    },
    Rashi.TAURUS: {
        PlanetBody.SUN: FunctionalNature.FUNCTIONAL_BENEFIC,
        PlanetBody.MOON: FunctionalNature.FUNCTIONAL_MALEFIC,
        PlanetBody.MARS: FunctionalNature.MARAKA,
        PlanetBody.MERCURY: FunctionalNature.FUNCTIONAL_BENEFIC,
        PlanetBody.JUPITER: FunctionalNature.FUNCTIONAL_MALEFIC,
        PlanetBody.VENUS: FunctionalNature.FUNCTIONAL_BENEFIC,
        PlanetBody.SATURN: FunctionalNature.YOGAKARAKA,
    },
    Rashi.GEMINI: {
        PlanetBody.SUN: FunctionalNature.NEUTRAL,
        PlanetBody.MOON: FunctionalNature.MARAKA,
        PlanetBody.MARS: FunctionalNature.FUNCTIONAL_MALEFIC,
        PlanetBody.MERCURY: FunctionalNature.FUNCTIONAL_BENEFIC,
        PlanetBody.JUPITER: FunctionalNature.BADHAKA,
        PlanetBody.VENUS: FunctionalNature.FUNCTIONAL_BENEFIC,
        PlanetBody.SATURN: FunctionalNature.FUNCTIONAL_BENEFIC,
    },
    Rashi.CANCER: {
        PlanetBody.SUN: FunctionalNature.MARAKA,
        PlanetBody.MOON: FunctionalNature.FUNCTIONAL_BENEFIC,
        PlanetBody.MARS: FunctionalNature.YOGAKARAKA,
        PlanetBody.MERCURY: FunctionalNature.FUNCTIONAL_MALEFIC,
        PlanetBody.JUPITER: FunctionalNature.FUNCTIONAL_BENEFIC,
        PlanetBody.VENUS: FunctionalNature.BADHAKA,
        PlanetBody.SATURN: FunctionalNature.FUNCTIONAL_MALEFIC,
    },
    Rashi.LEO: {
        PlanetBody.SUN: FunctionalNature.FUNCTIONAL_BENEFIC,
        PlanetBody.MOON: FunctionalNature.NEUTRAL,
        PlanetBody.MARS: FunctionalNature.YOGAKARAKA,
        PlanetBody.MERCURY: FunctionalNature.NEUTRAL,
        PlanetBody.JUPITER: FunctionalNature.FUNCTIONAL_BENEFIC,
        PlanetBody.VENUS: FunctionalNature.FUNCTIONAL_MALEFIC,
        PlanetBody.SATURN: FunctionalNature.MARAKA,
    },
    Rashi.VIRGO: {
        PlanetBody.SUN: FunctionalNature.NEUTRAL,
        PlanetBody.MOON: FunctionalNature.FUNCTIONAL_MALEFIC,
        PlanetBody.MARS: FunctionalNature.FUNCTIONAL_MALEFIC,
        PlanetBody.MERCURY: FunctionalNature.FUNCTIONAL_BENEFIC,
        PlanetBody.JUPITER: FunctionalNature.BADHAKA,
        PlanetBody.VENUS: FunctionalNature.FUNCTIONAL_BENEFIC,
        PlanetBody.SATURN: FunctionalNature.NEUTRAL,
    },
    Rashi.LIBRA: {
        PlanetBody.SUN: FunctionalNature.BADHAKA,
        PlanetBody.MOON: FunctionalNature.NEUTRAL,
        PlanetBody.MARS: FunctionalNature.MARAKA,
        PlanetBody.MERCURY: FunctionalNature.FUNCTIONAL_BENEFIC,
        PlanetBody.JUPITER: FunctionalNature.FUNCTIONAL_MALEFIC,
        PlanetBody.VENUS: FunctionalNature.FUNCTIONAL_BENEFIC,
        PlanetBody.SATURN: FunctionalNature.YOGAKARAKA,
    },
    Rashi.SCORPIO: {
        PlanetBody.SUN: FunctionalNature.FUNCTIONAL_BENEFIC,
        PlanetBody.MOON: FunctionalNature.BADHAKA,
        PlanetBody.MARS: FunctionalNature.FUNCTIONAL_BENEFIC,
        PlanetBody.MERCURY: FunctionalNature.FUNCTIONAL_MALEFIC,
        PlanetBody.JUPITER: FunctionalNature.FUNCTIONAL_BENEFIC,
        PlanetBody.VENUS: FunctionalNature.FUNCTIONAL_MALEFIC,
        PlanetBody.SATURN: FunctionalNature.NEUTRAL,
    },
    Rashi.SAGITTARIUS: {
        PlanetBody.SUN: FunctionalNature.FUNCTIONAL_BENEFIC,
        PlanetBody.MOON: FunctionalNature.NEUTRAL,
        PlanetBody.MARS: FunctionalNature.FUNCTIONAL_BENEFIC,
        PlanetBody.MERCURY: FunctionalNature.BADHAKA,
        PlanetBody.JUPITER: FunctionalNature.FUNCTIONAL_BENEFIC,
        PlanetBody.VENUS: FunctionalNature.FUNCTIONAL_MALEFIC,
        PlanetBody.SATURN: FunctionalNature.MARAKA,
    },
    Rashi.CAPRICORN: {
        PlanetBody.SUN: FunctionalNature.NEUTRAL,
        PlanetBody.MOON: FunctionalNature.MARAKA,
        PlanetBody.MARS: FunctionalNature.BADHAKA,
        PlanetBody.MERCURY: FunctionalNature.FUNCTIONAL_BENEFIC,
        PlanetBody.JUPITER: FunctionalNature.FUNCTIONAL_MALEFIC,
        PlanetBody.VENUS: FunctionalNature.YOGAKARAKA,
        PlanetBody.SATURN: FunctionalNature.FUNCTIONAL_BENEFIC,
    },
    Rashi.AQUARIUS: {
        PlanetBody.SUN: FunctionalNature.MARAKA,
        PlanetBody.MOON: FunctionalNature.FUNCTIONAL_MALEFIC,
        PlanetBody.MARS: FunctionalNature.FUNCTIONAL_MALEFIC,
        PlanetBody.MERCURY: FunctionalNature.FUNCTIONAL_BENEFIC,
        PlanetBody.JUPITER: FunctionalNature.NEUTRAL,
        PlanetBody.VENUS: FunctionalNature.YOGAKARAKA,
        PlanetBody.SATURN: FunctionalNature.FUNCTIONAL_BENEFIC,
    },
    Rashi.PISCES: {
        PlanetBody.SUN: FunctionalNature.FUNCTIONAL_MALEFIC,
        PlanetBody.MOON: FunctionalNature.FUNCTIONAL_BENEFIC,
        PlanetBody.MARS: FunctionalNature.FUNCTIONAL_BENEFIC,
        PlanetBody.MERCURY: FunctionalNature.BADHAKA,
        PlanetBody.JUPITER: FunctionalNature.FUNCTIONAL_BENEFIC,
        PlanetBody.VENUS: FunctionalNature.FUNCTIONAL_MALEFIC,
        PlanetBody.SATURN: FunctionalNature.FUNCTIONAL_MALEFIC,
    },
}

_TRADITIONAL_REMEDY_DATA: Final[dict[PlanetBody, tuple[str, str, str, str, str]]] = {
    PlanetBody.SUN: (
        "Ruby (Manikya)",
        "Om Hram Hreem Hraum Sah Suryaya Namah",
        "Wheat, copper, jaggery, or ruby-colored cloth on Sunday",
        "Sunday",
        "Honor elders/mentors, maintain steady morning discipline, and offer Arghya at sunrise.",
    ),
    PlanetBody.MOON: (
        "Natural Pearl (Moti)",
        "Om Shram Shreem Shraum Sah Chandraya Namah",
        "Rice, milk, white cloth, or silver on Monday",
        "Monday",
        "Cultivate emotional steadiness, hydration, and respectful care for mother/maternal figures.",
    ),
    PlanetBody.MARS: (
        "Red Coral (Moonga)",
        "Om Kram Kreem Kraum Sah Bhaumaya Namah",
        "Red lentils (masoor), jaggery, or copper on Tuesday",
        "Tuesday",
        "Channel physical vitality into disciplined exercise and patient conflict resolution.",
    ),
    PlanetBody.MERCURY: (
        "Emerald (Panna)",
        "Om Bram Breem Braum Sah Budhaya Namah",
        "Green moong dal, books, or green cloth on Wednesday",
        "Wednesday",
        "Practice truthful speech, structured study, and ethical commerce.",
    ),
    PlanetBody.JUPITER: (
        "Yellow Sapphire (Pukhraj)",
        "Om Gram Greem Graum Sah Gurave Namah",
        "Turmeric, chickpeas, yellow cloth, or educational aid on Thursday",
        "Thursday",
        "Respect teachers, study dharmic texts, and practice generous counsel.",
    ),
    PlanetBody.VENUS: (
        "Diamond / White Sapphire (Heera)",
        "Om Dram Dreem Draum Sah Shukraya Namah",
        "White rice, sugar, curd, or white garments on Friday",
        "Friday",
        "Foster cleanliness, artistic harmony, and mutual respect in partnerships.",
    ),
    PlanetBody.SATURN: (
        "Blue Sapphire (Neelam)",
        "Om Pram Preem Praum Sah Shanaischaraya Namah",
        "Black sesame, mustard oil, iron, or service to laborers on Saturday",
        "Saturday",
        "Practice humility, punctual duty, and patient perseverance under responsibility.",
    ),
    PlanetBody.RAHU: (
        "Hessonite (Gomed) [Strict Caution Only]",
        "Om Bhram Bhreem Bhraum Sah Rahave Namah",
        "Urad dal, dark blankets, or feeding birds on Saturday",
        "Saturday",
        "Avoid impulsive shortcuts; ground decisions in verifiable facts and clean routines.",
    ),
    PlanetBody.KETU: (
        "Cat's Eye (Lehsunia) [Strict Caution Only]",
        "Om Sram Sreem Sraum Sah Ketave Namah",
        "Warm blankets, sesame sweets, or caring for stray dogs on Tuesday/Thursday",
        "Tuesday",
        "Practice contemplative quiet, detachment from ego disputes, and mindful focus.",
    ),
}


@dataclass(frozen=True, slots=True)
class PlanetFunctionalProfile:
    """Lagna-relative functional classification, house lordships, and Maraka/Badhaka flags."""

    body: PlanetBody
    functional_nature: FunctionalNature
    houses_owned: tuple[int, ...]
    occupied_house: int
    is_yogakaraka: bool
    is_maraka: bool
    is_badhaka: bool
    owns_dusthana_houses: tuple[int, ...]
    in_dusthana: bool


@dataclass(frozen=True, slots=True)
class YogiAvayogiPoints:
    """Yogi Point, Yogi Planet, Sahayogi, and Avayogi Planet derived from Sun + Moon."""

    yogi_point_longitude: float
    yogi_point_rashi: Rashi
    yogi_point_nakshatra_name: str
    yogi_planet: PlanetBody
    sahayogi_planet: PlanetBody
    avayogi_point_longitude: float
    avayogi_planet: PlanetBody


@dataclass(frozen=True, slots=True)
class BhriguBinduPoint:
    """Directed Rahu-to-Moon midpoint longitude and sign."""

    longitude: float
    rashi: Rashi
    degree_in_sign: float
    nakshatra_name: str


@dataclass(frozen=True, slots=True)
class InduLagnaPoint:
    """Kalidasa Uttara Kalamrita Indu Lagna wealth anchor."""

    rashi: Rashi
    lord: PlanetBody
    ninth_lord_from_lagna: PlanetBody
    ninth_lord_from_moon: PlanetBody
    total_kalas: int
    steps_from_moon: int


@dataclass(frozen=True, slots=True)
class SpecialPointsResult:
    """Combined Yogi/Avayogi, Bhrigu Bindu, and Indu Lagna special points."""

    yogi_avayogi: YogiAvayogiPoints
    bhrigu_bindu: BhriguBinduPoint
    indu_lagna: InduLagnaPoint


@dataclass(frozen=True, slots=True)
class TrikonaGemstoneCandidate:
    """Safety-audited Life (1L), Punya (5L), or Bhagya (9L) gemstone assessment."""

    slot: Literal["life_stone", "punya_stone", "bhagya_stone"]
    house_ruled: int
    planet: PlanetBody
    gemstone_name: str
    is_safe_to_recommend: bool
    exclusion_reasons: tuple[str, ...]
    recommended_alternative: str


@dataclass(frozen=True, slots=True)
class PlanetRemedyGuidance:
    """Per-planet gemstone audit + deterministic Mantra, Daan & Behavioral remedies."""

    body: PlanetBody
    functional_role: str
    gemstone_name: str
    is_gemstone_safe: bool
    exclusion_reasons: tuple[str, ...]
    remedy_mode: Literal["strengthen_safe", "mantra_and_daan_only", "pacification_daan"]
    mantra: str
    daan_item: str
    prescribed_day: str
    behavioral_guidance: str


@dataclass(frozen=True, slots=True)
class FunctionalNatureAndRemediesResult:
    """Complete Functional Nature, Special Points, and AI-safe Remedy Matrix."""

    lagna_rashi: Rashi
    badhaka_house: int
    badhaka_lord: PlanetBody
    functional_table: dict[PlanetBody, PlanetFunctionalProfile]
    special_points: SpecialPointsResult
    trikona_gemstones: tuple[TrikonaGemstoneCandidate, ...]
    planet_remedies: dict[PlanetBody, PlanetRemedyGuidance]


def _badhaka_house_for_lagna(lagna_rashi: Rashi) -> int:
    mod = rashi_modality(lagna_rashi)
    if mod == RashiModality.MOVABLE:
        return 11
    if mod == RashiModality.FIXED:
        return 9
    return 7


def _compute_functional_table(
    lagna_rashi: Rashi,
    planet_states: dict[PlanetBody, VedicPlanetState],
) -> tuple[int, PlanetBody, dict[PlanetBody, PlanetFunctionalProfile]]:
    badhaka_house = _badhaka_house_for_lagna(lagna_rashi)
    badhaka_sign = Rashi(((int(lagna_rashi) - 1 + badhaka_house - 1) % 12) + 1)
    badhaka_lord = SIGN_LORDS[badhaka_sign]

    maraka_lords = {
        SIGN_LORDS[Rashi(((int(lagna_rashi) - 1 + 1) % 12) + 1)],  # 2nd lord
        SIGN_LORDS[Rashi(((int(lagna_rashi) - 1 + 6) % 12) + 1)],  # 7th lord
    }
    dusthana_set = {6, 8, 12}

    table: dict[PlanetBody, PlanetFunctionalProfile] = {}
    for body in CLASSICAL_SEVEN_PLANETS:
        owned_houses = tuple(sorted(whole_sign_house(s, lagna_rashi) for s in OWN_SIGNS[body]))
        owns_dusthana = tuple(h for h in owned_houses if h in dusthana_set)
        role = _LAGNA_FUNCTIONAL_ROLE[lagna_rashi][body]
        occ_house = planet_states[body].whole_sign_house
        table[body] = PlanetFunctionalProfile(
            body=body,
            functional_nature=role,
            houses_owned=owned_houses,
            occupied_house=occ_house,
            is_yogakaraka=(role == FunctionalNature.YOGAKARAKA),
            is_maraka=(body in maraka_lords),
            is_badhaka=(body == badhaka_lord),
            owns_dusthana_houses=owns_dusthana,
            in_dusthana=(occ_house in dusthana_set),
        )
    return badhaka_house, badhaka_lord, table


def _compute_special_points(
    lagna_rashi: Rashi,
    planet_states: dict[PlanetBody, VedicPlanetState],
) -> SpecialPointsResult:
    sun_lon = planet_states[PlanetBody.SUN].longitude
    moon_lon = planet_states[PlanetBody.MOON].longitude
    rahu_lon = planet_states[PlanetBody.RAHU].longitude
    moon_rashi = planet_states[PlanetBody.MOON].rashi

    # Yogi Point = normalize(Sun + Moon + 93 deg 20 min)
    yogi_lon = normalize_degrees(sun_lon + moon_lon + (93.0 + 20.0 / 60.0))
    yogi_rashi = rashi_from_longitude(yogi_lon)
    yogi_nak, _, _ = nakshatra_and_pada_from_longitude(yogi_lon)
    yogi_planet = yogi_nak.lord
    sahayogi = SIGN_LORDS[yogi_rashi]

    avayogi_lon = normalize_degrees(yogi_lon + (186.0 + 40.0 / 60.0))
    avayogi_planet = _VIMSHOTTARI_ORDER[(_VIMSHOTTARI_IDX[yogi_planet] + 5) % 9]

    yogi_avayogi = YogiAvayogiPoints(
        yogi_point_longitude=yogi_lon,
        yogi_point_rashi=yogi_rashi,
        yogi_point_nakshatra_name=yogi_nak.name,
        yogi_planet=yogi_planet,
        sahayogi_planet=sahayogi,
        avayogi_point_longitude=avayogi_lon,
        avayogi_planet=avayogi_planet,
    )

    # Directed Rahu -> Moon midpoint: Rahu + ((Moon - Rahu) % 360) / 2
    bb_lon = normalize_degrees(rahu_lon + ((moon_lon - rahu_lon) % 360.0) / 2.0)
    bb_rashi = rashi_from_longitude(bb_lon)
    bb_nak, _, _ = nakshatra_and_pada_from_longitude(bb_lon)
    bhrigu_bindu = BhriguBinduPoint(
        longitude=bb_lon,
        rashi=bb_rashi,
        degree_in_sign=bb_lon - (int(bb_rashi) - 1) * 30.0,
        nakshatra_name=bb_nak.name,
    )

    # Indu Lagna: (Kala[9L from Lagna] + Kala[9L from Moon]) % 12 counted from Moon.
    ninth_lagna_sign = Rashi(((int(lagna_rashi) - 1 + 8) % 12) + 1)
    ninth_moon_sign = Rashi(((int(moon_rashi) - 1 + 8) % 12) + 1)
    ninth_lagna_lord = SIGN_LORDS[ninth_lagna_sign]
    ninth_moon_lord = SIGN_LORDS[ninth_moon_sign]
    total_kalas = _INDU_KALA_VALUES[ninth_lagna_lord] + _INDU_KALA_VALUES[ninth_moon_lord]
    steps = (total_kalas % 12) or 12
    indu_sign = Rashi(((int(moon_rashi) - 1 + steps - 1) % 12) + 1)
    indu_lagna = InduLagnaPoint(
        rashi=indu_sign,
        lord=SIGN_LORDS[indu_sign],
        ninth_lord_from_lagna=ninth_lagna_lord,
        ninth_lord_from_moon=ninth_moon_lord,
        total_kalas=total_kalas,
        steps_from_moon=steps,
    )

    return SpecialPointsResult(
        yogi_avayogi=yogi_avayogi,
        bhrigu_bindu=bhrigu_bindu,
        indu_lagna=indu_lagna,
    )


def _audit_gemstone_safety(
    body: PlanetBody,
    *,
    lagna_rashi: Rashi,
    planet_states: dict[PlanetBody, VedicPlanetState],
    dignities: dict[PlanetBody, PlanetDignity],
    func_profile: PlanetFunctionalProfile | None,
) -> tuple[bool, tuple[str, ...]]:
    """Strict conservative AI safety guardrail determining Gemstone recommendation eligibility."""
    reasons: list[str] = []
    if body in (PlanetBody.RAHU, PlanetBody.KETU) or func_profile is None:
        reasons.append("Shadow nodes (Rahu/Ketu) are excluded from general gemstone prescriptions")
        return False, tuple(reasons)

    if func_profile.functional_nature == FunctionalNature.FUNCTIONAL_MALEFIC:
        reasons.append(f"Functional malefic for {lagna_rashi.name.title()} Lagna")
    if func_profile.is_maraka:
        reasons.append("Maraka lordship (rules 2nd or 7th house)")
    if func_profile.is_badhaka:
        reasons.append("Badhaka lordship for this Lagna")
    if func_profile.owns_dusthana_houses:
        dust_str = ", ".join(f"H{h}" for h in func_profile.owns_dusthana_houses)
        reasons.append(f"Owns Dusthana house(s) {dust_str}")
    if func_profile.in_dusthana:
        reasons.append(f"Placed in Dusthana House {func_profile.occupied_house}")

    dig = dignities[body]
    state = planet_states[body]
    if dig.is_debilitated:
        neecha_bhanga = detect_neecha_bhanga_reasons(
            body,
            lagna_rashi=lagna_rashi,
            planet_states=planet_states,
            dignities=dignities,
        )
        if not neecha_bhanga:
            reasons.append(
                f"Debilitated in {state.rashi.name.title()} without Neecha Bhanga cancellation"
            )
    if state.is_combust:
        reasons.append("Combust by proximity to Sun")

    return len(reasons) == 0, tuple(reasons)


def evaluate_functional_nature_and_remedies(
    *,
    lagna_rashi: Rashi,
    planet_states: dict[PlanetBody, VedicPlanetState],
    dignities: dict[PlanetBody, PlanetDignity],
) -> FunctionalNatureAndRemediesResult:
    """Compute 12-Lagna Functional Nature, Special Points, and AI-Safe Remedy Matrix."""
    badhaka_house, badhaka_lord, func_table = _compute_functional_table(lagna_rashi, planet_states)
    special_points = _compute_special_points(lagna_rashi, planet_states)

    trikona_specs: tuple[tuple[Literal["life_stone", "punya_stone", "bhagya_stone"], int], ...] = (
        ("life_stone", 1),
        ("punya_stone", 5),
        ("bhagya_stone", 9),
    )
    trikona_gemstones: list[TrikonaGemstoneCandidate] = []
    for slot, house_num in trikona_specs:
        sign = Rashi(((int(lagna_rashi) - 1 + house_num - 1) % 12) + 1)
        lord = SIGN_LORDS[sign]
        gem_name, mantra, daan, _, _ = _TRADITIONAL_REMEDY_DATA[lord]
        is_safe, exclusions = _audit_gemstone_safety(
            lord,
            lagna_rashi=lagna_rashi,
            planet_states=planet_states,
            dignities=dignities,
            func_profile=func_table[lord],
        )
        alt = (
            f"Gemstone strengthening eligible ({gem_name})"
            if is_safe
            else f"Use Mantra ({mantra}) and Daan ({daan})"
        )
        trikona_gemstones.append(
            TrikonaGemstoneCandidate(
                slot=slot,
                house_ruled=house_num,
                planet=lord,
                gemstone_name=gem_name,
                is_safe_to_recommend=is_safe,
                exclusion_reasons=exclusions,
                recommended_alternative=alt,
            )
        )

    planet_remedies: dict[PlanetBody, PlanetRemedyGuidance] = {}
    for body in VEDIC_NINE_PLANETS:
        gem_name, mantra, daan, day_name, behavior = _TRADITIONAL_REMEDY_DATA[body]
        func_prof = func_table.get(body)
        is_safe, exclusions = _audit_gemstone_safety(
            body,
            lagna_rashi=lagna_rashi,
            planet_states=planet_states,
            dignities=dignities,
            func_profile=func_prof,
        )
        if is_safe:
            mode: Literal["strengthen_safe", "mantra_and_daan_only", "pacification_daan"] = (
                "strengthen_safe"
            )
            role_str = func_prof.functional_nature.value if func_prof else "chaya_graha"
        elif func_prof is not None and (
            func_prof.functional_nature == FunctionalNature.FUNCTIONAL_MALEFIC
            or func_prof.is_maraka
            or func_prof.is_badhaka
            or bool(func_prof.owns_dusthana_houses)
        ):
            mode = "pacification_daan"
            role_str = func_prof.functional_nature.value
        else:
            mode = "mantra_and_daan_only"
            role_str = func_prof.functional_nature.value if func_prof else "chaya_graha"

        planet_remedies[body] = PlanetRemedyGuidance(
            body=body,
            functional_role=role_str,
            gemstone_name=gem_name,
            is_gemstone_safe=is_safe,
            exclusion_reasons=exclusions,
            remedy_mode=mode,
            mantra=mantra,
            daan_item=daan,
            prescribed_day=day_name,
            behavioral_guidance=behavior,
        )

    return FunctionalNatureAndRemediesResult(
        lagna_rashi=lagna_rashi,
        badhaka_house=badhaka_house,
        badhaka_lord=badhaka_lord,
        functional_table=func_table,
        special_points=special_points,
        trikona_gemstones=tuple(trikona_gemstones),
        planet_remedies=planet_remedies,
    )


def evaluate_remedies_for_chart(
    chart: VedicChartContext,
) -> FunctionalNatureAndRemediesResult:
    """Convenience entrypoint evaluating Functional Nature & Remedies for ``VedicChartContext``."""
    return evaluate_functional_nature_and_remedies(
        lagna_rashi=chart.lagna_rashi,
        planet_states=chart.planets,
        dignities=chart.dignities,
    )


def nakshatra_name_of_longitude(lon: float) -> str:
    """Return Nakshatra name helper (used cleanly in assertions)."""
    nak, _, _ = nakshatra_and_pada_from_longitude(lon)
    return NAKSHATRAS[nak.number - 1].name
