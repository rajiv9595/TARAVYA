"""Classical Gochar (Phaladeepika) tables, Vedha/Vipareeta Vedha, Kakshya, Tarabala & Sade Sati."""

from __future__ import annotations

from typing import Final

from src.astro_engine.core.types import PlanetBody

# BPHS Ashtakavarga Kakshya lords (8 segments of 3 deg 45 min = 3.75 deg each across a 30 deg sign).
KAKSHYA_ORDER: Final[tuple[str, ...]] = (
    "saturn",
    "jupiter",
    "mars",
    "sun",
    "venus",
    "mercury",
    "moon",
    "lagna",
)

# Phaladeepika / Brihat Samhita Gochar favorable houses from Natal Moon -> obstructing Vedha house.
GOCHAR_FAVORABLE_VEDHA: Final[dict[PlanetBody, dict[int, int]]] = {
    PlanetBody.SUN: {3: 9, 6: 12, 10: 4, 11: 5},
    PlanetBody.MOON: {1: 5, 3: 9, 6: 12, 7: 2, 10: 4, 11: 8},
    PlanetBody.MARS: {3: 12, 6: 9, 11: 5},
    PlanetBody.MERCURY: {2: 5, 4: 3, 6: 9, 8: 1, 10: 8, 11: 12},
    PlanetBody.JUPITER: {2: 12, 5: 4, 7: 3, 9: 10, 11: 8},
    PlanetBody.VENUS: {1: 8, 2: 7, 3: 1, 4: 10, 5: 9, 8: 5, 9: 11, 11: 6, 12: 3},
    PlanetBody.SATURN: {3: 12, 6: 9, 11: 5},
    PlanetBody.RAHU: {3: 12, 6: 9, 11: 5},
    PlanetBody.KETU: {3: 12, 6: 9, 11: 5},
}

# Classical mutual Vedha exemptions (father-son Sun<->Saturn and Moon<->Mercury never cause Vedha).
VEDHA_EXEMPT_PAIRS: Final[frozenset[frozenset[PlanetBody]]] = frozenset(
    {
        frozenset({PlanetBody.SUN, PlanetBody.SATURN}),
        frozenset({PlanetBody.MOON, PlanetBody.MERCURY}),
    }
)

TARA_METADATA: Final[dict[int, tuple[str, bool]]] = {
    1: ("Janma", True),
    2: ("Sampat", True),
    3: ("Vipat", False),
    4: ("Kshema", True),
    5: ("Pratyari", False),
    6: ("Sadhaka", True),
    7: ("Vadha", False),
    8: ("Mitra", True),
    9: ("Ati-Mitra", True),
}


def _build_reverse_vedha_map() -> dict[PlanetBody, dict[int, tuple[int, ...]]]:
    reverse: dict[PlanetBody, dict[int, tuple[int, ...]]] = {}
    for body, pairs in GOCHAR_FAVORABLE_VEDHA.items():
        buckets: dict[int, list[int]] = {}
        for fav_house, vedha_house in pairs.items():
            buckets.setdefault(vedha_house, []).append(fav_house)
        reverse[body] = {vh: tuple(sorted(fhs)) for vh, fhs in buckets.items()}
    return reverse


REVERSE_VEDHA_MAP: Final[dict[PlanetBody, dict[int, tuple[int, ...]]]] = _build_reverse_vedha_map()


def kakshya_from_degree_in_sign(deg_in_sign: float) -> tuple[int, str]:
    """Return 1-based Kakshya slot (1..8) and classical lord key for ``deg_in_sign``."""
    idx = min(max(int(deg_in_sign // 3.75), 0), 7)
    return idx + 1, KAKSHYA_ORDER[idx]


def is_vedha_exempt(body_a: PlanetBody, body_b: PlanetBody) -> bool:
    """Return True if ``body_a`` and ``body_b`` have classical mutual Vedha exemption."""
    return frozenset({body_a, body_b}) in VEDHA_EXEMPT_PAIRS
