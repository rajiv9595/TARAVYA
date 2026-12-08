import { parseTaravyaError, safeParseJson, TaravyaApiError } from "../helpers/api-errors.ts";
import { parseContentDispositionFilename } from "../helpers/milestone4-helpers.ts";
import type {
  AiMessageListResponsePayload,
  AiSessionListResponsePayload,
  AiSessionPayload,
  ConsultRequestPayload,
  ConsultResponsePayload,
  CreateAiSessionRequestPayload,
} from "../types/ai.ts";
import type {
  LocationAutocompleteRequestPayload,
  LocationAutocompleteResponsePayload,
} from "../types/locations.ts";
import type {
  DoshasAndRemediesEnvelope,
  DoshasAndRemediesRequestPayload,
  PrashnaEnvelope,
  PrashnaRequestPayload,
  VarshaphalEnvelope,
  VarshaphalRequestPayload,
} from "../types/m6-engines.ts";
import type {
  JobAcceptedResponsePayload,
  JobStatusResponsePayload,
  KundliReportRequestPayload,
  MatchmakingEnvelope,
  MatchmakingRequestPayload,
  PanchangRequestPayload,
  StandalonePanchangEnvelope,
} from "../types/milestone4.ts";
import type {
  JaiminiChartEnvelope,
  JaiminiChartRequestPayload,
  KPChartEnvelope,
  KPChartRequestPayload,
  NumerologyChartEnvelope,
  NumerologyChartRequestPayload,
  WesternChartEnvelope,
  WesternChartRequestPayload,
} from "../types/multi-system.ts";
import type {
  AuthLoginRequest,
  AuthRegisterRequest,
  AuthTokenResponse,
  HealthLiveResponse,
  HealthReadyResponse,
  PaginatedProfilesResponse,
  ProfileCreateRequest,
  ProfileResponse,
  UserResponse,
} from "../types/taravya.ts";
import type {
  MuhurtaPatrikaPdfDownloadResult,
  MuhurtaSearchRequestPayload,
  MuhurtaSearchResponsePayload,
  PatrikaPdfRequestPayload,
} from "../types/muhurta.ts";
import type {
  TransitEventsEnvelope,
  TransitEventsRequestPayload,
  TransitSnapshotEnvelope,
  TransitSnapshotRequestPayload,
} from "../types/transits.ts";
import type { VedicChartEnvelope, VedicChartRequestPayload } from "../types/vedic.ts";

export type TaravyaClientPlatform = "web" | "mobile";

export interface TokenStorageAdapter {
  getAccessToken: () => string | null | Promise<string | null>;
  setAccessToken: (token: string | null) => void | Promise<void>;
  getRefreshToken: () => string | null | Promise<string | null>;
  setRefreshToken: (token: string | null) => void | Promise<void>;
  clearTokens: () => void | Promise<void>;
}

export interface TaravyaApiClientConfig {
  baseUrl: string;
  platform: TaravyaClientPlatform;
  tokenStorage: TokenStorageAdapter;
  fetchImpl?: typeof fetch;
  /** Explicit override for Web BFF refresh flows (e.g. Next.js /api/auth/refresh). */
  refreshAccessTokenOverride?: () => Promise<string | null>;
  /** Override fetch credentials mode (defaults to "include" on web, "omit" on mobile). */
  credentialsMode?: RequestCredentials;
  /** Whether to attach X-Client-Platform header (defaults to true on mobile, false on web). */
  sendPlatformHeader?: boolean;
  onAuthFailure?: () => void | Promise<void>;
}

export function createMemoryTokenStorage(initial?: {
  accessToken?: string | null;
  refreshToken?: string | null;
}): TokenStorageAdapter {
  let accessToken: string | null = initial?.accessToken ?? null;
  let refreshToken: string | null = initial?.refreshToken ?? null;
  return {
    getAccessToken: () => accessToken,
    setAccessToken: (token) => {
      accessToken = token;
    },
    getRefreshToken: () => refreshToken,
    setRefreshToken: (token) => {
      refreshToken = token;
    },
    clearTokens: () => {
      accessToken = null;
      refreshToken = null;
    },
  };
}

