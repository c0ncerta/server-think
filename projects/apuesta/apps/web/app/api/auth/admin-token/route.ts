import { NextResponse } from "next/server";
import { getServerSession } from "next-auth";

import { ADMIN_TOKEN_TTL_SECONDS, authOptions, signAdminAccessToken } from "@/lib/auth";
import { logSecurityEvent } from "@/lib/security-audit";

export async function GET(request: Request) {
  const session = await getServerSession(authOptions);
  if (!session?.user?.isAdmin || !session.user.email) {
    await logSecurityEvent({
      event: "web.admin_token",
      outcome: "denied",
      request,
      reason: "missing_admin_session",
    });
    return NextResponse.json({ detail: "Unauthorized" }, { status: 401 });
  }

  const token = await signAdminAccessToken({
    email: session.user.email,
    role: session.user.role || "admin",
  });

  await logSecurityEvent({
    event: "web.admin_token",
    outcome: "issued",
    request,
    email: session.user.email,
    ttl_seconds: ADMIN_TOKEN_TTL_SECONDS,
  });

  return NextResponse.json({
    token,
    expires_in: ADMIN_TOKEN_TTL_SECONDS,
  });
}
