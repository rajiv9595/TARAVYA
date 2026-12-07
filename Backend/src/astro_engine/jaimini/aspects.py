"""Jaimini Rashi Drishti (Sign aspects) and Argala / Virodhargala."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from src.astro_engine.core.types import PlanetBody
from src.astro_engine.vedic.constants import (
    VEDIC_NINE_PLANETS,
    Rashi,
    RashiModality,
    rashi_modality,
)

# Primary Argala offsets (0-based from target sign) paired with Virodhargala obstruction offsets.
_ARGALA_PAIRS: Final[tuple[tuple[int, int, str], ...]] = (
    (1, 11, "2nd_wealth_family"),  # 2nd house obstructed by 12th
    (3, 9, "4th_happiness_home"),  # 4th house obstructed by 10th
    (10, 2, "11th_gains"),  # 11th house obstructed by 3rd
    (4, 8, "5th_secondary"),  # 5th house obstructed by 9th
)


@dataclass(frozen=True, slots=True)
class ArgalaEntry:
    """Single Argala / Virodhargala pair relative to a target Rashi."""

    category: str
    argala_house: int
    argala_rashi: Rashi
    argala_planets: tuple[PlanetBody, ...]
    virodhargala_house: int
    virodhargala_rashi: Rashi
    virodhargala_planets: tuple[PlanetBody, ...]
    is_active: bool
    is_obstructed: bool


def rashi_drishti_targets(source: Rashi) -> tuple[Rashi, ...]:
    """Return all Rashis aspected by ``source`` under Jaimini Rashi Drishti."""
    modality = rashi_modality(source)
    src_idx = int(source) - 1
    targets: list[Rashi] = []

    for candidate in Rashi:
        if candidate == source:
            continue
        cand_mod = rashi_modality(candidate)
        cand_idx = int(candidate) - 1

        if modality == RashiModality.MOVABLE:
            if cand_mod == RashiModality.FIXED and cand_idx != (src_idx + 1) % 12:
                targets.append(candidate)
        elif modality == RashiModality.FIXED:
            if cand_mod == RashiModality.MOVABLE and cand_idx != (src_idx - 1) % 12:
                targets.append(candidate)
        else:
            if cand_mod == RashiModality.DUAL:
                targets.append(candidate)

    return tuple(targets)


def has_rashi_drishti(source: Rashi, target: Rashi) -> bool:
    """Return True if ``source`` casts Jaimini Rashi Drishti onto ``target``."""
    return target in rashi_drishti_targets(source)


def calculate_argala(
    target_rashi: Rashi,
    planet_rashis: dict[PlanetBody, Rashi],
) -> tuple[ArgalaEntry, ...]:
    """Compute Argala and Virodhargala for ``target_rashi``."""
    base_idx = int(target_rashi) - 1
    entries: list[ArgalaEntry] = []

    for arg_off, vir_off, category in _ARGALA_PAIRS:
        arg_rashi = Rashi(((base_idx + arg_off) % 12) + 1)
        vir_rashi = Rashi(((base_idx + vir_off) % 12) + 1)

        arg_planets = tuple(b for b in VEDIC_NINE_PLANETS if planet_rashis[b] == arg_rashi)
        vir_planets = tuple(b for b in VEDIC_NINE_PLANETS if planet_rashis[b] == vir_rashi)

        is_obstructed = bool(arg_planets) and len(vir_planets) >= len(arg_planets)
        is_active = bool(arg_planets) and not is_obstructed

        entries.append(
            ArgalaEntry(
                category=category,
                argala_house=arg_off + 1,
                argala_rashi=arg_rashi,
                argala_planets=arg_planets,
                virodhargala_house=vir_off + 1,
                virodhargala_rashi=vir_rashi,
                virodhargala_planets=vir_planets,
                is_active=is_active,
                is_obstructed=is_obstructed,
            )
        )

    return tuple(entries)
