import type {
  AstroDomain,
  AstroSystem,
  CaseStudyStatus,
  IngestionStatus,
  RagSearchHitPayload,
  RuleBulkAction,
  RuleBulkActionRequestPayload,
  RuleStatus,
} from "../types/dev.ts";

export const MAX_PDF_UPLOAD_BYTES = 10 * 1024 * 1024;
export const MAX_PDF_UPLOAD_PAGES = 150;

export const ASTRO_SYSTEM_OPTIONS: readonly { value: AstroSystem; label: string }[] = [
  { value: "vedic", label: "Vedic (Parashari)" },
  { value: "kp", label: "KP System" },
  { value: "western", label: "Western Tropical" },
  { value: "lal_kitab", label: "Lal Kitab" },
  { value: "varshaphal", label: "Tajika Varshaphal" },
  { value: "prashna", label: "Prashna Horary" },
  { value: "remedies", label: "Safe Remedies" },
  { value: "general", label: "General Principles" },
];

export const ASTRO_DOMAIN_OPTIONS: readonly { value: AstroDomain; label: string }[] = [
  { value: "career", label: "Career & Vocation" },
  { value: "relationships", label: "Relationships & Marriage" },
  { value: "wealth", label: "Wealth & Finance" },
  { value: "health", label: "Health & Longevity" },
  { value: "timing", label: "Dashas & Transits" },
  { value: "dosha", label: "Doshas & Cancellations" },
  { value: "remedies", label: "Remedies & Ethics" },
  { value: "spirituality", label: "Dharma & Spirituality" },
  { value: "general", label: "General" },
];

export const RULE_STATUS_OPTIONS: readonly { value: RuleStatus; label: string }[] = [
  { value: "pending_review", label: "Pending Review" },
  { value: "approved", label: "Approved" },
  { value: "rejected", label: "Rejected" },
];

export const CASE_STUDY_STATUS_OPTIONS: readonly { value: CaseStudyStatus; label: string }[] = [
  { value: "draft", label: "Draft" },
  { value: "approved", label: "Approved" },
  { value: "archived", label: "Archived" },
];

export function validatePdfUploadCandidate(file: {
  name: string;
  size: number;
  type?: string;
}): string | null {
  const lowerName = file.name.trim().toLowerCase();
  const mime = (file.type ?? "").trim().toLowerCase();
  const isPdfMime = mime === "application/pdf" || mime === "";
  if (!lowerName.endsWith(".pdf") || !isPdfMime) {
    return "Select a valid .pdf document.";
  }
  if (file.size <= 0) {
    return "Selected PDF file is empty.";
  }
  if (file.size > MAX_PDF_UPLOAD_BYTES) {
    return "PDF exceeds the 10 MB upload limit.";
  }
  return null;
}

export function validateConditionJsonText(
  raw: string,
): { ok: true; value: Record<string, unknown> } | { ok: false; error: string } {
  const trimmed = raw.trim();
  if (!trimmed) {
    return { ok: true, value: {} };
  }
  try {
    const parsed: unknown = JSON.parse(trimmed);
    if (typeof parsed !== "object" || parsed === null || Array.isArray(parsed)) {
      return {
        ok: false,
        error: "Condition JSON must be an object (e.g. {\"planet\": \"Jupiter\"}).",
      };
    }
    return { ok: true, value: parsed as Record<string, unknown> };
  } catch (err) {
    const message = err instanceof Error ? err.message : "Invalid JSON syntax.";
    return { ok: false, error: message };
  }
}

export function buildRulesQueryString(filters: {
  status?: RuleStatus | "all";
  system?: AstroSystem | "all";
  domain?: AstroDomain | "all";
  search?: string;
  limit?: number;
  offset?: number;
}): string {
  const params = new URLSearchParams();
  if (filters.status && filters.status !== "all") {
    params.set("status", filters.status);
  }
  if (filters.system && filters.system !== "all") {
    params.set("system", filters.system);
  }
  if (filters.domain && filters.domain !== "all") {
    params.set("domain", filters.domain);
  }
  const cleanSearch = (filters.search ?? "").trim();
  if (cleanSearch) {
    params.set("search", cleanSearch);
  }
  if (typeof filters.limit === "number") {
    params.set("limit", String(filters.limit));
  }
  if (typeof filters.offset === "number") {
    params.set("offset", String(filters.offset));
  }
  const encoded = params.toString();
  return encoded ? `?${encoded}` : "";
}

