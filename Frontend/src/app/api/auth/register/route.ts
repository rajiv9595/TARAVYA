import { NextResponse } from "next/server";
import {
  clearRefreshCookie,
  postBackendJson,
  setRefreshCookie,
  toClientSession,
} from "@/lib/server/auth-bff";
import type { AuthTokenResponse } from "@/types/taravya";

export async function POST(request: Request): Promise<NextResponse> {
  let payload: unknown;
  try {
    payload = await request.json();
  } catch {
    return NextResponse.json(
      { error: { code: "INVALID_JSON", message: "Request body must be valid JSON.", details: {} } },
      { status: 400 },
    );
  }

  let backendRes: { status: number; body: unknown; ok: boolean };
  try {
    backendRes = await postBackendJson("/api/v1/auth/register", payload);
  } catch {
    return NextResponse.json(
      {
        error: {
          code: "BACKEND_UNAVAILABLE",
          message: "Unable to reach TARAVYA registration service.",
          details: {},
        },
      },
      { status: 503 },
    );
  }

  if (!backendRes.ok || typeof backendRes.body !== "object" || backendRes.body === null) {
    const errResp = NextResponse.json(backendRes.body, { status: backendRes.status });
    clearRefreshCookie(errResp);
    return errResp;
  }

  const bundle = backendRes.body as AuthTokenResponse;
  const response = NextResponse.json(toClientSession(bundle), { status: backendRes.status });
  if (bundle.refresh_token) {
    setRefreshCookie(response, bundle.refresh_token);
  }
  return response;
}
