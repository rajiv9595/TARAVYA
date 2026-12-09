import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  computePresetToDate,
  extractDayDisqualificationDetails,
  filterMuhurtaWindows,
  formatTraditionLabel,
  getLocalizedPatrikaLabels,
  getPatrikaScriptFontFamily,
  getPrimaryRedBlockersSummary,
  pickBestDefaultPatrikaWindow,
  pickCuratedWindows,
  pickTopMuhurtaWindow,
  validateMuhurtaDateRange,
} from "../muhurta-ui-helpers.ts";
import type {
  MuhurtaDailyOverviewPayload,
  MuhurtaWindowPayload,
} from "../../types/muhurta.ts";

function makeStubWindow(
  overrides: Partial<MuhurtaWindowPayload> & Pick<MuhurtaWindowPayload, "local_date" | "verdict" | "score">,
): MuhurtaWindowPayload {
  return {
    start_utc: `${overrides.local_date}T04:00:00Z`,
    end_utc: `${overrides.local_date}T05:00:00Z`,
    start_local_iso: `${overrides.local_date}T09:30:00+05:30`,
    end_local_iso: `${overrides.local_date}T10:30:00+05:30`,
    duration_minutes: 60,
    period: "day",
    lagna_rashi: 3,
    lagna_start_deg_in_sign: 2.0,
    lagna_end_deg_in_sign: 14.0,
    d9_lagna_rashi: 10,
    panchaka_rahita: {
      tithi_number: 5,
      weekday_number: 5,
      nakshatra_number: 8,
      lagna_rashi_number: 3,
      total: 21,
      remainder: 3,
      label: "Shuddha",
      is_clean: true,
      is_banned_for_event: false,
    },
    pushkara_navamsha: {
      is_active: false,
      d1_sign: 3,
      d9_sign: null,
      arc_start_deg: null,
      arc_end_deg: null,
    },
    pushkara_bhaga: {
      is_active: false,
      exact_deg: null,
      start_utc: null,
      end_utc: null,
    },
    cautions: [],
    disqualifiers: [],
    boosters: [],
    scorecard: {
      layer_1_macro: {
        amanta_masa: "Vaishakha",
        purnimanta_masa: "Vaishakha",
        sun_rashi: 2,
        is_adhika_masa: false,
        is_kharmas: false,
        is_chaturmas: false,
        is_pitru_paksha: false,
        guru_moudhya: false,
        shukra_moudhya: false,
        guru_sun_distance_deg: 28,
        shukra_sun_distance_deg: 32,
        active_flags: [],
        fatal_reasons: [],
        caution_reasons: [],
      },
      layer_2_panchanga: {
        vara: "guruvara",
        vara_name: "Thursday",
        vara_number: 5,
        tithi_number: 5,
        tithi_name: "Panchami",
        paksha: "shukla",
        tithi_class: "purna",
        nakshatra_number: 8,
        nakshatra_name: "Pushya",
        nakshatra_nature: "kshipra",
        yoga_number: 16,
        yoga_name: "Siddha",
        karana_name: "Bava",
        special_yogas: ["Sarvartha Siddhi Yoga"],
        fatal_reasons: [],
        caution_reasons: [],
      },
      layer_3_compatibility: [],
      layer_4_lagna: {
        lagna_rashi: 3,
        lagna_modality: "dual",
        d9_lagna_rashi: 10,
        eighth_house_planets: [],
        seventh_house_planets: [],
        kendra_benefics: ["jupiter"],
        trikona_benefics: [],
        house_11_count: 1,
        house_12_count: 0,
        panchaka_rahita: {
          tithi_number: 5,
          weekday_number: 5,
          nakshatra_number: 8,
          lagna_rashi_number: 3,
          total: 21,
          remainder: 3,
          label: "Shuddha",
          is_clean: true,
          is_banned_for_event: false,
        },
        fatal_reasons: [],
        caution_reasons: [],
        strength_notes: [],
      },
      layer_5_mahadosha: {
        kartari_dosha: false,
        kuja_ashtama: false,
        bhrigu_shatka: false,
        shad_ashta_chandra: false,
        sagraha_chandra: false,
        moon_gandanta: false,
        lagna_gandanta: false,
        sankranti_overlap: false,
        kunavamsha: false,
        detected_doshas: [],
      },
      layer_6_boosters: {
        pushkara_navamsha: {
          is_active: false,
          d1_sign: 3,
          d9_sign: null,
          arc_start_deg: null,
          arc_end_deg: null,
        },
        pushkara_bhaga: {
          is_active: false,
          exact_deg: null,
          start_utc: null,
          end_utc: null,
        },
        abhijit_overlap: true,
        abhijit_avoided_wednesday: false,
        choghadiya_name: "Shubha",
        choghadiya_quality: "auspicious",
        hora_lord: "jupiter",
        hora_aligned: true,
        booster_labels: [],
      },
    },
    kundli_snapshot: {
      midpoint_utc: `${overrides.local_date}T04:30:00Z`,
      ayanamsa_deg: 24.2,
      d1_lagna_rashi: 3,
      d1_lagna_longitude: 70.0,
      d9_lagna_rashi: 10,
      planets: [],
    },
    ...overrides,
  };
}

