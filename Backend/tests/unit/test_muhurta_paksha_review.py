"""Published paksha-specific Chandrabala convention, isolated from stricter schools."""

import pytest
from src.astro_engine.muhurta.events import NatalCompatibilityInput
from src.astro_engine.muhurta.layers import evaluate_partner_compatibility
from src.astro_engine.vedic.constants import Rashi
from src.astro_engine.vedic.panchang import Paksha


@pytest.mark.parametrize("paksha,houses", [(Paksha.SHUKLA, {2, 5, 9}), (Paksha.KRISHNA, {4, 12})])
def test_paksha_extension_and_ashtama_ceiling(paksha: Paksha, houses: set[int]) -> None:
    for house in range(1, 13):
        result = evaluate_partner_compatibility(
            natal=NatalCompatibilityInput(natal_moon_longitude=1, natal_lagna_rashi=Rashi(1)),
            muhurta_moon_longitude=(house - 1) * 30 + 1,
            methodology_id="telugu_amanta_purohita_v1",
            paksha=paksha,
        )
        if house == 8:
            assert result.chandrabala_status == "rejected"
        elif house in houses | {1, 3, 6, 7, 10, 11}:
            assert result.chandrabala_status == "good"
        else:
            assert result.chandrabala_status == "caution"


def test_strict_and_legacy_do_not_silently_adopt_extension() -> None:
    natal = NatalCompatibilityInput(natal_moon_longitude=1, natal_lagna_rashi=Rashi(1))
    legacy = evaluate_partner_compatibility(
        natal=natal, muhurta_moon_longitude=91, paksha=Paksha.KRISHNA
    )
    strict = evaluate_partner_compatibility(
        natal=natal,
        muhurta_moon_longitude=91,
        paksha=Paksha.KRISHNA,
        methodology_id="telugu_amanta_purohita_v1",
        strictness_mode="strict_purohita",
    )
    assert legacy.chandrabala_status == "caution"
    assert strict.chandrabala_status == "rejected"
