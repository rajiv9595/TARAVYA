import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  buildPrashnaToAiParams,
  parseAiRouteHandoff,
  parseToolsRouteMode,
  resolveInitialMatchmakingPair,
  validatePrashnaCustomMoment,
} from "../lib/m4-helpers.ts";

describe("m4-helpers deep-link parsing, matchmaking pairing, and Prashna validation", () => {
  it("parses AI deep-link params safely and rejects out-of-range KP horary seeds", () => {
    const valid = parseAiRouteHandoff({
      kpHorary: "108",
      prompt: "  Will job change succeed? ",
    });
    assert.equal(valid.kpHorary, 108);
    assert.equal(valid.prompt, "Will job change succeed?");

    const invalidSeed = parseAiRouteHandoff({
      kpHorary: "250",
      prompt: "Question",
    });
    assert.equal(invalidSeed.kpHorary, null);
    assert.equal(invalidSeed.prompt, "Question");

    const handoff = buildPrashnaToAiParams(144, "");
    assert.equal(handoff.kpHorary, "144");
    assert.ok(handoff.prompt.length > 0);
  });

  it("parses Tools deep-link mode cleanly", () => {
    assert.equal(parseToolsRouteMode("matchmaking"), "matchmaking");
    assert.equal(parseToolsRouteMode(["prashna"]), "prashna");
    assert.equal(parseToolsRouteMode("muhurta"), "muhurta");
    assert.equal(parseToolsRouteMode(["  MUHURTA  "]), "muhurta");
    assert.equal(parseToolsRouteMode("unknown"), null);
  });

  it("auto-pairs distinct profiles when 2+ exist and signals insufficient profiles cleanly", () => {
    const twoProfiles = [{ id: "p1" }, { id: "p2" }, { id: "p3" }];
    const paired = resolveInitialMatchmakingPair(twoProfiles, "p2");
    assert.equal(paired.hasEnoughProfiles, true);
    assert.equal(paired.partnerAId, "p2");
    assert.equal(paired.partnerBId, "p1");

    const single = resolveInitialMatchmakingPair([{ id: "p1" }], "p1");
    assert.equal(single.hasEnoughProfiles, false);
    assert.equal(single.partnerAId, "p1");
    assert.equal(single.partnerBId, "");
  });

  it("validates custom Prashna date/time inputs and permits live moment", () => {
    assert.deepEqual(validatePrashnaCustomMoment("live", "", ""), {
      ok: true,
      localDate: null,
      localTime: null,
    });
    assert.deepEqual(validatePrashnaCustomMoment("custom", "2026-12-08", "18:45"), {
      ok: true,
      localDate: "2026-12-08",
      localTime: "18:45:00",
    });
    const badDate = validatePrashnaCustomMoment("custom", "08-12-2026", "18:45");
    assert.equal(badDate.ok, false);
  });
});
