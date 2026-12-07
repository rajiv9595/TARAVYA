import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  buildKpHouseSignOverrides,
  computeHouseMidpointLongitude,
  extractKpCuspsOwned,
  findActiveCharaDashaKey,
  getCharaDashaKey,
  longitudeToSvgAngleDeg,
  polarToCartesian,
  spreadAngularLabels,
} from "../multi-system-helpers.ts";
import type { CharaDashaPeriodPayload, KPCuspPayload } from "../../types/multi-system.ts";

describe("multi-system-helpers", () => {
  it("anchors Western Ascendant at 9 o'clock and progresses counter-clockwise", () => {
    const asc = 63.89;
    const ascAngle = longitudeToSvgAngleDeg(asc, asc);
    const ascPoint = polarToCartesian(250, 250, 100, ascAngle);
    assert.equal(Math.round(ascPoint.x), 150);
    assert.equal(Math.round(ascPoint.y), 250);

    // +90 deg past Ascendant (approx IC) lands at 6 o'clock bottom (x=250, y=350)
    const icPoint = polarToCartesian(250, 250, 100, longitudeToSvgAngleDeg(asc + 90, asc));
    assert.equal(Math.round(icPoint.x), 250);
    assert.equal(Math.round(icPoint.y), 350);

    // +180 deg (Descendant) lands at 3 o'clock right (x=350, y=250)
    const descPoint = polarToCartesian(250, 250, 100, longitudeToSvgAngleDeg(asc + 180, asc));
    assert.equal(Math.round(descPoint.x), 350);
    assert.equal(Math.round(descPoint.y), 250);

    // Wrap-around house midpoint across 350..20 deg equals 5 deg
    assert.equal(computeHouseMidpointLongitude(350, 20), 5);
  });

  it("resolves tight angular clusters and 359/1 degree wraparound without collisions", () => {
    const resolved = spreadAngularLabels(
      [
        { id: "a", longitude: 358 },
        { id: "b", longitude: 2 },
        { id: "mercury", longitude: 128.78 },
        { id: "saturn", longitude: 124.0 },
      ],
      11,
    );

    const byId = new Map(resolved.map((r) => [r.id, r]));
    const sepAB = Math.abs(((byId.get("b")!.displayLongitude - byId.get("a")!.displayLongitude + 540) % 360) - 180);
    const sepMS = Math.abs(((byId.get("mercury")!.displayLongitude - byId.get("saturn")!.displayLongitude + 540) % 360) - 180);
    assert.ok(sepAB >= 10.9, `expected >=11 deg wraparound separation, got ${sepAB}`);
    assert.ok(sepMS >= 10.9, `expected >=11 deg Leo cluster separation, got ${sepMS}`);
  });

  it("projects KP cusp ownership and preserves intercepted Placidus signs", () => {
    const mkCusp = (house: number, rashi: number, lord: KPCuspPayload["lords"]["sign_lord"]): KPCuspPayload => ({
      house_number: house,
      longitude: (rashi - 1) * 30 + 5,
      lords: {
        longitude: (rashi - 1) * 30 + 5,
        division_249_number: 1,
        rashi,
        sign_lord: lord,
        nakshatra: {
          number: 1,
          name: "Ashwini",
          lord: "ketu",
          gana: "deva",
          nadi: "adi",
          yoni_animal: "Horse",
          yoni_gender: "M",
        },
        star_lord: "ketu",
        sub_lord: "venus",
        sub_sub_lord: "sun",
        division_start_deg: 0,
        division_end_deg: 1,
      },
    });

    const cusps: KPCuspPayload[] = [
      mkCusp(1, 2, "venus"),
      mkCusp(2, 3, "mercury"),
      mkCusp(3, 4, "moon"),
      mkCusp(4, 4, "moon"),
      mkCusp(5, 6, "mercury"),
      mkCusp(6, 7, "venus"),
    ];

    const owned = extractKpCuspsOwned(cusps);
    assert.deepEqual(owned.venus, [1, 6]);
    assert.deepEqual(owned.moon, [3, 4]);
    assert.deepEqual(owned.mercury, [2, 5]);

    const overrides = buildKpHouseSignOverrides(cusps);
    assert.equal(overrides[3], 4);
    assert.equal(overrides[4], 4);
    assert.equal(overrides[5], 6);
  });

  it("identifies the active Jaimini Chara Dasha Mahadasha cleanly", () => {
    const mahadashas: CharaDashaPeriodPayload[] = [
      {
        level: 1,
        rashi: 2,
        lord_used: "venus",
        duration_years: 4,
        start_jd_ut: 0,
        end_jd_ut: 0,
        start_utc: "2005-08-16T00:00:00+00:00",
        end_utc: "2009-08-16T00:00:00+00:00",
        sub_periods: [],
      },
      {
        level: 1,
        rashi: 3,
        lord_used: "mercury",
        duration_years: 9,
        start_jd_ut: 0,
        end_jd_ut: 0,
        start_utc: "2009-08-16T00:00:00+00:00",
        end_utc: "2030-08-16T00:00:00+00:00",
        sub_periods: [],
      },
    ];

    const key = findActiveCharaDashaKey(mahadashas, Date.parse("2026-12-07T00:00:00Z"));
    assert.equal(key, getCharaDashaKey(mahadashas[1]));
  });
});
