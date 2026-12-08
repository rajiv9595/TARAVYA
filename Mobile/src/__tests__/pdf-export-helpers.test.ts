import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  derivePdfJobUiPhase,
  formatPdfPhaseLabel,
  sanitizePdfFilename,
} from "../lib/pdf-export-helpers.ts";

describe("pdf-export-helpers polling transitions and filename sanitization", () => {
  it("transitions async job statuses across queued, running, ready, failed, and timeout", () => {
    assert.equal(derivePdfJobUiPhase(null, 0), "idle");
    assert.equal(derivePdfJobUiPhase("queued", 0), "queued");
    assert.equal(derivePdfJobUiPhase("running", 5), "running");
    assert.equal(derivePdfJobUiPhase("completed", 6), "ready");
    assert.equal(derivePdfJobUiPhase("failed", 3), "failed");
    assert.equal(derivePdfJobUiPhase("dead_lettered", 3), "failed");
    assert.equal(derivePdfJobUiPhase("running", 60, 60), "timed_out");
    assert.equal(formatPdfPhaseLabel("ready"), "PDF Ready");
  });

  it("sanitizes unsafe path characters and constructs clean fallback filenames", () => {
    assert.equal(
      sanitizePdfFilename("..\\..\\reports/Aarav * Kundli?: 2026.pdf"),
      "Aarav-Kundli-2026.pdf",
    );
    assert.equal(
      sanitizePdfFilename(null, "Rajiv Reddy", "a1b2c3d4-9999"),
      "taravya-kundli-rajiv-reddy-a1b2c3d4.pdf",
    );
    assert.equal(sanitizePdfFilename("", "", ""), "taravya-kundli.pdf");
  });
});
