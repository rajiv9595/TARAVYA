"""Deterministic randomized boundary fuzz / property tests for Vedic invariants."""

from __future__ import annotations

import math
import random
from datetime import date, time

import pytest
from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.types import Ayanamsa, GeoLocation, HouseSystem, NodeType
from src.astro_engine.vedic.ashtakavarga import calculate_ashtakavarga
from src.astro_engine.vedic.chart import compute_vedic_chart
from src.astro_engine.vedic.config import HoraRule, ShodhanaRule, VedicConfig
from src.astro_engine.vedic.constants import CLASSICAL_SEVEN_PLANETS, Rashi, rashi_from_longitude
from src.astro_engine.vedic.matchmaking import calculate_ashtakoota
from src.astro_engine.vedic.vargas import SHODASHVARGA_DIVISIONS, calculate_varga_sign_and_degree


@pytest.mark.unit
def test_fuzz_randomized_charts_preserve_all_vedic_invariants(
    ephemeris_engine: EphemerisEngine,
) -> None:
    """Fuzz 40 charts across 1805-2395 AD and non-polar coordinates checking invariants."""
    rng = random.Random(20261207)
    # Representative major cities across hemispheres and timezones.
    locations = (
        (GeoLocation(28.6139, 77.2090), "Asia/Kolkata"),
        (GeoLocation(40.7128, -74.0060), "America/New_York"),
        (GeoLocation(51.5074, -0.1278), "Europe/London"),
        (GeoLocation(-33.8688, 151.2093), "Australia/Sydney"),
        (GeoLocation(35.6762, 139.6503), "Asia/Tokyo"),
        (GeoLocation(-23.5505, -46.6333), "America/Sao_Paulo"),
    )
    cfg = VedicConfig.parashari_reference(
        ayanamsa=Ayanamsa.LAHIRI,
        house_system=HouseSystem.WHOLE_SIGN,
        node_type=NodeType.TRUE,
    )

    for _ in range(40):
        year = rng.randint(1805, 2395)
        month = rng.randint(1, 12)
        day = rng.randint(1, 28)
        hour = rng.randint(0, 23)
        minute = rng.randint(0, 59)
        loc, zone = rng.choice(locations)

        ctx = compute_vedic_chart(
            local_date=date(year, month, day),
            local_time=time(hour, minute),
            location=loc,
            iana_timezone=zone,
            config=cfg,
            engine=ephemeris_engine,
            vimshottari_max_level=2,
        )

        # SAV invariant strictly holds on every random chart.
        assert ctx.ashtakavarga.sav_total == 337
        assert sum(ctx.ashtakavarga.sav_by_sign) == 337

        # All 16 Vargas valid.
        assert len(ctx.vargas) == 16
        for chart in ctx.vargas.values():
            assert Rashi.ARIES <= chart.lagna.rashi <= Rashi.PISCES
            for p_pos in chart.planets.values():
                assert 1 <= p_pos.whole_sign_house <= 12
                assert 0.0 <= p_pos.degree_in_sign < 30.0

        # All 7 Shadbala planets finite & positive Virupas.
        for p_bala in ctx.shadbala.planets.values():
            assert math.isfinite(p_bala.total_virupas)
            assert p_bala.total_virupas > 0.0
            assert math.isfinite(p_bala.ishta_phala)
            assert math.isfinite(p_bala.kashta_phala)

        # Vimshottari Mahadashas contiguous without gap or overlap.
        for idx in range(1, 9):
            assert ctx.vimshottari.mahadashas[idx].start_jd_ut == pytest.approx(
                ctx.vimshottari.mahadashas[idx - 1].end_jd_ut, abs=1e-12
            )


@pytest.mark.unit
def test_fuzz_vargas_ashtakavarga_and_ashtakoota_bounds() -> None:
    """Property fuzz 250 random ecliptic longitudes across Vargas, SAV=337, and Ashtakoota."""
    rng = random.Random(99887766)
    for _ in range(250):
        lon_a = rng.uniform(0.0, 359.999999)
        lon_b = rng.uniform(0.0, 359.999999)

        for div in SHODASHVARGA_DIVISIONS:
            rashi, deg, v_lon, _ = calculate_varga_sign_and_degree(
                lon_a, div, hora_rule=HoraRule.PARASHARI
            )
            assert Rashi.ARIES <= rashi <= Rashi.PISCES
            assert 0.0 <= deg < 30.0
            assert 0.0 <= v_lon < 360.0

        koota = calculate_ashtakoota(lon_a, lon_b)
        assert 0.0 <= koota.varna <= 1.0
        assert 0.0 <= koota.vashya <= 2.0
        assert 0.0 <= koota.tara <= 3.0
        assert 0.0 <= koota.yoni <= 4.0
        assert 0.0 <= koota.graha_maitri <= 5.0
        assert 0.0 <= koota.gana <= 6.0
        assert 0.0 <= koota.bhakoot <= 7.0
        assert 0.0 <= koota.nadi <= 8.0
        assert 0.0 <= koota.total_points <= 36.0

        random_rashis = {
            b: rashi_from_longitude(rng.uniform(0.0, 359.999999)) for b in CLASSICAL_SEVEN_PLANETS
        }
        av = calculate_ashtakavarga(
            rashi_from_longitude(lon_a), random_rashis, shodhana_rule=ShodhanaRule.BPHS_STRICT
        )
        assert av.sav_total == 337