export function buildRuleBulkPayload(params: {
  action: RuleBulkAction;
  selectedIds: readonly string[];
  selectAllMatching: boolean;
  filters: {
    status: RuleStatus | "all";
    system: AstroSystem | "all";
    domain: AstroDomain | "all";
    search: string;
  };
}): RuleBulkActionRequestPayload {
  if (params.selectAllMatching) {
    return {
      action: params.action,
      apply_to_filter: true,
      ...(params.filters.status !== "all" ? { status: params.filters.status } : {}),
      ...(params.filters.system !== "all" ? { system: params.filters.system } : {}),
      ...(params.filters.domain !== "all" ? { domain: params.filters.domain } : {}),
      ...(params.filters.search.trim() ? { search: params.filters.search.trim() } : {}),
    };
  }
  return {
    action: params.action,
    rule_ids: [...params.selectedIds],
  };
}

export function formatRrfScoreBreakdown(hit: RagSearchHitPayload): {
  rrfLabel: string;
  denseLabel: string;
  sparseLabel: string;
  fusionChannelsLabel: string;
} {
  const rrfLabel = hit.rrf_score.toFixed(5);
  const denseLabel =
    hit.dense_rank !== null
      ? `#${hit.dense_rank} (${hit.dense_similarity !== null ? (hit.dense_similarity * 100).toFixed(1) + "%" : "—"})`
      : "—";
  const sparseLabel =
    hit.sparse_rank !== null
      ? `#${hit.sparse_rank} (${hit.sparse_bm25_score !== null ? hit.sparse_bm25_score.toFixed(3) : "—"})`
      : "—";

  let fusionChannelsLabel = "Unmatched";
  if (hit.dense_rank !== null && hit.sparse_rank !== null) {
    fusionChannelsLabel = "Dense + Lexical";
  } else if (hit.dense_rank !== null) {
    fusionChannelsLabel = "Dense Vector Only";
  } else if (hit.sparse_rank !== null) {
    fusionChannelsLabel = "Lexical BM25 Only";
  }

  return { rrfLabel, denseLabel, sparseLabel, fusionChannelsLabel };
}

export function getRuleStatusBadgeStyle(status: RuleStatus): {
  label: string;
  className: string;
} {
  switch (status) {
    case "approved":
      return {
        label: "APPROVED",
        className: "border-[#2D6A4F] bg-[#EDF5F0] text-[#2D6A4F]",
      };
    case "pending_review":
      return {
        label: "PENDING REVIEW",
        className: "border-[#9A6B26] bg-[#FAF3E3] text-[#9A6B26]",
      };
    case "rejected":
      return {
        label: "REJECTED",
        className: "border-[#7C241D] bg-[#FAF0EE] text-[#7C241D]",
      };
  }
}

export function getIngestionStatusBadgeStyle(status: IngestionStatus): {
  label: string;
  className: string;
} {
  switch (status) {
    case "completed":
      return {
        label: "COMPLETED",
        className: "border-[#2D6A4F] bg-[#EDF5F0] text-[#2D6A4F]",
      };
    case "running":
      return {
        label: "RUNNING",
        className: "border-[#9A6B26] bg-[#FAF3E3] text-[#9A6B26]",
      };
    case "queued":
      return {
        label: "QUEUED",
        className: "border-[#D8CFC0] bg-[#F5F0E6] text-[#5C5449]",
      };
    case "failed":
      return {
        label: "FAILED",
        className: "border-[#7C241D] bg-[#FAF0EE] text-[#7C241D]",
      };
  }
}

export function buildCaseStudiesQueryString(filters: {
  status?: CaseStudyStatus | "all";
  system?: AstroSystem | "all";
  domain?: AstroDomain | "all";
  limit?: number;
  offset?: number;
}): string {
  const params = new URLSearchParams();
  if (filters.status && filters.status !== "all") {
    params.set("status", filters.status);
  }
  if (filters.system && filters.system !== "all") {
    params.set("system", filters.system);
  }
  if (filters.domain && filters.domain !== "all") {
    params.set("domain", filters.domain);
  }
  if (typeof filters.limit === "number") {
    params.set("limit", String(filters.limit));
  }
  if (typeof filters.offset === "number") {
    params.set("offset", String(filters.offset));
  }
  const encoded = params.toString();
  return encoded ? `?${encoded}` : "";
}

export function getCaseStudyStatusBadgeStyle(status: CaseStudyStatus): {
  label: string;
  className: string;
} {
  switch (status) {
    case "approved":
      return {
        label: "APPROVED",
        className: "border-[#2D6A4F] bg-[#EDF5F0] text-[#2D6A4F]",
      };
    case "draft":
      return {
        label: "DRAFT",
        className: "border-[#9A6B26] bg-[#FAF3E3] text-[#9A6B26]",
      };
    case "archived":
      return {
        label: "ARCHIVED",
        className: "border-[#D8CFC0] bg-[#F5F0E6] text-[#5C5449]",
      };
  }
}
