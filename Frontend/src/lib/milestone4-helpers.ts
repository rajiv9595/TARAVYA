export * from "@taravya/shared/helpers/milestone4-helpers";

import type { TrackedPdfJobRecord } from "@taravya/shared/types/milestone4";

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
