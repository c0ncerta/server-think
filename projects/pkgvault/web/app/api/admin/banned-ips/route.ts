import { auditLog, bannedIps } from "@/db/schema";
import { db } from "@/lib/db";
import { getServerSession } from "@/lib/session";
import { desc, eq } from "drizzle-orm";
import { type NextRequest, NextResponse } from "next/server";
import { z } from "zod";

async function requireAdmin() {
  const session = await getServerSession();
  const role = (session?.user as { role?: string } | undefined)?.role;
  if (!session || role !== "admin") return null;
  return session;
}

// Accepts IPv4 / IPv6 (loose — we just store what the proxy reports).
const addSchema = z.object({
  ipAddress: z.string().trim().min(3).max(45),
  reason: z.string().max(500).optional(),
});

/** GET /api/admin/banned-ips — list blacklisted IPs (admin only). */
export async function GET() {
  const session = await requireAdmin();
  if (!session) return NextResponse.json({ error: "Forbidden" }, { status: 403 });

  const rows = await db
    .select({
      id: bannedIps.id,
      ipAddress: bannedIps.ipAddress,
      reason: bannedIps.reason,
      createdAt: bannedIps.createdAt,
    })
    .from(bannedIps)
    .orderBy(desc(bannedIps.createdAt))
    .limit(500);

  return NextResponse.json({ data: rows });
}

/** POST /api/admin/banned-ips — add an IP to the blacklist (admin only). */
export async function POST(request: NextRequest) {
  const session = await requireAdmin();
  if (!session) return NextResponse.json({ error: "Forbidden" }, { status: 403 });

  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return NextResponse.json({ error: "Invalid JSON" }, { status: 400 });
  }
  const parsed = addSchema.safeParse(body);
  if (!parsed.success) {
    return NextResponse.json({ error: "Invalid IP address" }, { status: 400 });
  }

  const [row] = await db
    .insert(bannedIps)
    .values({
      ipAddress: parsed.data.ipAddress,
      reason: parsed.data.reason ?? null,
      createdById: session.user.id,
    })
    .onConflictDoNothing()
    .returning({ id: bannedIps.id, ipAddress: bannedIps.ipAddress });

  if (!row) {
    return NextResponse.json({ error: "That IP is already blacklisted" }, { status: 409 });
  }

  await db.insert(auditLog).values({
    actorId: session.user.id,
    action: "ip.ban",
    targetType: "ip",
    metadata: { ipAddress: parsed.data.ipAddress, reason: parsed.data.reason ?? null },
  });

  return NextResponse.json({ data: row }, { status: 201 });
}

/** DELETE /api/admin/banned-ips?id=... — remove an IP from the blacklist. */
export async function DELETE(request: NextRequest) {
  const session = await requireAdmin();
  if (!session) return NextResponse.json({ error: "Forbidden" }, { status: 403 });

  const id = request.nextUrl.searchParams.get("id");
  if (!id) return NextResponse.json({ error: "Missing id" }, { status: 400 });

  const [row] = await db
    .delete(bannedIps)
    .where(eq(bannedIps.id, id))
    .returning({ ipAddress: bannedIps.ipAddress });
  if (!row) return NextResponse.json({ error: "Not found" }, { status: 404 });

  await db.insert(auditLog).values({
    actorId: session.user.id,
    action: "ip.unban",
    targetType: "ip",
    metadata: { ipAddress: row.ipAddress },
  });

  return NextResponse.json({ data: { id, deleted: true } });
}
