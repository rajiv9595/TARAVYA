"""Jaimini Chara Karakas (7 and 8 karaka schemes) and Karakamsha resolution."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from src.astro_engine.core.types import PlanetBody
from src.astro_engine.jaimini.config import CharaKarakaScheme
from src.astro_engine.vedic.config import HoraRule
from src.astro_engine.vedic.constants import (
    CLASSICAL_SEVEN_PLANETS,
    Rashi,
    degree_in_sign,
    rashi_from_longitude,
)
from src.astro_engine.vedic.vargas import VargaDivision, calculate_varga_sign_and_degree


class CharaKarakaRole(StrEnum):
    """Jaimini temporal significator roles ordered from highest degree to lowest."""

    AK = "AK"  # Atmakaraka
    AMK = "AmK"  # Amatyakaraka
    BK = "BK"  # Bhratrukaraka
    MK = "MK"  # Matrukaraka
    PIK = "PiK"  # Pitrukaraka (8-karaka scheme only)
    PK = "PK"  # Putrakaraka
    GK = "GK"  # Gnatikaraka
    DK = "DK"  # Darakaraka


_SEVEN_ROLES: Final[tuple[CharaKarakaRole, ...]] = (
    CharaKarakaRole.AK,
    CharaKarakaRole.AMK,
    CharaKarakaRole.BK,
    CharaKarakaRole.MK,
    CharaKarakaRole.PK,
    CharaKarakaRole.GK,
    CharaKarakaRole.DK,
)

_EIGHT_ROLES: Final[tuple[CharaKarakaRole, ...]] = (
    CharaKarakaRole.AK,
    CharaKarakaRole.AMK,
    CharaKarakaRole.BK,
    CharaKarakaRole.MK,
    CharaKarakaRole.PIK,
    CharaKarakaRole.PK,
    CharaKarakaRole.GK,
    CharaKarakaRole.DK,
)

_NATURAL_TIE_ORDER: Final[dict[PlanetBody, int]] = {
    PlanetBody.SUN: 0,
    PlanetBody.MOON: 1,
    PlanetBody.MARS: 2,
    PlanetBody.MERCURY: 3,
    PlanetBody.JUPITER: 4,
    PlanetBody.VENUS: 5,
    PlanetBody.SATURN: 6,
    PlanetBody.RAHU: 7,
}


@dataclass(frozen=True, slots=True)
class CharaKarakaEntry:
    """Single planet's Jaimini Chara Karaka assignment."""

    role: CharaKarakaRole
    body: PlanetBody
    rashi: Rashi
    raw_degree_in_sign: float
    effective_degree: float


@dataclass(frozen=True, slots=True)
class CharaKarakasResult:
    """Complete Chara Karaka ranking and Atmakaraka's Navamsa (Karakamsha)."""

    scheme: CharaKarakaScheme
    entries: tuple[CharaKarakaEntry, ...]
    by_role: dict[CharaKarakaRole, CharaKarakaEntry]
    by_planet: dict[PlanetBody, CharaKarakaEntry]
    atmakaraka: PlanetBody
    karakamsha_rashi: Rashi


def calculate_chara_karakas(
    planet_longitudes: dict[PlanetBody, float],
    *,
    scheme: CharaKarakaScheme,
) -> CharaKarakasResult:
    """Compute Chara Karakas and Karakamsha from sidereal planet longitudes."""
    if scheme == CharaKarakaScheme.SEVEN_KARAKA:
        bodies: tuple[PlanetBody, ...] = CLASSICAL_SEVEN_PLANETS
        roles = _SEVEN_ROLES
    else:
        bodies = (*CLASSICAL_SEVEN_PLANETS, PlanetBody.RAHU)
        roles = _EIGHT_ROLES

    scored: list[tuple[float, int, PlanetBody, float, Rashi]] = []
    for body in bodies:
        lon = planet_longitudes[body]
        raw_deg = degree_in_sign(lon)
        eff_deg = (30.0 - raw_deg) if body == PlanetBody.RAHU else raw_deg
        scored.append(
            (eff_deg, -_NATURAL_TIE_ORDER[body], body, raw_deg, rashi_from_longitude(lon))
        )

    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)

    entries: list[CharaKarakaEntry] = []
    by_role: dict[CharaKarakaRole, CharaKarakaEntry] = {}
    by_planet: dict[PlanetBody, CharaKarakaEntry] = {}
    for role, (eff_deg, _tie, body, raw_deg, rashi) in zip(roles, scored, strict=True):
        entry = CharaKarakaEntry(
            role=role,
            body=body,
            rashi=rashi,
            raw_degree_in_sign=raw_deg,
            effective_degree=eff_deg,
        )
        entries.append(entry)
        by_role[role] = entry
        by_planet[body] = entry

    ak = by_role[CharaKarakaRole.AK].body
    karakamsha_rashi = calculate_varga_sign_and_degree(
        planet_longitudes[ak],
        VargaDivision.D9,
        hora_rule=HoraRule.PARASHARI,
    )[0]

    return CharaKarakasResult(
        scheme=scheme,
        entries=tuple(entries),
        by_role=by_role,
        by_planet=by_planet,
        atmakaraka=ak,
        karakamsha_rashi=karakamsha_rashi,
    )
