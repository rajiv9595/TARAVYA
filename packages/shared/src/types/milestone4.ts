import type { DstAmbiguityPolicy } from "./taravya.ts";
import type {
  AyanamsaOption,
  ChartResponseRaw,
  NodeTypeOption,
  PanchangAlmanacPayload,
  PanchangPayload,
  SunriseConventionOption,
  VedicChartRequestPayload,
} from "./vedic.ts";

export type { PanchangAlmanacPayload };

export interface MatchmakingRequestPayload {
  bride_profile_id: string;
  groom_profile_id: string;
  ayanamsa: AyanamsaOption;
  node_type: NodeTypeOption;
  include_house_2_manglik: boolean;
  manglik_from_moon: boolean;
  manglik_from_venus: boolean;
  manglik_apply_cancellations: boolean;
}

export interface AshtakootaPayload {
  varna: number;
  vashya: number;
  tara: number;
  yoni: number;
  graha_maitri: number;
  gana: number;
  bhakoot: number;
  nadi: number;
  total_points: number;
  max_points: number;
  bhakoot_dosha: boolean;
  bhakoot_exception_reasons: string[];
  nadi_dosha: boolean;
  nadi_exception_reasons: string[];
}

export interface ManglikEvaluationPayload {
  mars_house_from_lagna: number;
  mars_house_from_moon: number;
  mars_house_from_venus: number;
  is_manglik_from_lagna: boolean;
  is_manglik_from_moon: boolean;
  is_manglik_from_venus: boolean;
  is_manglik_raw: boolean;
  cancellation_reasons: string[];
  is_manglik_effective: boolean;
}

export interface MatchmakingPayload {
  bride_profile_id: string;
  groom_profile_id: string;
  ashtakoota: AshtakootaPayload;
  bride_manglik: ManglikEvaluationPayload;
  groom_manglik: ManglikEvaluationPayload;
}

export interface MatchmakingEnvelope extends Omit<ChartResponseRaw, "payload"> {
  payload: MatchmakingPayload;
}

export interface PanchangRequestPayload {
  profile_id?: string | null;
  local_date?: string | null;
  local_time?: string | null;
  latitude?: number | null;
  longitude?: number | null;
  iana_timezone?: string | null;
  dst_ambiguity_policy: DstAmbiguityPolicy;
  ayanamsa: AyanamsaOption;
  node_type: NodeTypeOption;
  sunrise_convention: SunriseConventionOption;
  include_almanac?: boolean;
}

export type PanchangInputMode =
  | {
      mode: "profile";
      profileId: string;
      dstPolicy: DstAmbiguityPolicy;
      ayanamsa: AyanamsaOption;
      nodeType: NodeTypeOption;
      sunriseConvention: SunriseConventionOption;
      includeAlmanac?: boolean;
    }
  | {
      mode: "adhoc";
      localDate: string;
      localTime: string;
      latitude: number;
      longitude: number;
      ianaTimezone?: string | null;
      dstPolicy: DstAmbiguityPolicy;
      ayanamsa: AyanamsaOption;
      nodeType: NodeTypeOption;
      sunriseConvention: SunriseConventionOption;
      includeAlmanac?: boolean;
    };

export interface StandalonePanchangEnvelope extends Omit<ChartResponseRaw, "payload"> {
  payload: PanchangPayload;
}

export type KundliReportRequestPayload = VedicChartRequestPayload;

export type JobStatusValue =
  | "queued"
  | "running"
  | "completed"
  | "failed"
  | "dead_lettered";

export interface JobResultMetadataPayload {
  storage_key?: string;
  content_type?: string;
  size_bytes?: number;
  sha256_hex?: string;
  snapshot_id?: string | null;
  [key: string]: unknown;
}

export interface JobAcceptedResponsePayload {
  id: string;
  job_type: string;
  status: string;
  profile_id: string | null;
  correlation_id?: string | null;
  status_url: string;
  download_url: string;
  created_at: string;
}

export interface JobStatusResponsePayload {
  id: string;
  job_type: string;
  status: string;
  profile_id: string | null;
  correlation_id?: string | null;
  attempts: number;
  max_attempts: number;
  result_metadata?: JobResultMetadataPayload | null;
  error_message?: string | null;
  download_url?: string | null;
  created_at: string;
  updated_at: string;
  completed_at?: string | null;
}

export interface TrackedPdfJobRecord {
  jobId: string;
  profileId: string | null;
  profileName: string;
  configSummary: string;
  status: string;
  attempts: number;
  maxAttempts: number;
  correlationId: string | null;
  idempotencyKey: string | null;
  replayed: boolean;
  createdAt: string;
  updatedAt: string | null;
  completedAt: string | null;
  resultMetadata: JobResultMetadataPayload | null;
  errorMessage: string | null;
  pollCount: number;
}
