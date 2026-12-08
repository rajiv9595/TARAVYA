import type { NextRequest } from "next/server";
import { NextResponse } from "next/server";
import { REFRESH_COOKIE_NAME } from "@/lib/server/auth-constants";

const PROTECTED_PREFIXES = ["/workspace", "/profiles", "/dev"];

export function proxy(request: NextRequest): NextResponse {
  const { pathname } = request.nextUrl;
  const hasSessionCookie = request.cookies.has(REFRESH_COOKIE_NAME);

  if (pathname === "/") {
    const dest = hasSessionCookie ? "/workspace" : "/login";
    return NextResponse.redirect(new URL(dest, request.url));
  }

  const isProtected = PROTECTED_PREFIXES.some(
    (prefix) => pathname === prefix || pathname.startsWith(`${prefix}/`),
  );

  if (isProtected && !hasSessionCookie) {
    const loginUrl = new URL("/login", request.url);
    loginUrl.searchParams.set("next", pathname);
    return NextResponse.redirect(loginUrl);
  }

  return NextResponse.next();
}

export const config = {
  matcher: ["/", "/workspace/:path*", "/profiles/:path*", "/dev", "/dev/:path*"],
};
