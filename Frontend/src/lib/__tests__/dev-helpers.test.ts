import assert from "node:assert/strict";
import { describe, it } from "node:test";
import type { RagSearchHitPayload } from "../../types/dev.ts";
import {
  MAX_PDF_UPLOAD_BYTES,
  buildCaseStudiesQueryString,
  buildRuleBulkPayload,
  buildRulesQueryString,
  formatRrfScoreBreakdown,
  getCaseStudyStatusBadgeStyle,
  validateConditionJsonText,
  validatePdfUploadCandidate,
} from "../dev-helpers.ts";

describe("dev-helpers", () => {
  it("validates PDF extension, empty state, and 10 MB upper bound", () => {
    assert.equal(
      validatePdfUploadCandidate({ name: "bphs_ch1.pdf", size: 2048, type: "application/pdf" }),
      null,
    );
    assert.match(
      validatePdfUploadCandidate({ name: "notes.txt", size: 1200, type: "text/plain" }) ?? "",
      /\.pdf/i,
    );
    assert.match(
      validatePdfUploadCandidate({ name: "empty.pdf", size: 0, type: "application/pdf" }) ?? "",
      /empty/i,
    );
    assert.match(
      validatePdfUploadCandidate({
        name: "huge.pdf",
        size: MAX_PDF_UPLOAD_BYTES + 1,
        type: "application/pdf",
      }) ?? "",
      /10 MB/,
    );
  });

  it("validates condition_json as plain object only", () => {
    const empty = validateConditionJsonText("   ");
    assert.equal(empty.ok, true);
    if (empty.ok) {
      assert.deepEqual(empty.value, {});
    }

    const valid = validateConditionJsonText('{"planets":["Jupiter","Moon"],"kendra":true}');
    assert.equal(valid.ok, true);
    if (valid.ok) {
      assert.deepEqual(valid.value, { planets: ["Jupiter", "Moon"], kendra: true });
    }

    const arrayErr = validateConditionJsonText('["Jupiter"]');
    assert.equal(arrayErr.ok, false);

    const syntaxErr = validateConditionJsonText("{bad json");
    assert.equal(syntaxErr.ok, false);
  });

  it("builds normalized rules query string omitting 'all' filters", () => {
    const qs = buildRulesQueryString({
      status: "all",
      system: "vedic",
      domain: "career",
      search: " Gaja Kesari ",
      limit: 50,
      offset: 0,
    });
    assert.equal(qs, "?system=vedic&domain=career&search=Gaja+Kesari&limit=50&offset=0");
    assert.equal(buildRulesQueryString({ status: "all", system: "all", domain: "all" }), "");
  });

  it("formats dense, sparse, and combined RRF score telemetry accurately", () => {
    const mockHit: RagSearchHitPayload = {
      rule: {
        id: "rule-1",
        rule_code: "vedic_gaja_kesari",
        system: "vedic",
        domain: "career",
        title: "Gaja Kesari Yoga",
        condition_json: {},
        effect_text: "Jupiter in Kendra from Moon.",
        source_book: "BPHS",
        source_reference: "Ch. 36",
        confidence: 0.92,
        status: "approved",
        ingestion_job_id: null,
        embedding_model: "gemini-embedding-001",
        has_embedding: true,
        approved_by_user_id: null,
        approved_at: null,
        created_at: "2026-12-08T00:00:00Z",
        updated_at: "2026-12-08T00:00:00Z",
      },
      rrf_score: 0.032258,
      dense_rank: 2,
      sparse_rank: 2,
      dense_similarity: 0.874,
      sparse_bm25_score: 0.412,
    };

    const formatted = formatRrfScoreBreakdown(mockHit);
    assert.equal(formatted.rrfLabel, "0.03226");
    assert.equal(formatted.denseLabel, "#2 (87.4%)");
    assert.equal(formatted.sparseLabel, "#2 (0.412)");
    assert.equal(formatted.fusionChannelsLabel, "Dense + Lexical");
  });

  it("builds Practice Vault queries and status badge styles cleanly", () => {
    assert.equal(
      buildCaseStudiesQueryString({ status: "all", domain: "career", limit: 20, offset: 0 }),
      "?domain=career&limit=20&offset=0",
    );
    assert.equal(
      buildCaseStudiesQueryString({ status: "approved", domain: "all", system: "vedic" }),
      "?status=approved&system=vedic",
    );
    assert.equal(getCaseStudyStatusBadgeStyle("draft").label, "DRAFT");
    assert.equal(getCaseStudyStatusBadgeStyle("approved").label, "APPROVED");
    assert.equal(getCaseStudyStatusBadgeStyle("archived").label, "ARCHIVED");
  });

  it("builds bulk rule moderation & delete payloads for selected IDs or active filters", () => {
    assert.deepEqual(
      buildRuleBulkPayload({
        action: "approve",
        selectedIds: ["r-1", "r-2"],
        selectAllMatching: false,
        filters: { status: "pending_review", system: "all", domain: "all", search: "" },
      }),
      { action: "approve", rule_ids: ["r-1", "r-2"] },
    );

    assert.deepEqual(
      buildRuleBulkPayload({
        action: "delete",
        selectedIds: ["r-1"],
        selectAllMatching: true,
        filters: { status: "pending_review", system: "vedic", domain: "all", search: " BPHS " },
      }),
      {
        action: "delete",
        apply_to_filter: true,
        status: "pending_review",
        system: "vedic",
        search: "BPHS",
      },
    );
  });
});
