import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  KOOTA_DEFINITIONS,
  MAX_JOB_POLL_ATTEMPTS,
  buildPanchangRequestPayload,
  classifyScoreBenchmark,
  formatByteSize,
  isTerminalJobStatus,
  parseContentDispositionFilename,
  shouldContinueJobPolling,
} from "../helpers/milestone4-helpers.ts";

describe("milestone4-helpers", () => {
  it("sums KOOTA_DEFINITIONS max scores cleanly to 36 and classifies factual benchmarks", () => {
    const maxSum = KOOTA_DEFINITIONS.reduce((acc, item) => acc + item.maxPoints, 0);
    assert.equal(maxSum, 36);
    assert.equal(KOOTA_DEFINITIONS.length, 8);

    assert.equal(classifyScoreBenchmark(28.5).tone, "strong");
    assert.equal(classifyScoreBenchmark(18).tone, "acceptable");
    assert.equal(classifyScoreBenchmark(14.5).tone, "caution");
  });

  it("enforces PanchangRequest profile_id XOR explicit coordinate fields", () => {
    const profileReq = buildPanchangRequestPayload({
      mode: "profile",
      profileId: "11111111-1111-1111-1111-111111111111",
      dstPolicy: "raise",
      ayanamsa: "lahiri",
      nodeType: "mean",
      sunriseConvention: "hindu_geometric",
    });
    assert.equal(profileReq.profile_id, "11111111-1111-1111-1111-111111111111");
    assert.equal(profileReq.local_date, null);
    assert.equal(profileReq.latitude, null);
    assert.equal(profileReq.longitude, null);
    assert.equal(profileReq.include_almanac, true);

    const adhocReq = buildPanchangRequestPayload({
      mode: "adhoc",
      localDate: "2026-12-07",
      localTime: "06:30:00",
      latitude: 16.9341,
      longitude: 81.9552,
      ianaTimezone: "  Asia/Kolkata ",
      dstPolicy: "earlier",
      ayanamsa: "krishnamurti",
      nodeType: "true",
      sunriseConvention: "apparent_upper_limb",
    });
    assert.equal(adhocReq.profile_id, null);
    assert.equal(adhocReq.local_date, "2026-12-07");
    assert.equal(adhocReq.local_time, "06:30:00");
    assert.equal(adhocReq.latitude, 16.9341);
    assert.equal(adhocReq.longitude, 81.9552);
    assert.equal(adhocReq.iana_timezone, "Asia/Kolkata");
    assert.equal(adhocReq.include_almanac, true);
  });

  it("extracts Content-Disposition filenames safely and falls back gracefully", () => {
    assert.equal(
      parseContentDispositionFilename(
        'attachment; filename="taravya-kundli-abc123.pdf"',
        "kundli-fallback.pdf",
      ),
      "taravya-kundli-abc123.pdf",
    );
    assert.equal(
      parseContentDispositionFilename(
        "attachment; filename*=UTF-8''Rajiv%20Kundli.pdf",
        "kundli-fallback.pdf",
      ),
      "Rajiv Kundli.pdf",
    );
    assert.equal(
      parseContentDispositionFilename(
        'attachment; filename="../../etc/evil.pdf"',
        "kundli-fallback.pdf",
      ),
      "evil.pdf",
    );
    assert.equal(
      parseContentDispositionFilename(null, "kundli-fallback.pdf"),
      "kundli-fallback.pdf",
    );
  });

  it("evaluates async PDF job terminal states and poll safety bounds", () => {
    assert.equal(isTerminalJobStatus("queued"), false);
    assert.equal(isTerminalJobStatus("running"), false);
    assert.equal(isTerminalJobStatus("completed"), true);
    assert.equal(isTerminalJobStatus("failed"), true);
    assert.equal(isTerminalJobStatus("dead_lettered"), true);

    assert.equal(shouldContinueJobPolling("queued", 0), true);
    assert.equal(shouldContinueJobPolling("running", MAX_JOB_POLL_ATTEMPTS - 1), true);
    assert.equal(shouldContinueJobPolling("running", MAX_JOB_POLL_ATTEMPTS), false);
    assert.equal(shouldContinueJobPolling("completed", 1), false);
    assert.equal(shouldContinueJobPolling("failed", 1), false);
  });

  it("formats PDF byte sizes cleanly", () => {
    assert.equal(formatByteSize(null), "—");
    assert.equal(formatByteSize(512), "512 B");
    assert.equal(formatByteSize(145800), "142.4 KB");
    assert.equal(formatByteSize(2 * 1024 * 1024), "2.00 MB");
  });
});
