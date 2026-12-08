import {
  createTaravyaApiClient,
  type TaravyaApiClient,
} from "@taravya/shared/api/client";
import { parseTaravyaError, safeParseJson } from "@/lib/api-errors";
import { parseContentDispositionFilename } from "@/lib/milestone4-helpers";
import type { PaginatedProfilesResponse, ProfileCreateRequest, ProfileResponse } from "@/types/taravya";
import type {
  JobAcceptedResponsePayload,
  JobStatusResponsePayload,
  KundliReportRequestPayload,
  MatchmakingEnvelope,
  MatchmakingRequestPayload,
  PanchangRequestPayload,
  StandalonePanchangEnvelope,
} from "@/types/milestone4";
import type {
  JaiminiChartEnvelope,
  JaiminiChartRequestPayload,
  KPChartEnvelope,
  KPChartRequestPayload,
  NumerologyChartEnvelope,
  NumerologyChartRequestPayload,
  WesternChartEnvelope,
  WesternChartRequestPayload,
} from "@/types/multi-system";
import type {
  LocationAutocompleteRequestPayload,
  LocationAutocompleteResponsePayload,
} from "@/types/locations";
import type {
  TransitEventsEnvelope,
  TransitEventsRequestPayload,
  TransitSnapshotEnvelope,
  TransitSnapshotRequestPayload,
} from "@/types/transits";
import type {
  DoshasAndRemediesEnvelope,
  DoshasAndRemediesRequestPayload,
  PrashnaEnvelope,
  PrashnaRequestPayload,
  VarshaphalEnvelope,
  VarshaphalRequestPayload,
} from "@/types/m6-engines";
import type { VedicChartEnvelope, VedicChartRequestPayload } from "@/types/vedic";
import type {
  AiMessageListResponsePayload,
  AiSessionListResponsePayload,
  AiSessionPayload,
  ConsultRequestPayload,
  ConsultResponsePayload,
  CreateAiSessionRequestPayload,
} from "@/types/ai";
import type {
  MuhurtaPatrikaPdfDownloadResult,
  MuhurtaSearchRequestPayload,
  MuhurtaSearchResponsePayload,
  PatrikaPdfRequestPayload,
} from "@/types/muhurta";
import type {
  AstrologicalRulePayload,
  CaseStudyCaptureRequestPayload,
  CaseStudyCreateRequestPayload,
  CaseStudyListResponsePayload,
  CaseStudyPatchRequestPayload,
  CaseStudyPayload,
  DevAccessResponsePayload,
  IngestionJobListResponsePayload,
  IngestionJobPayload,
  RagSearchRequestPayload,
  RagSearchResponsePayload,
  RuleBulkActionRequestPayload,
  RuleBulkActionResponsePayload,
  RuleCreateRequestPayload,
  RuleListResponsePayload,
  RulePatchRequestPayload,
  TextIngestRequestPayload,
} from "@/types/dev";

export function getPublicApiBaseUrl(): string {
  const raw = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8080";
  return raw.replace(/\/+$/, "");
}

export interface ApiFetchAuthContext {
  getAccessToken: () => string | null;
  refreshAccessToken: () => Promise<string | null>;
}

const webClientCache = new WeakMap<ApiFetchAuthContext, TaravyaApiClient>();

function getWebClient(auth: ApiFetchAuthContext): TaravyaApiClient {
  const existing = webClientCache.get(auth);
  if (existing && existing.baseUrl === getPublicApiBaseUrl()) {
    return existing;
  }
  const client = createTaravyaApiClient({
    baseUrl: getPublicApiBaseUrl(),
    platform: "web",
    credentialsMode: "omit",
    sendPlatformHeader: false,
    refreshAccessTokenOverride: auth.refreshAccessToken,
    tokenStorage: {
      getAccessToken: () => auth.getAccessToken(),
      setAccessToken: () => undefined,
      getRefreshToken: () => null,
      setRefreshToken: () => undefined,
      clearTokens: () => undefined,
    },
  });
  webClientCache.set(auth, client);
  return client;
}

export function apiFetch<T>(
  path: string,
  auth: ApiFetchAuthContext,
  init: RequestInit = {},
): Promise<{ data: T; headers: Headers }> {
  return getWebClient(auth).apiFetch<T>(path, init);
}

