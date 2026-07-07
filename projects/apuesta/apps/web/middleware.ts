import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";
import { getToken } from "next-auth/jwt";

import { getAdminSessionCookieNameCandidates } from "@/lib/auth-cookies";
import { isProtectedPagePath } from "@/lib/protected-routes";
import { logSecurityEvent } from "@/lib/security-audit";

export async function middleware(request: NextRequest) {
  const { pathname, search } = request.nextUrl;
  if (!isProtectedPagePath(pathname)) {
    return NextResponse.next();
  }

  const cookieNames = getAdminSessionCookieNameCandidates(process.env.NEXTAUTH_URL);
  let token = null;
  for (const cookieName of cookieNames) {
    token = await getToken({
      req: request,
      secret: process.env.NEXTAUTH_SECRET,
      cookieName,
    });
    if (token?.isAdmin === true) {
      break;
    }
  }
  if (token?.isAdmin === true) {
    return NextResponse.next();
  }

  await logSecurityEvent({
    event: "web.admin_page",
    outcome: "redirect_to_login",
    request,
    reason: "missing_admin_session",
  });

  const signInUrl = new URL("/acceso", request.url);
  signInUrl.searchParams.set("callbackUrl", `${pathname}${search}`);
  return NextResponse.redirect(signInUrl);
}

export const config = {
  matcher: [
    "/ajustes/:path*",
    "/evaluation-reports/:path*",
    "/ingest-observability/:path*",
    "/odds-manual/:path*",
    "/odds-mapping-debug/:path*",
    "/pipeline-verification/:path*",
  ],
};
