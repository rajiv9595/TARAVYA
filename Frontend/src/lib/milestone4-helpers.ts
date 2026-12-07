import type {
  AshtakootaPayload,
  KundliReportRequestPayload,
  MatchmakingRequestPayload,
  PanchangInputMode,
  PanchangRequestPayload,
  TrackedPdfJobRecord,
} from "../types/milestone4.ts";
import { buildDefaultVedicRequest } from "./vedic-helpers.ts";

export interface KootaDefinition {
  key: keyof Pick<
    AshtakootaPayload,
    | "varna"
    | "vashya"
    | "tara"
    | "yoni"
    | "graha_maitri"
    | "gana"
    | "bhakoot"
    | "nadi"
  >;
  label: string;
  domain: string;
  maxPoints: number;
}

export const KOOTA_DEFINITIONS: readonly KootaDefinition[] = [
  { key: "varna", label: "Varna", domain: "Spiritual & Ego Harmony", maxPoints: 1 },
  { key: "vashya", label: "Vashya", domain: "Mutual Attraction & Influence", maxPoints: 2 },
  { key: "tara", label: "Tara (Dina)", domain: "Natal Star Destiny & Health", maxPoints: 3 },
  { key: "yoni", label: "Yoni", domain: "Biological & Temperament Fit", maxPoints: 4 },
  { key: "graha_maitri", label: "Graha Maitri", domain: "Rashi Lord Mental Rapport", maxPoints: 5 },
  { key: "gana", label: "Gana", domain: "Deva / Manushya / Rakshasa Nature", maxPoints: 6 },
  { key: "bhakoot", label: "Bhakoot", domain: "Rashi Relative House Prosperity", maxPoints: 7 },
  { key: "nadi", label: "Nadi", domain: "Vital Constitution & Progeny", maxPoints: 8 },
] as const;

export function classifyScoreBenchmark(totalPoints: number): {
  label: string;
  tone: "strong" | "acceptable" | "caution";
} {
  if (totalPoints >= 24) {
    return { label: "Strong Alignment (24+ / 36)", tone: "strong" };
  }
  if (totalPoints >= 18) {
    return { label: "Meets 18 / 36 Classical Benchmark", tone: "acceptable" };
  }
  return { label: "Below 18 / 36 Classical Benchmark", tone: "caution" };
}

export function buildDefaultMatchmakingRequest(
  brideProfileId: string,
  groomProfileId: string,
): MatchmakingRequestPayload {
  return {
    bride_profile_id: brideProfileId,
    groom_profile_id: groomProfileId,
    ayanamsa: "lahiri",
    node_type: "mean",
    include_house_2_manglik: true,
    manglik_from_moon: true,
    manglik_from_venus: true,
    manglik_apply_cancellations: true,
  };
}

/**
 * Construct a strictly mutually-exclusive PanchangRequest payload matching
 * FastAPI's `_validate_profile_xor_coordinates` rule.
 */
export function buildPanchangRequestPayload(
  input: PanchangInputMode,
): PanchangRequestPayload {
  const includeAlmanac = input.includeAlmanac ?? true;
  if (input.mode === "profile") {
    return {
      profile_id: input.profileId,
      local_date: null,
      local_time: null,
      latitude: null,
      longitude: null,
      iana_timezone: null,
      dst_ambiguity_policy: input.dstPolicy,
      ayanamsa: input.ayanamsa,
      node_type: input.nodeType,
      sunrise_convention: input.sunriseConvention,
      include_almanac: includeAlmanac,
    };
  }
  const trimmedTz = input.ianaTimezone?.trim();
  return {
    profile_id: null,
    local_date: input.localDate,
    local_time: input.localTime,
    latitude: input.latitude,
    longitude: input.longitude,
    iana_timezone: trimmedTz ? trimmedTz : null,
    dst_ambiguity_policy: input.dstPolicy,
    ayanamsa: input.ayanamsa,
    node_type: input.nodeType,
    sunrise_convention: input.sunriseConvention,
    include_almanac: includeAlmanac,
  };
}

export function buildDefaultKundliReportRequest(
  profileId: string,
): KundliReportRequestPayload {
  return buildDefaultVedicRequest(profileId);
}

/**
 * Extract a sanitized attachment filename from HTTP `Content-Disposition`
 * (`filename*="UTF-8''..."` or `filename="..."`), falling back cleanly when absent.
 */
export function parseContentDispositionFilename(
  headerValue: string | null | undefined,
  fallbackFilename: string,
): string {
  if (!headerValue) {
    return fallbackFilename;
  }

  let candidate: string | null = null;
  const starMatch = /filename\*\s*=\s*(?:UTF-8''|utf-8'')([^;\r\n]+)/i.exec(headerValue);
  if (starMatch?.[1]) {
    try {
      candidate = decodeURIComponent(starMatch[1].trim().replace(/^["']|["']$/g, ""));
    } catch {
      candidate = starMatch[1].trim();
    }
  } else {
    const quotedMatch = /filename\s*=\s*"([^"\r\n]+)"/i.exec(headerValue);
    if (quotedMatch?.[1]) {
      candidate = quotedMatch[1].trim();
    } else {
      const bareMatch = /filename\s*=\s*([^;\s\r\n]+)/i.exec(headerValue);
      if (bareMatch?.[1]) {
        candidate = bareMatch[1].trim();
      }
    }
  }

  if (!candidate) {
    return fallbackFilename;
  }

  // Strip directory components and unsafe characters
  const leaf = candidate.split(/[/\\]/).pop()?.trim() ?? "";
  return leaf.length > 0 ? leaf : fallbackFilename;
}

export const JOB_POLL_INTERVAL_MS = 2000;
export const MAX_JOB_POLL_ATTEMPTS = 60;

export function isTerminalJobStatus(status: string): boolean {
  return status === "completed" || status === "failed" || status === "dead_lettered";
}

export function shouldContinueJobPolling(
  status: string,
  pollCount: number,
  maxPolls: number = MAX_JOB_POLL_ATTEMPTS,
): boolean {
  return !isTerminalJobStatus(status) && pollCount < maxPolls;
}

export function formatByteSize(bytes: number | null | undefined): string {
  if (typeof bytes !== "number" || !Number.isFinite(bytes) || bytes < 0) {
    return "—";
  }
  if (bytes < 1024) {
    return `${Math.round(bytes)} B`;
  }
  if (bytes < 1024 * 1024) {
    return `${(bytes / 1024).toFixed(1)} KB`;
  }
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

const SESSION_JOBS_PREFIX = "taravya_m4_jobs:";

export function loadSessionTrackedJobs(userId: string): TrackedPdfJobRecord[] {
  if (typeof window === "undefined" || !userId) {
    return [];
  }
  try {
    const raw = window.sessionStorage.getItem(`${SESSION_JOBS_PREFIX}${userId}`);
    if (!raw) {
      return [];
    }
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? (parsed as TrackedPdfJobRecord[]) : [];
  } catch {
    return [];
  }
}

export function saveSessionTrackedJobs(
  userId: string,
  jobs: readonly TrackedPdfJobRecord[],
): void {
  if (typeof window === "undefined" || !userId) {
    return;
  }
  try {
    window.sessionStorage.setItem(
      `${SESSION_JOBS_PREFIX}${userId}`,
      JSON.stringify(jobs.slice(0, 25)),
    );
  } catch {
    // Ignore storage quota errors
  }
}
