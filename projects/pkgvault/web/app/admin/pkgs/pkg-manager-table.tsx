"use client";

import { GlassCard } from "@/components/liquid/glass";
import { IconAlertTriangle, IconSearch, IconTrash } from "@/components/ui/icons";
import { useToast } from "@/components/ui/toast";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";

export type PkgManagerRow = {
  id: string;
  title: string;
  status: string;
  sizeBytes: string;
  downloadCount: number;
  sha256: string;
  createdAt: string;
  uploaderName: string | null;
  gamePlatform: string | null;
  sourceCount: number;
  aliveCount: number;
  deadCount: number;
};

const statusColors: Record<string, string> = {
  approved: "var(--color-success-bright)",
  pending: "var(--color-warning-bright)",
  rejected: "var(--color-danger-bright)",
  taken_down: "var(--color-text-muted)",
};

function formatBytes(bytes: string | bigint | number): string {
  const num = Number(bytes);
  if (num >= 1e9) return `${(num / 1e9).toFixed(1)} GB`;
  if (num >= 1e6) return `${(num / 1e6).toFixed(1)} MB`;
  return `${(num / 1e3).toFixed(0)} KB`;
}

export function PkgManagerTable({ pkgs }: { pkgs: PkgManagerRow[] }) {
  const [query, setQuery] = useState("");
  const [confirmId, setConfirmId] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const router = useRouter();
  const { toast } = useToast();

  const handleDelete = async (pkg: PkgManagerRow) => {
    setDeletingId(pkg.id);
    try {
      const res = await fetch(`/api/pkg/${pkg.id}`, { method: "DELETE" });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        toast(data.error ?? "Could not remove package", "error");
        return;
      }
      toast(`Removed “${pkg.title}” from the catalog`, "success");
      router.refresh();
    } catch {
      toast("Network error — package not removed", "error");
    } finally {
      setDeletingId(null);
      setConfirmId(null);
    }
  };

  const filteredPkgs = useMemo(() => {
    const normalizedQuery = query.trim().toLowerCase();
    if (!normalizedQuery) return pkgs;

    return pkgs.filter((pkg) =>
      [
        pkg.title,
        pkg.status,
        pkg.sha256,
        pkg.uploaderName ?? "",
        pkg.gamePlatform ?? "",
        pkg.createdAt,
      ]
        .join(" ")
        .toLowerCase()
        .includes(normalizedQuery),
    );
  }, [pkgs, query]);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "var(--space-12)" }}>
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          gap: "var(--space-12)",
          flexWrap: "wrap",
        }}
      >
        <label style={{ position: "relative", display: "block", width: "min(100%, 360px)" }}>
          <IconSearch
            size={14}
            style={{
              position: "absolute",
              left: 12,
              top: "50%",
              transform: "translateY(-50%)",
              color: "var(--color-text-muted)",
            }}
          />
          <input
            className="input"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search packages, uploader, SHA..."
            style={{ paddingLeft: 34, height: 38, fontSize: "var(--fs-base)" }}
          />
        </label>
        <div
          style={{
            color: "var(--color-text-muted)",
            fontSize: "var(--fs-sm)",
            alignSelf: "center",
          }}
        >
          {filteredPkgs.length} shown
        </div>
      </div>

      <GlassCard variant="content" cornerRadius={16} padding="0" style={{ overflow: "hidden" }}>
        <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "var(--fs-base)" }}>
          <thead>
            <tr style={{ borderBottom: "1px solid rgba(255,255,255,0.06)" }}>
              {["Title", "Platform", "Size", "Status", "Sources", "Downloads", "Date", ""].map(
                (h) => (
                  <th
                    key={h || "actions"}
                    style={{
                      padding: "12px 16px",
                      textAlign: h ? "left" : "right",
                      fontWeight: 600,
                      color: "var(--color-text-muted)",
                      fontSize: "var(--fs-xs)",
                      textTransform: "uppercase",
                      letterSpacing: "0.06em",
                    }}
                  >
                    {h}
                  </th>
                ),
              )}
            </tr>
          </thead>
          <tbody>
            {filteredPkgs.map((pkg) => (
              <tr key={pkg.id} style={{ borderBottom: "1px solid rgba(255,255,255,0.04)" }}>
                <td style={{ padding: "12px 16px" }}>
                  <Link
                    href={`/admin/pkgs/${pkg.id}`}
                    style={{
                      color: "var(--color-text-primary)",
                      textDecoration: "none",
                      fontWeight: 500,
                    }}
                  >
                    {pkg.title}
                  </Link>
                  {pkg.uploaderName && (
                    <div
                      style={{
                        fontSize: "var(--fs-xs)",
                        color: "var(--color-text-faint)",
                        marginTop: "var(--space-2)",
                      }}
                    >
                      by @{pkg.uploaderName}
                    </div>
                  )}
                </td>
                <td style={{ padding: "12px 16px", color: "var(--color-text-secondary)" }}>
                  {pkg.gamePlatform ?? "-"}
                </td>
                <td
                  style={{
                    padding: "12px 16px",
                    color: "var(--color-text-secondary)",
                    fontFamily: "var(--font-mono)",
                  }}
                >
                  {formatBytes(pkg.sizeBytes)}
                </td>
                <td style={{ padding: "12px 16px" }}>
                  <span
                    style={{
                      padding: "3px 10px",
                      borderRadius: "var(--radius-pill)",
                      fontSize: "var(--fs-xs)",
                      fontWeight: 600,
                      color: statusColors[pkg.status] ?? "var(--color-text-muted)",
                      background: `${statusColors[pkg.status] ?? "var(--color-text-muted)"}15`,
                      border: `1px solid ${statusColors[pkg.status] ?? "var(--color-text-muted)"}30`,
                    }}
                  >
                    {pkg.status}
                  </span>
                </td>
                <td style={{ padding: "12px 16px" }}>
                  <div style={{ display: "flex", alignItems: "center", gap: "var(--space-6)" }}>
                    <span style={{ color: "var(--color-text-primary)", fontWeight: 600 }}>
                      {pkg.sourceCount}
                    </span>
                    {pkg.aliveCount > 0 && (
                      <span
                        style={{ color: "var(--color-success-bright)", fontSize: "var(--fs-xs)" }}
                      >
                        {pkg.aliveCount} alive
                      </span>
                    )}
                    {pkg.deadCount > 0 && (
                      <span
                        style={{ color: "var(--color-danger-bright)", fontSize: "var(--fs-xs)" }}
                      >
                        {pkg.deadCount} dead
                      </span>
                    )}
                    {pkg.sourceCount === 0 && (
                      <span
                        style={{
                          color: "var(--color-danger-bright)",
                          fontSize: "var(--fs-xs)",
                          display: "inline-flex",
                          alignItems: "center",
                          gap: "var(--space-2)",
                        }}
                      >
                        <IconAlertTriangle size={10} /> none
                      </span>
                    )}
                  </div>
                </td>
                <td
                  style={{
                    padding: "12px 16px",
                    color: "var(--color-text-secondary)",
                    fontFamily: "var(--font-mono)",
                  }}
                >
                  {pkg.downloadCount}
                </td>
                <td
                  style={{
                    padding: "12px 16px",
                    color: "var(--color-text-faint)",
                    fontSize: "var(--fs-sm)",
                  }}
                >
                  {pkg.createdAt.slice(0, 10)}
                </td>
                <td style={{ padding: "12px 16px" }}>
                  <div
                    style={{
                      display: "flex",
                      gap: "var(--space-6)",
                      justifyContent: "flex-end",
                      alignItems: "center",
                    }}
                  >
                    <Link
                      href={`/admin/pkgs/${pkg.id}#edit`}
                      className="btn-secondary"
                      style={{
                        padding: "6px 10px",
                        fontSize: "var(--fs-xs)",
                        textDecoration: "none",
                      }}
                    >
                      Edit
                    </Link>
                    {confirmId === pkg.id ? (
                      <>
                        <button
                          type="button"
                          onClick={() => handleDelete(pkg)}
                          disabled={deletingId === pkg.id}
                          style={{
                            padding: "6px 10px",
                            fontSize: "var(--fs-xs)",
                            fontWeight: 600,
                            borderRadius: "var(--radius-xs)",
                            border: "1px solid var(--color-danger-bright)",
                            background: "rgba(248,113,113,0.15)",
                            color: "var(--color-danger-bright)",
                            cursor: deletingId === pkg.id ? "not-allowed" : "pointer",
                            whiteSpace: "nowrap",
                          }}
                        >
                          {deletingId === pkg.id ? "Removing…" : "Confirm"}
                        </button>
                        <button
                          type="button"
                          onClick={() => setConfirmId(null)}
                          disabled={deletingId === pkg.id}
                          style={{
                            padding: "6px 8px",
                            fontSize: "var(--fs-xs)",
                            borderRadius: "var(--radius-xs)",
                            border: "1px solid rgba(255,255,255,0.1)",
                            background: "transparent",
                            color: "var(--color-text-muted)",
                            cursor: "pointer",
                          }}
                        >
                          Cancel
                        </button>
                      </>
                    ) : (
                      <button
                        type="button"
                        onClick={() => setConfirmId(pkg.id)}
                        title="Remove from public catalog (recoverable)"
                        aria-label={`Remove ${pkg.title} from catalog`}
                        style={{
                          display: "inline-flex",
                          alignItems: "center",
                          gap: "var(--space-4)",
                          padding: "6px 8px",
                          fontSize: "var(--fs-xs)",
                          borderRadius: "var(--radius-xs)",
                          border: "1px solid rgba(255,255,255,0.08)",
                          background: "transparent",
                          color: "var(--color-text-muted)",
                          cursor: "pointer",
                        }}
                      >
                        <IconTrash size={13} />
                      </button>
                    )}
                  </div>
                </td>
              </tr>
            ))}
            {filteredPkgs.length === 0 && (
              <tr>
                <td
                  colSpan={8}
                  style={{
                    padding: "60px 16px",
                    textAlign: "center",
                    color: "var(--color-text-faint)",
                  }}
                >
                  No packages match this search.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </GlassCard>
    </div>
  );
}
