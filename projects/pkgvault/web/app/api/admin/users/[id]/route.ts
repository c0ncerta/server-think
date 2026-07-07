import { auditLog, bannedIps, sessions, users } from "@/db/schema";
import { db } from "@/lib/db";
import { isOwnerEmail, isOwnerSession } from "@/lib/owner";
import { getServerSession } from "@/lib/session";
import { desc, eq } from "drizzle-orm";
import { type NextRequest, NextResponse } from "next/server";
import { z } from "zod";

const bodySchema = z.discriminatedUnion("action", [
  z.object({ action: z.literal("set-role"), role: z.enum(["user", "mod", "admin"]) }),
  z.object({
    action: z.literal("ban"),
    reason: z.string().max(500).optional(),
    alsoBanIp: z.boolean().optional(),
  }),
  z.object({ action: z.literal("unban") }),
]);

interface RouteParams {
  params: Promise<{ id: string }>;
}

/**
 * PATCH /api/admin/users/[id] — Manage a user's role (owner only) or ban state
 * (admin+). The owner account can never be demoted or banned through here.
 */
export async function PATCH(request: NextRequest, { params }: RouteParams) {
  const session = await getServerSession();
  const role = (session?.user as { role?: string } | undefined)?.role;
  if (!session || (role !== "admin" && role !== "mod")) {
    return NextResponse.json({ error: "Forbidden" }, { status: 403 });
  }

  const { id } = await params;
  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return NextResponse.json({ error: "Invalid JSON" }, { status: 400 });
  }
  const parsed = bodySchema.safeParse(body);
  if (!parsed.success) {
    return NextResponse.json(
      { error: "Validation failed", details: parsed.error.flatten() },
      { status: 400 },
    );
  }
  const data = parsed.data;

  // Load the target.
  const [target] = await db
    .select({ id: users.id, email: users.email, role: users.role, banned: users.banned })
    .from(users)
    .where(eq(users.id, id))
    .limit(1);
  if (!target) {
    return NextResponse.json({ error: "User not found" }, { status: 404 });
  }

  const targetIsOwner = isOwnerEmail(target.email);
  const actingOnSelf = target.id === session.user.id;

  // ─── Role changes: owner only, never on the owner account ───
  if (data.action === "set-role") {
    if (!isOwnerSession(session)) {
      return NextResponse.json({ error: "Only the owner can change roles" }, { status: 403 });
    }
    if (targetIsOwner) {
      return NextResponse.json({ error: "The owner's role is fixed" }, { status: 400 });
    }
    await db.update(users).set({ role: data.role, updatedAt: new Date() }).where(eq(users.id, id));
    await db.insert(auditLog).values({
      actorId: session.user.id,
      action: "user.role",
      targetType: "user",
      targetId: id,
      metadata: { from: target.role, to: data.role, email: target.email },
    });
    return NextResponse.json({ data: { id, role: data.role } });
  }

  // ─── Ban / unban: admin only, never the owner or yourself ───
  if (role !== "admin") {
    return NextResponse.json({ error: "Admin access required" }, { status: 403 });
  }
  if (targetIsOwner) {
    return NextResponse.json({ error: "The owner cannot be banned" }, { status: 400 });
  }
  if (actingOnSelf) {
    return NextResponse.json({ error: "You cannot ban yourself" }, { status: 400 });
  }

  if (data.action === "ban") {
    let bannedIp: string | null = null;

    await db.transaction(async (tx) => {
      await tx
        .update(users)
        .set({
          banned: true,
          banReason: data.reason ?? null,
          bannedAt: new Date(),
          updatedAt: new Date(),
        })
        .where(eq(users.id, id));

      // Revoke active sessions so the ban takes effect immediately.
      if (data.alsoBanIp) {
        const [recent] = await tx
          .select({ ip: sessions.ipAddress })
          .from(sessions)
          .where(eq(sessions.userId, id))
          .orderBy(desc(sessions.createdAt))
          .limit(1);
        if (recent?.ip) {
          bannedIp = recent.ip;
          await tx
            .insert(bannedIps)
            .values({
              ipAddress: recent.ip,
              reason: `User ban: ${target.email}`,
              createdById: session.user.id,
            })
            .onConflictDoNothing();
        }
      }

      await tx.delete(sessions).where(eq(sessions.userId, id));
    });

    await db.insert(auditLog).values({
      actorId: session.user.id,
      action: "user.ban",
      targetType: "user",
      targetId: id,
      metadata: { reason: data.reason ?? null, email: target.email, bannedIp },
    });
    return NextResponse.json({ data: { id, banned: true, bannedIp } });
  }

  // unban
  await db
    .update(users)
    .set({ banned: false, banReason: null, bannedAt: null, updatedAt: new Date() })
    .where(eq(users.id, id));
  await db.insert(auditLog).values({
    actorId: session.user.id,
    action: "user.unban",
    targetType: "user",
    targetId: id,
    metadata: { email: target.email },
  });
  return NextResponse.json({ data: { id, banned: false } });
}