export function fetchProfilesPage(
  auth: ApiFetchAuthContext,
  params: { limit?: number; offset?: number } = {},
): Promise<PaginatedProfilesResponse> {
  return getWebClient(auth).fetchProfilesPage(params);
}

export function createBirthProfile(
  auth: ApiFetchAuthContext,
  payload: ProfileCreateRequest,
  idempotencyKey: string,
): Promise<{ profile: ProfileResponse; replayed: boolean }> {
  return getWebClient(auth).createBirthProfile(payload, idempotencyKey);
}

export function fetchVedicChart(
  auth: ApiFetchAuthContext,
  payload: VedicChartRequestPayload,
): Promise<{ chart: VedicChartEnvelope; headerCacheStatus: string | null }> {
  return getWebClient(auth).fetchVedicChart(payload);
}

export function fetchKPChart(
  auth: ApiFetchAuthContext,
  payload: KPChartRequestPayload,
): Promise<{ chart: KPChartEnvelope; headerCacheStatus: string | null }> {
  return getWebClient(auth).fetchKPChart(payload);
}

export function fetchJaiminiChart(
  auth: ApiFetchAuthContext,
  payload: JaiminiChartRequestPayload,
): Promise<{ chart: JaiminiChartEnvelope; headerCacheStatus: string | null }> {
  return getWebClient(auth).fetchJaiminiChart(payload);
}

export function fetchWesternChart(
  auth: ApiFetchAuthContext,
  payload: WesternChartRequestPayload,
): Promise<{ chart: WesternChartEnvelope; headerCacheStatus: string | null }> {
  return getWebClient(auth).fetchWesternChart(payload);
}

export function fetchNumerologyChart(
  auth: ApiFetchAuthContext,
  payload: NumerologyChartRequestPayload,
): Promise<{ chart: NumerologyChartEnvelope; headerCacheStatus: string | null }> {
  return getWebClient(auth).fetchNumerologyChart(payload);
}

export function fetchMatchmaking(
  auth: ApiFetchAuthContext,
  payload: MatchmakingRequestPayload,
): Promise<{ chart: MatchmakingEnvelope; headerCacheStatus: string | null }> {
  return getWebClient(auth).fetchMatchmaking(payload);
}

export function fetchStandalonePanchang(
  auth: ApiFetchAuthContext,
  payload: PanchangRequestPayload,
): Promise<{ chart: StandalonePanchangEnvelope; headerCacheStatus: string | null }> {
  return getWebClient(auth).fetchStandalonePanchang(payload);
}

export function fetchTransitSnapshot(
  auth: ApiFetchAuthContext,
  payload: TransitSnapshotRequestPayload,
): Promise<{ chart: TransitSnapshotEnvelope; headerCacheStatus: string | null }> {
  return getWebClient(auth).fetchTransitSnapshot(payload);
}

export function fetchTransitEvents(
  auth: ApiFetchAuthContext,
  payload: TransitEventsRequestPayload,
): Promise<{ chart: TransitEventsEnvelope; headerCacheStatus: string | null }> {
  return getWebClient(auth).fetchTransitEvents(payload);
}

export function fetchVarshaphalChart(
  auth: ApiFetchAuthContext,
  payload: VarshaphalRequestPayload,
): Promise<{ chart: VarshaphalEnvelope; headerCacheStatus: string | null }> {
  return getWebClient(auth).fetchVarshaphalChart(payload);
}

export function fetchPrashnaChart(
  auth: ApiFetchAuthContext,
  payload: PrashnaRequestPayload,
): Promise<{ chart: PrashnaEnvelope; headerCacheStatus: string | null }> {
  return getWebClient(auth).fetchPrashnaChart(payload);
}

export function fetchDoshasAndRemedies(
  auth: ApiFetchAuthContext,
  payload: DoshasAndRemediesRequestPayload,
): Promise<{ chart: DoshasAndRemediesEnvelope; headerCacheStatus: string | null }> {
  return getWebClient(auth).fetchDoshasAndRemedies(payload);
}

