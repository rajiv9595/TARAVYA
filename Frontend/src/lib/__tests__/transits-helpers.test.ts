import assert from "node:assert/strict";
import { describe, it } from "node:test";
import type {
  TransitPlanetAssessmentPayload,
  TransitSnapshotPayload,
} from "../../types/transits.ts";
import type { VedicPlanetKey } from "../../types/vedic.ts";
import {
  DEFAULT_TRANSIT_EVENTS_PRESET_DAYS,
  MAX_TRANSIT_EVENTS_SPAN_DAYS,
  addDaysToIsoDate,
  buildDefaultTransitEventsRequest,
  buildDefaultTransitSnapshotRequest,
  buildGocharVargaAdapter,
  formatDurationSeconds,
  formatSiderealLongitudeWithRashi,
  formatTimeWindowInTimezone,
  isMomentInsideWindow,
  validateTransitEventsDateRange,
  zonedWallClockToUtcMs,
} from "../transits-helpers.ts";
import { VEDIC_PLANET_ORDER } from "../vedic-helpers.ts";

function buildMockAssessment(
  body: VedicPlanetKey,
  rashi: number,
  houseMoon: number,
  houseLagna: number,
): TransitPlanetAssessmentPayload {
  return {
    body,
    longitude: (rashi - 1) * 30 + 12.5,
    speed_longitude: body === "rahu" || body === "ketu" ? -0.05 : 0.25,
    is_retrograde: body === "rahu" || body === "ketu" || body === "saturn",
    rashi,
    degree_in_sign: 12.5,
    nakshatra: {
      number: 1,
      name: "Ashwini",
      lord: "ketu",
      gana: "deva",
      nadi: "adi",
      yoni_animal: "Horse",
      yoni_gender: "M",
    },
    pada: 4,
    kakshya_number: 4,
    kakshya_lord: "sun",
    house_from_natal_moon: houseMoon,
    house_from_natal_lagna: houseLagna,
    gochar_favorable_from_moon: true,
    vedha_house: 12,
    is_vedha_obstructed: false,
    vedha_obstructed_by: [],
    is_vipareeta_vedha: false,
    vipareeta_vedha_by: [],
    net_favorable_from_moon: true,
    natal_bav_bindus: body === "rahu" || body === "ketu" ? null : 5,
    kakshya_bindu: body === "rahu" || body === "ketu" ? null : true,
    natal_sav_bindus: 30,
  };
}

