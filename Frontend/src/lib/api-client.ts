import { parseTaravyaError, safeParseJson, TaravyaApiError } from "@/lib/api-errors";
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

function rethrowIfAborted(err: unknown, signal?: AbortSignal | null): void {
  if (
    signal?.aborted ||
    (err instanceof DOMException && err.name === "AbortError") ||
    (typeof err === "object" &&
      err !== null &&
      "name" in err &&
      (err as { name?: unknown }).name === "AbortError")
  ) {
    throw err;
  }
}

async function fetchWithAuthRetry(
  path: string,
  auth: ApiFetchAuthContext,
  init: RequestInit = {},
): Promise<Response> {
  const baseUrl = getPublicApiBaseUrl();
  const url = `${baseUrl}${path}`;

  const execute = async (token: string | null): Promise<Response> => {
    const headers = new Headers(init.headers);
    if (token) {
      headers.set("Authorization", `Bearer ${token}`);
    }
    if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
      headers.set("Content-Type", "application/json");
    }
    return fetch(url, {
      ...init,
      headers,
      credentials: "omit",
    });
  };

  let token = auth.getAccessToken();
  if (!token) {
    token = await auth.refreshAccessToken();
  }

  let response: Response;
  try {
    response = await execute(token);
  } catch (err) {
    rethrowIfAborted(err, init.signal);
    throw new TaravyaApiError({
      status: 0,
      code: "NETWORK_ERROR",
      message: "Unable to connect right now. Please try again in a moment.",
    });
  }

  if (response.status === 401) {
    const refreshedToken = await auth.refreshAccessToken();
    if (refreshedToken) {
      try {
        response = await execute(refreshedToken);
      } catch (err) {
        rethrowIfAborted(err, init.signal);
        throw new TaravyaApiError({
          status: 0,
          code: "NETWORK_ERROR",
          message: "Connection interrupted. Please try again.",
        });
      }
    }
  }

  return response;
}

export async function apiFetch<T>(
  path: string,
  auth: ApiFetchAuthContext,
  init: RequestInit = {},
): Promise<{ data: T; headers: Headers }> {
  const response = await fetchWithAuthRetry(path, auth, init);
  const body = await safeParseJson(response);
  if (!response.ok) {
    throw parseTaravyaError(response.status, body, response.headers);
  }

  return { data: body as T, headers: response.headers };
}

export async function fetchProfilesPage(
  auth: ApiFetchAuthContext,
  params: { limit?: number; offset?: number } = {},
): Promise<PaginatedProfilesResponse> {
  const limit = params.limit ?? 20;
  const offset = params.offset ?? 0;
  const { data } = await apiFetch<PaginatedProfilesResponse>(
    `/api/v1/profiles?limit=${limit}&offset=${offset}`,
    auth,
    { method: "GET" },
  );
  return data;
}

export async function createBirthProfile(
  auth: ApiFetchAuthContext,
  payload: ProfileCreateRequest,
  idempotencyKey: string,
): Promise<{ profile: ProfileResponse; replayed: boolean }> {
  const { data, headers } = await apiFetch<ProfileResponse>("/api/v1/profiles", auth, {
    method: "POST",
    headers: {
      "Idempotency-Key": idempotencyKey,
    },
    body: JSON.stringify(payload),
  });
  return {
    profile: data,
    replayed: headers.get("X-Idempotency-Replayed") === "true",
  };
}

async function postChartEnvelope<TRequest, TEnvelope>(
  path: string,
  auth: ApiFetchAuthContext,
  payload: TRequest,
): Promise<{ chart: TEnvelope; headerCacheStatus: string | null }> {
  const { data, headers } = await apiFetch<TEnvelope>(path, auth, {
    method: "POST",
    body: JSON.stringify(payload),
  });
  return {
    chart: data,
    headerCacheStatus: headers.get("X-Cache-Status"),
  };
}

export function fetchVedicChart(
  auth: ApiFetchAuthContext,
  payload: VedicChartRequestPayload,
): Promise<{ chart: VedicChartEnvelope; headerCacheStatus: string | null }> {
  return postChartEnvelope<VedicChartRequestPayload, VedicChartEnvelope>(
    "/api/v1/charts/vedic",
    auth,
    payload,
  );
}

