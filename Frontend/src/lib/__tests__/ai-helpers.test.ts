import assert from "node:assert/strict";
import { describe, it } from "node:test";
import type { ConsultResponsePayload } from "../../types/ai.ts";
import {
  AI_QUICK_PROMPTS,
  formatConvergenceBadge,
  formatEmotionDisplayLabel,
  formatSystemDisplayName,
  getStanceBadgeStyle,
  mapConsultResponseToAssistantMessage,
  shouldHideCouncilDrawer,
  validateKpHoraryInput,
} from "../ai-helpers.ts";

describe("ai-helpers", () => {
  it("validates KP 1..249 horary number strictly", () => {
    assert.deepEqual(validateKpHoraryInput("   "), { ok: true, value: null });
    assert.deepEqual(validateKpHoraryInput("108"), { ok: true, value: 108 });
    assert.equal(validateKpHoraryInput("0").ok, false);
    assert.equal(validateKpHoraryInput("250").ok, false);
    assert.equal(validateKpHoraryInput("12.5").ok, false);
    assert.equal(validateKpHoraryInput("abc").ok, false);
  });

  it("formats convergence percentages, stances, and emotion labels cleanly", () => {
    const high = formatConvergenceBadge(0.884, "high_convergence");
    assert.equal(high.pctText, "88%");
    assert.equal(high.labelText, "88% High Convergence");

    const div = formatConvergenceBadge(0.32, "divergent");
    assert.equal(div.labelText, "32% Divergent Signals");

    assert.equal(getStanceBadgeStyle("favorable").label, "FAVORABLE");
    assert.equal(getStanceBadgeStyle("challenging").label, "CHALLENGING");
    assert.equal(formatSystemDisplayName("gochar_varshaphal"), "Gochar & Varshaphal");
    assert.equal(formatEmotionDisplayLabel("angry_skeptical"), "Deep Evidence Mode");
    assert.equal(AI_QUICK_PROMPTS.length, 4);
  });

  it("maps ConsultResponsePayload into normalized assistant chat transcript item", () => {
    const payload: ConsultResponsePayload = {
      session_id: "s-1",
      user_message_id: "u-1",
      assistant_message_id: "a-1",
      response: "Verified answer.",
      emotion_state: "calm_curious",
      domain: "career",
      deep_rethink_mode: false,
      compassionate_remedy_mode: false,
      safety_bypass: false,
      convergence_score: 0.87,
      convergence_label: "high_convergence",
      specialist_summaries: [],
      cited_rules: [],
      cited_case_studies: [
        {
          case_study_id: "cs-1",
          domain: "career",
          chart_summary: "Taurus Lagna; Saturn in 10th; Venus-Jupiter period.",
          expert_guidance: "Emphasize steady leadership over impulsive change.",
          similarity_score: 0.842,
        },
      ],
      verification_report: {
        passed: true,
        checks_run: 6,
        violations: [],
        repaired: false,
        safety_bypass: false,
      },
      created_at: "2026-12-08T00:00:00Z",
    };

    const msg = mapConsultResponseToAssistantMessage(payload);
    assert.equal(msg.id, "a-1");
    assert.equal(msg.role, "assistant");
    assert.equal(msg.content, "Verified answer.");
    assert.equal(msg.verification_report?.checks_run, 6);
    assert.equal(msg.cited_case_studies?.length, 1);
    assert.equal(msg.cited_case_studies?.[0]?.similarity_score, 0.842);

    const legacyPayload: ConsultResponsePayload = {
      ...payload,
      cited_case_studies: undefined,
    };
    const legacyMsg = mapConsultResponseToAssistantMessage(legacyPayload);
    assert.deepEqual(legacyMsg.cited_case_studies, []);
  });

  it("hides CouncilVerificationDrawer for greetings, empty historical rows, and safety bypasses", () => {
    const baseMsg = mapConsultResponseToAssistantMessage({
      session_id: "s-1",
      user_message_id: "u-1",
      assistant_message_id: "a-1",
      response: "Namaste! Ask me about your chart.",
      emotion_state: "calm_curious",
      domain: "general",
      deep_rethink_mode: false,
      compassionate_remedy_mode: false,
      safety_bypass: false,
      convergence_score: 1.0,
      convergence_label: "high_convergence",
      specialist_summaries: [],
      cited_rules: [],
      cited_case_studies: [],
      verification_report: {
        passed: true,
        checks_run: 0,
        violations: [],
        repaired: false,
        safety_bypass: false,
        is_greeting: true,
      },
      created_at: "2026-12-08T00:00:00Z",
    });

    // Greeting with explicit is_greeting flag -> hidden
    assert.equal(shouldHideCouncilDrawer(baseMsg), true);

    // Pre-upgrade empty greeting (no is_greeting flag, 0 specialists, 0 rules) -> hidden
    assert.equal(
      shouldHideCouncilDrawer({
        ...baseMsg,
        verification_report: {
          passed: true,
          checks_run: 0,
          violations: [],
          repaired: false,
          safety_bypass: false,
        },
      }),
      true,
    );

    // Safety bypass -> hidden
    assert.equal(
      shouldHideCouncilDrawer({
        ...baseMsg,
        safety_bypass: true,
      }),
      true,
    );

    // Substantive consultation with active specialists -> shown
    assert.equal(
      shouldHideCouncilDrawer({
        ...baseMsg,
        verification_report: {
          passed: true,
          checks_run: 6,
          violations: [],
          repaired: false,
          safety_bypass: false,
          is_greeting: false,
        },
        specialist_summaries: [
          {
            system: "parashari",
            stance: "favorable",
            key_findings: "10th lord well placed.",
            timing_window: "Venus-Jupiter",
            cited_facts: ["10th lord: Saturn"],
            cited_rule_ids: [],
            confidence: 0.85,
          },
        ],
      }),
      false,
    );
  });
});
