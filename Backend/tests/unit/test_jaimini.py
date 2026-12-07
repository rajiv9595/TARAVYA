"""Unit tests for Jaimini Chara Karakas, Arudha Padas, Rashi Drishti, Argala, and Chara Dasha."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from src.astro_engine.core.julian import datetime_utc_to_jd_ut
from src.astro_engine.core.types import PlanetBody
from src.astro_engine.jaimini.aspects import (
    calculate_argala,
    has_rashi_drishti,
    rashi_drishti_targets,
)
from src.astro_engine.jaimini.config import (
    ArudhaExceptionRule,
    CharaDashaRule,
    CharaKarakaScheme,
    DualLordRule,
)
from src.astro_engine.jaimini.dashas import calculate_chara_dasha
from src.astro_engine.jaimini.karakas import CharaKarakaRole, calculate_chara_karakas
from src.astro_engine.jaimini.padas import calculate_arudha_padas
from src.astro_engine.vedic.config import DashaYearLength
from src.astro_engine.vedic.constants import Rashi


@pytest.mark.unit
def test_chara_karakas_7_vs_8_with_rahu_inversion_and_karakamsha() -> None:
    """7 vs 8 Chara Karaka ranking orders descending degree-in-sign and inverts Rahu (30 - deg)."""
    # Sun=28 deg, Moon=25, Mars=20, Mercury=15, Jupiter=12, Venus=8, Saturn=4, Rahu=1.0 (30-1=29 -> AK in 8-karaka!)
    longs = {
        PlanetBody.SUN: 28.0,  # Aries 28 -> D9 Sagittarius
        PlanetBody.MOON: 55.0,  # Taurus 25
        PlanetBody.MARS: 80.0,  # Gemini 20
        PlanetBody.MERCURY: 105.0,  # Cancer 15
        PlanetBody.JUPITER: 132.0,  # Leo 12
        PlanetBody.VENUS: 158.0,  # Virgo 8
        PlanetBody.SATURN: 184.0,  # Libra 4
        PlanetBody.RAHU: 1.0,  # Aries 1 -> 30-1=29 deg -> D9 Aries
        PlanetBody.KETU: 181.0,
    }

    k7 = calculate_chara_karakas(longs, scheme=CharaKarakaScheme.SEVEN_KARAKA)
    assert len(k7.entries) == 7
    assert k7.atmakaraka == PlanetBody.SUN
    assert k7.by_role[CharaKarakaRole.DK].body == PlanetBody.SATURN
    assert CharaKarakaRole.PIK not in k7.by_role
    assert (
        k7.karakamsha_rashi == Rashi.SAGITTARIUS
    )  # 28 deg Aries falls in 9th Navamsa = Sagittarius

    k8 = calculate_chara_karakas(longs, scheme=CharaKarakaScheme.EIGHT_KARAKA_WITH_RAHU)
    assert len(k8.entries) == 8
    assert k8.atmakaraka == PlanetBody.RAHU
    assert k8.by_role[CharaKarakaRole.AK].effective_degree == pytest.approx(29.0)
    assert k8.by_role[CharaKarakaRole.AMK].body == PlanetBody.SUN
    assert CharaKarakaRole.PIK in k8.by_role
    assert k8.karakamsha_rashi == Rashi.ARIES


@pytest.mark.unit
def test_arudha_padas_1st_7th_exception_resolves_to_10th_from_base() -> None:
    """Whenever raw Pada falls in 1st or 7th from base sign, final Pada resolves to 10th from base."""
    # Lagna = Aries (1).
    # H1 (Aries) lord Mars in Aries (1st from H1) -> raw = Aries (1st) -> exception -> Capricorn (10th from Aries).
    # H2 (Taurus) lord Venus in Leo (4th from Taurus) -> raw = Scorpio (7th from Taurus) -> exception -> Aquarius (10th from Taurus).
    # H3 (Gemini) lord Mercury in Leo (3rd from Gemini) -> raw = Libra (5th from Gemini) -> no exception -> Libra.
    longs = {
        PlanetBody.SUN: 10.0,
        PlanetBody.MOON: 40.0,
        PlanetBody.MARS: 15.0,  # Aries
        PlanetBody.MERCURY: 130.0,  # Leo
        PlanetBody.JUPITER: 250.0,
        PlanetBody.VENUS: 140.0,  # Leo (4th from Taurus)
        PlanetBody.SATURN: 310.0,
        PlanetBody.RAHU: 200.0,
        PlanetBody.KETU: 20.0,
    }
    res = calculate_arudha_padas(
        Rashi.ARIES,
        longs,
        dual_lord_rule=DualLordRule.JAIMINI_SUTRA_STRONGER,
        exception_rule=ArudhaExceptionRule.TENTH_FROM_BASE,
    )
    assert res.arudha_lagna.raw_rashi == Rashi.ARIES
    assert res.arudha_lagna.exception_applied is True
    assert res.arudha_lagna.pada_rashi == Rashi.CAPRICORN

    assert res.padas[2].raw_rashi == Rashi.SCORPIO  # 7th from Taurus
    assert res.padas[2].exception_applied is True
    assert res.padas[2].pada_rashi == Rashi.AQUARIUS  # 10th from Taurus

    assert res.padas[3].exception_applied is False
    assert res.padas[3].pada_rashi == Rashi.LIBRA


@pytest.mark.unit
def test_jaimini_rashi_drishti_and_argala() -> None:
    """Verify Rashi Drishti rules (adjacent fixed/movable excluded) and Argala/Virodhargala."""
    # Aries (Movable) aspects Fixed signs Leo (5), Scorpio (8), Aquarius (11) — NOT adjacent Taurus (2).
    assert set(rashi_drishti_targets(Rashi.ARIES)) == {Rashi.LEO, Rashi.SCORPIO, Rashi.AQUARIUS}
    assert has_rashi_drishti(Rashi.ARIES, Rashi.TAURUS) is False
    # Taurus (Fixed) aspects Movable signs Cancer, Libra, Capricorn — NOT adjacent Aries.
    assert set(rashi_drishti_targets(Rashi.TAURUS)) == {Rashi.CANCER, Rashi.LIBRA, Rashi.CAPRICORN}
    # Gemini (Dual) aspects Virgo, Sagittarius, Pisces.
    assert set(rashi_drishti_targets(Rashi.GEMINI)) == {
        Rashi.VIRGO,
        Rashi.SAGITTARIUS,
        Rashi.PISCES,
    }

    rashis = {
        PlanetBody.SUN: Rashi.TAURUS,  # 2nd from Aries -> Argala
        PlanetBody.MOON: Rashi.CANCER,  # 4th from Aries -> Argala
        PlanetBody.MARS: Rashi.CAPRICORN,  # 10th from Aries -> Virodhargala against 4th!
        PlanetBody.MERCURY: Rashi.CAPRICORN,
        PlanetBody.JUPITER: Rashi.SAGITTARIUS,
        PlanetBody.VENUS: Rashi.GEMINI,
        PlanetBody.SATURN: Rashi.LEO,
        PlanetBody.RAHU: Rashi.AQUARIUS,
        PlanetBody.KETU: Rashi.VIRGO,
    }
    argala = {a.argala_house: a for a in calculate_argala(Rashi.ARIES, rashis)}
    assert argala[2].is_active is True and argala[2].is_obstructed is False
    assert argala[4].is_active is False and argala[4].is_obstructed is True


@pytest.mark.unit
def test_chara_dasha_kn_rao_vs_jaimini_sutra_dual_lords() -> None:
    """Verify Chara Dasha forward/backward counting and KN_RAO vs JAIMINI_SUTRA durations."""
    birth_jd = datetime_utc_to_jd_ut(datetime(2000, 1, 1, 12, 0, tzinfo=UTC))
    # Aries Lagna (forward counting). Mars in Cancer (debilitated, 4th -> count=3).
    # Ketu in Scorpio with Jupiter+Venus (more conjoined planets than Mars -> Ketu stronger for Scorpio under JAIMINI_SUTRA).
    longs = {
        PlanetBody.SUN: 255.0,
        PlanetBody.MOON: 200.0,
        PlanetBody.MARS: 100.0,  # Cancer (debilitated)
        PlanetBody.MERCURY: 250.0,
        PlanetBody.JUPITER: 220.0,  # Scorpio
        PlanetBody.VENUS: 225.0,  # Scorpio
        PlanetBody.SATURN: 15.0,
        PlanetBody.RAHU: 45.0,
        PlanetBody.KETU: 228.0,  # Scorpio (in own sign!)
    }
    kn = calculate_chara_dasha(
        birth_jd,
        Rashi.ARIES,
        longs,
        rule=CharaDashaRule.KN_RAO,
        year_length=DashaYearLength.GREGORIAN_365_2425,
    )
    js = calculate_chara_dasha(
        birth_jd,
        Rashi.ARIES,
        longs,
        rule=CharaDashaRule.JAIMINI_SUTRA,
        year_length=DashaYearLength.GREGORIAN_365_2425,
    )

    assert kn.is_forward_from_lagna is True
    assert kn.mahadashas[0].rashi == Rashi.ARIES
    assert kn.mahadashas[0].duration_years == 3.0  # Mars in Cancer = 3 yrs raw
    assert js.mahadashas[0].duration_years == 2.0  # Debilitated Mars (-1 adjustment) -> 2 yrs
    assert len(kn.mahadashas[0].sub_periods) == 12
