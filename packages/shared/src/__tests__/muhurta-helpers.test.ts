import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  DEFAULT_MUHURTA_SEARCH_DAYS,
  MAX_MUHURTA_SEARCH_DAYS,
  MUHURTA_EVENTS_META,
  MUHURTA_VERDICT_STYLES,
  PATRIKA_SCRIPT_COPY,
  PATRIKA_SCRIPT_OPTIONS,
  PRIEST_TIER_STYLES,
  buildDefaultMuhurtaRequest,
  buildMuhurtaPatrikaPdfPath,
  buildMuhurtaVargaAdapter,
  buildPatrikaPdfRequestFromWindow,
  formatBhadraVasaLabel,
  formatMuhurtaDuration,
  formatMuhurtaLocalTimeRange,
  formatTarabalaParyayaBadge,
  getMuhurtaEventMeta,
  getWindowHighlights,
  resolveWindowPriestTier,
  summarizeBalaTraya,
  summarizeDoshaBhangas,
  summarizeM6AuditProofs,
  type MuhurtaKundliSnapshotPayload,
  type MuhurtaWindowPayload,
} from "../index.ts";

describe("muhurta-helpers contracts & adapters", () => {
  it("registers all 7 classical Sumuhurtam events & 4 Patrika scripts", () => {
    assert.equal(MUHURTA_EVENTS_META.length, 7);
    assert.equal(getMuhurtaEventMeta("marriage").supports_secondary_partner, true);
    assert.equal(getMuhurtaEventMeta("new_vehicle").sanskrit_name, "Vahana Kraya");

    assert.equal(PATRIKA_SCRIPT_OPTIONS.length, 4);
    assert.ok(PATRIKA_SCRIPT_COPY.te.title.includes("ముహూర్త"));
    assert.ok(PATRIKA_SCRIPT_COPY.hi.invocation.includes("श्री"));
    assert.ok(PATRIKA_SCRIPT_COPY.sa.invocation.includes("नमः"));
    assert.equal(MUHURTA_VERDICT_STYLES.most_favourable.shortLabel, "Sumuhurtam");
  });

  it("builds default search request with clamped date span & Patrika request builder", () => {
    const req = buildDefaultMuhurtaRequest({
      event_type: "griha_pravesh",
      profile_id: "profile-1",
      from_date: "2026-05-14",
    });
    assert.equal(req.from_date, "2026-05-14");
    assert.equal(req.to_date, "2026-05-27");
    assert.equal(req.ayanamsa, "lahiri");
    assert.equal(DEFAULT_MUHURTA_SEARCH_DAYS, 14);

    const clamped = buildDefaultMuhurtaRequest({
      from_date: "2026-05-01",
      days: 999,
    });
    assert.equal(clamped.to_date, "2026-06-29");
    assert.equal(MAX_MUHURTA_SEARCH_DAYS, 60);

    const pdfReq = buildPatrikaPdfRequestFromWindow({
      slot: {
        start_utc: "2026-05-14T04:15:00Z",
        end_utc: "2026-05-14T05:30:00Z",
      },
      searchRequest: req,
      script: "te",
      chart_style: "north",
    });
    assert.equal(pdfReq.script, "te");
    assert.equal(pdfReq.chart_style, "north");
    assert.equal(buildMuhurtaPatrikaPdfPath(), "/api/v1/muhurta/patrika-pdf");
    assert.equal(
      buildMuhurtaPatrikaPdfPath("https://api.taravya.in/"),
      "https://api.taravya.in/api/v1/muhurta/patrika-pdf",
    );
  });

  it("formats local time range, duration & adapts Muhurta Kundli snapshot to VargaChartPayload", () => {
    assert.equal(formatMuhurtaDuration(14), "14m");
    assert.equal(formatMuhurtaDuration(75), "1h 15m");
    assert.equal(
      formatMuhurtaLocalTimeRange({
        start_local_iso: "2026-05-14T09:45:00+05:30",
        end_local_iso: "2026-05-14T11:12:00+05:30",
      }),
      "09:45 - 11:12",
    );

    const snapshot: MuhurtaKundliSnapshotPayload = {
      midpoint_utc: "2026-05-14T04:52:30Z",
      ayanamsa_deg: 24.22,
      d1_lagna_rashi: 3,
      d1_lagna_longitude: 74.5,
      d9_lagna_rashi: 11,
      planets: [
        {
          body: "sun",
          rashi: 2,
          whole_sign_house: 12,
          degree_in_sign: 0.25,
          nakshatra_name: "Krittika",
          pada: 2,
          is_retrograde: false,
          is_combust: false,
        },
        {
          body: "jupiter",
          rashi: 3,
          whole_sign_house: 1,
          degree_in_sign: 24.5,
          nakshatra_name: "Punarvasu",
          pada: 2,
          is_retrograde: false,
          is_combust: false,
        },
      ],
    };

    const adapted = buildMuhurtaVargaAdapter(snapshot);
    assert.equal(adapted.varga.division, "D1");
    assert.equal(adapted.varga.lagna.rashi, 3);
    assert.equal(adapted.varga.planets.jupiter.whole_sign_house, 1);
    assert.equal(adapted.varga.planets.sun.rashi, 2);
    assert.equal(adapted.basePlanets.jupiter.nakshatra.name, "Punarvasu");
  });

  it("formats M5 Tarabala Paryaya, Bhadra Vasa, Bala Traya & Dosha Bhanga helpers cleanly", () => {
    const reqGroom = buildDefaultMuhurtaRequest({
      event_type: "marriage",
      primary_partner_role: "groom",
      from_date: "2026-05-14",
    });
    assert.equal(reqGroom.primary_partner_role, "groom");

    const pdfGroom = buildPatrikaPdfRequestFromWindow({
      slot: {
        start_utc: "2026-05-14T04:15:00Z",
        end_utc: "2026-05-14T05:30:00Z",
      },
      searchRequest: reqGroom,
    });
    assert.equal(pdfGroom.primary_partner_role, "groom");

    assert.equal(formatTarabalaParyayaBadge(2), "2nd Paryaya");
    assert.equal(formatBhadraVasaLabel("mrityuloka"), "Mrityuloka Bhadra (Earth - Fatal)");
    assert.deepEqual(
      summarizeBalaTraya({
        guru_bala_partner: "Bride",
        guru_bala_house: 5,
        guru_bala_status: "good",
        surya_bala_partner: "Groom",
        surya_bala_house: 10,
        surya_bala_status: "good",
        chandra_bala_ok: true,
        notes: ["Guru Bala (Bride): H5 (good)", "Surya Bala (Groom): H10 (good)"],
      }),
      ["Guru Bala (Bride): H5 (good)", "Surya Bala (Groom): H10 (good)"],
    );
    assert.deepEqual(
      summarizeDoshaBhangas([
        {
          code: "DB_BENEFIC_LAGNA",
          rule_name: "Benefic in Lagna",
          mitigated_issue: "Non-fatal Panchaka",
          reason: "Jupiter occupies rising Lagna.",
        },
      ]),
      ["Benefic in Lagna: Non-fatal Panchaka"],
    );
  });

  it("propagates M6 strictness/griha options and summarizes M6 Classical proofs cleanly", () => {
    const reqStrict = buildDefaultMuhurtaRequest({
      event_type: "griha_pravesh",
      from_date: "2026-04-29",
      strictness_mode: "strict_purohita",
      house_entry_type: "jeerna",
      door_facing: "north",
    });
    assert.equal(reqStrict.strictness_mode, "strict_purohita");
    assert.equal(reqStrict.house_entry_type, "jeerna");
    assert.equal(reqStrict.door_facing, "north");

    const pdfStrict = buildPatrikaPdfRequestFromWindow({
      slot: {
        start_utc: "2026-04-29T04:00:00Z",
        end_utc: "2026-04-29T05:15:00Z",
      },
      searchRequest: reqStrict,
    });
    assert.equal(pdfStrict.strictness_mode, "strict_purohita");
    assert.equal(pdfStrict.house_entry_type, "jeerna");
    assert.equal(pdfStrict.door_facing, "north");

    const m6Win: MuhurtaWindowPayload = {
      start_utc: "2026-04-29T06:20:00Z",
      end_utc: "2026-04-29T07:08:00Z",
      start_local_iso: "2026-04-29T11:50:00+05:30",
      end_local_iso: "2026-04-29T12:38:00+05:30",
      local_date: "2026-04-29",
      duration_minutes: 48,
      period: "day",
      verdict: "caution",
      score: 68,
      lagna_rashi: 4,
      lagna_start_deg_in_sign: 5,
      lagna_end_deg_in_sign: 17,
      d9_lagna_rashi: 9,
      panchaka_rahita: {
        tithi_number: 13,
        weekday_number: 4,
        nakshatra_number: 13,
        lagna_rashi_number: 4,
        total: 34,
        remainder: 7,
        label: "Shuddha",
        is_clean: true,
        is_banned_for_event: false,
      },
      pushkara_navamsha: {
        is_active: false,
        d1_sign: 4,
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
      cautions: ["Universal Abhijit recovery window"],
      disqualifiers: [],
      boosters: [],
      is_abhijit_fallback: true,
      scorecard: {
        layer_1_macro: {
          amanta_masa: "Vaishakha",
          purnimanta_masa: "Vaishakha",
          sun_rashi: 1,
          is_adhika_masa: false,
          is_kharmas: false,
          is_chaturmas: false,
          is_pitru_paksha: false,
          guru_moudhya: false,
          shukra_moudhya: false,
          guru_sun_distance_deg: 55,
          shukra_sun_distance_deg: 31,
          active_flags: [],
          fatal_reasons: [],
          caution_reasons: [],
          simhastha_guru: false,
          vivaha_masa_tier: "not_applicable",
          karaka_health_ok: true,
          karaka_health_notes: ["Jupiter & Venus strong"],
        },
        layer_2_panchanga: {
          vara: "budhavara",
          vara_name: "Wednesday",
          vara_number: 4,
          tithi_number: 13,
          tithi_name: "Trayodashi",
          paksha: "shukla",
          tithi_class: "jaya",
          nakshatra_number: 13,
          nakshatra_name: "Hasta",
          nakshatra_nature: "kshipra",
          yoga_number: 16,
          yoga_name: "Siddha",
          karana_name: "Kaulava",
          special_yogas: [],
          fatal_reasons: [],
          caution_reasons: [],
          kalasha_chakra_count: 5,
          kalasha_chakra_ok: true,
          bhumi_shayana_active: false,
          latta_planets: [],
          has_malefic_latta: false,
          abujha_muhurta: "Akshaya Tritiya",
          agnivasa: "prithvi",
          agnivasa_exempted_by_shastra: false,
        },
        layer_3_compatibility: [],
        layer_4_lagna: {
          lagna_rashi: 4,
          lagna_modality: "fixed",
          d9_lagna_rashi: 9,
          eighth_house_planets: [],
          seventh_house_planets: [],
          kendra_benefics: ["jupiter"],
          trikona_benefics: [],
          house_11_count: 1,
          house_12_count: 0,
          panchaka_rahita: {
            tithi_number: 13,
            weekday_number: 4,
            nakshatra_number: 13,
            lagna_rashi_number: 4,
            total: 34,
            remainder: 7,
            label: "Shuddha",
            is_clean: true,
            is_banned_for_event: false,
          },
          fatal_reasons: [],
          caution_reasons: [],
          strength_notes: [],
          lagna_lord: "sun",
          lagna_lord_house: 1,
          lagna_lord_weak: false,
          lagna_lord_neecha_bhanga: false,
          door_facing_alignment: "mismatch",
          door_facing_note: "North facing requires Gemini/Virgo/Sagittarius/Pisces Lagna",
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
            d1_sign: 4,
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
          abhijit_avoided_wednesday: true,
          choghadiya_name: "Amrit",
          choghadiya_quality: "auspicious",
          hora_lord: "jupiter",
          hora_aligned: true,
          booster_labels: [],
        },
      },
      kundli_snapshot: {
        midpoint_utc: "2026-04-29T06:44:00Z",
        ayanamsa_deg: 24.2,
        d1_lagna_rashi: 4,
        d1_lagna_longitude: 130,
        d9_lagna_rashi: 9,
        planets: [],
      },
    };

    const proofs = summarizeM6AuditProofs(m6Win, {
      strictness_mode: "strict_purohita",
      door_facing: "north",
      house_entry_type: "jeerna",
    });
    assert.ok(proofs.some((p) => p.key === "abhijit_fallback" && p.status === "caution"));
    assert.ok(proofs.some((p) => p.key === "abujha_muhurta" && p.value === "Akshaya Tritiya"));
    assert.ok(proofs.some((p) => p.key === "strictness_mode" && p.value === "Strict Purohita"));
    assert.ok(proofs.some((p) => p.key === "kalasha_chakra" && p.status === "good"));
    assert.ok(proofs.some((p) => p.key === "agnivasa" && p.status === "good"));
    assert.ok(proofs.some((p) => p.key === "lagna_lord" && p.status === "good"));
    assert.ok(proofs.some((p) => p.key === "door_facing" && p.status === "rejected"));
  });

  it("supports M7B serene Uttama/Shubha 4-script seals, check_date mode, and methodology_id propagation", () => {
    assert.equal(PRIEST_TIER_STYLES.uttama.shortLabel, "Uttama");
    assert.equal(PRIEST_TIER_STYLES.shubha.shortLabel, "Shubha");
    assert.equal(PATRIKA_SCRIPT_COPY.en.uttamaSeal, "Uttama Sumuhurtam");
    assert.equal(PATRIKA_SCRIPT_COPY.te.uttamaSeal, "ఉత్తమ సుముహూర్తం");
    assert.equal(PATRIKA_SCRIPT_COPY.hi.shubhaSeal, "शुभ मुहूर्त");
    assert.equal(PATRIKA_SCRIPT_COPY.sa.shubhaSeal, "शुभ मुहूर्तः");

    const checkReq = buildDefaultMuhurtaRequest({
      event_type: "marriage",
      mode: "check_date",
      from_date: "2026-05-08",
      to_date: "2026-05-20",
      methodology_id: "telugu_amanta_conservative_v1",
    });
    assert.equal(checkReq.mode, "check_date");
    assert.equal(checkReq.from_date, "2026-05-08");
    assert.equal(checkReq.to_date, "2026-05-08");
    assert.equal(checkReq.methodology_id, "telugu_amanta_conservative_v1");
    assert.equal(checkReq.strictness_mode, "strict_purohita");

    const pdfCheckReq = buildPatrikaPdfRequestFromWindow({
      slot: {
        start_utc: "2026-05-08T04:15:00Z",
        end_utc: "2026-05-08T05:30:00Z",
      },
      searchRequest: checkReq,
      script: "sa",
    });
    assert.equal(pdfCheckReq.methodology_id, "telugu_amanta_conservative_v1");
    assert.equal(pdfCheckReq.strictness_mode, "strict_purohita");
    assert.equal(resolveWindowPriestTier({ priest_tier: "uttama", verdict: "caution" }), "uttama");
    assert.equal(resolveWindowPriestTier({ priest_tier: null, verdict: "caution" }), "shubha");
  });
});
