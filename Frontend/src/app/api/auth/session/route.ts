import { cookies } from "next/headers";
import { NextResponse } from "next/server";
import {
  clearRefreshCookie,
  emptyClientSession,
  rotateRefreshSingleFlight,
  setRefreshCookie,
  toClientSession,
} from "@/lib/server/auth-bff";
import { REFRESH_COOKIE_NAME } from "@/lib/server/auth-constants";

export async function GET(): Promise<NextResponse> {
  const cookieStore = await cookies();
  const refreshToken = cookieStore.get(REFRESH_COOKIE_NAME)?.value;

  if (!refreshToken) {
    return NextResponse.json(emptyClientSession(), { status: 200 });
  }

  try {
    const outcome = await rotateRefreshSingleFlight(refreshToken);
    if (!outcome.ok || !outcome.data) {
      const resp = NextResponse.json(emptyClientSession(), { status: 200 });
      if (outcome.status === 401 || outcome.status === 403) {
        clearRefreshCookie(resp);
      }
      return resp;
    }

    const resp = NextResponse.json(toClientSession(outcome.data), { status: 200 });
    if (outcome.data.refresh_token) {
      setRefreshCookie(resp, outcome.data.refresh_token);
    }
    return resp;
  } catch {
    return NextResponse.json(
      {
        error: {
          code: "BACKEND_UNAVAILABLE",
          message: "Authentication backend temporarily unreachable.",
          details: {},
        },
      },
      { status: 503 },
    );
  }
}