describe("transits-helpers", () => {
  it("adapts Gochar snapshot cleanly for From Natal Moon vs From Natal Lagna anchors", () => {
    const planets = {} as Record<VedicPlanetKey, TransitPlanetAssessmentPayload>;
    for (const [idx, body] of VEDIC_PLANET_ORDER.entries()) {
      const rashi = ((idx + 2) % 12) + 1;
      planets[body] = buildMockAssessment(body, rashi, ((idx + 1) % 12) + 1, ((idx + 6) % 12) + 1);
    }

    const mockSnapshot: TransitSnapshotPayload = {
      engine_version: "1.3.0",
      ayanamsa: "lahiri",
      node_type: "mean",
      transit_utc: "2026-04-08T06:00:00+00:00",
      transit_jd_ut: 2461138.75,
      transit_location: { latitude: 16.9341, longitude: 81.9552, elevation_m: 0 },
      natal_lagna_rashi: 2,
      natal_moon_rashi: 9,
      planets,
      sade_sati: { is_active: false, phase: "none", saturn_house_from_moon: 4 },
      dhaiya: { is_active: true, dhaiya_type: "kantaka_4th", saturn_house_from_moon: 4 },
      tarabala: {
        transit_moon_nakshatra: planets.moon.nakshatra,
        natal_moon_nakshatra: planets.moon.nakshatra,
        tara_number: 9,
        tara_name: "Ati-Mitra",
        is_favorable: true,
      },
      chandrabala: { house_from_natal_moon: 1, is_ashtama_chandra: false, is_favorable: true },
      vedic_aspects: [],
      western_aspects: [],
    };

    const moonAdapted = buildGocharVargaAdapter(mockSnapshot, "moon");
    assert.equal(moonAdapted.varga.lagna.rashi, 9);
    assert.equal(
      moonAdapted.varga.planets.jupiter.whole_sign_house,
      mockSnapshot.planets.jupiter.house_from_natal_moon,
    );
    assert.equal(moonAdapted.basePlanets.saturn.is_retrograde, true);

    const lagnaAdapted = buildGocharVargaAdapter(mockSnapshot, "lagna");
    assert.equal(lagnaAdapted.varga.lagna.rashi, 2);
    assert.equal(
      lagnaAdapted.varga.planets.jupiter.whole_sign_house,
      mockSnapshot.planets.jupiter.house_from_natal_lagna,
    );
    assert.equal(lagnaAdapted.varga.planets.jupiter.rashi, mockSnapshot.planets.jupiter.rashi);
  });

  it("enforces the strict <= 730-day date range guard and date presets", () => {
    const end730 = addDaysToIsoDate("2026-01-01", MAX_TRANSIT_EVENTS_SPAN_DAYS);
    const valid730 = validateTransitEventsDateRange("2026-01-01", end730);
    assert.equal(valid730.valid, true);
    assert.equal(valid730.spanDays, 730);
    assert.equal(valid730.error, null);

    const end731 = addDaysToIsoDate("2026-01-01", 731);
    const invalid731 = validateTransitEventsDateRange("2026-01-01", end731);
    assert.equal(invalid731.valid, false);
    assert.equal(invalid731.spanDays, 731);
    assert.match(invalid731.error ?? "", /730 days/);

    const sameDay = validateTransitEventsDateRange("2026-05-01", "2026-05-01");
    assert.equal(sameDay.valid, false);
    assert.match(sameDay.error ?? "", /strictly after/);

    const reversed = validateTransitEventsDateRange("2026-05-10", "2026-05-01");
    assert.equal(reversed.valid, false);

    const defaultEv = buildDefaultTransitEventsRequest("2026-04-08");
    assert.equal(
      defaultEv.end_date,
      addDaysToIsoDate("2026-04-08", DEFAULT_TRANSIT_EVENTS_PRESET_DAYS),
    );
    assert.equal(defaultEv.bodies.length, 9);
    assert.equal(defaultEv.include_rashi_ingress, true);
    assert.equal(defaultEv.include_nakshatra_ingress, true);
    assert.equal(defaultEv.include_retrograde_stations, true);

    const defaultSnap = buildDefaultTransitSnapshotRequest("prof-1");
    assert.equal(defaultSnap.profile_id, "prof-1");
    assert.equal(defaultSnap.ayanamsa, "lahiri");
    assert.equal(defaultSnap.include_western_aspects, true);
  });

  it("formats Almanac durations, midnight-crossing windows, active checks, and longitudes", () => {
    assert.equal(formatDurationSeconds(44253.7), "12h 17m 34s");
    assert.equal(formatDurationSeconds(-5), "—");

    // Same IST date (2026-04-08 04:21:42 -> 05:08:33 IST) omits redundant date repetition
    const sameDayWin = formatTimeWindowInTimezone(
      "2026-04-07T22:51:42Z",
      "2026-04-07T23:38:33Z",
      "Asia/Kolkata",
    );
    assert.equal(sameDayWin, "04:21:42 – 05:08:33");

    // Crossing midnight in IST (2026-04-08 23:40:25 -> 2026-04-09 00:27:12 IST) preserves both dates
    const crossMidnightWin = formatTimeWindowInTimezone(
      "2026-04-08T18:10:25Z",
      "2026-04-08T18:57:12Z",
      "Asia/Kolkata",
    );
    assert.equal(crossMidnightWin, "08/04 23:40:25 – 09/04 00:27:12");

    const inside = Date.parse("2026-04-08T01:00:00Z");
    const boundaryEnd = Date.parse("2026-04-08T01:57:35Z");
    assert.equal(
      isMomentInsideWindow(inside, "2026-04-08T00:25:23Z", "2026-04-08T01:57:35Z"),
      true,
    );
    assert.equal(
      isMomentInsideWindow(boundaryEnd, "2026-04-08T00:25:23Z", "2026-04-08T01:57:35Z"),
      false,
    );

    assert.equal(formatSiderealLongitudeWithRashi(160.0), `Virgo (Kanya) 10°00'00"`);

    const utcMs = zonedWallClockToUtcMs("2026-04-08", "06:30:00", "Asia/Kolkata");
    assert.equal(utcMs, Date.parse("2026-04-08T01:00:00.000Z"));
  });
});
