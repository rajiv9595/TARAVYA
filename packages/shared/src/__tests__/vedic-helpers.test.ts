import assert from "node:assert/strict";
import { describe, it } from "node:test";
import type {
  VargaChartPayload,
  VedicPlanetStatePayload,
  VimshottariPeriodPayload,
} from "../types/vedic.ts";
import {
  findActiveDashaPath,
  formatCivilMomentWithWeekday,
  formatDms,
  formatUtcWithWeekdayInTimezone,
  formatVaraDisplay,
  getCalendarDateKeyInTimezone,
  getCurrentDateTimeInTimezone,
  getDashaNodeKey,
  getRashiMeta,
  groupPlanetsByNorthHouse,
  groupPlanetsBySouthSign,
  julianDayUtToIsoUtc,
  rashiForNorthHouse,
  verifySavTotal,
} from "../helpers/vedic-helpers.ts";

describe("vedic-helpers", () => {
  it("formats DMS angles cleanly with rounding carry", () => {
    assert.equal(formatDms(0.0), `0°00'00"`);
    assert.equal(formatDms(16.5156944444), `16°30'56"`);
    assert.equal(formatDms(29.99995), `30°00'00"`);
  });

  it("maps North Indian houses and South Indian signs for Pisces D9 Ascendant", () => {
    assert.equal(rashiForNorthHouse(12, 1), 12);
    assert.equal(rashiForNorthHouse(12, 2), 1);
    assert.equal(rashiForNorthHouse(12, 7), 6);
    assert.equal(rashiForNorthHouse(12, 12), 11);
    assert.equal(getRashiMeta(12).sanskrit, "Meena");

    const dummyD9 = {
      division: "D9",
      lagna: {
        division: "D9",
        body: null,
        rashi: 12,
        degree_in_sign: 29.6,
        longitude: 359.6,
        whole_sign_house: 1,
        is_vargottama: false,
        shashtiamsa_deity: null,
      },
      planets: {
        sun: {
          division: "D9",
          body: "sun",
          rashi: 1,
          degree_in_sign: 0.38,
          longitude: 0.38,
          whole_sign_house: 2,
          is_vargottama: false,
          shashtiamsa_deity: null,
        },
        moon: {
          division: "D9",
          body: "moon",
          rashi: 6,
          degree_in_sign: 10.77,
          longitude: 160.77,
          whole_sign_house: 7,
          is_vargottama: false,
          shashtiamsa_deity: null,
        },
        mars: {
          division: "D9",
          body: "mars",
          rashi: 5,
          degree_in_sign: 29.34,
          longitude: 149.34,
          whole_sign_house: 6,
          is_vargottama: false,
          shashtiamsa_deity: null,
        },
        mercury: {
          division: "D9",
          body: "mercury",
          rashi: 8,
          degree_in_sign: 13.56,
          longitude: 223.56,
          whole_sign_house: 9,
          is_vargottama: false,
          shashtiamsa_deity: null,
        },
        jupiter: {
          division: "D9",
          body: "jupiter",
          rashi: 4,
          degree_in_sign: 16.59,
          longitude: 106.59,
          whole_sign_house: 5,
          is_vargottama: false,
          shashtiamsa_deity: null,
        },
        venus: {
          division: "D9",
          body: "venus",
          rashi: 11,
          degree_in_sign: 20.78,
          longitude: 320.78,
          whole_sign_house: 12,
          is_vargottama: false,
          shashtiamsa_deity: null,
        },
        saturn: {
          division: "D9",
          body: "saturn",
          rashi: 7,
          degree_in_sign: 0.57,
          longitude: 180.57,
          whole_sign_house: 8,
          is_vargottama: false,
          shashtiamsa_deity: null,
        },
        rahu: {
          division: "D9",
          body: "rahu",
          rashi: 10,
          degree_in_sign: 20.94,
          longitude: 290.94,
          whole_sign_house: 11,
          is_vargottama: false,
          shashtiamsa_deity: null,
        },
        ketu: {
          division: "D9",
          body: "ketu",
          rashi: 4,
          degree_in_sign: 20.94,
          longitude: 110.94,
          whole_sign_house: 5,
          is_vargottama: false,
          shashtiamsa_deity: null,
        },
      },
    } as unknown as VargaChartPayload;

    const dummyPlanets = {
      mercury: { is_retrograde: true, is_combust: false },
      saturn: { is_retrograde: false, is_combust: true },
    } as unknown as Record<string, VedicPlanetStatePayload>;

    const north = groupPlanetsByNorthHouse(dummyD9, dummyPlanets);
    assert.deepEqual(
      north[5].map((p) => p.label),
      ["Ju", "Ke"],
    );
    assert.equal(north[9][0].label, "Me(R)");
    assert.equal(north[8][0].label, "Sa^");

    const south = groupPlanetsBySouthSign(dummyD9, dummyPlanets);
    assert.deepEqual(
      south[4].map((p) => p.abbr),
      ["Ju", "Ke"],
    );
    assert.deepEqual(
      south[1].map((p) => p.abbr),
      ["Su"],
    );
  });

  it("verifies SAV 337 total and active nested Dasha branch lookup", () => {
    assert.equal(verifySavTotal([26, 39, 26, 32, 23, 24, 30, 23, 24, 25, 36, 29]), 337);

    const tree: VimshottariPeriodPayload[] = [
      {
        level: 1,
        lord: "sun",
        start_jd_ut: 0,
        end_jd_ut: 1,
        start_utc: "2018-01-01T00:00:00Z",
        end_utc: "2024-01-01T00:00:00Z",
        duration_days: 2191,
        sub_periods: [],
      },
      {
        level: 1,
        lord: "moon",
        start_jd_ut: 1,
        end_jd_ut: 2,
        start_utc: "2024-01-01T00:00:00Z",
        end_utc: "2034-01-01T00:00:00Z",
        duration_days: 3652,
        sub_periods: [
          {
            level: 2,
            lord: "mars",
            start_jd_ut: 1,
            end_jd_ut: 1.5,
            start_utc: "2025-01-01T00:00:00Z",
            end_utc: "2028-01-01T00:00:00Z",
            duration_days: 1095,
            sub_periods: [],
          },
        ],
      },
    ];

    const path = findActiveDashaPath(tree, Date.parse("2026-06-01T00:00:00Z"));
    assert.deepEqual(path, [
      getDashaNodeKey(tree[1]),
      getDashaNodeKey(tree[1].sub_periods[0]),
    ]);
  });

  it("formats Panchang dates, weekdays, JD UT sunrise timestamps, and target timezone clocks accurately", () => {
    assert.equal(formatVaraDisplay("somavara"), "Somavara (Monday)");
    assert.equal(formatVaraDisplay("ravivara"), "Ravivara (Sunday)");

    const sunriseIso = julianDayUtToIsoUtc(2461381.536471233);
    assert.equal(getCalendarDateKeyInTimezone(sunriseIso, "Asia/Kolkata"), "2026-12-07");
    assert.match(
      formatUtcWithWeekdayInTimezone(sunriseIso, "Asia/Kolkata"),
      /Mon.*07\/12\/2026.*06:22:3/,
    );

    const istNow = getCurrentDateTimeInTimezone(
      "Asia/Kolkata",
      Date.parse("2026-12-06T20:00:00Z"),
    );
    assert.equal(istNow.localDate, "2026-12-07");
    assert.equal(istNow.localTime, "01:30:00");

    assert.equal(
      formatCivilMomentWithWeekday("2026-12-07", "21:31:00"),
      "Mon, 07/12/2026, 21:31:00",
    );
  });
});
