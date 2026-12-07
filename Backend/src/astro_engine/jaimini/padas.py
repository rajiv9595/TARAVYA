"""Jaimini dual-lord resolution and Arudha Padas (AL through A12 / UL)."""

from __future__ import annotations

from dataclasses import dataclass

from src.astro_engine.core.types import PlanetBody
from src.astro_engine.jaimini.config import ArudhaExceptionRule, DualLordRule
from src.astro_engine.vedic.constants import (
    CLASSICAL_SEVEN_PLANETS,
    EXALTATION_SIGNS,
    OWN_SIGNS,
    SIGN_LORDS,
    Rashi,
    RashiModality,
    degree_in_sign,
    rashi_from_longitude,
    rashi_modality,
)

_MODALITY_STRENGTH: dict[RashiModality, int] = {
    RashiModality.DUAL: 3,
    RashiModality.FIXED: 2,
    RashiModality.MOVABLE: 1,
}


@dataclass(frozen=True, slots=True)
class ArudhaPadaInfo:
    """Single house Arudha Pada (e.g., AL=1 .. UL=12)."""

    house_number: int
    code: str
    base_rashi: Rashi
    lord_used: PlanetBody
    lord_rashi: Rashi
    raw_rashi: Rashi
    pada_rashi: Rashi
    exception_applied: bool


@dataclass(frozen=True, slots=True)
class ArudhaPadasResult:
    """All 12 Arudha Padas plus explicit AL and UL references."""

    dual_lord_rule: DualLordRule
    exception_rule: ArudhaExceptionRule
    padas: dict[int, ArudhaPadaInfo]
    arudha_lagna: ArudhaPadaInfo
    upapada_lagna: ArudhaPadaInfo


def _is_exalted_or_own(body: PlanetBody, rashi: Rashi) -> int:
    if body == PlanetBody.RAHU:
        return 2 if rashi == Rashi.TAURUS else (1 if rashi == Rashi.AQUARIUS else 0)
    if body == PlanetBody.KETU:
        return 2 if rashi == Rashi.SCORPIO else 0
    if EXALTATION_SIGNS.get(body) == rashi:
        return 2
    if rashi in OWN_SIGNS.get(body, ()):
        return 1
    return 0


def resolve_jaimini_sign_lord(
    sign: Rashi,
    planet_longitudes: dict[PlanetBody, float],
    *,
    dual_lord_rule: DualLordRule,
) -> PlanetBody:
    """Resolve sign lordship for Scorpio (Mars/Ketu) and Aquarius (Saturn/Rahu)."""
    if dual_lord_rule == DualLordRule.MARS_SATURN_ONLY or sign not in (
        Rashi.SCORPIO,
        Rashi.AQUARIUS,
    ):
        return SIGN_LORDS[sign]

    primary, co_lord = (
        (PlanetBody.MARS, PlanetBody.KETU)
        if sign == Rashi.SCORPIO
        else (PlanetBody.SATURN, PlanetBody.RAHU)
    )
    rashis = {
        b: rashi_from_longitude(planet_longitudes[b])
        for b in (*CLASSICAL_SEVEN_PLANETS, PlanetBody.RAHU, PlanetBody.KETU)
    }
    p_in_own = rashis[primary] == sign
    c_in_own = rashis[co_lord] == sign
    if p_in_own != c_in_own:
        # Jaimini rule: co-lord situated outside the sign acts as the active lord.
        return co_lord if p_in_own else primary

    def score(body: PlanetBody) -> tuple[int, int, int, float]:
        r = rashis[body]
        conjoined = sum(1 for other, other_r in rashis.items() if other != body and other_r == r)
        dignity = _is_exalted_or_own(body, r)
        mod = _MODALITY_STRENGTH[rashi_modality(r)]
        raw_deg = degree_in_sign(planet_longitudes[body])
        eff_deg = (30.0 - raw_deg) if body in (PlanetBody.RAHU, PlanetBody.KETU) else raw_deg
        return (conjoined, dignity, mod, eff_deg)

    return primary if score(primary) >= score(co_lord) else co_lord


def calculate_arudha_padas(
    lagna_rashi: Rashi,
    planet_longitudes: dict[PlanetBody, float],
    *,
    dual_lord_rule: DualLordRule,
    exception_rule: ArudhaExceptionRule,
) -> ArudhaPadasResult:
    """Compute Arudha Padas A1 (AL) through A12 (UL) with 1st/7th exceptions."""
    padas: dict[int, ArudhaPadaInfo] = {}
    for h in range(1, 13):
        base_idx = (int(lagna_rashi) - 1 + h - 1) % 12
        base_rashi = Rashi(base_idx + 1)
        lord = resolve_jaimini_sign_lord(
            base_rashi,
            planet_longitudes,
            dual_lord_rule=dual_lord_rule,
        )
        lord_rashi = rashi_from_longitude(planet_longitudes[lord])
        lord_idx = int(lord_rashi) - 1

        dist = (lord_idx - base_idx) % 12
        raw_idx = (lord_idx + dist) % 12
        rel_from_base = (raw_idx - base_idx) % 12

        exception_applied = rel_from_base in (0, 6)
        if exception_applied:
            if exception_rule == ArudhaExceptionRule.TENTH_FROM_BASE:
                final_idx = (base_idx + 9) % 12
            else:
                final_idx = (raw_idx + 9) % 12
        else:
            final_idx = raw_idx

        code = "AL" if h == 1 else ("UL" if h == 12 else f"A{h}")
        padas[h] = ArudhaPadaInfo(
            house_number=h,
            code=code,
            base_rashi=base_rashi,
            lord_used=lord,
            lord_rashi=lord_rashi,
            raw_rashi=Rashi(raw_idx + 1),
            pada_rashi=Rashi(final_idx + 1),
            exception_applied=exception_applied,
        )

    return ArudhaPadasResult(
        dual_lord_rule=dual_lord_rule,
        exception_rule=exception_rule,
        padas=padas,
        arudha_lagna=padas[1],
        upapada_lagna=padas[12],
    )
