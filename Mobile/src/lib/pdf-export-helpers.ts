import {
  isTerminalJobStatus,
  MAX_JOB_POLL_ATTEMPTS,
  shouldContinueJobPolling,
} from "@taravya/shared/helpers/milestone4-helpers";
import type { JobStatusValue } from "@taravya/shared/types/milestone4";

export type PdfExportPhase =
  | "idle"
  | "enqueuing"
  | "queued"
  | "running"
  | "ready"
  | "downloading"
  | "failed"
  | "timed_out";

/**
 * Derive a deterministic UI phase from backend async job status and poll count.
 */
export function derivePdfJobUiPhase(
  status: JobStatusValue | string | null | undefined,
  pollCount: number,
  maxPolls: number = MAX_JOB_POLL_ATTEMPTS,
): Exclude<PdfExportPhase, "enqueuing" | "downloading"> {
  if (!status) {
    return "idle";
  }
  if (status === "completed") {
    return "ready";
  }
  if (status === "failed" || status === "dead_lettered") {
    return "failed";
  }
  if (!shouldContinueJobPolling(status, pollCount, maxPolls) && !isTerminalJobStatus(status)) {
    return "timed_out";
  }
  if (status === "running") {
    return "running";
  }
  return "queued";
}

/**
 * Sanitize a raw filename or profile name into a safe single-leaf `.pdf` filename
 * suitable for device cache storage and OS share sheets.
 */
export function sanitizePdfFilename(
  rawFilename: string | null | undefined,
  profileName?: string | null,
  jobId?: string | null,
): string {
  const leaf = (rawFilename ?? "")
    .split(/[/\\]/)
    .pop()
    ?.trim() ?? "";

  const slug = (text: string) =>
    text
      .replace(/[<>:"/\\|?*\x00-\x1F]/g, "")
      .replace(/\s+/g, "-")
      .replace(/-+/g, "-")
      .replace(/^[-.]+|[-.]+$/g, "");

  if (leaf) {
    const withoutExt = leaf.replace(/\.pdf$/i, "");
    const cleanLeaf = slug(withoutExt);
    if (cleanLeaf) {
      return `${cleanLeaf.slice(0, 64)}.pdf`;
    }
  }

  const profileSlug = slug(profileName ?? "").toLowerCase();
  const idSlug = slug((jobId ?? "").slice(0, 8)).toLowerCase();

  const parts = ["taravya", "kundli", profileSlug || null, idSlug || null].filter(
    (part): part is string => Boolean(part),
  );
  return `${parts.join("-").slice(0, 64)}.pdf`;
}

export function formatPdfPhaseLabel(phase: PdfExportPhase): string {
  switch (phase) {
    case "enqueuing":
      return "Queueing Job…";
    case "queued":
      return "Queued on Server";
    case "running":
      return "Typesetting Kundli…";
    case "ready":
      return "PDF Ready";
    case "downloading":
      return "Opening Share Sheet…";
    case "failed":
      return "Generation Failed";
    case "timed_out":
      return "Polling Timed Out";
    default:
      return "Idle";
  }
}