export function fetchKPChart(
  auth: ApiFetchAuthContext,
  payload: KPChartRequestPayload,
): Promise<{ chart: KPChartEnvelope; headerCacheStatus: string | null }> {
  return postChartEnvelope<KPChartRequestPayload, KPChartEnvelope>(
    "/api/v1/charts/kp",
    auth,
    payload,
  );
}

export function fetchJaiminiChart(
  auth: ApiFetchAuthContext,
  payload: JaiminiChartRequestPayload,
): Promise<{ chart: JaiminiChartEnvelope; headerCacheStatus: string | null }> {
  return postChartEnvelope<JaiminiChartRequestPayload, JaiminiChartEnvelope>(
    "/api/v1/charts/jaimini",
    auth,
    payload,
  );
}

export function fetchWesternChart(
  auth: ApiFetchAuthContext,
  payload: WesternChartRequestPayload,
): Promise<{ chart: WesternChartEnvelope; headerCacheStatus: string | null }> {
  return postChartEnvelope<WesternChartRequestPayload, WesternChartEnvelope>(
    "/api/v1/charts/western",
    auth,
    payload,
  );
}

export function fetchNumerologyChart(
  auth: ApiFetchAuthContext,
  payload: NumerologyChartRequestPayload,
): Promise<{ chart: NumerologyChartEnvelope; headerCacheStatus: string | null }> {
  return postChartEnvelope<NumerologyChartRequestPayload, NumerologyChartEnvelope>(
    "/api/v1/charts/numerology",
    auth,
    payload,
  );
}

export function fetchMatchmaking(
  auth: ApiFetchAuthContext,
  payload: MatchmakingRequestPayload,
): Promise<{ chart: MatchmakingEnvelope; headerCacheStatus: string | null }> {
  return postChartEnvelope<MatchmakingRequestPayload, MatchmakingEnvelope>(
    "/api/v1/matchmaking",
    auth,
    payload,
  );
}

export function fetchStandalonePanchang(
  auth: ApiFetchAuthContext,
  payload: PanchangRequestPayload,
): Promise<{ chart: StandalonePanchangEnvelope; headerCacheStatus: string | null }> {
  return postChartEnvelope<PanchangRequestPayload, StandalonePanchangEnvelope>(
    "/api/v1/panchang",
    auth,
    payload,
  );
}

export function fetchTransitSnapshot(
  auth: ApiFetchAuthContext,
  payload: TransitSnapshotRequestPayload,
): Promise<{ chart: TransitSnapshotEnvelope; headerCacheStatus: string | null }> {
  return postChartEnvelope<TransitSnapshotRequestPayload, TransitSnapshotEnvelope>(
    "/api/v1/transits/snapshot",
    auth,
    payload,
  );
}

export function fetchTransitEvents(
  auth: ApiFetchAuthContext,
  payload: TransitEventsRequestPayload,
): Promise<{ chart: TransitEventsEnvelope; headerCacheStatus: string | null }> {
  return postChartEnvelope<TransitEventsRequestPayload, TransitEventsEnvelope>(
    "/api/v1/transits/events",
    auth,
    payload,
  );
}

export function fetchVarshaphalChart(
  auth: ApiFetchAuthContext,
  payload: VarshaphalRequestPayload,
): Promise<{ chart: VarshaphalEnvelope; headerCacheStatus: string | null }> {
  return postChartEnvelope<VarshaphalRequestPayload, VarshaphalEnvelope>(
    "/api/v1/charts/varshaphal",
    auth,
    payload,
  );
}

export function fetchPrashnaChart(
  auth: ApiFetchAuthContext,
  payload: PrashnaRequestPayload,
): Promise<{ chart: PrashnaEnvelope; headerCacheStatus: string | null }> {
  return postChartEnvelope<PrashnaRequestPayload, PrashnaEnvelope>(
    "/api/v1/charts/prashna",
    auth,
    payload,
  );
}

