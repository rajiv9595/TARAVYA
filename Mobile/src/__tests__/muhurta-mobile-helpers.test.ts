import assert from "node:assert/strict";
import { describe, it } from "node:test";
import type {
  MuhurtaDailyOverviewPayload,
  MuhurtaWindowPayload,
} from "@taravya/shared/types/muhurta";
import {
  buildPatrikaShareFilename,
  computeMuhurtaPresetToDate,
  extractMobileRedDayDetails,
  filterMuhurtaMobileWindows,
  formatMobileTraditionLabel,
  getMobileAllRedBlockers,
  getMobileLocalizedPatrikaLabels,
  pickBestDefaultMobilePatrikaWindow,
  pickCuratedMobileWindows,
  pickTopMuhurtaMobileWindow,
  validateMuhurtaMobileDateRange,
} from "../lib/muhurta-mobile-helpers.ts";

function makeMobileStubWindow(
  overrides: Partial<MuhurtaWindowPayload> &
    Pick<MuhurtaWindowPayload, "local_date" | "verdict" | "score">,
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
      is_active: true,
      d1_sign: 3,
      d9_sign: 7,
      arc_start_deg: 20,
      arc_end_deg: 23.33,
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
        special_yogas: [],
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
          is_active: true,
          d1_sign: 3,
          d9_sign: 7,
          arc_start_deg: 20,
          arc_end_deg: 23.33,
        },
        pushkara_bhaga: {
          is_active: false,
          exact_deg: null,
          start_utc: null,
          end_utc: null,
        },
        abhijit_overlap: true,
        abhijit_avoided_wednesday: false,
        choghadiya_name: "Amrit",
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

