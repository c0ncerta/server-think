import { GlassCard } from "@/components/liquid/glass";
import { IconShield } from "@/components/ui/icons";
import type { Metadata } from "next";

export const metadata: Metadata = { title: "Account suspended" };

export default function BannedPage() {
  return (
    <div
      style={{
        minHeight: "100vh",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        padding: "var(--space-24)",
        position: "relative",
        zIndex: 1,
      }}
    >
      <GlassCard
        variant="elevated"
        padding="48px 40px"
        style={{ textAlign: "center", maxWidth: 460 }}
      >
        <div style={{ marginBottom: "var(--space-16)", opacity: 0.5 }}>
          <IconShield size={40} />
        </div>
        <h1
          style={{
            fontSize: "var(--fs-3xl)",
            fontWeight: 800,
            color: "var(--color-text-primary)",
            marginBottom: "var(--space-8)",
          }}
        >
          Account suspended
        </h1>
        <p
          style={{
            color: "var(--color-text-muted)",
            fontSize: "var(--fs-lg)",
            lineHeight: 1.6,
            marginBottom: "var(--space-24)",
          }}
        >
          Your account has been suspended and can no longer access this area. If you believe this is
          a mistake, contact the site owner.
        </p>
        <a href="/" className="btn-secondary">
          Back to home
        </a>
      </GlassCard>
    </div>
  );
}
