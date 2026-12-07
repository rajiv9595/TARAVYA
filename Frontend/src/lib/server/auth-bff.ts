import { createHash } from "node:crypto";
import type { NextResponse } from "next/server";
import {
  REFRESH_COOKIE_MAX_AGE_SECONDS,
  REFRESH_COOKIE_NAME,
} from "@/lib/server/auth-constants";
import type { AuthTokenResponse, ClientSessionResponse } from "@/types/taravya";

interface RefreshOutcome {
  ok: boolean;
  status: number;
  data: AuthTokenResponse | null;
  errorBody: unknown;
}

const globalForAuthBff = globalThis as typeof globalThis & {
  __taravyaRefreshInFlight?: Map<string, Promise<RefreshOutcome>>;
};

function getRefreshInFlightMap(): Map<string, Promise<RefreshOutcome>> {
  if (!globalForAuthBff.__taravyaRefreshInFlight) {
    globalForAuthBff.__taravyaRefreshInFlight = new Map<string, Promise<RefreshOutcome>>();
  }
  return globalForAuthBff.__taravyaRefreshInFlight;
}

export function getBackendBaseUrl(): string {
  const raw =
    process.env.TARAVYA_BACKEND_URL ??
    process.env.NEXT_PUBLIC_API_BASE_URL ??
    "http://127.0.0.1:8080";
  return raw.replace(/\/+$/, "");
}

export function setRefreshCookie(response: NextResponse, refreshToken: string): void {
  response.cookies.set({
    name: REFRESH_COOKIE_NAME,
    value: refreshToken,
    httpOnly: true,
    sameSite: "lax",
    secure: process.env.NODE_ENV === "production",
    path: "/",
    maxAge: REFRESH_COOKIE_MAX_AGE_SECONDS,
  });
}

export function clearRefreshCookie(response: NextResponse): void {
  response.cookies.set({
    name: REFRESH_COOKIE_NAME,
    value: "",
    httpOnly: true,
    sameSite: "lax",
    secure: process.env.NODE_ENV === "production",
    path: "/",
    maxAge: 0,
  });
}

export function toClientSession(bundle: AuthTokenResponse): ClientSessionResponse {
  return {
    authenticated: true,
    access_token: bundle.access_token,
    expires_in: bundle.expires_in,
    user: bundle.user,
  };
}

export function emptyClientSession(): ClientSessionResponse {
  return {
    authenticated: false,
    access_token: null,
    expires_in: null,
    user: null,
  };
}

export async function postBackendJson(
  path: string,
  payload: unknown,
  headers?: Record<string, string>,
): Promise<{ status: number; body: unknown; ok: boolean }> {
  const url = `${getBackendBaseUrl()}${path}`;
  const resp = await fetch(url, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...headers,
    },
    body: JSON.stringify(payload),
    cache: "no-store",
  });
  const text = await resp.text();
  let body: unknown = null;
  if (text) {
    try {
      body = JSON.parse(text) as unknown;
    } catch {
      body = { raw: text };
    }
  }
  return { status: resp.status, body, ok: resp.ok };
}

/**
 * Deduplicate concurrent BFF refresh requests sharing the same refresh token
 * so FastAPI's single-use rotation reuse detector never misfires under parallel renders.
 */
export async function rotateRefreshSingleFlight(refreshToken: string): Promise<RefreshOutcome> {
  const tokenKey = createHash("sha256").update(refreshToken).digest("hex");
  const inflight = getRefreshInFlightMap();
  const existing = inflight.get(tokenKey);
  if (existing) {
    return existing;
  }

  const pending = (async (): Promise<RefreshOutcome> => {
    try {
      const res = await postBackendJson("/api/v1/auth/refresh", {
        refresh_token: refreshToken,
      });
      if (res.ok && typeof res.body === "object" && res.body !== null) {
        return {
          ok: true,
          status: res.status,
          data: res.body as AuthTokenResponse,
          errorBody: null,
        };
      }
      return {
        ok: false,
        status: res.status,
        data: null,
        errorBody: res.body,
      };
    } finally {
      inflight.delete(tokenKey);
    }
  })();

  inflight.set(tokenKey, pending);
  return pending;
}
