"""Tests for canonical snapshot versioning keys."""

from __future__ import annotations

import pytest
from src.astro_engine.core.exceptions import InvalidAstroConfigError
from src.astro_engine.core.types import Ayanamsa, HouseSystem, NodeType
from src.astro_engine.core.versioning import ENGINE_VERSION, build_snapshot_version_key


@pytest.mark.unit
def test_snapshot_version_key_determinism_and_uniqueness() -> None:
    """Canonical key and tuple must deterministically capture all 5 versioning dimensions."""
    key_a = build_snapshot_version_key(
        profile_id="prof_123",
        ayanamsa=Ayanamsa.LAHIRI,
        house_system=HouseSystem.WHOLE_SIGN,
        node_type=NodeType.MEAN,
    )
    key_b = build_snapshot_version_key(
        profile_id="prof_123",
        ayanamsa=Ayanamsa.LAHIRI,
        house_system=HouseSystem.WHOLE_SIGN,
        node_type=NodeType.MEAN,
    )
    key_diff_node = build_snapshot_version_key(
        profile_id="prof_123",
        ayanamsa=Ayanamsa.LAHIRI,
        house_system=HouseSystem.WHOLE_SIGN,
        node_type=NodeType.TRUE,
    )

    assert key_a.as_tuple() == (
        "prof_123",
        ENGINE_VERSION,
        "lahiri",
        "whole_sign",
        "mean",
    )
    assert key_a.canonical_key() == key_b.canonical_key()
    assert key_a.cache_digest() == key_b.cache_digest()
    assert key_a.canonical_key() != key_diff_node.canonical_key()
    assert key_a.cache_digest() != key_diff_node.cache_digest()
    assert len(key_a.cache_digest()) == 64


@pytest.mark.unit
@pytest.mark.parametrize("bad_profile_id", ["", "   ", "prof:123", "prof 123", "prof\n123"])
def test_snapshot_version_key_rejects_unsafe_profile_ids(bad_profile_id: str) -> None:
    """Delimiters or whitespace in profile_id must raise InvalidAstroConfigError."""
    with pytest.raises(InvalidAstroConfigError):
        build_snapshot_version_key(
            profile_id=bad_profile_id,
            ayanamsa=Ayanamsa.LAHIRI,
            house_system=HouseSystem.PLACIDUS,
            node_type=NodeType.TRUE,
        )