export function enqueueKundliReport(
  auth: ApiFetchAuthContext,
  payload: KundliReportRequestPayload,
  idempotencyKey: string,
): Promise<{ accepted: JobAcceptedResponsePayload; replayed: boolean }> {
  return getWebClient(auth).enqueueKundliReport(payload, idempotencyKey);
}

export function fetchJobStatus(
  auth: ApiFetchAuthContext,
  jobId: string,
): Promise<JobStatusResponsePayload> {
  return getWebClient(auth).fetchJobStatus(jobId);
}

export function downloadKundliPdf(
  auth: ApiFetchAuthContext,
  jobId: string,
  fallbackFilename: string,
): Promise<{ blob: Blob; filename: string; sha256Hex: string | null }> {
  return getWebClient(auth).downloadKundliPdf(jobId, fallbackFilename);
}

export function autocompleteLocations(
  auth: ApiFetchAuthContext,
  payload: LocationAutocompleteRequestPayload,
  signal?: AbortSignal,
): Promise<LocationAutocompleteResponsePayload> {
  return getWebClient(auth).autocompleteLocations(payload, signal);
}

export function createAiSession(
  auth: ApiFetchAuthContext,
  payload: CreateAiSessionRequestPayload,
): Promise<AiSessionPayload> {
  return getWebClient(auth).createAiSession(payload);
}

export function fetchAiSessions(
  auth: ApiFetchAuthContext,
  profileId?: string,
): Promise<AiSessionListResponsePayload> {
  return getWebClient(auth).fetchAiSessions(profileId);
}

export function fetchAiSessionMessages(
  auth: ApiFetchAuthContext,
  sessionId: string,
): Promise<AiMessageListResponsePayload> {
  return getWebClient(auth).fetchAiSessionMessages(sessionId);
}

export function consultAiAstrologer(
  auth: ApiFetchAuthContext,
  sessionId: string,
  payload: ConsultRequestPayload,
): Promise<ConsultResponsePayload> {
  return getWebClient(auth).consultAiAstrologer(sessionId, payload);
}

export function fetchMuhurtaSearch(
  auth: ApiFetchAuthContext,
  payload: MuhurtaSearchRequestPayload,
): Promise<MuhurtaSearchResponsePayload> {
  return getWebClient(auth).fetchMuhurtaSearch(payload);
}

export function downloadMuhurtaPatrikaPdf(
  auth: ApiFetchAuthContext,
  payload: PatrikaPdfRequestPayload,
  fallbackFilename?: string,
): Promise<MuhurtaPatrikaPdfDownloadResult> {
  return getWebClient(auth).downloadMuhurtaPatrikaPdf(payload, fallbackFilename);
}

// ============================================================================
// Web-Only Developer Gateway Endpoints (/dev)
// ============================================================================

export async function checkDevAccess(
  auth: ApiFetchAuthContext,
): Promise<DevAccessResponsePayload> {
  const { data } = await apiFetch<DevAccessResponsePayload>(
    "/api/v1/dev/access",
    auth,
    { method: "GET" },
  );
  return data;
}

export async function fetchDevRules(
  auth: ApiFetchAuthContext,
  queryString = "",
): Promise<RuleListResponsePayload> {
  const { data } = await apiFetch<RuleListResponsePayload>(
    `/api/v1/dev/rules${queryString}`,
    auth,
    { method: "GET" },
  );
  return data;
}

