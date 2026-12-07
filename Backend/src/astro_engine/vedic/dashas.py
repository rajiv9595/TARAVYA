"""Vimshottari (4-level) and Yogini (2-level) Dasha timeline engines."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Final

from src.astro_engine.core.exceptions import InvalidAstroConfigError
from src.astro_engine.core.julian import jd_ut_to_datetime_utc
from src.astro_engine.core.types import PlanetBody
from src.astro_engine.vedic.config import DashaYearLength
from src.astro_engine.vedic.constants import nakshatra_and_pada_from_longitude

VIMSHOTTARI_TOTAL_YEARS: Final[float] = 120.0
VIMSHOTTARI_CYCLE: Final[tuple[tuple[PlanetBody, float], ...]] = (
    (PlanetBody.KETU, 7.0),
    (PlanetBody.VENUS, 20.0),
    (PlanetBody.SUN, 6.0),
    (PlanetBody.MOON, 10.0),
    (PlanetBody.MARS, 7.0),
    (PlanetBody.RAHU, 18.0),
    (PlanetBody.JUPITER, 16.0),
    (PlanetBody.SATURN, 19.0),
    (PlanetBody.MERCURY, 17.0),
)
VIMSHOTTARI_YEARS_BY_PLANET: Final[dict[PlanetBody, float]] = dict(VIMSHOTTARI_CYCLE)
_VIMSHOTTARI_INDEX: Final[dict[PlanetBody, int]] = {
    body: idx for idx, (body, _) in enumerate(VIMSHOTTARI_CYCLE)
}


class YoginiName(StrEnum):
    """The 8 Yoginis of the 36-year Yogini Dasha system."""

    MANGALA = "mangala"
    PINGALA = "pingala"
    DHANYA = "dhanya"
    BHRAMARI = "bhramari"
    BHADRIKA = "bhadrika"
    ULKA = "ulka"
    SIDDHA = "siddha"
    SANKATA = "sankata"


YOGINI_TOTAL_YEARS: Final[float] = 36.0
YOGINI_CYCLE: Final[tuple[tuple[YoginiName, PlanetBody, float], ...]] = (
    (YoginiName.MANGALA, PlanetBody.MOON, 1.0),
    (YoginiName.PINGALA, PlanetBody.SUN, 2.0),
    (YoginiName.DHANYA, PlanetBody.JUPITER, 3.0),
    (YoginiName.BHRAMARI, PlanetBody.MARS, 4.0),
    (YoginiName.BHADRIKA, PlanetBody.MERCURY, 5.0),
    (YoginiName.ULKA, PlanetBody.SATURN, 6.0),
    (YoginiName.SIDDHA, PlanetBody.VENUS, 7.0),
    (YoginiName.SANKATA, PlanetBody.RAHU, 8.0),
)


@dataclass(frozen=True, slots=True)
class VimshottariPeriod:
    """Single node in the 4-level Vimshottari hierarchy."""

    level: int
    lord: PlanetBody
    start_jd_ut: float
    end_jd_ut: float
    start_utc: datetime
    end_utc: datetime
    duration_days: float
    sub_periods: tuple[VimshottariPeriod, ...] = ()


@dataclass(frozen=True, slots=True)
class VimshottariTimeline:
    """Full 120-year Vimshottari Dasha tree from birth."""

    year_length: DashaYearLength
    moon_nakshatra_number: int
    moon_nakshatra_name: str
    birth_dasha_lord: PlanetBody
    balance_at_birth_years: float
    mahadashas: tuple[VimshottariPeriod, ...]


@dataclass(frozen=True, slots=True)
class YoginiPeriod:
    """Single node in the 2-level Yogini Dasha hierarchy."""

    level: int
    yogini: YoginiName
    lord: PlanetBody
    start_jd_ut: float
    end_jd_ut: float
    start_utc: datetime
    end_utc: datetime
    duration_days: float
    sub_periods: tuple[YoginiPeriod, ...] = ()


@dataclass(frozen=True, slots=True)
class YoginiTimeline:
    """Full 36-year Yogini Dasha tree from birth."""

    year_length: DashaYearLength
    moon_nakshatra_number: int
    birth_yogini: YoginiName
    balance_at_birth_years: float
    mahadashas: tuple[YoginiPeriod, ...]


def _build_vimshottari_children(
    *,
    level: int,
    max_level: int,
    parent_lord: PlanetBody,
    parent_full_start_jd: float,
    parent_full_end_jd: float,
    clip_start_jd: float,
) -> tuple[VimshottariPeriod, ...]:
    """Recursively partition a Vimshottari period without gaps or overlaps."""
    if level > max_level:
        return ()

    start_idx = _VIMSHOTTARI_INDEX[parent_lord]
    full_duration = parent_full_end_jd - parent_full_start_jd
    children: list[VimshottariPeriod] = []

    cum_ratio = 0.0
    prev_jd = parent_full_start_jd
    for offset in range(9):
        sub_lord, sub_years = VIMSHOTTARI_CYCLE[(start_idx + offset) % 9]
        if offset == 8:
            sub_end_jd = parent_full_end_jd
        else:
            cum_ratio += sub_years / VIMSHOTTARI_TOTAL_YEARS
            sub_end_jd = parent_full_start_jd + full_duration * cum_ratio

        if sub_end_jd > clip_start_jd:
            eff_start = max(prev_jd, clip_start_jd)
            nested = _build_vimshottari_children(
                level=level + 1,
                max_level=max_level,
                parent_lord=sub_lord,
                parent_full_start_jd=prev_jd,
                parent_full_end_jd=sub_end_jd,
                clip_start_jd=eff_start,
            )
            children.append(
                VimshottariPeriod(
                    level=level,
                    lord=sub_lord,
                    start_jd_ut=eff_start,
                    end_jd_ut=sub_end_jd,
                    start_utc=jd_ut_to_datetime_utc(eff_start),
                    end_utc=jd_ut_to_datetime_utc(sub_end_jd),
                    duration_days=sub_end_jd - eff_start,
                    sub_periods=nested,
                )
            )
        prev_jd = sub_end_jd

    return tuple(children)


def calculate_vimshottari_dasha(
    birth_jd_ut: float,
    sidereal_moon_lon: float,
    *,
    year_length: DashaYearLength,
    max_level: int = 4,
) -> VimshottariTimeline:
    """Calculate Vimshottari Dasha up to ``max_level`` (1=Maha .. 4=Sookshma)."""
    if not (1 <= max_level <= 4):
        raise InvalidAstroConfigError(f"Vimshottari max_level must be in [1, 4], got {max_level}")

    nak, _, elapsed_frac = nakshatra_and_pada_from_longitude(sidereal_moon_lon)
    birth_lord = nak.lord
    start_idx = _VIMSHOTTARI_INDEX[birth_lord]
    year_days = year_length.days

    first_full_years = VIMSHOTTARI_YEARS_BY_PLANET[birth_lord]
    balance_years = first_full_years * (1.0 - elapsed_frac)
    elapsed_days = first_full_years * elapsed_frac * year_days
    first_full_start_jd = birth_jd_ut - elapsed_days

    mahadashas: list[VimshottariPeriod] = []
    full_start = first_full_start_jd
    for offset in range(9):
        lord, years = VIMSHOTTARI_CYCLE[(start_idx + offset) % 9]
        full_end = full_start + years * year_days
        eff_start = max(full_start, birth_jd_ut)
        sub_periods = _build_vimshottari_children(
            level=2,
            max_level=max_level,
            parent_lord=lord,
            parent_full_start_jd=full_start,
            parent_full_end_jd=full_end,
            clip_start_jd=eff_start,
        )
        mahadashas.append(
            VimshottariPeriod(
                level=1,
                lord=lord,
                start_jd_ut=eff_start,
                end_jd_ut=full_end,
                start_utc=jd_ut_to_datetime_utc(eff_start),
                end_utc=jd_ut_to_datetime_utc(full_end),
                duration_days=full_end - eff_start,
                sub_periods=sub_periods,
            )
        )
        full_start = full_end

    return VimshottariTimeline(
        year_length=year_length,
        moon_nakshatra_number=nak.number,
        moon_nakshatra_name=nak.name,
        birth_dasha_lord=birth_lord,
        balance_at_birth_years=balance_years,
        mahadashas=tuple(mahadashas),
    )


def active_vimshottari_chain(
    timeline: VimshottariTimeline,
    target_jd_ut: float,
) -> tuple[VimshottariPeriod, ...]:
    """Return the active period chain (Maha -> Antar -> Pratyantar -> Sookshma) at ``target_jd_ut``."""
    chain: list[VimshottariPeriod] = []
    candidates = timeline.mahadashas
    while candidates:
        matched = next(
            (p for p in candidates if p.start_jd_ut <= target_jd_ut < p.end_jd_ut),
            None,
        )
        if matched is None:
            break
        chain.append(matched)
        candidates = matched.sub_periods
    return tuple(chain)


def calculate_yogini_dasha(
    birth_jd_ut: float,
    sidereal_moon_lon: float,
    *,
    year_length: DashaYearLength,
    include_antardasha: bool = True,
) -> YoginiTimeline:
    """Calculate full 36-year Yogini Dasha (Maha + optional Antar) from Moon's Nakshatra."""
    nak, _, elapsed_frac = nakshatra_and_pada_from_longitude(sidereal_moon_lon)
    # BPHS rule: (nak_num + 3) mod 8; 1=Mangala .. 8(0)=Sankata -> 0-based (nak_num + 2) % 8.
    start_idx = (nak.number + 2) % 8
    birth_yogini, _, first_years = YOGINI_CYCLE[start_idx]
    year_days = year_length.days

    balance_years = first_years * (1.0 - elapsed_frac)
    elapsed_days = first_years * elapsed_frac * year_days
    full_start = birth_jd_ut - elapsed_days

    mahas: list[YoginiPeriod] = []
    for offset in range(8):
        y_name, y_lord, y_years = YOGINI_CYCLE[(start_idx + offset) % 8]
        full_end = full_start + y_years * year_days
        eff_start = max(full_start, birth_jd_ut)

        antars: tuple[YoginiPeriod, ...] = ()
        if include_antardasha:
            antar_list: list[YoginiPeriod] = []
            full_dur = full_end - full_start
            cum_ratio = 0.0
            prev_jd = full_start
            maha_idx = (start_idx + offset) % 8
            for sub_off in range(8):
                sub_name, sub_lord, sub_years = YOGINI_CYCLE[(maha_idx + sub_off) % 8]
                if sub_off == 7:
                    sub_end = full_end
                else:
                    cum_ratio += sub_years / YOGINI_TOTAL_YEARS
                    sub_end = full_start + full_dur * cum_ratio

                if sub_end > eff_start:
                    sub_start = max(prev_jd, eff_start)
                    antar_list.append(
                        YoginiPeriod(
                            level=2,
                            yogini=sub_name,
                            lord=sub_lord,
                            start_jd_ut=sub_start,
                            end_jd_ut=sub_end,
                            start_utc=jd_ut_to_datetime_utc(sub_start),
                            end_utc=jd_ut_to_datetime_utc(sub_end),
                            duration_days=sub_end - sub_start,
                        )
                    )
                prev_jd = sub_end
            antars = tuple(antar_list)

        mahas.append(
            YoginiPeriod(
                level=1,
                yogini=y_name,
                lord=y_lord,
                start_jd_ut=eff_start,
                end_jd_ut=full_end,
                start_utc=jd_ut_to_datetime_utc(eff_start),
                end_utc=jd_ut_to_datetime_utc(full_end),
                duration_days=full_end - eff_start,
                sub_periods=antars,
            )
        )
        full_start = full_end

    return YoginiTimeline(
        year_length=year_length,
        moon_nakshatra_number=nak.number,
        birth_yogini=birth_yogini,
        balance_at_birth_years=balance_years,
        mahadashas=tuple(mahas),
    )
