"""Exact Fraction-based 249-division KP Sub-lord and Sub-Sub-lord table."""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import Final

from src.astro_engine.core.types import PlanetBody, normalize_degrees
from src.astro_engine.vedic.constants import NAKSHATRAS, SIGN_LORDS, NakshatraMeta, Rashi
from src.astro_engine.vedic.dashas import VIMSHOTTARI_CYCLE, VIMSHOTTARI_TOTAL_YEARS

_VIMSHOTTARI_ORDER: Final[tuple[tuple[PlanetBody, int], ...]] = tuple(
    (lord, int(years)) for lord, years in VIMSHOTTARI_CYCLE
)
_LORD_TO_VIMSHOTTARI_IDX: Final[dict[PlanetBody, int]] = {
    lord: idx for idx, (lord, _) in enumerate(_VIMSHOTTARI_ORDER)
}
_NAKSHATRA_SPAN: Final[Fraction] = Fraction(40, 3)  # 13 deg 20 min exact
_TOTAL_VIMSHOTTARI: Final[int] = int(VIMSHOTTARI_TOTAL_YEARS)  # 120


@dataclass(frozen=True, slots=True)
class KPSubDivision249:
    """Single entry in the exact 249-entry KP Sub-lord partition of ``[0, 360)``."""

    number: int
    start_deg: Fraction
    end_deg: Fraction
    raw_sub_start_deg: Fraction
    raw_sub_end_deg: Fraction
    rashi: Rashi
    sign_lord: PlanetBody
    nakshatra: NakshatraMeta
    star_lord: PlanetBody
    sub_lord: PlanetBody


@dataclass(frozen=True, slots=True)
class KPLordHierarchy:
    """Complete KP Sign -> Star -> Sub -> Sub-Sub lord chain at an ecliptic longitude."""

    longitude: float
    division_249_number: int
    rashi: Rashi
    sign_lord: PlanetBody
    nakshatra: NakshatraMeta
    star_lord: PlanetBody
    sub_lord: PlanetBody
    sub_sub_lord: PlanetBody
    division_start_deg: float
    division_end_deg: float


def _build_kp_249_table() -> tuple[KPSubDivision249, ...]:
    """Generate all 249 contiguous KP divisions with zero float boundary drift."""
    entries: list[KPSubDivision249] = []
    div_number = 1

    for nak_idx, nak in enumerate(NAKSHATRAS):
        nak_start = _NAKSHATRA_SPAN * nak_idx
        star_lord = nak.lord
        start_v_idx = _LORD_TO_VIMSHOTTARI_IDX[star_lord]

        sub_cursor = nak_start
        for offset in range(9):
            sub_lord, sub_years = _VIMSHOTTARI_ORDER[(start_v_idx + offset) % 9]
            sub_width = _NAKSHATRA_SPAN * Fraction(sub_years, _TOTAL_VIMSHOTTARI)
            sub_end = sub_cursor + sub_width

            # Check if a 30-deg Rashi boundary splits this Sub span into two entries.
            first_sign_idx = int(sub_cursor // 30)
            boundary_deg = Fraction((first_sign_idx + 1) * 30)
            if sub_cursor < boundary_deg < sub_end:
                rashi_a = Rashi(first_sign_idx + 1)
                entries.append(
                    KPSubDivision249(
                        number=div_number,
                        start_deg=sub_cursor,
                        end_deg=boundary_deg,
                        raw_sub_start_deg=sub_cursor,
                        raw_sub_end_deg=sub_end,
                        rashi=rashi_a,
                        sign_lord=SIGN_LORDS[rashi_a],
                        nakshatra=nak,
                        star_lord=star_lord,
                        sub_lord=sub_lord,
                    )
                )
                div_number += 1

                rashi_b = Rashi(((first_sign_idx + 1) % 12) + 1)
                entries.append(
                    KPSubDivision249(
                        number=div_number,
                        start_deg=boundary_deg,
                        end_deg=sub_end,
                        raw_sub_start_deg=sub_cursor,
                        raw_sub_end_deg=sub_end,
                        rashi=rashi_b,
                        sign_lord=SIGN_LORDS[rashi_b],
                        nakshatra=nak,
                        star_lord=star_lord,
                        sub_lord=sub_lord,
                    )
                )
                div_number += 1
            else:
                rashi = Rashi(first_sign_idx + 1)
                entries.append(
                    KPSubDivision249(
                        number=div_number,
                        start_deg=sub_cursor,
                        end_deg=sub_end,
                        raw_sub_start_deg=sub_cursor,
                        raw_sub_end_deg=sub_end,
                        rashi=rashi,
                        sign_lord=SIGN_LORDS[rashi],
                        nakshatra=nak,
                        star_lord=star_lord,
                        sub_lord=sub_lord,
                    )
                )
                div_number += 1

            sub_cursor = sub_end

    return tuple(entries)


KP_249_TABLE: Final[tuple[KPSubDivision249, ...]] = _build_kp_249_table()


def _find_sub_sub_lord(sub_entry: KPSubDivision249, lon_frac: Fraction) -> PlanetBody:
    """Subdivide the unsplit Sub span by Vimshottari ratios starting from ``sub_lord``."""
    raw_span = sub_entry.raw_sub_end_deg - sub_entry.raw_sub_start_deg
    start_idx = _LORD_TO_VIMSHOTTARI_IDX[sub_entry.sub_lord]
    cursor = sub_entry.raw_sub_start_deg
    for offset in range(9):
        ss_lord, ss_years = _VIMSHOTTARI_ORDER[(start_idx + offset) % 9]
        ss_end = cursor + raw_span * Fraction(ss_years, _TOTAL_VIMSHOTTARI)
        if offset == 8 or lon_frac < ss_end:
            return ss_lord
        cursor = ss_end
    return sub_entry.sub_lord


def lookup_kp_lords(longitude: float) -> KPLordHierarchy:
    """Resolve an ecliptic longitude to exact KP Sign, Star, Sub, and Sub-Sub lords."""
    norm = normalize_degrees(longitude)
    lon_frac = Fraction(norm)

    # Binary search over contiguous 249 intervals [start_deg, end_deg).
    lo = 0
    hi = len(KP_249_TABLE) - 1
    matched = KP_249_TABLE[-1]
    while lo <= hi:
        mid = (lo + hi) // 2
        entry = KP_249_TABLE[mid]
        if lon_frac < entry.start_deg:
            hi = mid - 1
        elif lon_frac >= entry.end_deg:
            lo = mid + 1
        else:
            matched = entry
            break

    sub_sub_lord = _find_sub_sub_lord(matched, lon_frac)
    return KPLordHierarchy(
        longitude=norm,
        division_249_number=matched.number,
        rashi=matched.rashi,
        sign_lord=matched.sign_lord,
        nakshatra=matched.nakshatra,
        star_lord=matched.star_lord,
        sub_lord=matched.sub_lord,
        sub_sub_lord=sub_sub_lord,
        division_start_deg=float(matched.start_deg),
        division_end_deg=float(matched.end_deg),
    )
