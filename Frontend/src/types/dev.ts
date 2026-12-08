export type AstroSystem =
  | "vedic"
  | "kp"
  | "western"
  | "lal_kitab"
  | "varshaphal"
  | "prashna"
  | "remedies"
  | "general";

export type AstroDomain =
  | "career"
  | "relationships"
  | "health"
  | "wealth"
  | "spirituality"
  | "timing"
  | "remedies"
  | "dosha"
  | "general";

export type RuleStatus = "pending_review" | "approved" | "rejected";
export type CaseStudyStatus = "draft" | "approved" | "archived";
export type IngestionStatus = "queued" | "running" | "completed" | "failed";

export interface DevAccessResponsePayload {
  authorized: boolean;
  user_id: string;
  email: string;
  role: string;
  auth_reason: "developer_role" | "allowlisted_email";
}

export interface RuleSummaryCountsPayload {
  total: number;
  approved: number;
  pending_review: number;
  rejected: number;
  indexed_approved: number;
}

export interface AstrologicalRulePayload {
  id: string;
  rule_code: string;
  system: AstroSystem;
  domain: AstroDomain;
  title: string;
  condition_json: Record<string, unknown>;
  effect_text: string;
  source_book: string;
  source_reference: string;
  confidence: number;
  status: RuleStatus;
  ingestion_job_id: string | null;
  embedding_model: string | null;
  has_embedding: boolean;
  approved_by_user_id: string | null;
  approved_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface RuleListResponsePayload {
  items: AstrologicalRulePayload[];
  total: number;
  limit: number;
  offset: number;
  summary: RuleSummaryCountsPayload;
}

export interface RuleCreateRequestPayload {
  rule_code: string;
  system: AstroSystem;
  domain: AstroDomain;
  title: string;
  condition_json: Record<string, unknown>;
  effect_text: string;
  source_book: string;
  source_reference: string;
  confidence: number;
  status: RuleStatus;
}

export interface RulePatchRequestPayload {
  status?: RuleStatus;
  system?: AstroSystem;
  domain?: AstroDomain;
  title?: string;
  condition_json?: Record<string, unknown>;
  effect_text?: string;
  source_book?: string;
  source_reference?: string;
  confidence?: number;
}

export type RuleBulkAction = "approve" | "reject" | "delete";

export interface RuleBulkActionRequestPayload {
  action: RuleBulkAction;
  rule_ids?: string[];
  apply_to_filter?: boolean;
  status?: RuleStatus;
  system?: AstroSystem;
  domain?: AstroDomain;
  search?: string;
}

export interface RuleBulkActionResponsePayload {
  action: RuleBulkAction;
  affected_count: number;
  embedded_count: number;
  summary: RuleSummaryCountsPayload;
}

export interface TextIngestRequestPayload {
  source_title: string;
  source_book: string;
  system: AstroSystem;
  default_domain: AstroDomain;
  raw_text: string;
}

export interface IngestionJobPayload {
  id: string;
  background_job_id: string | null;
  source_type: "text" | "pdf";
  source_title: string;
  source_book: string;
  system: AstroSystem;
  default_domain: AstroDomain;
  status: IngestionStatus;
  chunk_count: number;
  extracted_rules_count: number;
  error_message: string | null;
  metadata_json: Record<string, unknown>;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
}

export interface IngestionJobListResponsePayload {
  items: IngestionJobPayload[];
  total: number;
}

export interface RagSearchRequestPayload {
  query: string;
  system?: AstroSystem | null;
  domain?: AstroDomain | null;
  limit: number;
  rrf_k: number;
}

export interface RagSearchHitPayload {
  rule: AstrologicalRulePayload;
  rrf_score: number;
  dense_rank: number | null;
  sparse_rank: number | null;
  dense_similarity: number | null;
  sparse_bm25_score: number | null;
}

export interface RagSearchResponsePayload {
  query: string;
  system_filter: AstroSystem | null;
  domain_filter: AstroDomain | null;
  rrf_k: number;
  embedding_model: string;
  dense_candidate_count: number;
  sparse_candidate_count: number;
  embed_latency_ms: number;
  dense_latency_ms: number;
  sparse_latency_ms: number;
  total_latency_ms: number;
  hits: RagSearchHitPayload[];
}

export interface CaseStudySummaryCountsPayload {
  total: number;
  draft: number;
  approved: number;
  archived: number;
  indexed_approved: number;
  dpo_ready: number;
}

export interface CaseStudyPayload {
  id: string;
  case_code: string;
  title: string;
  system: AstroSystem;
  domain: AstroDomain;
  chart_summary_text: string;
  question_text: string;
  ai_draft_text: string;
  expert_correction_text: string;
  outcome_notes: string;
  rating: number | null;
  signatures_json: Record<string, unknown>;
  source_reference: string;
  status: CaseStudyStatus;
  embedding_model: string | null;
  has_embedding: boolean;
  source_session_id: string | null;
  source_message_id: string | null;
  approved_by_user_id: string | null;
  approved_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface CaseStudyListResponsePayload {
  items: CaseStudyPayload[];
  total: number;
  limit: number;
  offset: number;
  summary: CaseStudySummaryCountsPayload;
}

export interface CaseStudyCaptureRequestPayload {
  session_id: string;
  message_id: string;
}

export interface CaseStudyCreateRequestPayload {
  case_code: string;
  title: string;
  system: AstroSystem;
  domain: AstroDomain;
  chart_summary_text: string;
  question_text: string;
  ai_draft_text: string;
  expert_correction_text: string;
  outcome_notes: string;
  rating: number | null;
  signatures_json?: Record<string, unknown>;
  source_reference?: string;
  status: CaseStudyStatus;
}

export interface CaseStudyPatchRequestPayload {
  status?: CaseStudyStatus;
  system?: AstroSystem;
  domain?: AstroDomain;
  title?: string;
  chart_summary_text?: string;
  question_text?: string;
  ai_draft_text?: string;
  expert_correction_text?: string;
  outcome_notes?: string;
  rating?: number | null;
  source_reference?: string;
}
