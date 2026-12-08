import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  DEFAULT_MUHURTA_SEARCH_DAYS,
  MAX_MUHURTA_SEARCH_DAYS,
  MUHURTA_EVENTS_META,
  MUHURTA_VERDICT_STYLES,
  PATRIKA_SCRIPT_COPY,
  PATRIKA_SCRIPT_OPTIONS,
  buildDefaultMuhurtaRequest,
  buildMuhurtaPatrikaPdfPath,
  buildMuhurtaVargaAdapter,
  buildPatrikaPdfRequestFromWindow,
  formatBhadraVasaLabel,
  formatMuhurtaDuration,
  formatMuhurtaLocalTimeRange,
  formatTarabalaParyayaBadge,
  getMuhurtaEventMeta,
  summarizeBalaTraya,
  summarizeDoshaBhangas,
  type MuhurtaKundliSnapshotPayload,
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
});