describe("muhurta-mobile-helpers date bounds, filenames & heatmap selectors", () => {
  it("validates 1..60 day Muhurta ranges and preset computation cleanly", () => {
    assert.deepEqual(validateMuhurtaMobileDateRange("2026-05-01", "2026-05-14"), {
      ok: true,
      totalDays: 14,
    });
    assert.equal(validateMuhurtaMobileDateRange("2026-05-15", "2026-05-14").ok, false);
    assert.equal(validateMuhurtaMobileDateRange("2026-05-01", "2026-07-05").ok, false);
    assert.equal(computeMuhurtaPresetToDate("2026-05-01", 7), "2026-05-07");
    assert.equal(computeMuhurtaPresetToDate("2026-05-01", 15), "2026-05-15");
    assert.equal(computeMuhurtaPresetToDate("2026-05-01", 30), "2026-05-30");
  });

  it("sanitizes Patrika PDF cache filenames strictly and filters/ranks windows", () => {
    assert.equal(
      buildPatrikaShareFilename("marriage", "te", "2026-05-14"),
      "taravya-sumuhurtam-patrika-marriage-te-2026-05-14.pdf",
    );
    assert.equal(
      buildPatrikaShareFilename("../bad*event?", "hi", "2026/05/14"),
      "taravya-sumuhurtam-patrika-bad-event-hi-2026-05-14.pdf",
    );

    const w1 = makeMobileStubWindow({ local_date: "2026-05-14", verdict: "caution", score: 62 });
    const w2 = makeMobileStubWindow({
      local_date: "2026-05-15",
      verdict: "most_favourable",
      score: 95,
    });
    const wRed = makeMobileStubWindow({
      local_date: "2026-05-16",
      verdict: "not_considerable",
      score: 10,
      disqualifiers: ["Chandrashtama"],
    });

    assert.equal(pickTopMuhurtaMobileWindow([w1, wRed, w2])?.local_date, "2026-05-15");
    assert.equal(pickTopMuhurtaMobileWindow([wRed]), null);

    const visible = filterMuhurtaMobileWindows([w1, wRed, w2], {
      selectedDate: null,
      verdictFilter: "all",
      showRejected: false,
    });
    assert.equal(visible.length, 2);
    assert.equal(visible[0].verdict, "most_favourable");
  });

  it("extracts red-day disqualifiers and multi-script localized Patrika copy", () => {
    const redDay: MuhurtaDailyOverviewPayload = {
      local_date: "2026-05-16",
      best_verdict: "not_considerable",
      window_count: 0,
      most_favourable_count: 0,
      favourable_count: 0,
      caution_count: 0,
      vara: "mangalavara",
      vara_name: "Tuesday",
      tithi_number: 9,
      tithi_name: "Navami",
      paksha: "krishna",
      nakshatra_number: 18,
      nakshatra_name: "Jyeshtha",
      yoga_name: "Vyatipata",
      karana_name: "Gara",
      macro_flags: ["pitru_paksha"],
      top_reasons: ["Rikta Tithi Navami"],
    };

    const details = extractMobileRedDayDetails(redDay, []);
    assert.deepEqual(details.macroFlags, ["Pitru Paksha"]);
    assert.deepEqual(details.headlineReasons, ["Rikta Tithi Navami"]);
    assert.ok(getMobileAllRedBlockers([redDay]).includes("Pitru Paksha"));

    assert.ok(getMobileLocalizedPatrikaLabels("te").title.includes("ముహూర్త"));
    assert.ok(getMobileLocalizedPatrikaLabels("hi").invocation.includes("श्री"));
    assert.ok(getMobileLocalizedPatrikaLabels("sa").invocation.includes("गणेशाय"));
  });

  it("propagates M6 strictness/griha parameters and summarizes M6 proof badges for mobile", async () => {
    const {
      buildDefaultMuhurtaRequest,
      buildPatrikaPdfRequestFromWindow,
      summarizeM6AuditProofs,
    } = await import("@taravya/shared/helpers/muhurta-helpers");

    const req = buildDefaultMuhurtaRequest({
      event_type: "griha_pravesh",
      from_date: "2026-04-29",
      strictness_mode: "strict_purohita",
      house_entry_type: "jeerna",
      door_facing: "south",
    });
    const win = makeMobileStubWindow({
      local_date: "2026-04-29",
      verdict: "caution",
      score: 65,
      is_abhijit_fallback: true,
    });
    win.scorecard.layer_2_panchanga.kalasha_chakra_count = 7;
    win.scorecard.layer_2_panchanga.kalasha_chakra_ok = false;
    win.scorecard.layer_4_lagna.door_facing_alignment = "mismatch";

    const pdfReq = buildPatrikaPdfRequestFromWindow({ slot: win, searchRequest: req });
    assert.equal(pdfReq.strictness_mode, "strict_purohita");
    assert.equal(pdfReq.door_facing, "south");

    const proofs = summarizeM6AuditProofs(win, {
      strictness_mode: req.strictness_mode,
      door_facing: req.door_facing,
    });
    assert.ok(proofs.some((p) => p.key === "abhijit_fallback" && p.status === "caution"));
    assert.ok(proofs.some((p) => p.key === "kalasha_chakra" && p.status === "rejected"));
    assert.ok(proofs.some((p) => p.key === "door_facing" && p.status === "rejected"));
  });

  it("curates top non-overlapping mobile timings, provides serene Uttama/Shubha seals, and propagates M7B methodology_id", async () => {
    const {
      buildDefaultMuhurtaRequest,
      buildPatrikaPdfRequestFromWindow,
    } = await import("@taravya/shared/helpers/muhurta-helpers");

    const w1a = makeMobileStubWindow({
      local_date: "2026-05-01",
      start_utc: "2026-05-01T02:00:00Z",
      verdict: "most_favourable",
      priest_tier: "uttama",
      score: 91,
    });
    const w1b = makeMobileStubWindow({
      local_date: "2026-05-01",
      start_utc: "2026-05-01T04:00:00Z",
      verdict: "favourable",
      priest_tier: "shubha",
      score: 84,
    });
    const w1c = makeMobileStubWindow({
      local_date: "2026-05-01",
      start_utc: "2026-05-01T06:00:00Z",
      verdict: "favourable",
      priest_tier: "shubha",
      score: 79,
    });
    const w2 = makeMobileStubWindow({
      local_date: "2026-05-02",
      start_utc: "2026-05-02T03:00:00Z",
      verdict: "most_favourable",
      priest_tier: "uttama",
      score: 89,
    });

    const curated = pickCuratedMobileWindows({
      windows: [w1a, w1b, w1c, w2],
      curated_windows: [],
    });
    assert.equal(curated.length, 3);
    assert.equal(curated[0].local_date, "2026-05-01");
    assert.equal(curated[1].local_date, "2026-05-02");
    assert.equal(curated[2].local_date, "2026-05-01");

    assert.equal(
      pickBestDefaultMobilePatrikaWindow({
        mode: "check_date",
        date_verdict: "avoid_date",
        windows: [],
        curated_windows: [],
      }),
      null,
    );
    assert.equal(
      pickBestDefaultMobilePatrikaWindow({
        mode: "find_best",
        windows: [w1a, w2],
        curated_windows: [w2],
      })?.local_date,
      "2026-05-02",
    );

    assert.equal(
      formatMobileTraditionLabel("telugu_amanta_purohita_v1"),
      "Telugu Amanta Purohita (Default)",
    );
    assert.equal(
      formatMobileTraditionLabel("telugu_amanta_conservative_v1"),
      "Conservative Telugu Family Custom",
    );

    for (const script of ["en", "te", "hi", "sa"] as const) {
      const labels = getMobileLocalizedPatrikaLabels(script);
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
    const pdfReq = buildPatrikaPdfRequestFromWindow({ slot: w2, searchRequest: req });
    assert.equal(pdfReq.methodology_id, "telugu_amanta_conservative_v1");
  });
});
