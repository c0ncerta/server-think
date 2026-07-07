"use client";

import { GlassCard } from "@/components/liquid/glass";
import { IconPlus, IconShield, IconTrash } from "@/components/ui/icons";
import { useToast } from "@/components/ui/toast";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import type { AdminUserRow } from "./page";

interface BannedIp {
  id: string;
  ipAddress: string;
  reason: string | null;
  createdAt: string;
}

export function UsersManager({
  users,
  isOwner,
  canBan,
  currentUserId,
  ownerEmail,
}: {
  users: AdminUserRow[];
  isOwner: boolean;
  canBan: boolean;
  currentUserId: string;
  ownerEmail: string;
}) {
  const router = useRouter();
  const { toast } = useToast();
  const [busyId, setBusyId] = useState<string | null>(null);
  const [banningId, setBanningId] = useState<string | null>(null);
  const [banReason, setBanReason] = useState("");
  const [alsoBanIp, setAlsoBanIp] = useState(true);

  const isOwnerRow = useCallback(
    (email: string) => email.toLowerCase() === ownerEmail.toLowerCase(),
    [ownerEmail],
  );

  const changeRole = async (u: AdminUserRow, role: string) => {
    setBusyId(u.id);
    try {
      const res = await fetch(`/api/admin/users/${u.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: "set-role", role }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        toast(data.error ?? "Could not change role", "error");
        return;
      }
      toast(`${u.name ?? u.email} is now ${role}`, "success");
      router.refresh();
    } catch {
      toast("Network error", "error");
    } finally {
      setBusyId(null);
    }
  };

  const confirmBan = async (u: AdminUserRow) => {
    setBusyId(u.id);
    try {
      const res = await fetch(`/api/admin/users/${u.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: "ban", reason: banReason.trim() || undefined, alsoBanIp }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        toast(data.error ?? "Could not ban user", "error");
        return;
      }
      toast(
        data.data?.bannedIp
          ? `Banned ${u.name ?? u.email} + IP ${data.data.bannedIp}`
          : `Banned ${u.name ?? u.email}`,
        "success",
      );
      setBanningId(null);
      setBanReason("");
      router.refresh();
    } catch {
      toast("Network error", "error");
    } finally {
      setBusyId(null);
    }
  };

  const unban = async (u: AdminUserRow) => {
    setBusyId(u.id);
    try {
      const res = await fetch(`/api/admin/users/${u.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: "unban" }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        toast(data.error ?? "Could not unban", "error");
        return;
      }
      toast(`Unbanned ${u.name ?? u.email}`, "success");
      router.refresh();
    } catch {
      toast("Network error", "error");
    } finally {
      setBusyId(null);
    }
  };

  const showActions = isOwner || canBan;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "var(--space-20)" }}>
      <GlassCard padding="0" style={{ overflow: "hidden" }}>
        <div style={{ overflowX: "auto" }}>
          <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "var(--fs-base)" }}>
            <thead>
              <tr style={{ borderBottom: "1px solid rgba(255,255,255,0.06)" }}>
                {["User", "Email", "Role", "Status", ...(showActions ? ["Actions"] : [])].map(
                  (h) => (
                    <th
                      key={h}
                      style={{
                        padding: "12px 16px",
                        textAlign: h === "Actions" ? "right" : "left",
                        fontSize: "var(--fs-xs)",
                        fontWeight: 600,
                        color: "var(--color-text-muted)",
                        textTransform: "uppercase",
                        letterSpacing: "0.04em",
                      }}
                    >
                      {h}
                    </th>
                  ),
                )}
              </tr>
            </thead>
            <tbody>
              {users.map((u) => {
                const owner = isOwnerRow(u.email);
                const self = u.id === currentUserId;
                const canEditRole = isOwner && !owner && !self;
                const canBanRow = canBan && !owner && !self;
                return (
                  <tr key={u.id} style={{ borderBottom: "1px solid rgba(255,255,255,0.04)" }}>
                    <td style={{ padding: "10px 16px" }}>
                      <div
                        style={{ display: "flex", alignItems: "center", gap: "var(--space-10)" }}
                      >
                        <div
                          style={{
                            width: 28,
                            height: 28,
                            borderRadius: "50%",
                            background: owner
                              ? "linear-gradient(135deg, #f59e0b, #f97316)"
                              : "linear-gradient(135deg, #6366f1, #8b5cf6)",
                            display: "flex",
                            alignItems: "center",
                            justifyContent: "center",
                            fontWeight: 700,
                            fontSize: "var(--fs-2xs)",
                            color: "#fff",
                            flexShrink: 0,
                          }}
                        >
                          {(u.name ?? "?").slice(0, 2).toUpperCase()}
                        </div>
                        <span style={{ color: "var(--color-text-primary)", fontWeight: 500 }}>
                          {u.name ?? "—"}
                          {owner && (
                            <span
                              className="tag tag-warning"
                              style={{ marginLeft: 8, fontSize: "var(--fs-2xs)" }}
                            >
                              owner
                            </span>
                          )}
                        </span>
                      </div>
                    </td>
                    <td
                      style={{
                        padding: "10px 16px",
                        fontFamily: "var(--font-mono)",
                        color: "var(--color-text-secondary)",
                        fontSize: "var(--fs-sm)",
                      }}
                    >
                      {u.email}
                    </td>
                    <td style={{ padding: "10px 16px" }}>
                      {canEditRole ? (
                        <select
                          className="input"
                          value={u.role}
                          disabled={busyId === u.id}
                          onChange={(e) => changeRole(u, e.target.value)}
                          style={{ height: 32, fontSize: "var(--fs-xs)", cursor: "pointer" }}
                        >
                          <option value="user">user</option>
                          <option value="mod">mod</option>
                          <option value="admin">admin</option>
                        </select>
                      ) : (
                        <span
                          className={`tag ${u.role === "admin" ? "tag-warning" : u.role === "mod" ? "tag-accent" : ""}`}
                          style={{ fontSize: "var(--fs-2xs)" }}
                        >
                          {u.role}
                        </span>
                      )}
                    </td>
                    <td style={{ padding: "10px 16px" }}>
                      {u.banned ? (
                        <span
                          className="tag"
                          style={{
                            fontSize: "var(--fs-2xs)",
                            color: "var(--color-danger-bright)",
                            background: "rgba(248,113,113,0.12)",
                            border: "1px solid rgba(248,113,113,0.25)",
                          }}
                          title={u.banReason ?? undefined}
                        >
                          banned
                        </span>
                      ) : (
                        <span
                          style={{ color: "var(--color-text-faint)", fontSize: "var(--fs-xs)" }}
                        >
                          active
                        </span>
                      )}
                    </td>
                    {showActions && (
                      <td style={{ padding: "10px 16px", textAlign: "right" }}>
                        {banningId === u.id ? (
                          <div
                            style={{
                              display: "flex",
                              gap: "var(--space-6)",
                              alignItems: "center",
                              justifyContent: "flex-end",
                              flexWrap: "wrap",
                            }}
                          >
                            <input
                              className="input"
                              placeholder="Reason (optional)"
                              value={banReason}
                              onChange={(e) => setBanReason(e.target.value)}
                              style={{ height: 30, width: 150, fontSize: "var(--fs-xs)" }}
                            />
                            <label
                              style={{
                                display: "inline-flex",
                                alignItems: "center",
                                gap: 4,
                                fontSize: "var(--fs-2xs)",
                                color: "var(--color-text-muted)",
                              }}
                            >
                              <input
                                type="checkbox"
                                checked={alsoBanIp}
                                onChange={(e) => setAlsoBanIp(e.target.checked)}
                              />
                              IP
                            </label>
                            <button
                              type="button"
                              className="btn-danger"
                              disabled={busyId === u.id}
                              onClick={() => confirmBan(u)}
                              style={{ padding: "5px 10px", fontSize: "var(--fs-xs)" }}
                            >
                              {busyId === u.id ? "…" : "Ban"}
                            </button>
                            <button
                              type="button"
                              className="btn-ghost"
                              onClick={() => setBanningId(null)}
                              style={{ padding: "5px 8px", fontSize: "var(--fs-xs)" }}
                            >
                              Cancel
                            </button>
                          </div>
                        ) : (
                          <div
                            style={{
                              display: "flex",
                              gap: "var(--space-6)",
                              justifyContent: "flex-end",
                            }}
                          >
                            {canBanRow &&
                              (u.banned ? (
                                <button
                                  type="button"
                                  className="btn-secondary"
                                  disabled={busyId === u.id}
                                  onClick={() => unban(u)}
                                  style={{ padding: "5px 10px", fontSize: "var(--fs-xs)" }}
                                >
                                  Unban
                                </button>
                              ) : (
                                <button
                                  type="button"
                                  className="btn-secondary"
                                  onClick={() => {
                                    setBanningId(u.id);
                                    setBanReason("");
                                    setAlsoBanIp(true);
                                  }}
                                  style={{
                                    padding: "5px 10px",
                                    fontSize: "var(--fs-xs)",
                                    color: "var(--color-danger-bright)",
                                  }}
                                >
                                  Ban
                                </button>
                              ))}
                            {!canBanRow && !canEditRole && (
                              <span
                                style={{
                                  color: "var(--color-text-faint)",
                                  fontSize: "var(--fs-xs)",
                                }}
                              >
                                —
                              </span>
                            )}
                          </div>
                        )}
                      </td>
                    )}
                  </tr>
                );
              })}
              {users.length === 0 && (
                <tr>
                  <td
                    colSpan={showActions ? 5 : 4}
                    style={{
                      padding: "var(--space-32)",
                      textAlign: "center",
                      color: "var(--color-text-muted)",
                    }}
                  >
                    No users found
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </GlassCard>

      {canBan && <IpBlacklistPanel />}
    </div>
  );
}

function IpBlacklistPanel() {
  const { toast } = useToast();
  const [ips, setIps] = useState<BannedIp[]>([]);
  const [loading, setLoading] = useState(true);
  const [newIp, setNewIp] = useState("");
  const [newReason, setNewReason] = useState("");
  const [adding, setAdding] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await fetch("/api/admin/banned-ips");
      const data = await res.json().catch(() => ({}));
      if (res.ok) setIps(data.data ?? []);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const add = async () => {
    if (!newIp.trim()) return;
    setAdding(true);
    try {
      const res = await fetch("/api/admin/banned-ips", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ipAddress: newIp.trim(), reason: newReason.trim() || undefined }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        toast(data.error ?? "Could not add IP", "error");
        return;
      }
      toast(`Blacklisted ${newIp.trim()}`, "success");
      setNewIp("");
      setNewReason("");
      void load();
    } finally {
      setAdding(false);
    }
  };

  const remove = async (ip: BannedIp) => {
    try {
      const res = await fetch(`/api/admin/banned-ips?id=${encodeURIComponent(ip.id)}`, {
        method: "DELETE",
      });
      if (!res.ok) {
        toast("Could not remove IP", "error");
        return;
      }
      toast(`Removed ${ip.ipAddress}`, "success");
      setIps((prev) => prev.filter((x) => x.id !== ip.id));
    } catch {
      toast("Network error", "error");
    }
  };

  return (
    <GlassCard padding="20px">
      <div
        style={{
          display: "flex",
          alignItems: "center",
          gap: "var(--space-8)",
          marginBottom: "var(--space-12)",
        }}
      >
        <IconShield size={16} />
        <h2
          style={{
            fontSize: "var(--fs-lg)",
            fontWeight: 700,
            color: "var(--color-text-primary)",
          }}
        >
          IP blacklist
        </h2>
        <span style={{ color: "var(--color-text-muted)", fontSize: "var(--fs-xs)" }}>
          Blocks new account creation from these addresses
        </span>
      </div>

      <div style={{ display: "flex", gap: "var(--space-8)", marginBottom: "var(--space-12)" }}>
        <input
          className="input"
          placeholder="IP address (e.g. 203.0.113.7)"
          value={newIp}
          onChange={(e) => setNewIp(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && add()}
          style={{ height: 36, fontSize: "var(--fs-sm)", maxWidth: 240 }}
        />
        <input
          className="input"
          placeholder="Reason (optional)"
          value={newReason}
          onChange={(e) => setNewReason(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && add()}
          style={{ height: 36, fontSize: "var(--fs-sm)", flex: 1 }}
        />
        <button
          type="button"
          className="btn-primary"
          disabled={adding || !newIp.trim()}
          onClick={add}
          style={{ display: "inline-flex", alignItems: "center", gap: 6, whiteSpace: "nowrap" }}
        >
          <IconPlus size={14} /> Add
        </button>
      </div>

      {loading ? (
        <div style={{ color: "var(--color-text-faint)", fontSize: "var(--fs-sm)" }}>Loading…</div>
      ) : ips.length === 0 ? (
        <div style={{ color: "var(--color-text-faint)", fontSize: "var(--fs-sm)" }}>
          No blacklisted IPs.
        </div>
      ) : (
        <div style={{ display: "flex", flexDirection: "column", gap: "var(--space-4)" }}>
          {ips.map((ip) => (
            <div
              key={ip.id}
              style={{
                display: "flex",
                alignItems: "center",
                gap: "var(--space-10)",
                padding: "8px 12px",
                borderRadius: "var(--radius-xs)",
                background: "rgba(255,255,255,0.02)",
                border: "1px solid rgba(255,255,255,0.05)",
              }}
            >
              <span
                style={{
                  fontFamily: "var(--font-mono)",
                  fontSize: "var(--fs-sm)",
                  color: "var(--color-text-primary)",
                  minWidth: 140,
                }}
              >
                {ip.ipAddress}
              </span>
              <span style={{ flex: 1, color: "var(--color-text-muted)", fontSize: "var(--fs-xs)" }}>
                {ip.reason ?? "—"}
              </span>
              <button
                type="button"
                aria-label={`Remove ${ip.ipAddress}`}
                onClick={() => remove(ip)}
                style={{
                  display: "inline-flex",
                  padding: "5px 7px",
                  borderRadius: "var(--radius-xs)",
                  border: "1px solid rgba(255,255,255,0.08)",
                  background: "transparent",
                  color: "var(--color-text-muted)",
                  cursor: "pointer",
                }}
              >
                <IconTrash size={13} />
              </button>
            </div>
          ))}
        </div>
      )}
    </GlassCard>
  );
}
