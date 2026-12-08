import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  ARCHIVAL_COLORS,
  ARCHIVAL_FONTS,
  createMemoryTokenStorage,
} from "@taravya/shared";
import type { HealthLiveResponse } from "@taravya/shared/types/taravya";
import {
  formatConvergenceBadge,
  validateKpHoraryInput,
} from "../ai-helpers.ts";
import {
  classifyScoreBenchmark,
  loadSessionTrackedJobs,
  saveSessionTrackedJobs,
} from "../milestone4-helpers.ts";
import { getRashiMeta, PLANET_DISPLAY } from "../vedic-helpers.ts";

describe("@taravya/shared Frontend re-exports", () => {
  it("resolves shared palette tokens, memory token storage, and types cleanly", async () => {
    assert.equal(ARCHIVAL_COLORS.parchment, "#F5F0E6");
    assert.equal(ARCHIVAL_COLORS.surface, "#FAF7F0");
    assert.equal(ARCHIVAL_FONTS.serif, "Noto Serif");

    const storage = createMemoryTokenStorage();
    await storage.setAccessToken("acc");
    await storage.setRefreshToken("ref");
    assert.equal(await storage.getAccessToken(), "acc");
    assert.equal(await storage.getRefreshToken(), "ref");

    const sampleHealth: HealthLiveResponse = {
      status: "ok",
      service: "taravya-backend",
      engine_version: "1.4.0",
      min_mobile_version: "1.0.0",
    };
    assert.equal(sampleHealth.min_mobile_version, "1.0.0");
  });

  it("preserves Frontend helper re-exports and browser-safe session helpers", () => {
    assert.deepEqual(validateKpHoraryInput("108"), { ok: true, value: 108 });
    assert.equal(formatConvergenceBadge(0.85, "high_convergence").pctText, "85%");
    assert.equal(getRashiMeta(2).sanskrit, "Vrishabha");
    assert.equal(PLANET_DISPLAY.jupiter.sanskrit, "Guru");
    assert.equal(classifyScoreBenchmark(25).tone, "strong");

    assert.deepEqual(loadSessionTrackedJobs("user-1"), []);
    saveSessionTrackedJobs("user-1", []);
  });
});
