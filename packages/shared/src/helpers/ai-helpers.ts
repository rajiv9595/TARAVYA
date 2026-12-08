import type { AiMessagePayload, ConsultResponsePayload } from "../types/ai.ts";

export interface QuickPromptPreset {
  id: string;
  label: string;
  prompt: string;
}

export const AI_QUICK_PROMPTS: readonly QuickPromptPreset[] = [
  {
    id: "career",
    label: "Career & Dasha",
    prompt:
      "What do my natal career yogas, KP 10th sub-lord, and active Dasha period highlight for work?",
  },
  {
    id: "marriage",
    label: "Marriage & Relationships",
    prompt:
      "Analyze my 7th house, Navamsha, Upapada Lagna, and upcoming relationship timing.",
  },
  {
    id: "timing",
    label: "Current Gochar & Relief Timing",
    prompt:
      "How do current Gochar transits, Sade Sati status, and Varshaphal Mudda Dasha affect my next 6 months?",
  },
  {
    id: "remedies",
    label: "Safe Remedies",
    prompt:
      "Which non-harmful Mantras, Daan practices, or gemstone safety rules apply to my chart right now?",
  },
];

export function validateKpHoraryInput(
  raw: string,
): { ok: true; value: number | null } | { ok: false; error: string } {
  const trimmed = raw.trim();
  if (!trimmed) {
    return { ok: true, value: null };
  }
  if (!/^\d+$/.test(trimmed)) {
    return { ok: false, error: "KP Horary seed must be a whole number from 1 to 249." };
  }
  const num = Number.parseInt(trimmed, 10);
  if (num < 1 || num > 249) {
    return { ok: false, error: "KP Horary seed must stay within 1 to 249." };
  }
  return { ok: true, value: num };
}

export function formatConvergenceBadge(
  score: number | null,
  label: string | null,
): {
  pctText: string;
  labelText: string;
  className: string;
} {
  const pct = score !== null ? `${Math.round(Math.max(0, Math.min(1, score)) * 100)}%` : "—";
  if (label === "high_convergence" || (score !== null && score >= 0.75)) {
    return {
      pctText: pct,
      labelText: `${pct} High Convergence`,
      className: "border-[#2D6A4F] bg-[#EDF5F0] text-[#2D6A4F]",
    };
  }
  if (label === "divergent" || (score !== null && score < 0.45)) {
    return {
      pctText: pct,
      labelText: `${pct} Divergent Signals`,
      className: "border-[#7C241D] bg-[#FAF0EE] text-[#7C241D]",
    };
  }
  return {
    pctText: pct,
    labelText: `${pct} Moderate Convergence`,
    className: "border-[#9A6B26] bg-[#FAF3E3] text-[#9A6B26]",
  };
}

export function getStanceBadgeStyle(stance: string): { label: string; className: string } {
  switch (stance.toLowerCase()) {
    case "favorable":
      return {
        label: "FAVORABLE",
        className: "border-[#2D6A4F] bg-[#EDF5F0] text-[#2D6A4F]",
      };
    case "challenging":
      return {
        label: "CHALLENGING",
        className: "border-[#7C241D] bg-[#FAF0EE] text-[#7C241D]",
      };
    case "neutral":
      return {
        label: "NEUTRAL",
        className: "border-[#D8CFC0] bg-[#F5F0E6] text-[#5C5449]",
      };
    default:
      return {
        label: "MIXED",
        className: "border-[#9A6B26] bg-[#FAF3E3] text-[#9A6B26]",
      };
  }
}

export function formatSystemDisplayName(systemKey: string): string {
  switch (systemKey.toLowerCase()) {
    case "parashari":
      return "Parashari";
    case "kp":
      return "KP System";
    case "jaimini":
      return "Jaimini Sutras";
    case "gochar_varshaphal":
      return "Gochar & Varshaphal";
    default:
      return systemKey;
  }
}

export function formatEmotionDisplayLabel(emotion: string | null): string | null {
  switch ((emotion ?? "").toLowerCase()) {
    case "calm_curious":
      return "Calm Inquiry";
    case "worried_anxious":
      return "Supportive Guidance";
    case "angry_skeptical":
      return "Deep Evidence Mode";
    case "urgent_decision":
      return "Urgent Timing Focus";
    case "severe_distress":
      return "Immediate Support";
    default:
      return null;
  }
}

export function shouldHideCouncilDrawer(message: AiMessagePayload): boolean {
  if (message.safety_bypass || message.verification_report?.is_greeting === true) {
    return true;
  }
  return (
    message.specialist_summaries.length === 0 &&
    message.cited_rules.length === 0 &&
    !message.safety_bypass
  );
}

export function mapConsultResponseToAssistantMessage(
  res: ConsultResponsePayload,
): AiMessagePayload {
  return {
    id: res.assistant_message_id,
    session_id: res.session_id,
    role: "assistant",
    content: res.response,
    emotion_state: res.emotion_state,
    domain: res.domain,
    convergence_score: res.convergence_score,
    convergence_label: res.convergence_label,
    deep_rethink_mode: res.deep_rethink_mode,
    compassionate_remedy_mode: res.compassionate_remedy_mode,
    specialist_summaries: res.specialist_summaries,
    cited_rules: res.cited_rules,
    cited_case_studies: res.cited_case_studies ?? [],
    verification_report: res.verification_report,
    safety_bypass: res.safety_bypass,
    created_at: res.created_at,
  };
}