export async function createDevRule(
  auth: ApiFetchAuthContext,
  payload: RuleCreateRequestPayload,
): Promise<AstrologicalRulePayload> {
  const { data } = await apiFetch<AstrologicalRulePayload>(
    "/api/v1/dev/rules",
    auth,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
  return data;
}

export async function patchDevRule(
  auth: ApiFetchAuthContext,
  ruleId: string,
  payload: RulePatchRequestPayload,
): Promise<AstrologicalRulePayload> {
  const { data } = await apiFetch<AstrologicalRulePayload>(
    `/api/v1/dev/rules/${encodeURIComponent(ruleId)}`,
    auth,
    {
      method: "PATCH",
      body: JSON.stringify(payload),
    },
  );
  return data;
}

export async function bulkDevRulesAction(
  auth: ApiFetchAuthContext,
  payload: RuleBulkActionRequestPayload,
): Promise<RuleBulkActionResponsePayload> {
  const { data } = await apiFetch<RuleBulkActionResponsePayload>(
    "/api/v1/dev/rules/bulk",
    auth,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
  return data;
}

export async function fetchDevIngestionJobs(
  auth: ApiFetchAuthContext,
  limit = 20,
): Promise<IngestionJobListResponsePayload> {
  const { data } = await apiFetch<IngestionJobListResponsePayload>(
    `/api/v1/dev/ingest?limit=${limit}`,
    auth,
    { method: "GET" },
  );
  return data;
}

export async function submitDevTextIngestion(
  auth: ApiFetchAuthContext,
  payload: TextIngestRequestPayload,
): Promise<IngestionJobPayload> {
  const { data } = await apiFetch<IngestionJobPayload>(
    "/api/v1/dev/ingest",
    auth,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
  return data;
}

export async function submitDevPdfIngestion(
  auth: ApiFetchAuthContext,
  formData: FormData,
): Promise<IngestionJobPayload> {
  const { data } = await apiFetch<IngestionJobPayload>(
    "/api/v1/dev/ingest",
    auth,
    {
      method: "POST",
      body: formData,
    },
  );
  return data;
}

export async function fetchDevIngestionJob(
  auth: ApiFetchAuthContext,
  jobId: string,
): Promise<IngestionJobPayload> {
  const { data } = await apiFetch<IngestionJobPayload>(
    `/api/v1/dev/ingest/${encodeURIComponent(jobId)}`,
    auth,
    { method: "GET" },
  );
  return data;
}

export async function searchDevRag(
  auth: ApiFetchAuthContext,
  payload: RagSearchRequestPayload,
): Promise<RagSearchResponsePayload> {
  const { data } = await apiFetch<RagSearchResponsePayload>(
    "/api/v1/dev/rag/search",
    auth,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
  return data;
}

export async function fetchDevCaseStudies(
  auth: ApiFetchAuthContext,
  queryString = "",
): Promise<CaseStudyListResponsePayload> {
  const { data } = await apiFetch<CaseStudyListResponsePayload>(
    `/api/v1/dev/case-studies${queryString}`,
    auth,
    { method: "GET" },
  );
  return data;
}

export async function captureDevCaseStudy(
  auth: ApiFetchAuthContext,
  payload: CaseStudyCaptureRequestPayload,
): Promise<CaseStudyPayload> {
  const { data } = await apiFetch<CaseStudyPayload>(
    "/api/v1/dev/case-studies/capture",
    auth,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
  return data;
}

export async function createDevCaseStudy(
  auth: ApiFetchAuthContext,
  payload: CaseStudyCreateRequestPayload,
): Promise<CaseStudyPayload> {
  const { data } = await apiFetch<CaseStudyPayload>(
    "/api/v1/dev/case-studies",
    auth,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
  return data;
}

export async function patchDevCaseStudy(
  auth: ApiFetchAuthContext,
  caseStudyId: string,
  payload: CaseStudyPatchRequestPayload,
): Promise<CaseStudyPayload> {
  const { data } = await apiFetch<CaseStudyPayload>(
    `/api/v1/dev/case-studies/${encodeURIComponent(caseStudyId)}`,
    auth,
    {
      method: "PATCH",
      body: JSON.stringify(payload),
    },
  );
  return data;
}

export async function downloadDevDpoDataset(
  auth: ApiFetchAuthContext,
  queryString = "",
): Promise<{ blob: Blob; filename: string; recordCount: number }> {
  const response = await getWebClient(auth).fetchRawWithAuthRetry(
    `/api/v1/dev/case-studies/export/dpo${queryString}`,
    { method: "GET" },
  );
  if (!response.ok) {
    const errBody = await safeParseJson(response);
    throw parseTaravyaError(response.status, errBody, response.headers);
  }
  const blob = await response.blob();
  const filename = parseContentDispositionFilename(
    response.headers.get("Content-Disposition"),
    "taravya_dpo_dataset.jsonl",
  );
  const countRaw = response.headers.get("X-DPO-Record-Count");
  const parsedCount = countRaw ? Number.parseInt(countRaw, 10) : 0;
  return {
    blob,
    filename,
    recordCount: Number.isFinite(parsedCount) ? parsedCount : 0,
  };
}
