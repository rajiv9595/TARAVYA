import assert from "node:assert/strict";
import { describe, it } from "node:test";
import type {
  VargaChartPayload,
  VargaPositionPayload,
  VedicPlanetKey,
  VedicPlanetStatePayload,
} from "@taravya/shared/types/vedic";
import { VEDIC_PLANET_ORDER } from "@taravya/shared/helpers/vedic-helpers";
import {
  buildMobileChartCacheKey,
  chunkChartBadges,
  NORTH_HOUSE_GEOMETRY,
  resolveNorthChartHouses,
  resolveSouthChartCells,
  SOUTH_CELL_SIZE,
  SOUTH_ORIGIN,
  SOUTH_SIGN_CELLS,
} from "../lib/chart-helpers.ts";

function buildMockVedicChart(lagnaRashi: number): {
  varga: VargaChartPayload;
  basePlanets: Record<VedicPlanetKey, VedicPlanetStatePayload>;
} {
  const makePos = (
    body: VedicPlanetKey | null,
    rashi: number,
    wholeSignHouse: number,
    isVargottama = false,
  ): VargaPositionPayload => ({
    division: "D1",
    body,
    rashi,
    degree_in_sign: 14.5,
    longitude: (rashi - 1) * 30 + 14.5,
    whole_sign_house: wholeSignHouse,
    is_vargottama: isVargottama,
    shashtiamsa_deity: null,
  });

  const basePlanets = {} as Record<VedicPlanetKey, VedicPlanetStatePayload>;
  const planets = {} as Record<VedicPlanetKey, VargaPositionPayload>;

  for (let i = 0; i < VEDIC_PLANET_ORDER.length; i += 1) {
    const key = VEDIC_PLANET_ORDER[i];
    const house = (i % 12) + 1;
    const rashi = ((lagnaRashi - 1 + house - 1) % 12) + 1;
    planets[key] = makePos(key, rashi, house, key === "jupiter");
    basePlanets[key] = {
      body: key,
      longitude: planets[key].longitude,
      latitude: 0,
      speed_longitude: 1,
      rashi,
      degree_in_sign: 14.5,
      nakshatra: {
        number: 1,
        name: "Ashwini",
        lord: "ketu",
        gana: "deva",
        nadi: "adi",
        yoni_animal: "horse",
        yoni_gender: "male",
      },
      pada: 1,
      nakshatra_elapsed_fraction: 0.25,
      whole_sign_house: house,
      bhava_chalit_house: house,
      motion_state: key === "saturn" ? "retrograde" : "direct",
      is_retrograde: key === "saturn",
      is_combust: key === "mercury",
      sun_distance_deg: null,
      combustion_orb_deg: null,
      war_state: {
        in_war: false,
        opponent: null,
        is_winner: null,
        separation_deg: null,
      },
    };
  }

  return {
    varga: {
      division: "D1",
      lagna: makePos(null, lagnaRashi, 1, false),
      planets,
    },
    basePlanets,
  };
}

describe("Mobile Kundli geometry and profile-scoped cache helpers", () => {
  it("maps all 12 North Indian houses accurately with KP sign overrides support", () => {
    assert.equal(NORTH_HOUSE_GEOMETRY.length, 12);
    const { varga, basePlanets } = buildMockVedicChart(12); // Pisces Lagna

    const resolved = resolveNorthChartHouses(varga, basePlanets);
    assert.equal(resolved.length, 12);
    assert.equal(resolved[0].house, 1);
    assert.equal(resolved[0].signNum, 12);
    assert.equal(resolved[1].house, 2);
    assert.equal(resolved[1].signNum, 1);
    assert.equal(resolved[11].house, 12);
    assert.equal(resolved[11].signNum, 11);

    // Jupiter in house 5 (i=4 -> Aries/Cancer: house 5 from Pisces is Cancer=4) + Vargottama *
    assert.equal(resolved[4].signNum, 4);
    assert.equal(resolved[4].occupants[0]?.label, "Ju*");
    // Saturn in house 7 (i=6 -> retrograde (R))
    assert.equal(resolved[6].occupants[0]?.label, "Sa(R)");
    // Mercury in house 4 (i=3 -> combust ^)
    assert.equal(resolved[3].occupants[0]?.label, "Me^");

    // KP Placidus cusp override preserves custom house sign numbers
    const kpOverridden = resolveNorthChartHouses(varga, basePlanets, { 2: 2, 3: 2 });
    assert.equal(kpOverridden[1].signNum, 2);
    assert.equal(kpOverridden[2].signNum, 2);
  });

  it("maps all 12 South Indian fixed-sign perimeter cells outside central courtyard", () => {
    assert.equal(SOUTH_SIGN_CELLS.length, 12);
    const { varga, basePlanets } = buildMockVedicChart(4); // Cancer Lagna

    const cells = resolveSouthChartCells(varga, basePlanets);
    assert.equal(cells.length, 12);

    // Verify top-left cell is fixed Pisces (12) and no cell overlaps center courtyard (col 1..2, row 1..2)
    assert.equal(cells[0].rashi, 12);
    assert.equal(cells[0].x, SOUTH_ORIGIN);
    assert.equal(cells[0].y, SOUTH_ORIGIN);

    const occupiedCoords = new Set<string>();
    for (const cell of cells) {
      assert.ok(cell.col >= 0 && cell.col <= 3);
      assert.ok(cell.row >= 0 && cell.row <= 3);
      const isCenter =
        (cell.col === 1 || cell.col === 2) && (cell.row === 1 || cell.row === 2);
      assert.equal(isCenter, false);
      occupiedCoords.add(`${cell.col},${cell.row}`);
      assert.equal(cell.cellSize, SOUTH_CELL_SIZE);
    }
    assert.equal(occupiedCoords.size, 12);

    const lagnaCells = cells.filter((c) => c.isLagna);
    assert.equal(lagnaCells.length, 1);
    assert.equal(lagnaCells[0].rashi, 4);
    assert.equal(lagnaCells[0].tickLine.x2, lagnaCells[0].x + 20);
  });

  it("chunks dense planet badges adaptively and isolates cache keys by profile, ayanamsa, system, and variant", () => {
    const sampleBadges = buildMockVedicChart(1);
    const rows = resolveNorthChartHouses(sampleBadges.varga, sampleBadges.basePlanets);
    const denseRow = Array.from({ length: 6 }, () => rows[0].occupants[0]);
    assert.equal(chunkChartBadges(denseRow, 1, true).length, 3);
    assert.equal(chunkChartBadges(denseRow, 2, false).length, 3);
    assert.deepEqual(chunkChartBadges([], 2, false), []);

    const kVedicLahiriP1 = buildMobileChartCacheKey({
      profileId: "prof-1",
      ayanamsa: "lahiri",
      system: "vedic",
    });
    const kVedicKpP1 = buildMobileChartCacheKey({
      profileId: "prof-1",
      ayanamsa: "krishnamurti",
      system: "vedic",
    });
    const kVedicLahiriP2 = buildMobileChartCacheKey({
      profileId: "prof-2",
      ayanamsa: "lahiri",
      system: "vedic",
    });
    const kNumChaldean = buildMobileChartCacheKey({
      profileId: "prof-1",
      ayanamsa: "none",
      system: "numerology",
      subVariant: "2026-12-08",
    });

    assert.notEqual(kVedicLahiriP1, kVedicKpP1);
    assert.notEqual(kVedicLahiriP1, kVedicLahiriP2);
    assert.notEqual(kVedicLahiriP1, kNumChaldean);
  });
});
