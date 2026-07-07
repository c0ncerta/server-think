"use client";

import { signIn } from "@/lib/auth-client";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

const inputStyle: React.CSSProperties = {
  width: "100%",
  padding: "12px 18px",
  borderRadius: "var(--radius-pill)",
  border: "1px solid rgba(255, 255, 255, 0.10)",
  background: "rgba(255, 255, 255, 0.06)",
  color: "var(--color-text-primary)",
  fontSize: "var(--fs-lg)",
  fontFamily: "var(--font-sans)",
  outline: "none",
  transition:
    "border-color var(--dur-base), box-shadow var(--dur-base), background var(--dur-base)",
  boxSizing: "border-box" as const,
  boxShadow: "inset 0 2px 4px rgba(0, 0, 0, 0.2)",
};

const labelStyle: React.CSSProperties = {
  display: "block",
  color: "var(--color-text-secondary)",
  fontSize: "var(--fs-base)",
  fontWeight: 500,
  marginBottom: "var(--space-6)",
  letterSpacing: "0.02em",
};

export function LoginForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [pendingDevice, setPendingDevice] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);

    try {
      const result = await signIn.email({
        email,
        password,
      });

      if (result.error) {
        const msg = result.error.message ?? "Invalid email or password";
        if (
          msg.toLowerCase().includes("verify") ||
          msg.toLowerCase().includes("email is not verified") ||
          msg.toLowerCase().includes("not verified")
        ) {
          setError(
            "Please verify your email before signing in. Check your inbox for the verification link.",
          );
        } else {
          setError(msg);
        }
      } else {
        // New-device verification gate (a no-op unless enabled server-side). If
        // this device isn't trusted yet, the user is signed back out and emailed
        // an approval link, so we stop here and tell them to check their inbox.
        try {
          const dc = await fetch("/api/auth/device-check", { method: "POST" });
          const dcData = await dc.json().catch(() => ({}));
          if (dcData.pending) {
            setPendingDevice(true);
            return;
          }
        } catch {
          // If the check fails, fall through to a normal login.
        }
        // Return to wherever the user was gated from (set by middleware / auth modal).
        const callbackUrl = searchParams.get("callbackUrl");
        const dest = callbackUrl?.startsWith("/") ? callbackUrl : "/";
        router.push(dest);
        router.refresh();
      }
    } catch (err) {
      console.error("Login error:", err);
      setError(err instanceof Error ? err.message : "Something went wrong. Please try again.");
    } finally {
      setLoading(false);
    }
  };

  if (pendingDevice) {
    return (
      <div style={{ textAlign: "center" }}>
        <div style={{ fontSize: "var(--fs-6xl)", marginBottom: "var(--space-16)" }}>📧</div>
        <h2
          style={{
            fontSize: "var(--fs-2xl)",
            fontWeight: 700,
            color: "var(--color-text-primary)",
            marginBottom: "var(--space-8)",
          }}
        >
          Approve this device
        </h2>
        <p
          style={{
            color: "var(--color-text-muted)",
            fontSize: "var(--fs-lg)",
            lineHeight: 1.6,
          }}
        >
          We sent an approval link to <strong>{email}</strong>. Open it from your inbox to trust
          this device, then come back and sign in — you won't be asked again.
        </p>
      </div>
    );
  }

  return (
    <form onSubmit={handleSubmit}>
      <div style={{ marginBottom: "var(--space-20)" }}>
        <label htmlFor="login-email" style={labelStyle}>
          Email
        </label>
        <input
          id="login-email"
          type="email"
          placeholder="you@example.com"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          required
          autoComplete="email"
          style={inputStyle}
          onFocus={(e) => {
            e.currentTarget.style.borderColor = "var(--color-accent)";
            e.currentTarget.style.boxShadow = "0 0 0 3px rgba(99, 102, 241, 0.15)";
          }}
          onBlur={(e) => {
            e.currentTarget.style.borderColor = "rgba(255, 255, 255, 0.1)";
            e.currentTarget.style.boxShadow = "none";
          }}
        />
      </div>

      <div style={{ marginBottom: "var(--space-24)" }}>
        <label htmlFor="login-password" style={labelStyle}>
          Password
        </label>
        <input
          id="login-password"
          type="password"
          placeholder="••••••••"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          required
          minLength={8}
          autoComplete="current-password"
          style={inputStyle}
          onFocus={(e) => {
            e.currentTarget.style.borderColor = "var(--color-accent)";
            e.currentTarget.style.boxShadow = "0 0 0 3px rgba(99, 102, 241, 0.15)";
          }}
          onBlur={(e) => {
            e.currentTarget.style.borderColor = "rgba(255, 255, 255, 0.1)";
            e.currentTarget.style.boxShadow = "none";
          }}
        />
      </div>

      {error && (
        <div
          style={{
            padding: "10px 14px",
            borderRadius: "var(--radius-xs)",
            background: "rgba(239, 68, 68, 0.1)",
            border: "1px solid rgba(239, 68, 68, 0.2)",
            color: "var(--color-danger-soft)",
            fontSize: "var(--fs-md)",
            marginBottom: "var(--space-16)",
          }}
        >
          {error}
        </div>
      )}

      <button
        type="submit"
        disabled={loading}
        style={{
          width: "100%",
          padding: "12px 24px",
          borderRadius: "var(--radius-sm)",
          border: "none",
          background: loading
            ? "rgba(99, 102, 241, 0.5)"
            : "linear-gradient(135deg, #6366f1, #8b5cf6)",
          color: "#fff",
          fontSize: "var(--fs-lg)",
          fontWeight: 600,
          fontFamily: "var(--font-sans)",
          cursor: loading ? "not-allowed" : "pointer",
          transition: "transform var(--dur-fast), box-shadow var(--dur-fast)",
          boxShadow: "0 4px 20px rgba(99, 102, 241, 0.3)",
        }}
      >
        {loading ? "Signing in…" : "Sign In"}
      </button>
    </form>
  );
}
