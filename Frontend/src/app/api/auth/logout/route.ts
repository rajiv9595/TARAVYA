import { cookies } from "next/headers";
import { NextResponse } from "next/server";
import {
  clearRefreshCookie,
  postBackendJson,
  rotateRefreshSingleFlight,
} from "@/lib/server/auth-bff";
import { REFRESH_COOKIE_NAME } from "@/lib/server/auth-constants";

export async function POST(request: Request): Promise<NextResponse> {
  const cookieStore = await cookies();
  const refreshToken = cookieStore.get(REFRESH_COOKIE_NAME)?.value;
  const authHeader = request.headers.get("authorization");

  if (refreshToken) {
    try {
      if (authHeader) {
        const res = await postBackendJson(
          "/api/v1/auth/logout",
          { refresh_token: refreshToken },
          { Authorization: authHeader },
        );
        if (res.status === 401) {
          const refreshed = await rotateRefreshSingleFlight(refreshToken);
          if (refreshed.ok && refreshed.data) {
            await postBackendJson(
              "/api/v1/auth/logout",
              { refresh_token: refreshed.data.refresh_token ?? refreshToken },
              { Authorization: `Bearer ${refreshed.data.access_token}` },
            );
          }
        }
      } else {
        const refreshed = await rotateRefreshSingleFlight(refreshToken);
        if (refreshed.ok && refreshed.data) {
          await postBackendJson(
            "/api/v1/auth/logout",
            { refresh_token: refreshed.data.refresh_token ?? refreshToken },
            { Authorization: `Bearer ${refreshed.data.access_token}` },
          );
        }
      }
    } catch {
      // Best-effort revocation; always clear the HttpOnly cookie locally.
    }
  }

  const response = NextResponse.json({ ok: true }, { status: 200 });
  clearRefreshCookie(response);
  return response;
}