export function fetchDoshasAndRemedies(
  auth: ApiFetchAuthContext,
  payload: DoshasAndRemediesRequestPayload,
): Promise<{ chart: DoshasAndRemediesEnvelope; headerCacheStatus: string | null }> {
  return postChartEnvelope<DoshasAndRemediesRequestPayload, DoshasAndRemediesEnvelope>(
    "/api/v1/charts/analysis/doshas-and-remedies",
    auth,
    payload,
  );
}

export async function enqueueKundliReport(
  auth: ApiFetchAuthContext,
  payload: KundliReportRequestPayload,
  idempotencyKey: string,
): Promise<{ accepted: JobAcceptedResponsePayload; replayed: boolean }> {
  const { data, headers } = await apiFetch<JobAcceptedResponsePayload>(
    "/api/v1/reports/kundli",
    auth,
    {
      method: "POST",
      headers: {
        "Idempotency-Key": idempotencyKey,
      },
      body: JSON.stringify(payload),
    },
  );
  return {
    accepted: data,
    replayed: headers.get("X-Idempotency-Replayed") === "true",
  };
}

export async function fetchJobStatus(
  auth: ApiFetchAuthContext,
  jobId: string,
): Promise<JobStatusResponsePayload> {
  const { data } = await apiFetch<JobStatusResponsePayload>(
    `/api/v1/jobs/${encodeURIComponent(jobId)}`,
    auth,
    { method: "GET" },
  );
  return data;
}

export async function downloadKundliPdf(
  auth: ApiFetchAuthContext,
  jobId: string,
  fallbackFilename: string,
): Promise<{ blob: Blob; filename: string; sha256Hex: string | null }> {
  const response = await fetchWithAuthRetry(
    `/api/v1/reports/${encodeURIComponent(jobId)}/download`,
    auth,
    { method: "GET" },
  );
  if (!response.ok) {
    const errBody = await safeParseJson(response);
    throw parseTaravyaError(response.status, errBody, response.headers);
  }
  const blob = await response.blob();
  const filename = parseContentDispositionFilename(
    response.headers.get("Content-Disposition"),
    fallbackFilename,
  );
  return {
    blob,
    filename,
    sha256Hex: response.headers.get("X-Artifact-SHA256"),
  };
}

export async function autocompleteLocations(
  auth: ApiFetchAuthContext,
  payload: LocationAutocompleteRequestPayload,
  signal?: AbortSignal,
): Promise<LocationAutocompleteResponsePayload> {
  const { data } = await apiFetch<LocationAutocompleteResponsePayload>(
    "/api/v1/locations/autocomplete",
    auth,
    {
      method: "POST",
      body: JSON.stringify(payload),
      signal,
    },
  );
  return data;
}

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
  const response = await fetchWithAuthRetry(
    `/api/v1/dev/case-studies/export/dpo${queryString}`,
    auth,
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

export async function createAiSession(
  auth: ApiFetchAuthContext,
  payload: CreateAiSessionRequestPayload,
): Promise<AiSessionPayload> {
  const { data } = await apiFetch<AiSessionPayload>("/api/v1/ai/sessions", auth, {
    method: "POST",
    body: JSON.stringify(payload),
  });
  return data;
}

export async function fetchAiSessions(
  auth: ApiFetchAuthContext,
  profileId?: string,
): Promise<AiSessionListResponsePayload> {
  const qs = profileId ? `?profile_id=${encodeURIComponent(profileId)}` : "";
  const { data } = await apiFetch<AiSessionListResponsePayload>(
    `/api/v1/ai/sessions${qs}`,
    auth,
    { method: "GET" },
  );
  return data;
}

export async function fetchAiSessionMessages(
  auth: ApiFetchAuthContext,
  sessionId: string,
): Promise<AiMessageListResponsePayload> {
  const { data } = await apiFetch<AiMessageListResponsePayload>(
    `/api/v1/ai/sessions/${encodeURIComponent(sessionId)}/messages`,
    auth,
    { method: "GET" },
  );
  return data;
}

export async function consultAiAstrologer(
  auth: ApiFetchAuthContext,
  sessionId: string,
  payload: ConsultRequestPayload,
): Promise<ConsultResponsePayload> {
  const { data } = await apiFetch<ConsultResponsePayload>(
    `/api/v1/ai/sessions/${encodeURIComponent(sessionId)}/consult`,
    auth,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
  return data;
}
