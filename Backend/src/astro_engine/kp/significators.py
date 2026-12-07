"""KP 4-level (A-D) Significators and Rahu/Ketu agent representation engine."""

from __future__ import annotations

from dataclasses import dataclass

from src.astro_engine.core.types import PlanetBody
from src.astro_engine.kp.config import KPNodeAgentRule
from src.astro_engine.kp.cusps import KPCuspInfo, KPPlanetPlacement
from src.astro_engine.vedic.constants import (
    CLASSICAL_SEVEN_PLANETS,
    VEDIC_NINE_PLANETS,
    Rashi,
    circular_distance_deg,
    whole_sign_house,
)


@dataclass(frozen=True, slots=True)
class KPHouseSignificators:
    """4-level KP Significators for a single house (1..12)."""

    house_number: int
    cusp_lord: PlanetBody
    occupants: tuple[PlanetBody, ...]
    level_a: tuple[PlanetBody, ...]  # Planets in star of house occupants
    level_b: tuple[PlanetBody, ...]  # House occupants
    level_c: tuple[PlanetBody, ...]  # Planets in star of house lord
    level_d: tuple[PlanetBody, ...]  # House lord
    all_significators: tuple[
        PlanetBody, ...
    ]  # Deduplicated priority order A -> B -> C -> D + node agency


@dataclass(frozen=True, slots=True)
class KPPlanetSignification:
    """Houses signified by a planet (direct A-D levels + inherited node agency)."""

    body: PlanetBody
    direct_houses: tuple[int, ...]
    agent_for_planets: tuple[PlanetBody, ...]
    combined_houses: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class KPSignificatorTable:
    """Complete KP Significators matrix (both House->Planets and Planet->Houses)."""

    node_agent_rule: KPNodeAgentRule
    by_house: dict[int, KPHouseSignificators]
    by_planet: dict[PlanetBody, KPPlanetSignification]


def _planet_aspects_rashi(aspecter: PlanetBody, asp_rashi: Rashi, target_rashi: Rashi) -> bool:
    dist = whole_sign_house(target_rashi, asp_rashi)
    if dist == 7:
        return True
    if aspecter == PlanetBody.MARS and dist in (4, 8):
        return True
    if aspecter == PlanetBody.JUPITER and dist in (5, 9):
        return True
    return aspecter == PlanetBody.SATURN and dist in (3, 10)


def _resolve_node_agents(
    node: PlanetBody,
    placements: dict[PlanetBody, KPPlanetPlacement],
    *,
    rule: KPNodeAgentRule,
    conjunction_orb_deg: float,
) -> tuple[PlanetBody, ...]:
    """Resolve classical planets represented by Rahu or Ketu in priority order."""
    node_place = placements[node]
    if rule == KPNodeAgentRule.DISPOSITOR_ONLY:
        return (node_place.lords.sign_lord,)

    agents: list[PlanetBody] = []
    # 1. Conjoined planets (within configured orb)
    for body in CLASSICAL_SEVEN_PLANETS:
        if (
            circular_distance_deg(node_place.longitude, placements[body].longitude)
            <= conjunction_orb_deg
        ):
            agents.append(body)

    # 2. Aspecting planets (if ALL_FOUR_LEVELS)
    if rule == KPNodeAgentRule.ALL_FOUR_LEVELS:
        for body in CLASSICAL_SEVEN_PLANETS:
            if body not in agents and _planet_aspects_rashi(
                body, placements[body].lords.rashi, node_place.lords.rashi
            ):
                agents.append(body)

    # 3. Star lord (if classical or distinct)
    star_lord = node_place.lords.star_lord
    if star_lord not in agents and star_lord != node:
        agents.append(star_lord)

    # 4. Sign lord (dispositor)
    sign_lord = node_place.lords.sign_lord
    if sign_lord not in agents:
        agents.append(sign_lord)

    return tuple(agents)


def compute_kp_significators(
    cusps: tuple[KPCuspInfo, ...],
    placements: dict[PlanetBody, KPPlanetPlacement],
    *,
    node_agent_rule: KPNodeAgentRule,
    node_conjunction_orb_deg: float,
) -> KPSignificatorTable:
    """Compute 4-level KP Significators and Rahu/Ketu agent inheritance."""
    node_agents: dict[PlanetBody, tuple[PlanetBody, ...]] = {
        node: _resolve_node_agents(
            node,
            placements,
            rule=node_agent_rule,
            conjunction_orb_deg=node_conjunction_orb_deg,
        )
        for node in (PlanetBody.RAHU, PlanetBody.KETU)
    }

    occupants_by_house: dict[int, tuple[PlanetBody, ...]] = {
        h: tuple(b for b in VEDIC_NINE_PLANETS if placements[b].house == h) for h in range(1, 13)
    }

    direct_houses_for_planet: dict[PlanetBody, set[int]] = {b: set() for b in VEDIC_NINE_PLANETS}
    raw_by_house: dict[
        int,
        tuple[
            PlanetBody,
            tuple[PlanetBody, ...],
            tuple[PlanetBody, ...],
            tuple[PlanetBody, ...],
            tuple[PlanetBody, ...],
            tuple[PlanetBody, ...],
        ],
    ] = {}

    for h in range(1, 13):
        cusp_lord = cusps[h - 1].lords.sign_lord
        occs = occupants_by_house[h]
        occ_set = set(occs)

        level_a = tuple(b for b in VEDIC_NINE_PLANETS if placements[b].lords.star_lord in occ_set)
        level_b = occs
        level_c = tuple(b for b in VEDIC_NINE_PLANETS if placements[b].lords.star_lord == cusp_lord)
        level_d = (cusp_lord,)

        ordered: list[PlanetBody] = []
        for grp in (level_a, level_b, level_c, level_d):
            for b in grp:
                if b not in ordered:
                    ordered.append(b)
                direct_houses_for_planet[b].add(h)

        raw_by_house[h] = (cusp_lord, occs, level_a, level_b, level_c, level_d)

    # Expand node agency cleanly (only 1-hop to classical planets or opposite node's direct houses).
    combined_houses_for_planet: dict[PlanetBody, set[int]] = {
        b: set(direct_houses_for_planet[b]) for b in VEDIC_NINE_PLANETS
    }
    for node, agents in node_agents.items():
        for agent in agents:
            combined_houses_for_planet[node].update(direct_houses_for_planet[agent])

    by_house: dict[int, KPHouseSignificators] = {}
    for h in range(1, 13):
        cusp_lord, occs, la, lb, lc, ld = raw_by_house[h]
        ordered = []
        for grp in (la, lb, lc, ld):
            for b in grp:
                if b not in ordered:
                    ordered.append(b)
        for node in (PlanetBody.RAHU, PlanetBody.KETU):
            if h in combined_houses_for_planet[node] and node not in ordered:
                ordered.append(node)

        by_house[h] = KPHouseSignificators(
            house_number=h,
            cusp_lord=cusp_lord,
            occupants=occs,
            level_a=la,
            level_b=lb,
            level_c=lc,
            level_d=ld,
            all_significators=tuple(ordered),
        )

    by_planet: dict[PlanetBody, KPPlanetSignification] = {
        b: KPPlanetSignification(
            body=b,
            direct_houses=tuple(sorted(direct_houses_for_planet[b])),
            agent_for_planets=node_agents.get(b, ()),
            combined_houses=tuple(sorted(combined_houses_for_planet[b])),
        )
        for b in VEDIC_NINE_PLANETS
    }

    return KPSignificatorTable(
        node_agent_rule=node_agent_rule,
        by_house=by_house,
        by_planet=by_planet,
    )
