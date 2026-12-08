import assert from "node:assert/strict";
import { describe, it } from "node:test";
import type { TransitSnapshotPayload } from "@taravya/shared/types/transits";
import type { VedicPlanetKey, VimshottariPeriodPayload } from "@taravya/shared/types/vedic";
import { VEDIC_PLANET_ORDER } from "@taravya/shared/helpers/vedic-helpers";
import {
  buildTodayCacheKey,
  extractActiveVimshottariTriad,
  shiftIsoDate,
  summarizeGocharHighlights,
} from "../lib/today-helpers.ts";

function buildMockTransitSnapshot(): TransitSnapshotPayload {
  const planets = {} as TransitSnapshotPayload["planets"];
  VEDIC_PLANET_ORDER.forEach((body, idx) => {
    planets[body] = {
      body,
      longitude: idx * 30 + 10,
      speed_longitude: body === "saturn" ? -0.05 : 0.8,
      is_retrograde: body === "saturn" || body === "rahu" || body === "ketu",
      rashi: (idx % 12) + 1,
      degree_in_sign: 10,
      nakshatra: {
        number: 1,
        name: "Ashwini",
        lord: "ketu",
        gana: "deva",
        nadi: "adi",
        yoni_animal: "Horse",
        yoni_gender: "male",
      },
      pada: 2,
      kakshya_number: 4,
      kakshya_lord: "sun",
      house_from_natal_moon: body === "moon" ? 6 : body === "saturn" ? 12 : body === "jupiter" ? 5 : idx + 1,
      house_from_natal_lagna: body === "moon" ? 3 : idx + 1,
      gochar_favorable_from_moon: body === "jupiter" || body === "venus",
      vedha_house: body === "venus" ? 8 : null,
      is_vedha_obstructed: body === "venus",
      vedha_obstructed_by: body === "venus" ? ["mars"] : [],
      is_vipareeta_vedha: false,
      vipareeta_vedha_by: [],
      net_favorable_from_moon: body === "jupiter",
      natal_bav_bindus: 5,
      kakshya_bindu: true,
      natal_sav_bindus: 29,
    };
  });

  return {
    engine_version: "1.4.0",
    ayanamsa: "lahiri",
    node_type: "mean",
    transit_utc: "2026-12-08T12:00:00Z",
    transit_jd_ut: 2461000.0,
    transit_location: { latitude: 28.6139, longitude: 77.209, elevation_m: 0 },
    natal_lagna_rashi: 2,
    natal_moon_rashi: 9,
    planets,
    sade_sati: { is_active: true, phase: "rising_12th", saturn_house_from_moon: 12 },
    dhaiya: { is_active: false, dhaiya_type: "none", saturn_house_from_moon: 12 },
    tarabala: {
      transit_moon_nakshatra: planets.moon.nakshatra,
      natal_moon_nakshatra: planets.moon.nakshatra,
      tara_number: 3,
      tara_name: "Vipat",
      is_favorable: false,
    },
    chandrabala: { house_from_natal_moon: 6, is_ashtama_chandra: false, is_favorable: true },
    vedic_aspects: [],
    western_aspects: [],
  };
}

describe("today-helpers date stepping, cache isolation, and selectors", () => {
  it("rolls across month, year, non-leap Feb 28, and leap Feb 29 boundaries accurately", () => {
    assert.equal(shiftIsoDate("2024-02-28", 1), "2024-02-29");
    assert.equal(shiftIsoDate("2024-02-29", 1), "2024-03-01");
    assert.equal(shiftIsoDate("2025-02-28", 1), "2025-03-01");
    assert.equal(shiftIsoDate("2025-03-01", -1), "2025-02-28");
    assert.equal(shiftIsoDate("2026-12-31", 1), "2027-01-01");
    assert.equal(shiftIsoDate("2027-01-01", -1), "2026-12-31");
    assert.throws(() => shiftIsoDate("2025-02-29", 1), /Invalid ISO calendar date/);
  });

  it("isolates Today cache keys by domain, profile/fallback, ayanamsa, date, and coordinates", () => {
    const base = {
      domain: "panchang" as const,
      profileIdOrFallback: "prof-a",
      ayanamsa: "lahiri" as const,
      localDate: "2026-12-08",
      latitude: 28.61391,
      longitude: 77.20902,
    };

    const keyA = buildTodayCacheKey(base);
    const keyNextDay = buildTodayCacheKey({ ...base, localDate: "2026-12-09" });
    const keyCity = buildTodayCacheKey({ ...base, latitude: 19.076, longitude: 72.8777 });
    const keyProfileB = buildTodayCacheKey({ ...base, profileIdOrFallback: "prof-b" });
    const keyRaman = buildTodayCacheKey({ ...base, ayanamsa: "raman" });
    const keyGochar = buildTodayCacheKey({ ...base, domain: "gochar" });

    assert.equal(new Set([keyA, keyNextDay, keyCity, keyProfileB, keyRaman, keyGochar]).size, 6);
  });

  it("extracts active Mahadasha, Antardasha, and Pratyantardasha triad plus Gochar highlights", () => {
    const mahadashas: VimshottariPeriodPayload[] = [
      {
        level: 1,
        lord: "moon",
        start_jd_ut: 0,
        end_jd_ut: 0,
        start_utc: "2024-10-29T00:00:00Z",
        end_utc: "2034-10-30T00:00:00Z",
        duration_days: 3652,
        sub_periods: [
          {
            level: 2,
            lord: "rahu",
            start_jd_ut: 0,
            end_jd_ut: 0,
            start_utc: "2026-03-31T00:00:00Z",
            end_utc: "2027-09-30T00:00:00Z",
            duration_days: 548,
            sub_periods: [
              {
                level: 3,
                lord: "mercury",
                start_jd_ut: 0,
                end_jd_ut: 0,
                start_utc: "2026-11-28T00:00:00Z",
                end_utc: "2027-02-13T00:00:00Z",
                duration_days: 77,
                sub_periods: [],
              },
            ],
          },
        ],
      },
    ];

    const triad = extractActiveVimshottariTriad(mahadashas, Date.parse("2026-12-08T12:00:00Z"));
    assert.equal(triad.maha?.lord, "moon");
    assert.equal(triad.antar?.lord, "rahu");
    assert.equal(triad.pratyantar?.lord, "mercury");

    const highlights = summarizeGocharHighlights(buildMockTransitSnapshot());
    assert.deepEqual(highlights.favorableBodies, ["jupiter"]);
    assert.deepEqual(highlights.obstructedBodies, ["venus"]);
    assert.deepEqual(highlights.retrogradeBodies, ["saturn" satisfies VedicPlanetKey]);
    assert.equal(highlights.moonHouseFromMoon, 6);
    assert.equal(highlights.saturnHouseFromMoon, 12);
  });
});
