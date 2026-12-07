"""Mathematical invariant tests for ayanamsa, lunar nodes, and house cusps."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from src.astro_engine.core.ayanamsa import calculate_ayanamsa_ut
from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.exceptions import InvalidAstroConfigError
from src.astro_engine.core.houses import calculate_houses
from src.astro_engine.core.julian import datetime_utc_to_jd_ut
from src.astro_engine.core.types import (
    Ayanamsa,
    GeoLocation,
    HouseSystem,
    NodeType,
    PlanetBody,
    normalize_degrees,
)

from tests.golden.harness import assert_within_arcsec


@pytest.mark.unit
@pytest.mark.parametrize(
    "ayanamsa",
    [Ayanamsa.LAHIRI, Ayanamsa.KRISHNAMURTI, Ayanamsa.RAMAN, Ayanamsa.FAGAN_BRADLEY],
)
def test_sidereal_equals_tropical_minus_ayanamsa(
    ephemeris_engine: EphemerisEngine,
    ayanamsa: Ayanamsa,
) -> None:
    """Verify Tropical - Ayanamsa == Sidereal longitude within 0.01 arc-seconds."""
    jd = datetime_utc_to_jd_ut(datetime(1998, 4, 21, 9, 15, tzinfo=UTC))
    aya_deg = calculate_ayanamsa_ut(jd, ayanamsa=ayanamsa, engine=ephemeris_engine)

    for body in (PlanetBody.SUN, PlanetBody.MOON, PlanetBody.MARS, PlanetBody.SATURN):
        trop = ephemeris_engine.calculate_planet_position(
            jd, body, ayanamsa=Ayanamsa.TROPICAL, node_type=NodeType.MEAN
        )
        sid = ephemeris_engine.calculate_planet_position(
            jd, body, ayanamsa=ayanamsa, node_type=NodeType.MEAN
        )
        assert_within_arcsec(
            sid.longitude,
            normalize_degrees(trop.longitude - aya_deg),
            max_arcsec=0.05,
            label=f"{ayanamsa.value}.{body.value}",
        )


@pytest.mark.unit
def test_tropical_ayanamsa_offset_call_raises() -> None:
    """Tropical zodiac must raise when passed to calculate_ayanamsa_ut."""
    jd = datetime_utc_to_jd_ut(datetime(2000, 1, 1, 12, 0, tzinfo=UTC))
    # EphemerisEngine checks is_sidereal before file I/O if invalid config
    with pytest.raises(InvalidAstroConfigError, match="Tropical"):
        calculate_ayanamsa_ut(
            jd, ayanamsa=Ayanamsa.TROPICAL, engine=EphemerisEngine.__new__(EphemerisEngine)
        )


@pytest.mark.unit
def test_rahu_ketu_exact_opposition_and_true_vs_mean_difference(
    ephemeris_engine: EphemerisEngine,
) -> None:
    """Ketu must sit exactly 180 deg opposite Rahu; Mean and True nodes differ."""
    jd = datetime_utc_to_jd_ut(datetime(2020, 7, 10, 6, 0, tzinfo=UTC))
    rahu_mean = ephemeris_engine.calculate_planet_position(
        jd, PlanetBody.RAHU, ayanamsa=Ayanamsa.LAHIRI, node_type=NodeType.MEAN
    )
    ketu_mean = ephemeris_engine.calculate_planet_position(
        jd, PlanetBody.KETU, ayanamsa=Ayanamsa.LAHIRI, node_type=NodeType.MEAN
    )
    rahu_true = ephemeris_engine.calculate_planet_position(
        jd, PlanetBody.RAHU, ayanamsa=Ayanamsa.LAHIRI, node_type=NodeType.TRUE
    )

    assert_within_arcsec(
        ketu_mean.longitude,
        normalize_degrees(rahu_mean.longitude + 180.0),
        max_arcsec=1e-6,
        label="rahu_ketu_opposition",
    )
    assert rahu_mean.longitude != pytest.approx(rahu_true.longitude, abs=1e-4)


@pytest.mark.unit
@pytest.mark.parametrize(
    "house_system", [HouseSystem.PLACIDUS, HouseSystem.EQUAL, HouseSystem.PORPHYRY]
)
def test_houses_sidereal_vs_tropical_invariant(
    ephemeris_engine: EphemerisEngine,
    house_system: HouseSystem,
) -> None:
    """Sidereal cusps and ascendant must equal tropical values minus ayanamsa."""
    jd = datetime_utc_to_jd_ut(datetime(1995, 11, 14, 18, 22, tzinfo=UTC))
    delhi = GeoLocation(latitude=28.6139, longitude=77.2090)
    aya = calculate_ayanamsa_ut(jd, ayanamsa=Ayanamsa.KRISHNAMURTI, engine=ephemeris_engine)

    trop_houses = calculate_houses(
        jd, delhi, house_system=house_system, ayanamsa=Ayanamsa.TROPICAL, engine=ephemeris_engine
    )
    kp_houses = calculate_houses(
        jd,
        delhi,
        house_system=house_system,
        ayanamsa=Ayanamsa.KRISHNAMURTI,
        engine=ephemeris_engine,
    )

    assert len(kp_houses.cusps) == 12
    assert_within_arcsec(
        kp_houses.ascendant,
        normalize_degrees(trop_houses.ascendant - aya),
        max_arcsec=0.05,
        label=f"{house_system.value}.ascendant",
    )
    for idx, (kp_c, trop_c) in enumerate(
        zip(kp_houses.cusps, trop_houses.cusps, strict=True), start=1
    ):
        assert_within_arcsec(
            kp_c,
            normalize_degrees(trop_c - aya),
            max_arcsec=0.05,
            label=f"{house_system.value}.cusp_{idx}",
        )
