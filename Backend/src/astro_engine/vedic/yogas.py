"""Deterministic rule-based Parashari Yoga evaluator."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from src.astro_engine.core.types import PlanetBody, normalize_degrees
from src.astro_engine.vedic.constants import (
    CLASSICAL_SEVEN_PLANETS,
    EXALTATION_SIGNS,
    SIGN_LORDS,
    Rashi,
    whole_sign_house,
)
from src.astro_engine.vedic.dignities import PlanetDignity
from src.astro_engine.vedic.planets import VedicPlanetState

_MAHAPURUSHA_NAMES: Final[dict[PlanetBody, str]] = {
    PlanetBody.MARS: "Ruchaka Yoga",
    PlanetBody.MERCURY: "Bhadra Yoga",
    PlanetBody.JUPITER: "Hamsa Yoga",
    PlanetBody.VENUS: "Malavya Yoga",
    PlanetBody.SATURN: "Sasa Yoga",
}


@dataclass(frozen=True, slots=True)
class DetectedYoga:
    """Single detected Parashari Yoga with participating bodies and rationale."""

    code: str
    name: str
    category: str
    is_benefic: bool
    planets: tuple[PlanetBody, ...]
    description: str
    notes: tuple[str, ...] = ()


def _house_lord(house_num: int, lagna_rashi: Rashi) -> PlanetBody:
    sign = Rashi(((int(lagna_rashi) - 1 + house_num - 1) % 12) + 1)
    return SIGN_LORDS[sign]


def _planet_aspects_rashi(
    aspecter: PlanetBody,
    aspecter_rashi: Rashi,
    target_rashi: Rashi,
) -> bool:
    dist = whole_sign_house(target_rashi, aspecter_rashi)
    if dist == 7:
        return True
    if aspecter == PlanetBody.MARS and dist in (4, 8):
        return True
    if aspecter == PlanetBody.JUPITER and dist in (5, 9):
        return True
    return aspecter == PlanetBody.SATURN and dist in (3, 10)


def evaluate_parashari_yogas(
    lagna_rashi: Rashi,
    planet_states: dict[PlanetBody, VedicPlanetState],
    dignities: dict[PlanetBody, PlanetDignity],
) -> tuple[DetectedYoga, ...]:
    """Evaluate core classical Parashari Yogas deterministically from D1 chart state."""
    yogas: list[DetectedYoga] = []
    kendras = {1, 4, 7, 10}

    # 1. Pancha Mahapurusha Yogas
    for body, yoga_name in _MAHAPURUSHA_NAMES.items():
        state = planet_states[body]
        dig = dignities[body]
        if state.whole_sign_house in kendras and (
            dig.is_exalted or dig.is_moolatrikona or dig.is_own_sign
        ):
            notes = ("Combust",) if state.is_combust else ()
            yogas.append(
                DetectedYoga(
                    code=f"mahapurusha_{body.value}",
                    name=yoga_name,
                    category="pancha_mahapurusha",
                    is_benefic=True,
                    planets=(body,),
                    description=(
                        f"{body.value.title()} in house {state.whole_sign_house} in "
                        f"{dig.dignity.value} ({state.rashi.name.title()})"
                    ),
                    notes=notes,
                )
            )

    # 2. Gajakesari Yoga (Jupiter in Kendra from Moon)
    moon = planet_states[PlanetBody.MOON]
    jupiter = planet_states[PlanetBody.JUPITER]
    if whole_sign_house(jupiter.rashi, moon.rashi) in kendras:
        yogas.append(
            DetectedYoga(
                code="gajakesari",
                name="Gajakesari Yoga",
                category="lunar_chandra",
                is_benefic=True,
                planets=(PlanetBody.JUPITER, PlanetBody.MOON),
                description="Jupiter occupies a Kendra from the Moon",
                notes=("Jupiter combust",) if jupiter.is_combust else (),
            )
        )

    # 3. Budhaditya Yoga (Sun + Mercury in same Rashi)
    sun = planet_states[PlanetBody.SUN]
    mercury = planet_states[PlanetBody.MERCURY]
    if sun.rashi == mercury.rashi:
        yogas.append(
            DetectedYoga(
                code="budhaditya",
                name="Budhaditya Yoga",
                category="solar_raja",
                is_benefic=True,
                planets=(PlanetBody.SUN, PlanetBody.MERCURY),
                description=f"Sun and Mercury conjunct in {sun.rashi.name.title()}",
                notes=("Mercury combust",) if mercury.is_combust else (),
            )
        )

    # 4. Chandra-Mangala Yoga
    mars = planet_states[PlanetBody.MARS]
    if moon.rashi == mars.rashi:
        yogas.append(
            DetectedYoga(
                code="chandra_mangala",
                name="Chandra-Mangala Yoga",
                category="wealth_dhana",
                is_benefic=True,
                planets=(PlanetBody.MOON, PlanetBody.MARS),
                description=f"Moon and Mars conjunct in {moon.rashi.name.title()}",
            )
        )

    # 5. Kemadruma Yoga (Moon isolated in 2nd & 12th from Moon, excluding Sun/Rahu/Ketu)
    adjacent_moon = {Rashi(((int(moon.rashi) - 1 + off) % 12) + 1) for off in (1, 11)}
    non_lunar_planets = (
        PlanetBody.MARS,
        PlanetBody.MERCURY,
        PlanetBody.JUPITER,
        PlanetBody.VENUS,
        PlanetBody.SATURN,
    )
    has_adjacent = any(planet_states[p].rashi in adjacent_moon for p in non_lunar_planets)
    has_conjunct = any(planet_states[p].rashi == moon.rashi for p in non_lunar_planets)
    if not has_adjacent and not has_conjunct:
        kendra_from_lagna_or_moon = any(
            planet_states[p].whole_sign_house in kendras
            or whole_sign_house(planet_states[p].rashi, moon.rashi) in kendras
            for p in non_lunar_planets
        )
        notes = (
            ("Kemadruma Bhanga: planet in Kendra from Lagna/Moon",)
            if kendra_from_lagna_or_moon
            else ()
        )
        yogas.append(
            DetectedYoga(
                code="kemadruma",
                name="Kemadruma Yoga",
                category="lunar_arishta",
                is_benefic=False,
                planets=(PlanetBody.MOON,),
                description="No Tara Graha in 1st, 2nd, or 12th from Moon",
                notes=notes,
            )
        )

    # 6. Neecha Bhanga Raja Yoga
    for body in CLASSICAL_SEVEN_PLANETS:
        dig = dignities[body]
        if not dig.is_debilitated:
            continue
        state = planet_states[body]
        deb_lord = SIGN_LORDS[state.rashi]
        exalt_sign_lord = SIGN_LORDS[EXALTATION_SIGNS[body]]
        # Lord of sign where planet would be exalted, or planet exalted in debilitation sign:
        exalted_in_this_sign = next(
            (p for p, ex_s in EXALTATION_SIGNS.items() if ex_s == state.rashi),
            None,
        )
        reasons: list[str] = []
        for check_body, label in (
            (deb_lord, "Debilitation sign lord"),
            (exalt_sign_lord, "Exaltation sign lord"),
            (exalted_in_this_sign, "Planet exalted in debilitation sign"),
        ):
            if check_body is None:
                continue
            cb_state = planet_states[check_body]
            if cb_state.whole_sign_house in kendras or (
                whole_sign_house(cb_state.rashi, moon.rashi) in kendras
            ):
                reasons.append(f"{label} ({check_body.value}) in Kendra from Lagna/Moon")
        if _planet_aspects_rashi(deb_lord, planet_states[deb_lord].rashi, state.rashi):
            reasons.append(f"Debilitated planet aspected by {deb_lord.value}")
        if reasons:
            yogas.append(
                DetectedYoga(
                    code=f"neecha_bhanga_{body.value}",
                    name=f"Neecha Bhanga Raja Yoga ({body.value.title()})",
                    category="raja_yoga",
                    is_benefic=True,
                    planets=(body,),
                    description=f"Debilitated {body.value.title()} attains cancellation",
                    notes=tuple(reasons),
                )
            )

    # 7. Vipareeta Raja Yogas (Harsha=6th, Sarala=8th, Vimala=12th lord in Dusthana 6/8/12)
    dusthanas = {6, 8, 12}
    for house_num, code, y_name in (
        (6, "vipareeta_harsha", "Harsha Vipareeta Raja Yoga"),
        (8, "vipareeta_sarala", "Sarala Vipareeta Raja Yoga"),
        (12, "vipareeta_vimala", "Vimala Vipareeta Raja Yoga"),
    ):
        lord = _house_lord(house_num, lagna_rashi)
        lord_house = planet_states[lord].whole_sign_house
        if lord_house in dusthanas:
            yogas.append(
                DetectedYoga(
                    code=code,
                    name=y_name,
                    category="vipareeta_raja",
                    is_benefic=True,
                    planets=(lord,),
                    description=f"Lord of house {house_num} ({lord.value}) placed in house {lord_house}",
                )
            )

    # 8. Dhana Yogas (wealth house lords {2, 11} connected with {1, 5, 9})
    wealth_lords = {_house_lord(h, lagna_rashi) for h in (2, 11)}
    trine_lagna_lords = {_house_lord(h, lagna_rashi) for h in (1, 5, 9)}
    for w_lord in sorted(wealth_lords, key=lambda b: b.value):
        for t_lord in sorted(trine_lagna_lords, key=lambda b: b.value):
            if w_lord == t_lord:
                continue
            ws = planet_states[w_lord]
            ts = planet_states[t_lord]
            conjunct = ws.rashi == ts.rashi
            mutual_aspect = _planet_aspects_rashi(w_lord, ws.rashi, ts.rashi) and (
                _planet_aspects_rashi(t_lord, ts.rashi, ws.rashi)
            )
            if conjunct or mutual_aspect:
                yogas.append(
                    DetectedYoga(
                        code=f"dhana_{w_lord.value}_{t_lord.value}",
                        name="Dhana Yoga",
                        category="wealth_dhana",
                        is_benefic=True,
                        planets=(w_lord, t_lord),
                        description=(
                            f"Wealth lord {w_lord.value} and Kendra/Trikona lord {t_lord.value} "
                            f"{'conjunct' if conjunct else 'in mutual aspect'}"
                        ),
                    )
                )

    # 9. Kala Sarpa Yoga (all 7 classical planets inside one Rahu -> Ketu arc)
    rahu_lon = planet_states[PlanetBody.RAHU].longitude
    ketu_lon = planet_states[PlanetBody.KETU].longitude
    arc_rk = normalize_degrees(ketu_lon - rahu_lon)
    all_on_rahu_to_ketu = all(
        normalize_degrees(planet_states[b].longitude - rahu_lon) <= arc_rk
        for b in CLASSICAL_SEVEN_PLANETS
    )
    all_on_ketu_to_rahu = all(
        normalize_degrees(planet_states[b].longitude - ketu_lon) <= (360.0 - arc_rk)
        for b in CLASSICAL_SEVEN_PLANETS
    )
    if all_on_rahu_to_ketu or all_on_ketu_to_rahu:
        yogas.append(
            DetectedYoga(
                code="kala_sarpa",
                name="Kala Sarpa Yoga",
                category="nodal_axis",
                is_benefic=False,
                planets=(PlanetBody.RAHU, PlanetBody.KETU),
                description="All seven classical planets hemmed strictly within the Rahu-Ketu axis",
            )
        )

    return tuple(yogas)
