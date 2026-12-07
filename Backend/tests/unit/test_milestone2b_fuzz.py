"""Deterministic randomized fuzz / property tests for KP, Jaimini, Numerology & Western."""

from __future__ import annotations

import math
import random
from datetime import date, time

import pytest
from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.types import GeoLocation
from src.astro_engine.jaimini.config import (
    ArudhaExceptionRule,
    CharaKarakaScheme,
    DualLordRule,
)
from src.astro_engine.jaimini.karakas import calculate_chara_karakas
from src.astro_engine.jaimini.padas import calculate_arudha_padas
from src.astro_engine.kp.chart import compute_kp_chart
from src.astro_engine.kp.config import KPConfig
from src.astro_engine.kp.sublords import lookup_kp_lords
from src.astro_engine.numerology.calculator import NumerologyConfig, calculate_numerology
from src.astro_engine.vedic.constants import VEDIC_NINE_PLANETS, Rashi, rashi_from_longitude
from src.astro_engine.western.chart import compute_western_chart
from src.astro_engine.western.config import WesternConfig


@pytest.mark.unit
def test_fuzz_kp_249_and_jaimini_properties() -> None:
    """Fuzz 500 random longitudes across KP sub-lords, Chara Karakas, and Arudha Padas."""
    rng = random.Random(20261208)
    for _ in range(500):
        lon = rng.uniform(0.0, 359.999999)
        lords = lookup_kp_lords(lon)
        assert 1 <= lords.division_249_number <= 249
        assert lords.division_start_deg <= lords.longitude < lords.division_end_deg

    for _ in range(100):
        planet_lons = {b: rng.uniform(0.0, 359.999999) for b in VEDIC_NINE_PLANETS}
        k7 = calculate_chara_karakas(planet_lons, scheme=CharaKarakaScheme.SEVEN_KARAKA)
        k8 = calculate_chara_karakas(planet_lons, scheme=CharaKarakaScheme.EIGHT_KARAKA_WITH_RAHU)
        for i in range(len(k7.entries) - 1):
            assert k7.entries[i].effective_degree >= k7.entries[i + 1].effective_degree
        for i in range(len(k8.entries) - 1):
            assert k8.entries[i].effective_degree >= k8.entries[i + 1].effective_degree

        lagna_rashi = rashi_from_longitude(rng.uniform(0.0, 359.999999))
        padas = calculate_arudha_padas(
            lagna_rashi,
            planet_lons,
            dual_lord_rule=DualLordRule.JAIMINI_SUTRA_STRONGER,
            exception_rule=ArudhaExceptionRule.TENTH_FROM_BASE,
        )
        for h, info in padas.padas.items():
            assert Rashi.ARIES <= info.pada_rashi <= Rashi.PISCES
            rel = (int(info.pada_rashi) - int(info.base_rashi)) % 12
            assert rel not in (0, 6), f"Pada {h} violated 1st/7th avoidance: {info}"


@pytest.mark.unit
def test_fuzz_kp_western_and_numerology_across_dates_and_locations(
    ephemeris_engine: EphemerisEngine,
) -> None:
    """Fuzz 25 full KP + Western charts and 50 Numerology inputs ensuring clean invariants."""
    rng = random.Random(31415926)
    cities = (
        (GeoLocation(28.6139, 77.2090), "Asia/Kolkata"),
        (GeoLocation(40.7128, -74.0060), "America/New_York"),
        (GeoLocation(51.5074, -0.1278), "Europe/London"),
        (GeoLocation(-33.8688, 151.2093), "Australia/Sydney"),
    )
    kp_cfg = KPConfig.kp_reference()
    w_cfg = WesternConfig.tropical_reference(include_minor_aspects=True)

    for _ in range(25):
        dt = date(rng.randint(1810, 2390), rng.randint(1, 12), rng.randint(1, 28))
        tm = time(rng.randint(0, 23), rng.randint(0, 59))
        loc, zone = rng.choice(cities)

        kp_ctx = compute_kp_chart(
            local_date=dt,
            local_time=tm,
            location=loc,
            iana_timezone=zone,
            config=kp_cfg,
            engine=ephemeris_engine,
        )
        assert len(kp_ctx.cusps) == 12
        for p in kp_ctx.planets.values():
            assert 1 <= p.house <= 12
            assert 1 <= p.lords.division_249_number <= 249

        w_ctx = compute_western_chart(
            local_date=dt,
            local_time=tm,
            location=loc,
            iana_timezone=zone,
            config=w_cfg,
            engine=ephemeris_engine,
        )
        assert sum(w_ctx.element_counts.values()) == 10
        for asp in w_ctx.aspects:
            assert math.isfinite(asp.orb_deg)
            assert 0.0 <= asp.separation_deg <= 180.0

    for _ in range(50):
        name = "".join(rng.choices("ABCDEFGHIJKLMNOPQRSTUVWXYZ", k=rng.randint(4, 14)))
        dob = date(rng.randint(1950, 2020), rng.randint(1, 12), rng.randint(1, 28))
        target = date(rng.randint(2020, 2040), rng.randint(1, 12), rng.randint(1, 28))
        prof = calculate_numerology(
            name, dob, target_date=target, config=NumerologyConfig.chaldean_reference()
        )
        assert prof.birth_number.reduced in set(range(1, 10)) | {11, 22}
        assert prof.life_path.reduced in set(range(1, 10)) | {11, 22, 33}
        assert prof.expression_number.reduced in set(range(1, 10)) | {11, 22, 33}
