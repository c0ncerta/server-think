import { GlassStat } from "@/components/liquid/glass";
import { users } from "@/db/schema";
import { db } from "@/lib/db";
import { getOwnerEmail, isOwnerSession } from "@/lib/owner";
import { getServerSession } from "@/lib/session";
import { desc, sql } from "drizzle-orm";
import { UsersManager } from "./users-manager";

export type AdminUserRow = {
  id: string;
  name: string | null;
  email: string;
  role: string;
  banned: boolean;
  bannedAt: string | null;
  banReason: string | null;
  createdAt: string;
};

export default async function AdminUsersPage() {
  const session = await getServerSession();
  const owner = isOwnerSession(session);
  const currentUserId = session?.user?.id ?? "";
  const viewerRole = (session?.user as { role?: string } | undefined)?.role ?? "user";
  const canBan = viewerRole === "admin";

  let userList: AdminUserRow[] = [];
  let totalCount = 0;

  try {
    const rows = await db
      .select({
        id: users.id,
        name: users.name,
        email: users.email,
        role: users.role,
        banned: users.banned,
        bannedAt: users.bannedAt,
        banReason: users.banReason,
        createdAt: users.createdAt,
      })
      .from(users)
      .orderBy(desc(users.createdAt))
      .limit(200);

    userList = rows.map((u) => ({
      ...u,
      bannedAt: u.bannedAt ? u.bannedAt.toISOString() : null,
      createdAt: u.createdAt.toISOString(),
    }));

    const result = await db.select({ count: sql<number>`count(*)` }).from(users);
    totalCount = Number(result[0]?.count ?? 0);
  } catch {
    // DB offline
  }

  const admins = userList.filter((u) => u.role === "admin").length;
  const mods = userList.filter((u) => u.role === "mod").length;
  const banned = userList.filter((u) => u.banned).length;

  return (
    <div
      className="animate-fade-in"
      style={{ display: "flex", flexDirection: "column", gap: "var(--space-20)" }}
    >
      <div>
        <h1
          style={{
            fontSize: "var(--fs-3xl)",
            fontWeight: 800,
            color: "var(--color-text-primary)",
            marginBottom: "var(--space-4)",
          }}
        >
          Users
        </h1>
        <p style={{ fontSize: "var(--fs-base)", color: "var(--color-text-muted)" }}>
          {owner
            ? "Manage accounts, grant roles, and apply sanctions"
            : "Manage registered accounts"}
        </p>
      </div>

      {/* Stats */}
      <div
        style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: "var(--space-10)" }}
      >
        <GlassStat value={totalCount} label="Total users" />
        <GlassStat value={admins} label="Admins" />
        <GlassStat value={mods} label="Moderators" />
        <GlassStat value={banned} label="Banned" />
      </div>

      <UsersManager
        users={userList}
        isOwner={owner}
        canBan={canBan}
        currentUserId={currentUserId}
        ownerEmail={getOwnerEmail()}
      />
    </div>
  );
}
