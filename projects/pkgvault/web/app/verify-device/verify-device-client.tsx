"use client";

import { useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";

type State =
  | { kind: "loading" }
  | { kind: "ready"; label: string | null; ip: string | null }
  | { kind: "approved" }
  | { kind: "error"; message: string };

const titleStyle: React.CSSProperties = {
  fontSize: "var(--fs-2xl)",
  fontWeight: 800,
  color: "var(--color-text-primary)",
  marginBottom: "var(--space-8)",
  textAlign: "center",
};

const textStyle: React.CSSProperties = {
  color: "var(--color-text-muted)",
  textAlign: "center",
  fontSize: "var(--fs-md)",
  lineHeight: 1.6,
};

export function VerifyDeviceClient() {
  const params = useSearchParams();
  const token = params.get("token") ?? "";
  const [state, setState] = useState<State>({ kind: "loading" });
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (!token) {
      setState({ kind: "error", message: "Missing approval token." });
      return;
    }
    fetch(`/api/auth/verify-device?token=${encodeURIComponent(token)}`)
      .then(async (res) => {
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
          setState({ kind: "error", message: data.message ?? "This link is invalid." });
          return;
        }
        if (data.data?.approved) {
          setState({ kind: "approved" });
          return;
        }
        setState({
          kind: "ready",
          label: data.data?.label ?? null,
          ip: data.data?.ipAddress ?? null,
        });
      })
      .catch(() => setState({ kind: "error", message: "Network error." }));
  }, [token]);

  const approve = async () => {
    setSubmitting(true);
    try {
      const res = await fetch("/api/auth/verify-device", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        setState({ kind: "error", message: data.error ?? "Could not approve device." });
        return;
      }
      setState({ kind: "approved" });
    } catch {
      setState({ kind: "error", message: "Network error." });
    } finally {
      setSubmitting(false);
    }
  };

  if (state.kind === "loading") {
    return <p style={textStyle}>Checking link…</p>;
  }

  if (state.kind === "error") {
    return (
      <>
        <div style={{ fontSize: "var(--fs-5xl)", textAlign: "center", marginBottom: 12 }}>⚠️</div>
        <h1 style={titleStyle}>Link problem</h1>
        <p style={textStyle}>{state.message}</p>
      </>
    );
  }

  if (state.kind === "approved") {
    return (
      <>
        <div style={{ fontSize: "var(--fs-5xl)", textAlign: "center", marginBottom: 12 }}>✅</div>
        <h1 style={titleStyle}>Device approved</h1>
        <p style={textStyle}>
          You can now return to that device and sign in. You won't be asked to approve it again.
        </p>
        <div style={{ textAlign: "center", marginTop: "var(--space-20)" }}>
          <a href="/login" className="btn-secondary">
            Go to sign in
          </a>
        </div>
      </>
    );
  }

  return (
    <>
      <div style={{ fontSize: "var(--fs-5xl)", textAlign: "center", marginBottom: 12 }}>🔐</div>
      <h1 style={titleStyle}>Approve this device?</h1>
      <p style={textStyle}>Approve the sign-in attempt from:</p>
      <div
        style={{
          margin: "var(--space-16) 0",
          padding: "12px 16px",
          borderRadius: "var(--radius-sm)",
          background: "rgba(255,255,255,0.03)",
          border: "1px solid rgba(255,255,255,0.06)",
          fontSize: "var(--fs-sm)",
          color: "var(--color-text-secondary)",
        }}
      >
        <div>
          <strong style={{ color: "var(--color-text-muted)" }}>Device:</strong>{" "}
          {state.label ?? "Unknown"}
        </div>
        <div>
          <strong style={{ color: "var(--color-text-muted)" }}>IP:</strong> {state.ip ?? "Unknown"}
        </div>
      </div>
      <button
        type="button"
        className="btn-primary"
        onClick={approve}
        disabled={submitting}
        style={{ width: "100%" }}
      >
        {submitting ? "Approving…" : "Approve device"}
      </button>
      <p style={{ ...textStyle, marginTop: "var(--space-16)", fontSize: "var(--fs-xs)" }}>
        If you didn't try to sign in, close this page and change your password.
      </p>
    </>
  );
}
