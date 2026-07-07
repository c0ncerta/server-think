import { randomBytes, randomUUID } from "node:crypto";
import { trustedDevices } from "@/db/schema";
import { auth } from "@/lib/auth";
import { db } from "@/lib/db";
import { sendDeviceApprovalEmail } from "@/lib/email";
import { getIpFromHeaders } from "@/lib/ip";
import { getServerSession } from "@/lib/session";
import { and, eq } from "drizzle-orm";
import { headers } from "next/headers";
import { type NextRequest, NextResponse } from "next/server";

const DEVICE_COOKIE = "pkgv_device";
const TRUST_DAYS = 365;
const TOKEN_TTL_MS = 60 * 60 * 1000; // 1 hour to click the email link

function deviceTrustEnabled(): boolean {
  return process.env["TRUSTED_DEVICE_VERIFICATION"] === "on";
}

/** Coarse, human-friendly device label from a User-Agent string. */
function labelFromUa(ua: string): string {
  const browser = /Edg/.test(ua)
    ? "Edge"
    : /Chrome/.test(ua)
      ? "Chrome"
      : /Firefox/.test(ua)
        ? "Firefox"
        : /Safari/.test(ua)
          ? "Safari"
          : "Browser";
  const os = /Windows/.test(ua)
    ? "Windows"
    : /Android/.test(ua)
      ? "Android"
      : /iPhone|iPad|iOS/.test(ua)
        ? "iOS"
        : /Mac OS X|Macintosh/.test(ua)
          ? "macOS"
          : /Linux/.test(ua)
            ? "Linux"
            : "Unknown OS";
  return `${browser} on ${os}`;
}

function setDeviceCookie(res: NextResponse, deviceId: string) {
  res.cookies.set(DEVICE_COOKIE, deviceId, {
    httpOnly: true,
    sameSite: "lax",
    secure: process.env["NODE_ENV"] === "production",
    path: "/",
    maxAge: 60 * 60 * 24 * TRUST_DAYS,
  });
}

/**
 * POST /api/auth/device-check — called by the login form right after a successful
 * password sign-in. When trusted-device verification is enabled and this device
 * isn't approved yet, it emails an approval link and signs the user back out until
 * they approve from their inbox (Discord-style). Returns `{ trusted: true }` when
 * the feature is off or the device is already trusted.
 */
export async function POST(request: NextRequest) {
  if (!deviceTrustEnabled()) {
    return NextResponse.json({ trusted: true });
  }

  const session = await getServerSession();
  if (!session) {
    // Not logged in — nothing to gate.
    return NextResponse.json({ trusted: true });
  }

  const hdrs = await headers();
  const now = new Date();
  let deviceId = request.cookies.get(DEVICE_COOKIE)?.value ?? "";
  if (!deviceId) deviceId = randomUUID();

  const [existing] = await db
    .select()
    .from(trustedDevices)
    .where(and(eq(trustedDevices.userId, session.user.id), eq(trustedDevices.deviceId, deviceId)))
    .limit(1);

  if (existing?.approved && existing.expiresAt > now) {
    const res = NextResponse.json({ trusted: true });
    setDeviceCookie(res, deviceId);
    return res;
  }

  // Untrusted device → create/refresh a pending approval and email the link.
  const token = randomBytes(32).toString("hex");
  const ip = getIpFromHeaders(hdrs);
  const label = labelFromUa(hdrs.get("user-agent") ?? "Unknown device");
  const tokenExpiresAt = new Date(now.getTime() + TOKEN_TTL_MS);

  if (existing) {
    await db
      .update(trustedDevices)
      .set({
        approvalToken: token,
        approved: false,
        label,
        ipAddress: ip,
        createdAt: now,
        expiresAt: tokenExpiresAt,
      })
      .where(eq(trustedDevices.id, existing.id));
  } else {
    await db.insert(trustedDevices).values({
      userId: session.user.id,
      deviceId,
      approvalToken: token,
      approved: false,
      label,
      ipAddress: ip,
      expiresAt: tokenExpiresAt,
    });
  }

  const appUrl =
    process.env["NEXT_PUBLIC_APP_URL"] ?? process.env["BETTER_AUTH_URL"] ?? "http://localhost:3000";
  const url = `${appUrl}/verify-device?token=${token}`;
  try {
    await sendDeviceApprovalEmail({ to: session.user.email, url, label, ip });
  } catch {
    // If the email fails we still sign out; the user can retry login.
  }

  // Sign the just-created session out so the user isn't actually logged in until
  // they approve. Carry over better-auth's session-clearing cookies.
  const res = NextResponse.json({ trusted: false, pending: true });
  try {
    const signOut = await auth.api.signOut({ headers: hdrs, asResponse: true });
    for (const cookie of signOut.headers.getSetCookie?.() ?? []) {
      res.headers.append("set-cookie", cookie);
    }
  } catch {
    // ignore — worst case the lingering session expires on its own
  }
  setDeviceCookie(res, deviceId);
  return res;
}