function isAbortSignalOrError(err: unknown, signal?: AbortSignal | null): boolean {
  return (
    Boolean(signal?.aborted) ||
    (typeof DOMException !== "undefined" &&
      err instanceof DOMException &&
      err.name === "AbortError") ||
    (typeof err === "object" &&
      err !== null &&
      "name" in err &&
      (err as { name?: unknown }).name === "AbortError")
  );
}

export function createTaravyaApiClient(config: TaravyaApiClientConfig) {
  const baseUrl = config.baseUrl.replace(/\/+$/, "");
  const fetchFn: typeof fetch = config.fetchImpl ?? ((...args) => fetch(...args));
  const credentialsMode: RequestCredentials =
    config.credentialsMode ?? (config.platform === "web" ? "include" : "omit");
  const attachPlatformHeader = config.sendPlatformHeader ?? config.platform === "mobile";

  let refreshInFlight: Promise<string | null> | null = null;

  function buildHeaders(
    initHeaders: HeadersInit | undefined,
    token: string | null,
    body: BodyInit | null | undefined,
    forcePlatformHeader = false,
  ): Headers {
    const headers = new Headers(initHeaders);
    if (token) {
      headers.set("Authorization", `Bearer ${token}`);
    }
    if (attachPlatformHeader || forcePlatformHeader) {
      headers.set("X-Client-Platform", config.platform);
    }
    const isFormData = typeof FormData !== "undefined" && body instanceof FormData;
    if (body !== undefined && body !== null && !isFormData && !headers.has("Content-Type")) {
      headers.set("Content-Type", "application/json");
    }
    return headers;
  }

  async function persistTokenBundle(bundle: AuthTokenResponse): Promise<void> {
    await config.tokenStorage.setAccessToken(bundle.access_token);
    if (typeof bundle.refresh_token === "string" && bundle.refresh_token.length > 0) {
      await config.tokenStorage.setRefreshToken(bundle.refresh_token);
    }
  }

  async function refreshSessionLocked(): Promise<string | null> {
    if (!refreshInFlight) {
      refreshInFlight = (async (): Promise<string | null> => {
        try {
          if (config.refreshAccessTokenOverride) {
            const nextToken = await config.refreshAccessTokenOverride();
            if (!nextToken) {
              await config.tokenStorage.clearTokens();
              await config.onAuthFailure?.();
              return null;
            }
            await config.tokenStorage.setAccessToken(nextToken);
            return nextToken;
          }

          const currentRefresh = await config.tokenStorage.getRefreshToken();
          if (config.platform === "mobile" && !currentRefresh) {
            await config.tokenStorage.clearTokens();
            await config.onAuthFailure?.();
            return null;
          }

          const payload = currentRefresh ? { refresh_token: currentRefresh } : {};
          const response = await fetchFn(`${baseUrl}/api/v1/auth/refresh`, {
            method: "POST",
            credentials: credentialsMode,
            headers: buildHeaders(undefined, null, JSON.stringify(payload), true),
            body: JSON.stringify(payload),
          });
          const body = await safeParseJson(response);
          if (!response.ok || typeof body !== "object" || body === null) {
            await config.tokenStorage.clearTokens();
            await config.onAuthFailure?.();
            return null;
          }
          const bundle = body as AuthTokenResponse;
          if (!bundle.access_token) {
            await config.tokenStorage.clearTokens();
            await config.onAuthFailure?.();
            return null;
          }
          await persistTokenBundle(bundle);
          return bundle.access_token;
        } catch {
          return null;
        } finally {
          refreshInFlight = null;
        }
      })();
    }
    return refreshInFlight;
  }

  async function fetchRawWithAuthRetry(path: string, init: RequestInit = {}): Promise<Response> {
    const url = `${baseUrl}${path}`;

    const execute = async (token: string | null): Promise<Response> => {
      const headers = buildHeaders(init.headers, token, init.body);
      return fetchFn(url, {
        ...init,
        headers,
        credentials: credentialsMode,
      });
    };

    let token = await config.tokenStorage.getAccessToken();
    if (!token) {
      if (config.refreshAccessTokenOverride) {
        token = await refreshSessionLocked();
      } else {
        const storedRefresh = await config.tokenStorage.getRefreshToken();
        if (storedRefresh || config.platform === "web") {
          token = await refreshSessionLocked();
        }
      }
    }

    let response: Response;
    try {
      response = await execute(token);
    } catch (err) {
      if (isAbortSignalOrError(err, init.signal)) {
        throw err;
      }
      throw new TaravyaApiError({
        status: 0,
        code: "NETWORK_ERROR",
        message: "Unable to connect right now. Please try again in a moment.",
      });
    }

    if (response.status === 401) {
      const refreshedToken = await refreshSessionLocked();
      if (refreshedToken) {
        try {
          response = await execute(refreshedToken);
        } catch (err) {
          if (isAbortSignalOrError(err, init.signal)) {
            throw err;
          }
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

  async function apiFetch<T>(
    path: string,
    init: RequestInit = {},
  ): Promise<{ data: T; headers: Headers }> {
    const response = await fetchRawWithAuthRetry(path, init);
    const body = await safeParseJson(response);
    if (!response.ok) {
      throw parseTaravyaError(response.status, body, response.headers);
    }
    return { data: body as T, headers: response.headers };
  }

  async function postJsonPublic<T>(path: string, payload: unknown): Promise<T> {
    const bodyText = JSON.stringify(payload);
    let response: Response;
    try {
      response = await fetchFn(`${baseUrl}${path}`, {
        method: "POST",
        credentials: credentialsMode,
        headers: buildHeaders(undefined, null, bodyText, true),
        body: bodyText,
      });
    } catch {
      throw new TaravyaApiError({
        status: 0,
        code: "NETWORK_ERROR",
        message: "Unable to reach TARAVYA service right now.",
      });
    }
    const parsed = await safeParseJson(response);
    if (!response.ok) {
      throw parseTaravyaError(response.status, parsed, response.headers);
    }
    return parsed as T;
  }

  async function postChartEnvelope<TRequest, TEnvelope>(
    path: string,
    payload: TRequest,
  ): Promise<{ chart: TEnvelope; headerCacheStatus: string | null }> {
    const { data, headers } = await apiFetch<TEnvelope>(path, {
      method: "POST",
      body: JSON.stringify(payload),
    });
    return {
      chart: data,
      headerCacheStatus: headers.get("X-Cache-Status"),
    };
  }

  return {
    baseUrl,
    platform: config.platform,
    apiFetch,
    fetchRawWithAuthRetry,

    async fetchHealthLive(): Promise<HealthLiveResponse> {
      const response = await fetchFn(`${baseUrl}/health/live`, {
        method: "GET",
        credentials: "omit",
      });
      const body = await safeParseJson(response);
      if (!response.ok) {
        throw parseTaravyaError(response.status, body, response.headers);
      }
      return body as HealthLiveResponse;
    },

    async fetchHealthReady(): Promise<HealthReadyResponse> {
      const response = await fetchFn(`${baseUrl}/health/ready`, {
        method: "GET",
        credentials: "omit",
      });
      const body = await safeParseJson(response);
      if (!response.ok && response.status !== 503) {
        throw parseTaravyaError(response.status, body, response.headers);
      }
      if (typeof body === "object" && body !== null && "status" in body) {
        return body as HealthReadyResponse;
      }
      throw parseTaravyaError(response.status, body, response.headers);
    },

    async register(payload: AuthRegisterRequest): Promise<AuthTokenResponse> {
      const bundle = await postJsonPublic<AuthTokenResponse>("/api/v1/auth/register", {
        email: payload.email.trim().toLowerCase(),
        password: payload.password,
      });
      await persistTokenBundle(bundle);
      return bundle;
    },

    async login(payload: AuthLoginRequest): Promise<AuthTokenResponse> {
      const bundle = await postJsonPublic<AuthTokenResponse>("/api/v1/auth/login", {
        email: payload.email.trim().toLowerCase(),
        password: payload.password,
      });
      await persistTokenBundle(bundle);
      return bundle;
    },

    async refresh(): Promise<string | null> {
      return refreshSessionLocked();
    },

    async logout(): Promise<void> {
      const currentRefresh = await config.tokenStorage.getRefreshToken();
      const payload = currentRefresh ? { refresh_token: currentRefresh } : {};
      try {
        await fetchRawWithAuthRetry("/api/v1/auth/logout", {
          method: "POST",
          body: JSON.stringify(payload),
        });
      } catch {
        // Best-effort revocation; always wipe client tokens below.
      } finally {
        await config.tokenStorage.clearTokens();
      }
    },

    async fetchMe(): Promise<UserResponse> {
      const { data } = await apiFetch<UserResponse>("/api/v1/auth/me", { method: "GET" });
      return data;
    },

    async fetchProfilesPage(
      params: { limit?: number; offset?: number } = {},
    ): Promise<PaginatedProfilesResponse> {
      const limit = params.limit ?? 20;
      const offset = params.offset ?? 0;
      const { data } = await apiFetch<PaginatedProfilesResponse>(
        `/api/v1/profiles?limit=${limit}&offset=${offset}`,
        { method: "GET" },
      );
      return data;
    },

    async createBirthProfile(
      payload: ProfileCreateRequest,
      idempotencyKey: string,
    ): Promise<{ profile: ProfileResponse; replayed: boolean }> {
      const { data, headers } = await apiFetch<ProfileResponse>("/api/v1/profiles", {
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
    },

    fetchVedicChart(payload: VedicChartRequestPayload) {
      return postChartEnvelope<VedicChartRequestPayload, VedicChartEnvelope>(
        "/api/v1/charts/vedic",
        payload,
      );
    },

    fetchKPChart(payload: KPChartRequestPayload) {
      return postChartEnvelope<KPChartRequestPayload, KPChartEnvelope>(
        "/api/v1/charts/kp",
        payload,
      );
    },

    fetchJaiminiChart(payload: JaiminiChartRequestPayload) {
      return postChartEnvelope<JaiminiChartRequestPayload, JaiminiChartEnvelope>(
        "/api/v1/charts/jaimini",
        payload,
      );
    },

    fetchWesternChart(payload: WesternChartRequestPayload) {
      return postChartEnvelope<WesternChartRequestPayload, WesternChartEnvelope>(
        "/api/v1/charts/western",
        payload,
      );
    },

    fetchNumerologyChart(payload: NumerologyChartRequestPayload) {
      return postChartEnvelope<NumerologyChartRequestPayload, NumerologyChartEnvelope>(
        "/api/v1/charts/numerology",
        payload,
      );
    },

    fetchMatchmaking(payload: MatchmakingRequestPayload) {
      return postChartEnvelope<MatchmakingRequestPayload, MatchmakingEnvelope>(
        "/api/v1/matchmaking",
        payload,
      );
    },

    fetchStandalonePanchang(payload: PanchangRequestPayload) {
      return postChartEnvelope<PanchangRequestPayload, StandalonePanchangEnvelope>(
        "/api/v1/panchang",
        payload,
      );
    },

    fetchTransitSnapshot(payload: TransitSnapshotRequestPayload) {
      return postChartEnvelope<TransitSnapshotRequestPayload, TransitSnapshotEnvelope>(
        "/api/v1/transits/snapshot",
        payload,
      );
    },

    fetchTransitEvents(payload: TransitEventsRequestPayload) {
      return postChartEnvelope<TransitEventsRequestPayload, TransitEventsEnvelope>(
        "/api/v1/transits/events",
        payload,
      );
    },

    fetchVarshaphalChart(payload: VarshaphalRequestPayload) {
      return postChartEnvelope<VarshaphalRequestPayload, VarshaphalEnvelope>(
        "/api/v1/charts/varshaphal",
        payload,
      );
    },

    fetchPrashnaChart(payload: PrashnaRequestPayload) {
      return postChartEnvelope<PrashnaRequestPayload, PrashnaEnvelope>(
        "/api/v1/charts/prashna",
        payload,
      );
    },

    fetchDoshasAndRemedies(payload: DoshasAndRemediesRequestPayload) {
      return postChartEnvelope<DoshasAndRemediesRequestPayload, DoshasAndRemediesEnvelope>(
        "/api/v1/charts/analysis/doshas-and-remedies",
        payload,
      );
    },

    async enqueueKundliReport(
      payload: KundliReportRequestPayload,
      idempotencyKey: string,
    ): Promise<{ accepted: JobAcceptedResponsePayload; replayed: boolean }> {
      const { data, headers } = await apiFetch<JobAcceptedResponsePayload>(
        "/api/v1/reports/kundli",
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
    },

    async fetchJobStatus(jobId: string): Promise<JobStatusResponsePayload> {
      const { data } = await apiFetch<JobStatusResponsePayload>(
        `/api/v1/jobs/${encodeURIComponent(jobId)}`,
        { method: "GET" },
      );
      return data;
    },

    async downloadKundliPdf(
      jobId: string,
      fallbackFilename: string,
    ): Promise<{ blob: Blob; filename: string; sha256Hex: string | null }> {
      const response = await fetchRawWithAuthRetry(
        `/api/v1/reports/${encodeURIComponent(jobId)}/download`,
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
    },

    async autocompleteLocations(
      payload: LocationAutocompleteRequestPayload,
      signal?: AbortSignal,
    ): Promise<LocationAutocompleteResponsePayload> {
      const { data } = await apiFetch<LocationAutocompleteResponsePayload>(
        "/api/v1/locations/autocomplete",
        {
          method: "POST",
          body: JSON.stringify(payload),
          signal,
        },
      );
      return data;
    },

    async createAiSession(payload: CreateAiSessionRequestPayload): Promise<AiSessionPayload> {
      const { data } = await apiFetch<AiSessionPayload>("/api/v1/ai/sessions", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      return data;
    },

    async fetchAiSessions(profileId?: string): Promise<AiSessionListResponsePayload> {
      const qs = profileId ? `?profile_id=${encodeURIComponent(profileId)}` : "";
      const { data } = await apiFetch<AiSessionListResponsePayload>(
        `/api/v1/ai/sessions${qs}`,
        { method: "GET" },
      );
      return data;
    },

    async fetchAiSessionMessages(sessionId: string): Promise<AiMessageListResponsePayload> {
      const { data } = await apiFetch<AiMessageListResponsePayload>(
        `/api/v1/ai/sessions/${encodeURIComponent(sessionId)}/messages`,
        { method: "GET" },
      );
      return data;
    },

    async consultAiAstrologer(
      sessionId: string,
      payload: ConsultRequestPayload,
    ): Promise<ConsultResponsePayload> {
      const { data } = await apiFetch<ConsultResponsePayload>(
        `/api/v1/ai/sessions/${encodeURIComponent(sessionId)}/consult`,
        {
          method: "POST",
          body: JSON.stringify(payload),
        },
      );
      return data;
    },

    buildMuhurtaPatrikaPdfPath(): string {
      return buildMuhurtaPatrikaPdfPath(baseUrl);
    },

    async fetchMuhurtaSearch(
      payload: MuhurtaSearchRequestPayload,
    ): Promise<MuhurtaSearchResponsePayload> {
      const { data } = await apiFetch<MuhurtaSearchResponsePayload>("/api/v1/muhurta/search", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      return data;
    },

    async downloadMuhurtaPatrikaPdf(
      payload: PatrikaPdfRequestPayload,
      fallbackFilename = "taravya-sumuhurtam-patrika.pdf",
    ): Promise<MuhurtaPatrikaPdfDownloadResult> {
      const response = await fetchRawWithAuthRetry(buildMuhurtaPatrikaPdfPath(), {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Accept: "application/pdf",
        },
        body: JSON.stringify(payload),
      });
      if (!response.ok) {
        const body = await safeParseJson(response);
        throw parseTaravyaError(response.status, body, response.headers);
      }
      const disposition = response.headers.get("Content-Disposition") ?? "";
      const filenameMatch = /filename="?([^";]+)"?/i.exec(disposition);
      const filename = filenameMatch?.[1]?.trim() || fallbackFilename;
      const contentType = response.headers.get("Content-Type") ?? "application/pdf";
      const blob = await response.blob();
      return { blob, filename, contentType };
    },
  };
}

export function buildMuhurtaPatrikaPdfPath(baseUrl = ""): string {
  const cleanBase = baseUrl.replace(/\/+$/, "");
  return `${cleanBase}/api/v1/muhurta/patrika-pdf`;
}

export type TaravyaApiClient = ReturnType<typeof createTaravyaApiClient>;
