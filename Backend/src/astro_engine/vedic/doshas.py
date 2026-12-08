"""Deterministic Dosha, Classical Bhanga Cancellation & Vulnerability Point Detector."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final, Literal

from src.astro_engine.core.types import PlanetBody, normalize_degrees
from src.astro_engine.vedic.chart import VedicChartContext
from src.astro_engine.vedic.config import HoraRule
from src.astro_engine.vedic.constants import (
    CLASSICAL_SEVEN_PLANETS,
    EXALTATION_SIGNS,
    SIGN_LORDS,
    TARA_GRAHAS,
    VEDIC_NINE_PLANETS,
    Rashi,
    circular_distance_deg,
    planet_aspects_rashi,
    rashi_from_longitude,
    whole_sign_house,
)
from src.astro_engine.vedic.dignities import PlanetDignity
from src.astro_engine.vedic.panchang import Paksha, PanchangResult
from src.astro_engine.vedic.planets import VedicPlanetState
from src.astro_engine.vedic.vargas import VargaChart, VargaDivision, calculate_varga_sign_and_degree

# 12 classical Kaal Sarp types indexed by Rahu's whole-sign house from Lagna (1..12).
KAAL_SARP_TYPES: Final[tuple[str, ...]] = (
    "Anant",
    "Kulika",
    "Vasuki",
    "Shankhapal",
    "Padma",
    "Mahapadma",
    "Takshak",
    "Karkotak",
    "Shankhachood",
    "Ghatak",
    "Vishdhar",
    "Sheshnag",
)

_EXALTATION_LORD_OF_SIGN: Final[dict[Rashi, PlanetBody]] = {
    sign: body for body, sign in EXALTATION_SIGNS.items()
}


@dataclass(frozen=True, slots=True)
class DoshaAssessment:
    """Structured classical Dosha detection with explicit rule triggers and cancellations."""

    code: str
    name: str
    is_present: bool
    severity: Literal["none", "partial", "full"]
    dosha_type: str | None
    involved_planets: tuple[PlanetBody, ...]
    triggers: tuple[str, ...]
    cancellation_reasons: tuple[str, ...]
    is_effective: bool


@dataclass(frozen=True, slots=True)
class VulnerabilityPoint:
    """Sensitive 64th Navamsha or 22nd Drekkana (Khara) vulnerability sign and lord."""

    code: str
    label: str
    anchor: Literal["lagna", "moon"]
    rashi: Rashi
    lord: PlanetBody
    occupants_in_d1: tuple[PlanetBody, ...]


@dataclass(frozen=True, slots=True)
class DoshasAndVulnerabilitiesResult:
    """All deterministic Dosha evaluations plus 64th Navamsha & 22nd Drekkana points."""

    kaal_sarp: DoshaAssessment
    pitru: DoshaAssessment
    shrapit: DoshaAssessment
    guru_chandal: DoshaAssessment
    kemadruma: DoshaAssessment
    vulnerability_64th_navamsha_lagna: VulnerabilityPoint
    vulnerability_64th_navamsha_moon: VulnerabilityPoint
    vulnerability_22nd_drekkana_lagna: VulnerabilityPoint
    vulnerability_22nd_drekkana_moon: VulnerabilityPoint


def detect_neecha_bhanga_reasons(
    body: PlanetBody,
    *,
    lagna_rashi: Rashi,
    planet_states: dict[PlanetBody, VedicPlanetState],
    dignities: dict[PlanetBody, PlanetDignity],
) -> tuple[str, ...]:
    """Return classical Neecha Bhanga cancellation reasons if ``body`` is debilitated."""
    dig = dignities[body]
    if not dig.is_debilitated or body in (PlanetBody.RAHU, PlanetBody.KETU):
        return ()

    state = planet_states[body]
    moon_rashi = planet_states[PlanetBody.MOON].rashi
    kendras = {1, 4, 7, 10}
    reasons: list[str] = []

    def in_kendra(target_rashi: Rashi) -> bool:
        return (
            whole_sign_house(target_rashi, lagna_rashi) in kendras
            or whole_sign_house(target_rashi, moon_rashi) in kendras
        )

    deb_sign_lord = SIGN_LORDS[state.rashi]
    if in_kendra(planet_states[deb_sign_lord].rashi):
        reasons.append(
            f"Debilitation sign lord {deb_sign_lord.value.title()} occupies a Kendra from Lagna/Moon"
        )

    if body in EXALTATION_SIGNS:
        ex_sign_lord = SIGN_LORDS[EXALTATION_SIGNS[body]]
        if in_kendra(planet_states[ex_sign_lord].rashi):
            reasons.append(
                f"Exaltation sign lord {ex_sign_lord.value.title()} occupies a Kendra from Lagna/Moon"
            )

    co_exalter = _EXALTATION_LORD_OF_SIGN.get(state.rashi)
    if co_exalter is not None and in_kendra(planet_states[co_exalter].rashi):
        reasons.append(f"Sign exalter {co_exalter.value.title()} sits in a Kendra from Lagna/Moon")

    if planet_aspects_rashi(deb_sign_lord, planet_states[deb_sign_lord].rashi, state.rashi):
        reasons.append(
            f"Debilitated {body.value.title()} is aspected by dispositor {deb_sign_lord.value.title()}"
        )

    if state.is_retrograde:
        reasons.append(f"Retrograde motion ({body.value.title()} Vakra) strengthens Neecha state")

    return tuple(reasons)


def _evaluate_kaal_sarp(
    lagna_rashi: Rashi,
    planet_states: dict[PlanetBody, VedicPlanetState],
    dignities: dict[PlanetBody, PlanetDignity],
) -> DoshaAssessment:
    rahu_st = planet_states[PlanetBody.RAHU]
    ketu_st = planet_states[PlanetBody.KETU]
    rahu_lon = rahu_st.longitude
    ketu_lon = ketu_st.longitude

    rahu_house = whole_sign_house(rahu_st.rashi, lagna_rashi)
    ks_name = KAAL_SARP_TYPES[(rahu_house - 1) % 12]

    in_rk = [
        b
        for b in CLASSICAL_SEVEN_PLANETS
        if 0.0 < ((planet_states[b].longitude - rahu_lon) % 360.0) < 180.0
    ]
    in_kr = [
        b
        for b in CLASSICAL_SEVEN_PLANETS
        if 0.0 < ((planet_states[b].longitude - ketu_lon) % 360.0) < 180.0
    ]

    triggers: list[str] = []
    cancellations: list[str] = []
    severity: Literal["none", "partial", "full"] = "none"
    is_present = False
    dosha_type: str | None = None

    if len(in_rk) == 7 or len(in_kr) == 7:
        is_present = True
        severity = "full"
        arc_label = "Rahu -> Ketu" if len(in_rk) == 7 else "Ketu -> Rahu"
        dosha_type = ks_name
        triggers.append(
            f"All 7 planets Sun-Saturn lie strictly inside the {arc_label} nodal arc "
            f"(Rahu in House {rahu_house}: {ks_name})"
        )
    else:
        # Check partial Kaal Sarp: at most 1 planet outside arc ONLY by longitude while occupying node's sign.
        out_rk = [b for b in CLASSICAL_SEVEN_PLANETS if b not in in_rk]
        out_kr = [b for b in CLASSICAL_SEVEN_PLANETS if b not in in_kr]
        for outside_list, arc_label in ((out_rk, "Rahu -> Ketu"), (out_kr, "Ketu -> Rahu")):
            if outside_list and all(
                planet_states[b].rashi in (rahu_st.rashi, ketu_st.rashi) for b in outside_list
            ):
                is_present = True
                severity = "partial"
                dosha_type = f"{ks_name} (Anshik)"
                names = ", ".join(b.value.title() for b in outside_list)
                triggers.append(
                    f"Partial axis break (Anshik): {names} conjunct nodal Rashi outside {arc_label} arc"
                )
                break

    if is_present:
        for b in (PlanetBody.JUPITER, PlanetBody.VENUS, PlanetBody.MERCURY):
            if planet_states[b].whole_sign_house in {1, 4, 7, 10} and (
                dignities[b].is_exalted or dignities[b].is_own_sign
            ):
                cancellations.append(
                    f"Exalted/own-sign benefic {b.value.title()} in Kendra mitigates intensity"
                )
        for b in CLASSICAL_SEVEN_PLANETS:
            if (
                planet_states[b].rashi == rahu_st.rashi or planet_states[b].rashi == ketu_st.rashi
            ) and severity == "partial":
                cancellations.append(
                    f"{b.value.title()} breaks the strict longitude arc via nodal sign placement"
                )

    return DoshaAssessment(
        code="kaal_sarp",
        name=f"Kaal Sarp Dosha ({dosha_type})" if dosha_type else "Kaal Sarp Dosha",
        is_present=is_present,
        severity=severity,
        dosha_type=dosha_type,
        involved_planets=(
            (PlanetBody.RAHU, PlanetBody.KETU, *CLASSICAL_SEVEN_PLANETS) if is_present else ()
        ),
        triggers=tuple(triggers),
        cancellation_reasons=tuple(cancellations),
        is_effective=is_present and severity == "full" and len(cancellations) == 0,
    )


def _evaluate_pitru(
    lagna_rashi: Rashi,
    planet_states: dict[PlanetBody, VedicPlanetState],
    dignities: dict[PlanetBody, PlanetDignity],
) -> DoshaAssessment:
    sun = planet_states[PlanetBody.SUN]
    rahu = planet_states[PlanetBody.RAHU]
    ketu = planet_states[PlanetBody.KETU]
    saturn = planet_states[PlanetBody.SATURN]
    mars = planet_states[PlanetBody.MARS]
    jupiter = planet_states[PlanetBody.JUPITER]

    ninth_sign = Rashi(((int(lagna_rashi) - 1 + 8) % 12) + 1)
    ninth_lord = SIGN_LORDS[ninth_sign]
    ninth_lord_st = planet_states[ninth_lord]

    triggers: list[str] = []
    involved: list[PlanetBody] = []

    if sun.rashi == rahu.rashi:
        triggers.append(f"Sun conjunct Rahu in {sun.rashi.name.title()}")
        involved.extend((PlanetBody.SUN, PlanetBody.RAHU))
    elif sun.rashi == ketu.rashi:
        triggers.append(f"Sun conjunct Ketu in {sun.rashi.name.title()}")
        involved.extend((PlanetBody.SUN, PlanetBody.KETU))

    if sun.rashi == saturn.rashi:
        triggers.append(f"Sun conjunct Saturn in {sun.rashi.name.title()}")
        involved.extend((PlanetBody.SUN, PlanetBody.SATURN))
    elif whole_sign_house(saturn.rashi, sun.rashi) == 7:
        triggers.append("Saturn opposes Sun across 1/7 axis")
        involved.extend((PlanetBody.SUN, PlanetBody.SATURN))

    ninth_malefics = [
        b
        for b in (PlanetBody.RAHU, PlanetBody.KETU, PlanetBody.SATURN, PlanetBody.MARS)
        if planet_states[b].rashi == ninth_sign
    ]
    if ninth_malefics:
        names = ", ".join(b.value.title() for b in ninth_malefics)
        triggers.append(f"9th House ({ninth_sign.name.title()}) occupied by malefic(s): {names}")
        involved.extend(ninth_malefics)

    if ninth_lord_st.rashi in (rahu.rashi, ketu.rashi, saturn.rashi, mars.rashi) and (
        ninth_lord != PlanetBody.MARS or ninth_lord_st.rashi in (rahu.rashi, saturn.rashi)
    ):
        triggers.append(
            f"9th Lord {ninth_lord.value.title()} conjunct malefic in {ninth_lord_st.rashi.name.title()}"
        )
        involved.append(ninth_lord)
    elif ninth_lord_st.whole_sign_house in {6, 8, 12} and (
        planet_aspects_rashi(saturn.body, saturn.rashi, ninth_lord_st.rashi)
        or planet_aspects_rashi(mars.body, mars.rashi, ninth_lord_st.rashi)
    ):
        triggers.append(
            f"9th Lord {ninth_lord.value.title()} placed in Dusthana H{ninth_lord_st.whole_sign_house} under malefic aspect"
        )
        involved.append(ninth_lord)

    is_present = len(triggers) > 0
    if len(triggers) >= 2 or sun.rashi == rahu.rashi:
        severity: Literal["none", "partial", "full"] = "full"
    elif is_present:
        severity = "partial"
    else:
        severity = "none"

    cancellations: list[str] = []
    if is_present:
        if (
            jupiter.rashi == sun.rashi
            or planet_aspects_rashi(PlanetBody.JUPITER, jupiter.rashi, sun.rashi)
        ) and not jupiter.is_combust:
            cancellations.append("Benefic Jupiter conjuncts or aspects Sun")
        if (
            jupiter.rashi == ninth_sign
            or planet_aspects_rashi(PlanetBody.JUPITER, jupiter.rashi, ninth_sign)
        ) and not dignities[PlanetBody.JUPITER].is_debilitated:
            cancellations.append("Jupiter protects the 9th House by conjunction or Drishti")
        if (dignities[PlanetBody.SUN].is_exalted or dignities[PlanetBody.SUN].is_own_sign) and (
            sun.rashi not in (rahu.rashi, ketu.rashi)
        ):
            cancellations.append("Sun is strong (Exalted/Own Sign) free from nodal eclipse")

    unique_involved = tuple(dict.fromkeys(involved))
    dosha_type = (
        "solar_nodal"
        if sun.rashi in (rahu.rashi, ketu.rashi)
        else ("ninth_house_affliction" if is_present else None)
    )
    return DoshaAssessment(
        code="pitru",
        name="Pitru Dosha",
        is_present=is_present,
        severity=severity,
        dosha_type=dosha_type,
        involved_planets=unique_involved,
        triggers=tuple(triggers),
        cancellation_reasons=tuple(cancellations),
        is_effective=is_present and len(cancellations) == 0,
    )


def _evaluate_shrapit(
    planet_states: dict[PlanetBody, VedicPlanetState],
    dignities: dict[PlanetBody, PlanetDignity],
) -> DoshaAssessment:
    saturn = planet_states[PlanetBody.SATURN]
    rahu = planet_states[PlanetBody.RAHU]
    jupiter = planet_states[PlanetBody.JUPITER]

    triggers: list[str] = []
    severity: Literal["none", "partial", "full"] = "none"
    is_present = False
    dosha_type: str | None = None

    if saturn.rashi == rahu.rashi:
        is_present = True
        severity = "full"
        dosha_type = "conjunction"
        orb = circular_distance_deg(saturn.longitude, rahu.longitude)
        triggers.append(
            f"Saturn conjunct Rahu in {saturn.rashi.name.title()} (separation {orb:.2f}°)"
        )
    elif planet_aspects_rashi(PlanetBody.SATURN, saturn.rashi, rahu.rashi):
        dist = whole_sign_house(rahu.rashi, saturn.rashi)
        is_present = True
        severity = "partial"
        dosha_type = f"saturn_{dist}th_aspect"
        triggers.append(
            f"Saturn aspects Rahu via {dist}th Drishti from {saturn.rashi.name.title()}"
        )

    cancellations: list[str] = []
    if is_present:
        if dignities[PlanetBody.SATURN].is_exalted or dignities[PlanetBody.SATURN].is_own_sign:
            cancellations.append(
                f"Saturn holds dignified strength ({dignities[PlanetBody.SATURN].dignity.value})"
            )
        if (
            jupiter.rashi == saturn.rashi
            or planet_aspects_rashi(PlanetBody.JUPITER, jupiter.rashi, saturn.rashi)
        ) and not dignities[PlanetBody.JUPITER].is_debilitated:
            cancellations.append("Benefic Jupiter associates with or aspects Saturn-Rahu axis")

    return DoshaAssessment(
        code="shrapit",
        name="Shrapit Dosha",
        is_present=is_present,
        severity=severity,
        dosha_type=dosha_type,
        involved_planets=(PlanetBody.SATURN, PlanetBody.RAHU) if is_present else (),
        triggers=tuple(triggers),
        cancellation_reasons=tuple(cancellations),
        is_effective=is_present and len(cancellations) == 0,
    )


def _evaluate_guru_chandal(
    planet_states: dict[PlanetBody, VedicPlanetState],
    dignities: dict[PlanetBody, PlanetDignity],
) -> DoshaAssessment:
    jupiter = planet_states[PlanetBody.JUPITER]
    rahu = planet_states[PlanetBody.RAHU]
    ketu = planet_states[PlanetBody.KETU]

    triggers: list[str] = []
    involved: tuple[PlanetBody, ...] = ()
    severity: Literal["none", "partial", "full"] = "none"
    is_present = False
    dosha_type: str | None = None
    sep = 0.0

    if jupiter.rashi == rahu.rashi:
        sep = circular_distance_deg(jupiter.longitude, rahu.longitude)
        is_present = True
        severity = "full"
        dosha_type = "jupiter_rahu"
        involved = (PlanetBody.JUPITER, PlanetBody.RAHU)
        triggers.append(
            f"Jupiter conjunct Rahu in {jupiter.rashi.name.title()} (separation {sep:.2f}°)"
        )
    elif jupiter.rashi == ketu.rashi:
        sep = circular_distance_deg(jupiter.longitude, ketu.longitude)
        is_present = True
        severity = "partial"
        dosha_type = "jupiter_ketu"
        involved = (PlanetBody.JUPITER, PlanetBody.KETU)
        triggers.append(
            f"Jupiter conjunct Ketu in {jupiter.rashi.name.title()} (separation {sep:.2f}°)"
        )

    cancellations: list[str] = []
    if is_present:
        jup_dig = dignities[PlanetBody.JUPITER]
        if jup_dig.is_exalted or jup_dig.is_own_sign or jup_dig.is_moolatrikona:
            cancellations.append(
                f"Jupiter has inherent dignity ({jup_dig.dignity.value}) in {jupiter.rashi.name.title()}"
            )
        if sep > 15.0:
            cancellations.append(f"Wide orb separation ({sep:.2f}° > 15°) weakens nodal taint")
        moon = planet_states[PlanetBody.MOON]
        if whole_sign_house(jupiter.rashi, moon.rashi) in {1, 4, 7, 10}:
            cancellations.append("Gajakesari Yoga (Jupiter in Kendra from Moon) provides strength")

    return DoshaAssessment(
        code="guru_chandal",
        name="Guru Chandal Dosha",
        is_present=is_present,
        severity=severity,
        dosha_type=dosha_type,
        involved_planets=involved,
        triggers=tuple(triggers),
        cancellation_reasons=tuple(cancellations),
        is_effective=is_present and len(cancellations) == 0,
    )


def _evaluate_kemadruma(
    lagna_rashi: Rashi,
    planet_states: dict[PlanetBody, VedicPlanetState],
    dignities: dict[PlanetBody, PlanetDignity],
    panchang: PanchangResult,
) -> DoshaAssessment:
    moon = planet_states[PlanetBody.MOON]
    second_from_moon = Rashi(((int(moon.rashi) - 1 + 1) % 12) + 1)
    twelfth_from_moon = Rashi(((int(moon.rashi) - 1 + 11) % 12) + 1)

    flanking = [
        b for b in TARA_GRAHAS if planet_states[b].rashi in (second_from_moon, twelfth_from_moon)
    ]

    if flanking:
        return DoshaAssessment(
            code="kemadruma",
            name="Kemadruma Dosha",
            is_present=False,
            severity="none",
            dosha_type=None,
            involved_planets=(),
            triggers=(),
            cancellation_reasons=(),
            is_effective=False,
        )

    triggers = (
        f"No Tara Graha occupies 2nd ({second_from_moon.name.title()}) or 12th "
        f"({twelfth_from_moon.name.title()}) house from Moon in {moon.rashi.name.title()}",
    )
    cancellations: list[str] = []
    kendras = {1, 4, 7, 10}

    conjunct_moon = [b for b in TARA_GRAHAS if planet_states[b].rashi == moon.rashi]
    if conjunct_moon:
        names = ", ".join(b.value.title() for b in conjunct_moon)
        cancellations.append(f"Planet(s) conjunct Moon ({names}) cause Kemadruma Bhanga")

    kendra_lagna = [
        b
        for b in (*TARA_GRAHAS, PlanetBody.SUN)
        if whole_sign_house(planet_states[b].rashi, lagna_rashi) in kendras
    ]
    if kendra_lagna:
        names = ", ".join(b.value.title() for b in kendra_lagna)
        cancellations.append(f"Planet(s) in Kendra from Lagna ({names}) trigger Kemadruma Bhanga")

    kendra_moon = [
        b
        for b in TARA_GRAHAS
        if b not in conjunct_moon
        and whole_sign_house(planet_states[b].rashi, moon.rashi) in kendras
    ]
    if kendra_moon:
        names = ", ".join(b.value.title() for b in kendra_moon)
        cancellations.append(f"Planet(s) in Kendra from Moon ({names}) trigger Kemadruma Bhanga")

    jupiter = planet_states[PlanetBody.JUPITER]
    if planet_aspects_rashi(PlanetBody.JUPITER, jupiter.rashi, moon.rashi):
        cancellations.append("Jupiter aspects Moon cleanly (Guru Drishti Bhanga)")

    moon_dig = dignities[PlanetBody.MOON]
    if (moon_dig.is_exalted or moon_dig.is_own_sign) and whole_sign_house(
        moon.rashi, lagna_rashi
    ) in kendras:
        cancellations.append("Exalted/own-sign Moon in Kendra cancels Kemadruma")

    if panchang.tithi.paksha == Paksha.SHUKLA and panchang.tithi.number >= 10:
        cancellations.append("Bright Shukla Paksha Moon (Tithi >= 10) gives Paksha Bala Bhanga")

    is_effective = len(cancellations) == 0
    return DoshaAssessment(
        code="kemadruma",
        name="Kemadruma Dosha",
        is_present=True,
        severity="full" if is_effective else "partial",
        dosha_type="bhanga_cancelled" if not is_effective else "unbroken",
        involved_planets=(PlanetBody.MOON,),
        triggers=triggers,
        cancellation_reasons=tuple(cancellations),
        is_effective=is_effective,
    )


def _compute_vulnerability_point(
    *,
    code: str,
    label: str,
    anchor: Literal["lagna", "moon"],
    rashi: Rashi,
    planet_states: dict[PlanetBody, VedicPlanetState],
) -> VulnerabilityPoint:
    occupants = tuple(b for b in VEDIC_NINE_PLANETS if planet_states[b].rashi == rashi)
    return VulnerabilityPoint(
        code=code,
        label=label,
        anchor=anchor,
        rashi=rashi,
        lord=SIGN_LORDS[rashi],
        occupants_in_d1=occupants,
    )


def evaluate_doshas_and_vulnerabilities(
    *,
    lagna_longitude: float,
    lagna_rashi: Rashi,
    planet_states: dict[PlanetBody, VedicPlanetState],
    dignities: dict[PlanetBody, PlanetDignity],
    d9_chart: VargaChart,
    panchang: PanchangResult,
    hora_rule: HoraRule = HoraRule.PARASHARI,
) -> DoshasAndVulnerabilitiesResult:
    """Evaluate all 5 major Doshas plus 64th Navamsha & 22nd Drekkana vulnerability points."""
    kaal_sarp = _evaluate_kaal_sarp(lagna_rashi, planet_states, dignities)
    pitru = _evaluate_pitru(lagna_rashi, planet_states, dignities)
    shrapit = _evaluate_shrapit(planet_states, dignities)
    guru_chandal = _evaluate_guru_chandal(planet_states, dignities)
    kemadruma = _evaluate_kemadruma(lagna_rashi, planet_states, dignities, panchang)

    # 64th Navamsha = 4th sign clockwise from anchor's D9 sign.
    nav64_lagna_sign = Rashi(((int(d9_chart.lagna.rashi) - 1 + 3) % 12) + 1)
    nav64_moon_sign = Rashi(((int(d9_chart.planets[PlanetBody.MOON].rashi) - 1 + 3) % 12) + 1)

    # 22nd Drekkana (Khara) = D3 of (anchor_longitude + 210 deg) [7 signs ahead, same decanate].
    moon_lon = planet_states[PlanetBody.MOON].longitude
    drek22_lagna_sign, _, _, _ = calculate_varga_sign_and_degree(
        normalize_degrees(lagna_longitude + 210.0),
        VargaDivision.D3,
        hora_rule=hora_rule,
    )
    drek22_moon_sign, _, _, _ = calculate_varga_sign_and_degree(
        normalize_degrees(moon_lon + 210.0),
        VargaDivision.D3,
        hora_rule=hora_rule,
    )

    return DoshasAndVulnerabilitiesResult(
        kaal_sarp=kaal_sarp,
        pitru=pitru,
        shrapit=shrapit,
        guru_chandal=guru_chandal,
        kemadruma=kemadruma,
        vulnerability_64th_navamsha_lagna=_compute_vulnerability_point(
            code="64th_navamsha_lagna",
            label="64th Navamsha from Lagna",
            anchor="lagna",
            rashi=nav64_lagna_sign,
            planet_states=planet_states,
        ),
        vulnerability_64th_navamsha_moon=_compute_vulnerability_point(
            code="64th_navamsha_moon",
            label="64th Navamsha from Moon",
            anchor="moon",
            rashi=nav64_moon_sign,
            planet_states=planet_states,
        ),
        vulnerability_22nd_drekkana_lagna=_compute_vulnerability_point(
            code="22nd_drekkana_lagna",
            label="22nd Drekkana (Khara) from Lagna",
            anchor="lagna",
            rashi=drek22_lagna_sign,
            planet_states=planet_states,
        ),
        vulnerability_22nd_drekkana_moon=_compute_vulnerability_point(
            code="22nd_drekkana_moon",
            label="22nd Drekkana (Khara) from Moon",
            anchor="moon",
            rashi=drek22_moon_sign,
            planet_states=planet_states,
        ),
    )


def evaluate_doshas_for_chart(chart: VedicChartContext) -> DoshasAndVulnerabilitiesResult:
    """Convenience entrypoint evaluating Doshas directly on a ``VedicChartContext``."""
    return evaluate_doshas_and_vulnerabilities(
        lagna_longitude=chart.lagna_longitude,
        lagna_rashi=chart.lagna_rashi,
        planet_states=chart.planets,
        dignities=chart.dignities,
        d9_chart=chart.vargas[VargaDivision.D9],
        panchang=chart.panchang,
        hora_rule=chart.config.hora_rule,
    )


def sign_of_longitude(lon: float) -> Rashi:
    """Return Rashi of normalized ecliptic longitude."""
    return rashi_from_longitude(lon)
