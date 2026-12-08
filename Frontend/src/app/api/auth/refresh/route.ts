import { cookies } from "next/headers";
import { NextResponse } from "next/server";
import {
  clearRefreshCookie,
  rotateRefreshSingleFlight,
  setRefreshCookie,
  toClientSession,
} from "@/lib/server/auth-bff";
import { REFRESH_COOKIE_NAME } from "@/lib/server/auth-constants";

export async function POST(): Promise<NextResponse> {
  const cookieStore = await cookies();
  const refreshToken = cookieStore.get(REFRESH_COOKIE_NAME)?.value;

  if (!refreshToken) {
    const missing = NextResponse.json(
      {
        error: {
          code: "MISSING_REFRESH_COOKIE",
          message: "No active session cookie present.",
          details: {},
        },
      },
      { status: 401 },
    );
    clearRefreshCookie(missing);
    return missing;
  }

  try {
    const outcome = await rotateRefreshSingleFlight(refreshToken);
    if (!outcome.ok || !outcome.data) {
      const failed = NextResponse.json(
        outcome.errorBody ?? {
          error: {
            code: "REFRESH_FAILED",
            message: "Session expired. Please sign in again.",
            details: {},
          },
        },
        { status: outcome.status || 401 },
      );
      if (outcome.status === 401 || outcome.status === 403) {
        clearRefreshCookie(failed);
      }
      return failed;
    }

    const okResp = NextResponse.json(toClientSession(outcome.data), { status: 200 });
    if (outcome.data.refresh_token) {
      setRefreshCookie(okResp, outcome.data.refresh_token);
    }
    return okResp;
  } catch {
    return NextResponse.json(
      {
        error: {
          code: "BACKEND_UNAVAILABLE",
          message: "Unable to refresh session cleanly.",
          details: {},
        },
      },
      { status: 503 },
    );
  }
}
