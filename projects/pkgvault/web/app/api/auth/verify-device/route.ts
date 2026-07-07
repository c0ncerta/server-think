import { trustedDevices } from "@/db/schema";
import { db } from "@/lib/db";
import { eq } from "drizzle-orm";
import { type NextRequest, NextResponse } from "next/server";

const TRUST_DAYS = 365;

/** GET /api/auth/verify-device?token=... — fetch the pending device for display. */
export async function GET(request: NextRequest) {
  const token = request.nextUrl.searchParams.get("token");
  if (!token) return NextResponse.json({ error: "Missing token" }, { status: 400 });

  const [device] = await db
    .select({
      label: trustedDevices.label,
      ipAddress: trustedDevices.ipAddress,
      approved: trustedDevices.approved,
      expiresAt: trustedDevices.expiresAt,
    })
    .from(trustedDevices)
    .where(eq(trustedDevices.approvalToken, token))
    .limit(1);

  if (!device) {
    return NextResponse.json(
      { error: "invalid", message: "Link is invalid or already used" },
      {
        status: 404,
      },
    );
  }
  if (device.expiresAt < new Date()) {
    return NextResponse.json(
      { error: "expired", message: "This link has expired" },
      { status: 410 },
    );
  }

  return NextResponse.json({
    data: { label: device.label, ipAddress: device.ipAddress, approved: device.approved },
  });
}

/** POST /api/auth/verify-device — approve the pending device by its token. */
export async function POST(request: NextRequest) {
  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return NextResponse.json({ error: "Invalid JSON" }, { status: 400 });
  }
  const token = (body as { token?: string } | undefined)?.token;
  if (!token) return NextResponse.json({ error: "Missing token" }, { status: 400 });

  const [device] = await db
    .select({ id: trustedDevices.id, expiresAt: trustedDevices.expiresAt })
    .from(trustedDevices)
    .where(eq(trustedDevices.approvalToken, token))
    .limit(1);

  if (!device) {
    return NextResponse.json({ error: "Link is invalid or already used" }, { status: 404 });
  }
  if (device.expiresAt < new Date()) {
    return NextResponse.json({ error: "This link has expired" }, { status: 410 });
  }

  await db
    .update(trustedDevices)
    .set({
      approved: true,
      approvedAt: new Date(),
      approvalToken: null,
      expiresAt: new Date(Date.now() + 60 * 60 * 24 * TRUST_DAYS * 1000),
    })
    .where(eq(trustedDevices.id, device.id));

  return NextResponse.json({ data: { approved: true } });
}
