"""Parashari Ashtakavarga: 8x12 BAV matrices, 337-bindu SAV, Shodhana, and Shodhya Pinda."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from src.astro_engine.core.types import PlanetBody
from src.astro_engine.vedic.config import ShodhanaRule
from src.astro_engine.vedic.constants import CLASSICAL_SEVEN_PLANETS, Rashi

# Reference points for BAV (7 classical planets + Lagna = 8 contributors).
LAGNA_KEY: Final[str] = "lagna"
_CONTRIBUTORS: Final[tuple[PlanetBody | None, ...]] = (*CLASSICAL_SEVEN_PLANETS, None)

# BPHS Ch. 66-67 benefic house offsets (1..12) from each contributor.
# Total SAV across the 7 classical planets mathematically equals 48+49+39+54+56+52+39 = 337.
_BAV_TABLES: Final[dict[PlanetBody | None, dict[PlanetBody | None, tuple[int, ...]]]] = {
    PlanetBody.SUN: {
        PlanetBody.SUN: (1, 2, 4, 7, 8, 9, 10, 11),
        PlanetBody.MOON: (3, 6, 10, 11),
        PlanetBody.MARS: (1, 2, 4, 7, 8, 9, 10, 11),
        PlanetBody.MERCURY: (3, 5, 6, 9, 10, 11, 12),
        PlanetBody.JUPITER: (5, 6, 9, 11),
        PlanetBody.VENUS: (6, 7, 12),
        PlanetBody.SATURN: (1, 2, 4, 7, 8, 9, 10, 11),
        None: (3, 4, 6, 10, 11, 12),
    },
    PlanetBody.MOON: {
        PlanetBody.SUN: (3, 6, 7, 8, 10, 11),
        PlanetBody.MOON: (1, 3, 6, 7, 10, 11),
        PlanetBody.MARS: (2, 3, 5, 6, 9, 10, 11),
        PlanetBody.MERCURY: (1, 3, 4, 5, 7, 8, 10, 11),
        PlanetBody.JUPITER: (1, 4, 7, 8, 10, 11, 12),
        PlanetBody.VENUS: (3, 4, 5, 7, 9, 10, 11),
        PlanetBody.SATURN: (3, 5, 6, 11),
        None: (3, 6, 10, 11),
    },
    PlanetBody.MARS: {
        PlanetBody.SUN: (3, 5, 6, 10, 11),
        PlanetBody.MOON: (3, 6, 11),
        PlanetBody.MARS: (1, 2, 4, 7, 8, 10, 11),
        PlanetBody.MERCURY: (3, 5, 6, 11),
        PlanetBody.JUPITER: (6, 10, 11, 12),
        PlanetBody.VENUS: (6, 8, 11, 12),
        PlanetBody.SATURN: (1, 4, 7, 8, 9, 10, 11),
        None: (1, 3, 6, 10, 11),
    },
    PlanetBody.MERCURY: {
        PlanetBody.SUN: (5, 6, 9, 11, 12),
        PlanetBody.MOON: (2, 4, 6, 8, 10, 11),
        PlanetBody.MARS: (1, 2, 4, 7, 8, 9, 10, 11),
        PlanetBody.MERCURY: (1, 3, 5, 6, 9, 10, 11, 12),
        PlanetBody.JUPITER: (6, 8, 11, 12),
        PlanetBody.VENUS: (1, 2, 3, 4, 5, 8, 9, 11),
        PlanetBody.SATURN: (1, 2, 4, 7, 8, 9, 10, 11),
        None: (1, 2, 4, 6, 8, 10, 11),
    },
    PlanetBody.JUPITER: {
        PlanetBody.SUN: (1, 2, 3, 4, 7, 8, 9, 10, 11),
        PlanetBody.MOON: (2, 5, 7, 9, 11),
        PlanetBody.MARS: (1, 2, 4, 7, 8, 10, 11),
        PlanetBody.MERCURY: (1, 2, 4, 5, 6, 9, 10, 11),
        PlanetBody.JUPITER: (1, 2, 3, 4, 7, 8, 10, 11),
        PlanetBody.VENUS: (2, 5, 6, 9, 10, 11),
        PlanetBody.SATURN: (3, 5, 6, 12),
        None: (1, 2, 4, 5, 6, 7, 9, 10, 11),
    },
    PlanetBody.VENUS: {
        PlanetBody.SUN: (8, 11, 12),
        PlanetBody.MOON: (1, 2, 3, 4, 5, 8, 9, 11, 12),
        PlanetBody.MARS: (3, 5, 6, 9, 11, 12),
        PlanetBody.MERCURY: (3, 5, 6, 9, 11),
        PlanetBody.JUPITER: (5, 8, 9, 10, 11),
        PlanetBody.VENUS: (1, 2, 3, 4, 5, 8, 9, 10, 11),
        PlanetBody.SATURN: (3, 4, 5, 8, 9, 10, 11),
        None: (1, 2, 3, 4, 5, 8, 9, 11),
    },
    PlanetBody.SATURN: {
        PlanetBody.SUN: (1, 2, 4, 7, 8, 10, 11),
        PlanetBody.MOON: (3, 6, 11),
        PlanetBody.MARS: (3, 5, 6, 10, 11, 12),
        PlanetBody.MERCURY: (6, 8, 9, 10, 11, 12),
        PlanetBody.JUPITER: (5, 6, 11, 12),
        PlanetBody.VENUS: (6, 11, 12),
        PlanetBody.SATURN: (3, 5, 6, 11),
        None: (1, 3, 4, 6, 10, 11),
    },
    None: {
        PlanetBody.SUN: (3, 4, 6, 10, 11, 12),
        PlanetBody.MOON: (3, 6, 10, 11, 12),
        PlanetBody.MARS: (1, 3, 6, 10, 11),
        PlanetBody.MERCURY: (1, 2, 4, 6, 8, 10, 11),
        PlanetBody.JUPITER: (1, 2, 4, 5, 6, 7, 9, 10, 11),
        PlanetBody.VENUS: (1, 2, 3, 4, 5, 8, 9),
        PlanetBody.SATURN: (1, 3, 4, 6, 10, 11),
        None: (3, 6, 10, 11),
    },
}

# BPHS Ch. 71 Rashi Gunakara (sign multipliers, Aries=0 .. Pisces=11).
RASHI_MULTIPLIERS: Final[tuple[int, ...]] = (7, 10, 8, 4, 10, 5, 7, 8, 9, 5, 11, 12)

# BPHS Ch. 71 Graha Gunakara (planet multipliers).
GRAHA_MULTIPLIERS: Final[dict[PlanetBody, int]] = {
    PlanetBody.SUN: 5,
    PlanetBody.MOON: 5,
    PlanetBody.MARS: 8,
    PlanetBody.MERCURY: 5,
    PlanetBody.JUPITER: 10,
    PlanetBody.VENUS: 7,
    PlanetBody.SATURN: 5,
}

# Dual-ruled sign index pairs (0-based): Aries/Scorpio, Taurus/Libra, Gemini/Virgo, Sag/Pisces, Cap/Aqu.
_DUAL_LORD_SIGN_PAIRS: Final[tuple[tuple[int, int], ...]] = (
    (0, 7),
    (1, 6),
    (2, 5),
    (8, 11),
    (9, 10),
)


@dataclass(frozen=True, slots=True)
class BhinnaAshtakavarga:
    """8x12 BAV matrix, 12-sign totals, Shodhana reductions, and Shodhya Pinda."""

    target: PlanetBody | None
    matrix_8x12: dict[str, tuple[int, ...]]
    bindus_by_sign: tuple[int, ...]
    total_bindus: int
    trikona_reduced: tuple[int, ...]
    ekadhipatya_reduced: tuple[int, ...]
    rashi_pinda: int
    graha_pinda: int
    shodhya_pinda: int


@dataclass(frozen=True, slots=True)
class AshtakavargaResult:
    """Complete BAV charts, 337-bindu SAV, and Shodhana outputs."""

    shodhana_rule: ShodhanaRule
    planet_bavs: dict[PlanetBody, BhinnaAshtakavarga]
    lagna_bav: BhinnaAshtakavarga
    sav_by_sign: tuple[int, ...]
    sav_total: int
    sav_trikona_reduced: tuple[int, ...]
    sav_ekadhipatya_reduced: tuple[int, ...]


def apply_trikona_shodhana(values: tuple[int, ...]) -> tuple[int, ...]:
    """Apply BPHS Trikona Shodhana across Fire, Earth, Air, and Water trines."""
    out = list(values)
    for trine_start in range(4):
        i0, i1, i2 = trine_start, trine_start + 4, trine_start + 8
        m = min(out[i0], out[i1], out[i2])
        out[i0] -= m
        out[i1] -= m
        out[i2] -= m
    return tuple(out)


def apply_ekadhipatya_shodhana(
    values: tuple[int, ...],
    occupied_sign_indices: set[int],
) -> tuple[int, ...]:
    """Apply BPHS Ekadhipatya Shodhana across the 5 dual-ruled sign pairs."""
    out = list(values)
    for idx_a, idx_b in _DUAL_LORD_SIGN_PAIRS:
        va, vb = out[idx_a], out[idx_b]
        if va == 0 or vb == 0:
            continue
        occ_a = idx_a in occupied_sign_indices
        occ_b = idx_b in occupied_sign_indices

        if occ_a and occ_b:
            continue
        if not occ_a and not occ_b:
            if va == vb:
                out[idx_a] = 0
                out[idx_b] = 0
            else:
                smaller = min(va, vb)
                out[idx_a] = smaller
                out[idx_b] = smaller
        elif occ_a and not occ_b:
            out[idx_b] = va if vb > va else 0
        else:
            out[idx_a] = vb if va > vb else 0
    return tuple(out)


def _compute_bav_for_target(
    target: PlanetBody | None,
    ref_sign_indices: dict[PlanetBody | None, int],
    occupied_sign_indices: set[int],
) -> BhinnaAshtakavarga:
    table = _BAV_TABLES[target]
    matrix: dict[str, tuple[int, ...]] = {}
    sign_totals = [0] * 12

    for contributor in _CONTRIBUTORS:
        ref_idx = ref_sign_indices[contributor]
        row = [0] * 12
        for house_offset in table[contributor]:
            target_sign_idx = (ref_idx + house_offset - 1) % 12
            row[target_sign_idx] = 1
            sign_totals[target_sign_idx] += 1
        key = LAGNA_KEY if contributor is None else contributor.value
        matrix[key] = tuple(row)

    bindus = tuple(sign_totals)
    trikona = apply_trikona_shodhana(bindus)
    ekadhipatya = apply_ekadhipatya_shodhana(trikona, occupied_sign_indices)

    rashi_pinda = sum(ekadhipatya[i] * RASHI_MULTIPLIERS[i] for i in range(12))
    graha_pinda = sum(
        ekadhipatya[ref_sign_indices[p]] * GRAHA_MULTIPLIERS[p] for p in CLASSICAL_SEVEN_PLANETS
    )

    return BhinnaAshtakavarga(
        target=target,
        matrix_8x12=matrix,
        bindus_by_sign=bindus,
        total_bindus=sum(bindus),
        trikona_reduced=trikona,
        ekadhipatya_reduced=ekadhipatya,
        rashi_pinda=rashi_pinda,
        graha_pinda=graha_pinda,
        shodhya_pinda=rashi_pinda + graha_pinda,
    )


def calculate_ashtakavarga(
    lagna_rashi: Rashi,
    planet_rashis: dict[PlanetBody, Rashi],
    *,
    shodhana_rule: ShodhanaRule,
) -> AshtakavargaResult:
    """Compute BAV matrices, 337-bindu SAV, Shodhana reductions, and Shodhya Pinda."""
    ref_sign_indices: dict[PlanetBody | None, int] = {
        body: int(planet_rashis[body]) - 1 for body in CLASSICAL_SEVEN_PLANETS
    }
    ref_sign_indices[None] = int(lagna_rashi) - 1
    occupied_sign_indices = {int(planet_rashis[body]) - 1 for body in CLASSICAL_SEVEN_PLANETS}

    planet_bavs = {
        body: _compute_bav_for_target(body, ref_sign_indices, occupied_sign_indices)
        for body in CLASSICAL_SEVEN_PLANETS
    }
    lagna_bav = _compute_bav_for_target(None, ref_sign_indices, occupied_sign_indices)

    sav_by_sign = tuple(
        sum(planet_bavs[body].bindus_by_sign[i] for body in CLASSICAL_SEVEN_PLANETS)
        for i in range(12)
    )
    sav_trikona = apply_trikona_shodhana(sav_by_sign)
    sav_ekadhipatya = apply_ekadhipatya_shodhana(sav_trikona, occupied_sign_indices)

    return AshtakavargaResult(
        shodhana_rule=shodhana_rule,
        planet_bavs=planet_bavs,
        lagna_bav=lagna_bav,
        sav_by_sign=sav_by_sign,
        sav_total=sum(sav_by_sign),
        sav_trikona_reduced=sav_trikona,
        sav_ekadhipatya_reduced=sav_ekadhipatya,
    )
