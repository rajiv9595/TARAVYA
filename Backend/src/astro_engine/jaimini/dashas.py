"""Jaimini Chara Dasha (sign-based Maha & Antar dashas)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Final

from src.astro_engine.core.julian import jd_ut_to_datetime_utc
from src.astro_engine.core.types import PlanetBody
from src.astro_engine.jaimini.config import CharaDashaRule, DualLordRule
from src.astro_engine.jaimini.padas import resolve_jaimini_sign_lord
from src.astro_engine.vedic.config import DashaYearLength
from src.astro_engine.vedic.constants import (
    DEBILITATION_SIGNS,
    EXALTATION_SIGNS,
    Rashi,
    rashi_from_longitude,
)

# K.N. Rao / Jaimini Sutra 1.2.15 odd-footed signs count forward; even-footed count backward.
_FORWARD_COUNTING_SIGNS: Final[frozenset[Rashi]] = frozenset(
    {
        Rashi.ARIES,
        Rashi.TAURUS,
        Rashi.GEMINI,
        Rashi.LIBRA,
        Rashi.SCORPIO,
        Rashi.SAGITTARIUS,
    }
)


@dataclass(frozen=True, slots=True)
class CharaDashaPeriod:
    """Single Jaimini Chara Dasha Maha or Antar sign period."""

    level: int
    rashi: Rashi
    lord_used: PlanetBody
    duration_years: float
    start_jd_ut: float
    end_jd_ut: float
    start_utc: datetime
    end_utc: datetime
    sub_periods: tuple[CharaDashaPeriod, ...] = ()


@dataclass(frozen=True, slots=True)
class CharaDashaTimeline:
    """Full 12-sign Jaimini Chara Dasha cycle from birth."""

    rule: CharaDashaRule
    year_length: DashaYearLength
    lagna_rashi: Rashi
    is_forward_from_lagna: bool
    mahadashas: tuple[CharaDashaPeriod, ...]


def _is_forward_sign(rashi: Rashi) -> bool:
    return rashi in _FORWARD_COUNTING_SIGNS


def _sign_duration_years(
    sign: Rashi,
    lord: PlanetBody,
    lord_rashi: Rashi,
    rule: CharaDashaRule,
) -> float:
    if lord_rashi == sign:
        return 12.0

    s_idx = int(sign) - 1
    l_idx = int(lord_rashi) - 1
    raw = (l_idx - s_idx) % 12 if _is_forward_sign(sign) else (s_idx - l_idx) % 12

    if rule == CharaDashaRule.KN_RAO:
        return float(raw)

    # JAIMINI_SUTRA adds +1 if lord exalted, -1 if debilitated (clamped [1, 12]).
    adj = 0
    if (
        EXALTATION_SIGNS.get(lord) == lord_rashi
        or (lord == PlanetBody.RAHU and lord_rashi == Rashi.TAURUS)
        or (lord == PlanetBody.KETU and lord_rashi == Rashi.SCORPIO)
    ):
        adj = 1
    elif (
        DEBILITATION_SIGNS.get(lord) == lord_rashi
        or (lord == PlanetBody.RAHU and lord_rashi == Rashi.SCORPIO)
        or (lord == PlanetBody.KETU and lord_rashi == Rashi.TAURUS)
    ):
        adj = -1

    return float(max(1, min(12, raw + adj)))


def calculate_chara_dasha(
    birth_jd_ut: float,
    lagna_rashi: Rashi,
    planet_longitudes: dict[PlanetBody, float],
    *,
    rule: CharaDashaRule,
    year_length: DashaYearLength,
    include_antardasha: bool = True,
) -> CharaDashaTimeline:
    """Calculate Jaimini Chara Dasha sign periods from birth."""
    dual_rule = (
        DualLordRule.MARS_SATURN_ONLY
        if rule == CharaDashaRule.KN_RAO
        else DualLordRule.JAIMINI_SUTRA_STRONGER
    )
    lagna_forward = _is_forward_sign(lagna_rashi)
    step = 1 if lagna_forward else -1
    lagna_idx = int(lagna_rashi) - 1
    year_days = year_length.days

    mahas: list[CharaDashaPeriod] = []
    cursor_jd = birth_jd_ut
    for offset in range(12):
        sign_idx = (lagna_idx + step * offset) % 12
        sign = Rashi(sign_idx + 1)
        lord = resolve_jaimini_sign_lord(
            sign,
            planet_longitudes,
            dual_lord_rule=dual_rule,
        )
        lord_rashi = rashi_from_longitude(planet_longitudes[lord])
        years = _sign_duration_years(sign, lord, lord_rashi, rule)
        dur_days = years * year_days
        end_jd = cursor_jd + dur_days

        antars: tuple[CharaDashaPeriod, ...] = ()
        if include_antardasha:
            antar_step = 1 if _is_forward_sign(sign) else -1
            antar_years = years / 12.0
            antar_list: list[CharaDashaPeriod] = []
            sub_cursor = cursor_jd
            for sub_off in range(12):
                sub_sign = Rashi(((sign_idx + antar_step * sub_off) % 12) + 1)
                sub_lord = resolve_jaimini_sign_lord(
                    sub_sign,
                    planet_longitudes,
                    dual_lord_rule=dual_rule,
                )
                sub_end = (
                    end_jd if sub_off == 11 else (cursor_jd + dur_days * ((sub_off + 1) / 12.0))
                )
                antar_list.append(
                    CharaDashaPeriod(
                        level=2,
                        rashi=sub_sign,
                        lord_used=sub_lord,
                        duration_years=antar_years,
                        start_jd_ut=sub_cursor,
                        end_jd_ut=sub_end,
                        start_utc=jd_ut_to_datetime_utc(sub_cursor),
                        end_utc=jd_ut_to_datetime_utc(sub_end),
                    )
                )
                sub_cursor = sub_end
            antars = tuple(antar_list)

        mahas.append(
            CharaDashaPeriod(
                level=1,
                rashi=sign,
                lord_used=lord,
                duration_years=years,
                start_jd_ut=cursor_jd,
                end_jd_ut=end_jd,
                start_utc=jd_ut_to_datetime_utc(cursor_jd),
                end_utc=jd_ut_to_datetime_utc(end_jd),
                sub_periods=antars,
            )
        )
        cursor_jd = end_jd

    return CharaDashaTimeline(
        rule=rule,
        year_length=year_length,
        lagna_rashi=lagna_rashi,
        is_forward_from_lagna=lagna_forward,
        mahadashas=tuple(mahas),
    )
