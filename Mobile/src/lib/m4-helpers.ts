import { validateKpHoraryInput } from "@taravya/shared/helpers/ai-helpers";
import type { ProfileResponse } from "@taravya/shared/types/taravya";

export type ToolsModeKey = "prashna" | "matchmaking" | "muhurta";

export interface AiRouteHandoff {
  kpHorary: number | null;
  prompt: string;
}

const DEFAULT_PRASHNA_AI_PROMPT =
  "Please interpret this Prashna & KP-249 Horary chart, ruling planets, house significators, and near-term timing indications.";

const ISO_DATE_RE = /^\d{4}-\d{2}-\d{2}$/;
const CLOCK_TIME_RE = /^([01]\d|2[0-3]):[0-5]\d(?::[0-5]\d)?$/;

function firstScalarParam(raw: string | string[] | undefined): string {
  if (typeof raw === "string") {
    return raw;
  }
  if (Array.isArray(raw) && typeof raw[0] === "string") {
    return raw[0];
  }
  return "";
}

export function parseAiRouteHandoff(params: {
  kpHorary?: string | string[];
  prompt?: string | string[];
}): AiRouteHandoff {
  const rawSeed = firstScalarParam(params.kpHorary);
  const rawPrompt = firstScalarParam(params.prompt).trim();
  const checked = validateKpHoraryInput(rawSeed);
  return {
    kpHorary: checked.ok ? checked.value : null,
    prompt: rawPrompt,
  };
}

export function buildPrashnaToAiParams(
  kpHoraryNumber: number | null,
  question: string,
): { kpHorary?: string; prompt: string } {
  const trimmedQuestion = question.trim();
  const prompt = trimmedQuestion || DEFAULT_PRASHNA_AI_PROMPT;
  if (
    typeof kpHoraryNumber === "number" &&
    Number.isInteger(kpHoraryNumber) &&
    kpHoraryNumber >= 1 &&
    kpHoraryNumber <= 249
  ) {
    return { kpHorary: String(kpHoraryNumber), prompt };
  }
  return { prompt };
}

export function parseToolsRouteMode(
  toolParam: string | string[] | undefined,
): ToolsModeKey | null {
  const scalar = firstScalarParam(toolParam).trim().toLowerCase();
  if (scalar === "matchmaking" || scalar === "prashna" || scalar === "muhurta") {
    return scalar;
  }
  return null;
}

export function resolveInitialMatchmakingPair(
  profiles: readonly Pick<ProfileResponse, "id">[],
  activeProfileId: string | null,
): {
  partnerAId: string;
  partnerBId: string;
  hasEnoughProfiles: boolean;
} {
  if (profiles.length === 0) {
    return { partnerAId: "", partnerBId: "", hasEnoughProfiles: false };
  }
  const preferredA =
    activeProfileId && profiles.some((p) => p.id === activeProfileId)
      ? activeProfileId
      : profiles[0].id;
  const second = profiles.find((p) => p.id !== preferredA)?.id ?? "";
  return {
    partnerAId: preferredA,
    partnerBId: second,
    hasEnoughProfiles: Boolean(preferredA && second && preferredA !== second),
  };
}

export function validatePrashnaCustomMoment(
  momentMode: "live" | "custom",
  localDate: string,
  localTime: string,
): {
  ok: true;
  localDate: string | null;
  localTime: string | null;
} | {
  ok: false;
  error: string;
} {
  if (momentMode === "live") {
    return { ok: true, localDate: null, localTime: null };
  }
  const d = localDate.trim();
  const tRaw = localTime.trim();
  if (!ISO_DATE_RE.test(d)) {
    return { ok: false, error: "Custom date must use YYYY-MM-DD format." };
  }
  if (!CLOCK_TIME_RE.test(tRaw)) {
    return { ok: false, error: "Custom time must use HH:MM or HH:MM:SS (24h)." };
  }
  const normalizedTime = tRaw.length === 5 ? `${tRaw}:00` : tRaw;
  return { ok: true, localDate: d, localTime: normalizedTime };
}
