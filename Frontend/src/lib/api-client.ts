import { parseTaravyaError, safeParseJson, TaravyaApiError } from "@/lib/api-errors";
import type { PaginatedProfilesResponse, ProfileCreateRequest, ProfileResponse } from "@/types/taravya";
import type { VedicChartEnvelope, VedicChartRequestPayload } from "@/types/vedic";

export function getPublicApiBaseUrl(): string {
  const raw = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8080";
  return raw.replace(/\/+$/, "");
}

export interface ApiFetchAuthContext {
  getAccessToken: () => string | null;
  refreshAccessToken: () => Promise<string | null>;
}

export async function apiFetch<T>(
  path: string,
  auth: ApiFetchAuthContext,
  init: RequestInit = {},
): Promise<{ data: T; headers: Headers }> {
  const baseUrl = getPublicApiBaseUrl();
  const url = `${baseUrl}${path}`;

  const execute = async (token: string | null): Promise<Response> => {
    const headers = new Headers(init.headers);
    if (token) {
      headers.set("Authorization", `Bearer ${token}`);
    }
    if (init.body && !headers.has("Content-Type")) {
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
  } catch {
    throw new TaravyaApiError({
      status: 0,
      code: "NETWORK_ERROR",
      message: "Unable to reach the TARAVYA API server. Verify FastAPI is running on :8080.",
    });
  }

  if (response.status === 401) {
    const refreshedToken = await auth.refreshAccessToken();
    if (refreshedToken) {
      try {
        response = await execute(refreshedToken);
      } catch {
        throw new TaravyaApiError({
          status: 0,
          code: "NETWORK_ERROR",
          message: "Network failure while retrying authenticated request.",
        });
      }
    }
  }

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

export async function fetchVedicChart(
  auth: ApiFetchAuthContext,
  payload: VedicChartRequestPayload,
): Promise<{ chart: VedicChartEnvelope; headerCacheStatus: string | null }> {
  const { data, headers } = await apiFetch<VedicChartEnvelope>("/api/v1/charts/vedic", auth, {
    method: "POST",
    body: JSON.stringify(payload),
  });
  return {
    chart: data,
    headerCacheStatus: headers.get("X-Cache-Status"),
  };
}
