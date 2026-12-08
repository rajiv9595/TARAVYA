import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  buildDefaultDoshasRemediesRequest,
  buildDefaultPrashnaRequest,
  buildDefaultVarshaphalRequest,
  clampVarshaYear,
  classifyDoshaStatus,
  computeActiveTajikaYear,
  extractPrashnaKpBlock,
  formatFunctionalNatureLabel,
  isMuddaDashaActive,
} from "../helpers/m6-helpers.ts";

describe("m6-helpers", () => {
  it("computes active Tajika year respecting birthday boundary and clamps bounds", () => {
    const augBirth = "2005-08-17";
    assert.equal(computeActiveTajikaYear(augBirth, new Date("2026-12-08T10:00:00Z")), 2026);
    assert.equal(computeActiveTajikaYear(augBirth, new Date("2026-08-17T00:00:00Z")), 2026);
    assert.equal(computeActiveTajikaYear(augBirth, new Date("2026-03-10T10:00:00Z")), 2025);
    assert.equal(computeActiveTajikaYear(augBirth, new Date("2001-01-01T00:00:00Z")), 2005);

    assert.equal(clampVarshaYear(1990, 2005), 2005);
    assert.equal(clampVarshaYear(2450, 2005), 2399);
    assert.equal(clampVarshaYear(2026, 2005), 2026);
  });

  it("identifies active Mudda Dasha window inclusively on start_utc and exclusively on end_utc", () => {
    const span = {
      start_utc: "2026-08-17T03:32:55Z",
      end_utc: "2026-09-02T23:55:00Z",
    };
    assert.equal(isMuddaDashaActive(span, Date.parse("2026-08-20T12:00:00Z")), true);
    assert.equal(isMuddaDashaActive(span, Date.parse("2026-08-17T03:32:55Z")), true);
    assert.equal(isMuddaDashaActive(span, Date.parse("2026-09-02T23:55:00Z")), false);
    assert.equal(isMuddaDashaActive(span, Date.parse("2026-07-01T00:00:00Z")), false);
  });

  it("classifies Dosha assessments cleanly across active, cancelled (bhanga), and absent states", () => {
    const active = classifyDoshaStatus({
      code: "shrapit",
      name: "Shrapit Dosha",
      is_present: true,
      severity: "full",
      dosha_type: "saturn_rahu",
      involved_planets: ["saturn", "rahu"],
      triggers: ["Saturn conjunct Rahu"],
      cancellation_reasons: [],
      is_effective: true,
    });
    assert.equal(active.status, "active");
    assert.equal(active.label, "ACTIVE · FULL");

    const cancelled = classifyDoshaStatus({
      code: "kemadruma",
      name: "Kemadruma Dosha",
      is_present: true,
      severity: "partial",
      dosha_type: "bhanga_cancelled",
      involved_planets: ["moon"],
      triggers: ["Empty 2nd/12th from Moon"],
      cancellation_reasons: ["Kendra from Lagna occupied"],
      is_effective: false,
    });
    assert.equal(cancelled.status, "cancelled");
    assert.equal(cancelled.label, "CANCELLED (BHANGA)");

    const absent = classifyDoshaStatus({
      code: "kaal_sarp",
      name: "Kaal Sarp Dosha",
      is_present: false,
      severity: "none",
      dosha_type: null,
      involved_planets: [],
      triggers: [],
      cancellation_reasons: [],
      is_effective: false,
    });
    assert.equal(absent.status, "absent");
    assert.equal(absent.label, "ABSENT");
  });

  it("extracts KP horary vs moment blocks and constructs M6 default requests accurately", () => {
    const mockBlock = {
      engine_version: "1.4.0",
      ayanamsa_deg: 24.22,
      cusps: [],
      planets: {} as never,
      significators: {} as never,
      ruling_planets: {} as never,
      horary_number: 108,
    };
    assert.equal(
      extractPrashnaKpBlock({ kp_horary: mockBlock, kp_moment: null }).mode,
      "horary_249",
    );
    assert.equal(
      extractPrashnaKpBlock({ kp_horary: null, kp_moment: mockBlock }).mode,
      "moment",
    );

    const vpReq = buildDefaultVarshaphalRequest({ id: "prof-1", birth_date: "2005-08-17" });
    assert.equal(vpReq.profile_id, "prof-1");
    assert.equal(vpReq.varsha_latitude, null);

    const prReq = buildDefaultPrashnaRequest(null);
    assert.equal(prReq.kp_horary_number, 108);
    assert.equal(prReq.ayanamsa, "krishnamurti");
    assert.equal(prReq.iana_timezone, "Asia/Kolkata");

    const drReq = buildDefaultDoshasRemediesRequest("prof-1");
    assert.equal(drReq.node_dignity_rule, "taurus_scorpio_exaltation");
    assert.equal(formatFunctionalNatureLabel("yogakaraka"), "Yogakaraka");
    assert.equal(formatFunctionalNatureLabel("functional_malefic"), "Functional Malefic");
  });
});
