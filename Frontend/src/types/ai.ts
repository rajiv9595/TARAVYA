export interface AiSessionPayload {
  id: string;
  profile_id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface AiSessionListResponsePayload {
  items: AiSessionPayload[];
  total: number;
}

export interface CreateAiSessionRequestPayload {
  profile_id: string;
  title?: string;
}

export interface ConsultRequestPayload {
  message: string;
  kp_horary_number?: number | null;
}

export interface SpecialistSummaryPayload {
  system: string;
  stance: string;
  key_findings: string;
  timing_window: string;
  cited_facts: string[];
  cited_rule_ids: string[];
  confidence: number;
}

export interface CitedRulePayload {
  rule_id: string | null;
  rule_code: string;
  title: string;
  system: string;
  domain: string;
  source_book: string;
  source_reference: string;
  rrf_score: number;
}

export interface CitedCaseStudyPayload {
  case_study_id: string;
  domain: string;
  chart_summary: string;
  expert_guidance?: string;
  outcome_notes?: string;
  similarity_score: number;
}

export interface VerificationReportPayload {
  passed: boolean;
  checks_run: number;
  violations: string[];
  repaired: boolean;
  safety_bypass: boolean;
  is_greeting?: boolean;
}

export interface AiMessagePayload {
  id: string;
  session_id: string;
  role: "user" | "assistant";
  content: string;
  emotion_state: string | null;
  domain: string | null;
  convergence_score: number | null;
  convergence_label: string | null;
  deep_rethink_mode: boolean;
  compassionate_remedy_mode: boolean;
  specialist_summaries: SpecialistSummaryPayload[];
  cited_rules: CitedRulePayload[];
  cited_case_studies?: CitedCaseStudyPayload[];
  verification_report: VerificationReportPayload | null;
  safety_bypass: boolean;
  created_at: string;
}

export interface AiMessageListResponsePayload {
  session: AiSessionPayload;
  items: AiMessagePayload[];
}

export interface ConsultResponsePayload {
  session_id: string;
  user_message_id: string;
  assistant_message_id: string;
  response: string;
  emotion_state: string;
  domain: string;
  deep_rethink_mode: boolean;
  compassionate_remedy_mode: boolean;
  safety_bypass: boolean;
  convergence_score: number;
  convergence_label: string;
  specialist_summaries: SpecialistSummaryPayload[];
  cited_rules: CitedRulePayload[];
  cited_case_studies?: CitedCaseStudyPayload[];
  verification_report: VerificationReportPayload;
  created_at: string;
}
