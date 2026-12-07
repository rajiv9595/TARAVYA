"""All 16 Parashari Shodashvarga divisional charts (D1-D60), D60 deities, and Vargottama."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from src.astro_engine.core.types import PlanetBody, normalize_degrees
from src.astro_engine.vedic.config import HoraRule
from src.astro_engine.vedic.constants import (
    VEDIC_NINE_PLANETS,
    Rashi,
    degree_in_sign,
    rashi_from_longitude,
    sign_index_from_longitude,
)
from src.astro_engine.vedic.planets import VedicPlanetState


class VargaDivision(StrEnum):
    """The 16 Parashari Shodashvarga divisional charts."""

    D1 = "D1"
    D2 = "D2"
    D3 = "D3"
    D4 = "D4"
    D7 = "D7"
    D9 = "D9"
    D10 = "D10"
    D12 = "D12"
    D16 = "D16"
    D20 = "D20"
    D24 = "D24"
    D27 = "D27"
    D30 = "D30"
    D40 = "D40"
    D45 = "D45"
    D60 = "D60"


SHODASHVARGA_DIVISIONS: Final[tuple[VargaDivision, ...]] = tuple(VargaDivision)


@dataclass(frozen=True, slots=True)
class ShashtiamsaDeity:
    """Classical BPHS Shashtiamsa (D60) 1..60 classification."""

    number: int
    name: str
    is_benefic: bool


# Classical 60 Shashtiamsa names and benefic/malefic nature (BPHS Ch. 6).
SHASHTIAMSA_DEITIES: Final[tuple[ShashtiamsaDeity, ...]] = (
    ShashtiamsaDeity(1, "Ghora", False),
    ShashtiamsaDeity(2, "Rakshasa", False),
    ShashtiamsaDeity(3, "Deva", True),
    ShashtiamsaDeity(4, "Kubera", True),
    ShashtiamsaDeity(5, "Yaksha", True),
    ShashtiamsaDeity(6, "Kinnara", True),
    ShashtiamsaDeity(7, "Bhrashta", False),
    ShashtiamsaDeity(8, "Kulaghna", False),
    ShashtiamsaDeity(9, "Garala", False),
    ShashtiamsaDeity(10, "Vahni", False),
    ShashtiamsaDeity(11, "Maya", False),
    ShashtiamsaDeity(12, "Purishaka", False),
    ShashtiamsaDeity(13, "Apampati", True),
    ShashtiamsaDeity(14, "Marut", True),
    ShashtiamsaDeity(15, "Kala", False),
    ShashtiamsaDeity(16, "Sarpa", False),
    ShashtiamsaDeity(17, "Amrita", True),
    ShashtiamsaDeity(18, "Indu", True),
    ShashtiamsaDeity(19, "Mridu", True),
    ShashtiamsaDeity(20, "Komala", True),
    ShashtiamsaDeity(21, "Heramba", True),
    ShashtiamsaDeity(22, "Brahma", True),
    ShashtiamsaDeity(23, "Vishnu", True),
    ShashtiamsaDeity(24, "Maheshwara", True),
    ShashtiamsaDeity(25, "Deva", True),
    ShashtiamsaDeity(26, "Ardra", True),
    ShashtiamsaDeity(27, "Kalinasa", True),
    ShashtiamsaDeity(28, "Kshitiswara", True),
    ShashtiamsaDeity(29, "Kamalakara", True),
    ShashtiamsaDeity(30, "Gulika", False),
    ShashtiamsaDeity(31, "Mrityu", False),
    ShashtiamsaDeity(32, "Kala", False),
    ShashtiamsaDeity(33, "Davagni", False),
    ShashtiamsaDeity(34, "Ghora", False),
    ShashtiamsaDeity(35, "Yama", False),
    ShashtiamsaDeity(36, "Kantaka", False),
    ShashtiamsaDeity(37, "Sudha", True),
    ShashtiamsaDeity(38, "Amrita", True),
    ShashtiamsaDeity(39, "Purnachandra", True),
    ShashtiamsaDeity(40, "Vishadagdha", False),
    ShashtiamsaDeity(41, "Kulanasa", False),
    ShashtiamsaDeity(42, "Vamsakshaya", False),
    ShashtiamsaDeity(43, "Utpata", False),
    ShashtiamsaDeity(44, "Kala", False),
    ShashtiamsaDeity(45, "Saumya", True),
    ShashtiamsaDeity(46, "Komala", True),
    ShashtiamsaDeity(47, "Shitala", True),
    ShashtiamsaDeity(48, "Karaladamshtra", False),
    ShashtiamsaDeity(49, "Chandramukhi", True),
    ShashtiamsaDeity(50, "Pravina", True),
    ShashtiamsaDeity(51, "Kalapavaka", False),
    ShashtiamsaDeity(52, "Dandayudha", False),
    ShashtiamsaDeity(53, "Nirmala", True),
    ShashtiamsaDeity(54, "Saumya", True),
    ShashtiamsaDeity(55, "Krura", False),
    ShashtiamsaDeity(56, "Atisheetala", True),
    ShashtiamsaDeity(57, "Amrita", True),
    ShashtiamsaDeity(58, "Payodhi", True),
    ShashtiamsaDeity(59, "Brahman", True),
    ShashtiamsaDeity(60, "Indurekha", True),
)


@dataclass(frozen=True, slots=True)
class VargaPosition:
    """Computed divisional chart sign, mapped degree, house, and optional D60 deity."""

    division: VargaDivision
    body: PlanetBody | None
    rashi: Rashi
    degree_in_sign: float
    longitude: float
    whole_sign_house: int
    is_vargottama: bool
    shashtiamsa_deity: ShashtiamsaDeity | None = None


@dataclass(frozen=True, slots=True)
class VargaChart:
    """Single divisional chart containing Lagna and all 9 Graha placements."""

    division: VargaDivision
    lagna: VargaPosition
    planets: dict[PlanetBody, VargaPosition]


def _part_index(deg_in_sign: float, divisions: int) -> int:
    """Compute exact 0-based part index in ``[0, divisions - 1]`` avoiding float drift."""
    idx = int((deg_in_sign * divisions) / 30.0)
    return min(max(idx, 0), divisions - 1)


def _scaled_longitude(
    varga_sign_idx: int, deg_in_sign: float, divisions: int
) -> tuple[float, float]:
    """Return ``(degree_in_sign, full_longitude)`` stretched cleanly to ``[0, 30)``."""
    part_width = 30.0 / divisions
    part = _part_index(deg_in_sign, divisions)
    within_part = max(0.0, deg_in_sign - part * part_width)
    varga_deg = min(within_part * divisions, 30.0 - 1e-12)
    full_lon = normalize_degrees(varga_sign_idx * 30.0 + varga_deg)
    return varga_deg, full_lon


def calculate_varga_sign_and_degree(
    longitude: float,
    division: VargaDivision,
    *,
    hora_rule: HoraRule,
) -> tuple[Rashi, float, float, ShashtiamsaDeity | None]:
    """Compute Parashari divisional sign, degree-in-sign, and mapped longitude."""
    norm = normalize_degrees(longitude)
    s = sign_index_from_longitude(norm)  # 0..11
    d = degree_in_sign(norm)
    is_odd = (s % 2) == 0  # Aries=0 (sign 1) is odd
    deity: ShashtiamsaDeity | None = None

    if division == VargaDivision.D1:
        return Rashi(s + 1), d, norm, None

    if division == VargaDivision.D2:
        part = _part_index(d, 2)
        if hora_rule == HoraRule.PARASHARI:
            v_sign = (4 if part == 0 else 3) if is_odd else (3 if part == 0 else 4)
        else:
            v_sign = (s * 2 + part) % 12
        v_deg, v_lon = _scaled_longitude(v_sign, d, 2)
        return Rashi(v_sign + 1), v_deg, v_lon, None

    if division == VargaDivision.D3:
        part = _part_index(d, 3)
        v_sign = (s + 4 * part) % 12
        v_deg, v_lon = _scaled_longitude(v_sign, d, 3)
        return Rashi(v_sign + 1), v_deg, v_lon, None

    if division == VargaDivision.D4:
        part = _part_index(d, 4)
        v_sign = (s + 3 * part) % 12
        v_deg, v_lon = _scaled_longitude(v_sign, d, 4)
        return Rashi(v_sign + 1), v_deg, v_lon, None

    if division == VargaDivision.D7:
        part = _part_index(d, 7)
        start = s if is_odd else (s + 6)
        v_sign = (start + part) % 12
        v_deg, v_lon = _scaled_longitude(v_sign, d, 7)
        return Rashi(v_sign + 1), v_deg, v_lon, None

    if division == VargaDivision.D9:
        part = _part_index(d, 9)
        v_sign = (s * 9 + part) % 12
        v_deg, v_lon = _scaled_longitude(v_sign, d, 9)
        return Rashi(v_sign + 1), v_deg, v_lon, None

    if division == VargaDivision.D10:
        part = _part_index(d, 10)
        start = s if is_odd else (s + 8)
        v_sign = (start + part) % 12
        v_deg, v_lon = _scaled_longitude(v_sign, d, 10)
        return Rashi(v_sign + 1), v_deg, v_lon, None

    if division == VargaDivision.D12:
        part = _part_index(d, 12)
        v_sign = (s + part) % 12
        v_deg, v_lon = _scaled_longitude(v_sign, d, 12)
        return Rashi(v_sign + 1), v_deg, v_lon, None

    if division == VargaDivision.D16:
        part = _part_index(d, 16)
        start = (s % 3) * 4  # Movable=Aries(0), Fixed=Leo(4), Dual=Sag(8)
        v_sign = (start + part) % 12
        v_deg, v_lon = _scaled_longitude(v_sign, d, 16)
        return Rashi(v_sign + 1), v_deg, v_lon, None

    if division == VargaDivision.D20:
        part = _part_index(d, 20)
        v_sign = (s * 20 + part) % 12  # Movable=Ari(0), Fixed=Sag(8), Dual=Leo(4)
        v_deg, v_lon = _scaled_longitude(v_sign, d, 20)
        return Rashi(v_sign + 1), v_deg, v_lon, None

    if division == VargaDivision.D24:
        part = _part_index(d, 24)
        start = 4 if is_odd else 3  # Odd=Leo(4), Even=Cancer(3)
        v_sign = (start + part) % 12
        v_deg, v_lon = _scaled_longitude(v_sign, d, 24)
        return Rashi(v_sign + 1), v_deg, v_lon, None

    if division == VargaDivision.D27:
        part = _part_index(d, 27)
        v_sign = (s * 27 + part) % 12  # Fire=Ari(0), Earth=Can(3), Air=Lib(6), Water=Cap(9)
        v_deg, v_lon = _scaled_longitude(v_sign, d, 27)
        return Rashi(v_sign + 1), v_deg, v_lon, None

    if division == VargaDivision.D30:
        # Strict Parashari unequal Trimsamsa zones.
        if is_odd:
            zones = ((5.0, 0), (10.0, 10), (18.0, 8), (25.0, 2), (30.0, 6))
        else:
            zones = ((5.0, 1), (12.0, 5), (20.0, 11), (25.0, 9), (30.0, 7))
        prev_edge = 0.0
        v_sign = zones[-1][1]
        span = 5.0
        for edge, sign_idx in zones:
            if d < edge or edge == 30.0:
                v_sign = sign_idx
                span = edge - prev_edge
                break
            prev_edge = edge
        v_deg = min(((d - prev_edge) / span) * 30.0, 30.0 - 1e-12)
        v_lon = normalize_degrees(v_sign * 30.0 + v_deg)
        return Rashi(v_sign + 1), v_deg, v_lon, None

    if division == VargaDivision.D40:
        part = _part_index(d, 40)
        start = 0 if is_odd else 6  # Odd=Aries(0), Even=Libra(6)
        v_sign = (start + part) % 12
        v_deg, v_lon = _scaled_longitude(v_sign, d, 40)
        return Rashi(v_sign + 1), v_deg, v_lon, None

    if division == VargaDivision.D45:
        part = _part_index(d, 45)
        start = (s % 3) * 4  # Movable=Aries(0), Fixed=Leo(4), Dual=Sag(8)
        v_sign = (start + part) % 12
        v_deg, v_lon = _scaled_longitude(v_sign, d, 45)
        return Rashi(v_sign + 1), v_deg, v_lon, None

    # D60 (Shashtiamsa): sign-relative (sign_idx + part_idx) % 12; deity reverses on even signs.
    part = _part_index(d, 60)
    v_sign = (s + part) % 12
    v_deg, v_lon = _scaled_longitude(v_sign, d, 60)
    deity_idx = part if is_odd else (59 - part)
    deity = SHASHTIAMSA_DEITIES[deity_idx]
    return Rashi(v_sign + 1), v_deg, v_lon, deity


def build_varga_chart(
    division: VargaDivision,
    lagna_longitude: float,
    planet_states: dict[PlanetBody, VedicPlanetState],
    *,
    hora_rule: HoraRule,
) -> VargaChart:
    """Build a complete divisional chart (Lagna + all 9 Grahas) for ``division``."""
    d1_lagna_sign = rashi_from_longitude(lagna_longitude)
    lagna_sign, lagna_deg, lagna_lon, lagna_deity = calculate_varga_sign_and_degree(
        lagna_longitude,
        division,
        hora_rule=hora_rule,
    )
    lagna_pos = VargaPosition(
        division=division,
        body=None,
        rashi=lagna_sign,
        degree_in_sign=lagna_deg,
        longitude=lagna_lon,
        whole_sign_house=1,
        is_vargottama=(lagna_sign == d1_lagna_sign),
        shashtiamsa_deity=lagna_deity,
    )

    planet_positions: dict[PlanetBody, VargaPosition] = {}
    for body in VEDIC_NINE_PLANETS:
        state = planet_states[body]
        v_sign, v_deg, v_lon, deity = calculate_varga_sign_and_degree(
            state.longitude,
            division,
            hora_rule=hora_rule,
        )
        planet_positions[body] = VargaPosition(
            division=division,
            body=body,
            rashi=v_sign,
            degree_in_sign=v_deg,
            longitude=v_lon,
            whole_sign_house=((int(v_sign) - int(lagna_sign)) % 12) + 1,
            is_vargottama=(v_sign == state.rashi),
            shashtiamsa_deity=deity,
        )

    return VargaChart(division=division, lagna=lagna_pos, planets=planet_positions)


def build_all_shodashvargas(
    lagna_longitude: float,
    planet_states: dict[PlanetBody, VedicPlanetState],
    *,
    hora_rule: HoraRule,
) -> dict[VargaDivision, VargaChart]:
    """Compute all 16 Parashari Shodashvarga charts (D1 through D60)."""
    return {
        div: build_varga_chart(
            div,
            lagna_longitude,
            planet_states,
            hora_rule=hora_rule,
        )
        for div in SHODASHVARGA_DIVISIONS
    }