describe("muhurta-ui-helpers validation, filtering & script localization", () => {
  it("validates 1..60 day Muhurta spans and computes quick presets cleanly", () => {
    const ok = validateMuhurtaDateRange("2026-05-01", "2026-05-14");
    assert.deepEqual(ok, { ok: true, totalDays: 14 });

    const reversed = validateMuhurtaDateRange("2026-05-20", "2026-05-14");
    assert.equal(reversed.ok, false);

    const tooLong = validateMuhurtaDateRange("2026-05-01", "2026-07-05");
    assert.equal(tooLong.ok, false);

    assert.equal(computePresetToDate("2026-05-01", 7), "2026-05-07");
    assert.equal(computePresetToDate("2026-05-01", 15), "2026-05-15");
    assert.equal(computePresetToDate("2026-05-01", 30), "2026-05-30");
    assert.equal(computePresetToDate("2026-05-01", 999), "2026-06-29");
  });

  it("filters by date/verdict, excludes rejected unless toggled, and picks top valid window", () => {
    const winA = makeStubWindow({ local_date: "2026-05-14", verdict: "favourable", score: 78 });
    const winB = makeStubWindow({ local_date: "2026-05-15", verdict: "most_favourable", score: 94 });
    const winRed = makeStubWindow({
      local_date: "2026-05-16",
      verdict: "not_considerable",
      score: 12,
      disqualifiers: ["Guru Moudhya active"],
    });

    assert.equal(pickTopMuhurtaWindow([winA, winRed, winB])?.local_date, "2026-05-15");
    assert.equal(pickTopMuhurtaWindow([winRed]), null);

    const filteredDefault = filterMuhurtaWindows([winA, winRed, winB], {
      selectedDate: null,
      verdictFilter: "all",
      showRejected: false,
    });
    assert.equal(filteredDefault.length, 2);
    assert.equal(filteredDefault[0].verdict, "most_favourable");

    const filteredWithRed = filterMuhurtaWindows([winA, winRed, winB], {
      selectedDate: "2026-05-16",
      verdictFilter: "all",
      showRejected: true,
    });
    assert.equal(filteredWithRed.length, 1);
    assert.equal(filteredWithRed[0].verdict, "not_considerable");
  });

  it("extracts red-day disqualifiers and resolves offline-safe Unicode font stacks & localized Patrika copy", () => {
    const redDay: MuhurtaDailyOverviewPayload = {
      local_date: "2026-05-16",
      best_verdict: "not_considerable",
      window_count: 0,
      most_favourable_count: 0,
      favourable_count: 0,
      caution_count: 0,
      vara: "shanivara",
      vara_name: "Saturday",
      tithi_number: 4,
      tithi_name: "Chaturthi",
      paksha: "krishna",
      nakshatra_number: 9,
      nakshatra_name: "Ashlesha",
      yoga_name: "Vyaghata",
      karana_name: "Vishti",
      macro_flags: ["guru_moudhya"],
      top_reasons: ["Vishti (Bhadra) Karana active", "Rikta Tithi Chaturthi"],
    };

    const details = extractDayDisqualificationDetails(redDay, []);
    assert.deepEqual(details.macroFlags, ["Guru Moudhya"]);
    assert.equal(details.headlineReasons.length, 2);
    assert.ok(details.panchangaSummary.includes("Ashlesha"));

    const redSummary = getPrimaryRedBlockersSummary([redDay]);
    assert.ok(redSummary.includes("Guru Moudhya"));

    assert.ok(getPatrikaScriptFontFamily("te").includes("Noto Sans Telugu"));
    assert.ok(getPatrikaScriptFontFamily("hi").includes("Noto Sans Devanagari"));
    assert.ok(getLocalizedPatrikaLabels("te").title.includes("ముహూర్త"));
    assert.ok(getLocalizedPatrikaLabels("sa").invocation.includes("गणेशाय"));
  });

  it("propagates M6 options and exposes Abhijit fallback / Griha Pravesh proof helpers", async () => {
    const {
      buildDefaultMuhurtaRequest,
      buildPatrikaPdfRequestFromWindow,
      summarizeM6AuditProofs,
    } = await import("../muhurta-helpers.ts");

    const req = buildDefaultMuhurtaRequest({
      event_type: "griha_pravesh",
      from_date: "2026-04-29",
      strictness_mode: "strict_purohita",
      house_entry_type: "jeerna",
      door_facing: "east",
    });
    const win = makeStubWindow({
      local_date: "2026-04-29",
      verdict: "caution",
      score: 64,
      is_abhijit_fallback: true,
    });
    win.scorecard.layer_2_panchanga.kalasha_chakra_count = 3;
    win.scorecard.layer_2_panchanga.kalasha_chakra_ok = true;
    win.scorecard.layer_4_lagna.door_facing_alignment = "aligned";
    win.scorecard.layer_4_lagna.door_facing_note = "East door aligned with Aries/Leo/Sagittarius Lagna";

    const pdfReq = buildPatrikaPdfRequestFromWindow({ slot: win, searchRequest: req });
    assert.equal(pdfReq.strictness_mode, "strict_purohita");
    assert.equal(pdfReq.house_entry_type, "jeerna");
    assert.equal(pdfReq.door_facing, "east");

    const proofs = summarizeM6AuditProofs(win, {
      strictness_mode: req.strictness_mode,
      house_entry_type: req.house_entry_type,
      door_facing: req.door_facing,
    });
    assert.ok(proofs.some((p) => p.key === "abhijit_fallback"));
    assert.ok(proofs.some((p) => p.key === "kalasha_chakra" && p.status === "good"));
    assert.ok(proofs.some((p) => p.key === "door_facing" && p.status === "good"));
  });

  it("curates top non-overlapping windows, formats tradition labels, and provides serene Uttama/Shubha seals", async () => {
    const {
      buildDefaultMuhurtaRequest,
      buildPatrikaPdfRequestFromWindow,
    } = await import("../muhurta-helpers.ts");

    const wDay1A = makeStubWindow({
      local_date: "2026-05-01",
      start_utc: "2026-05-01T02:00:00Z",
      verdict: "most_favourable",
      priest_tier: "uttama",
      score: 92,
    });
    const wDay1B = makeStubWindow({
      local_date: "2026-05-01",
      start_utc: "2026-05-01T04:00:00Z",
      verdict: "favourable",
      priest_tier: "shubha",
      score: 84,
    });
    const wDay1C = makeStubWindow({
      local_date: "2026-05-01",
      start_utc: "2026-05-01T06:00:00Z",
      verdict: "favourable",
      priest_tier: "shubha",
      score: 80,
    });
    const wDay2 = makeStubWindow({
      local_date: "2026-05-02",
      start_utc: "2026-05-02T03:00:00Z",
      verdict: "most_favourable",
      priest_tier: "uttama",
      score: 90,
    });

    const curated = pickCuratedWindows({
      windows: [wDay1A, wDay1B, wDay1C, wDay2],
      curated_windows: [],
    });
    assert.equal(curated.length, 3);
    assert.equal(curated[0].local_date, "2026-05-01");
    assert.equal(curated[1].local_date, "2026-05-02");

    assert.equal(
      pickBestDefaultPatrikaWindow({
        mode: "check_date",
        date_verdict: "avoid_date",
        windows: [],
        curated_windows: [],
      }),
      null,
    );
    assert.equal(
      pickBestDefaultPatrikaWindow({
        mode: "find_best",
        windows: [wDay1A, wDay2],
        curated_windows: [wDay2],
      })?.local_date,
      "2026-05-02",
    );

    assert.equal(
      formatTraditionLabel("telugu_amanta_purohita_v1"),
      "Telugu Amanta Purohita (Default)",
    );
    assert.equal(
      formatTraditionLabel("telugu_amanta_conservative_v1"),
      "Conservative Telugu Family Custom",
    );

    for (const script of ["en", "te", "hi", "sa"] as const) {
      const labels = getLocalizedPatrikaLabels(script);
      assert.ok(labels.priestSeals.uttama.length > 0);
      assert.ok(labels.priestSeals.shubha.length > 0);
      assert.ok(!labels.priestSeals.shubha.toUpperCase().includes("CAUTION"));
      assert.ok(!labels.priestSeals.shubha.toUpperCase().includes("MADHYAMA"));
    }

    const req = buildDefaultMuhurtaRequest({
      event_type: "marriage",
      mode: "check_date",
      methodology_id: "telugu_amanta_conservative_v1",
      from_date: "2026-05-02",
    });
    const pdfReq = buildPatrikaPdfRequestFromWindow({ slot: wDay2, searchRequest: req });
    assert.equal(pdfReq.methodology_id, "telugu_amanta_conservative_v1");
  });
});
