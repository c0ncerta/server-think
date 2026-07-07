import { GlassCard } from "@/components/liquid/glass";
import type { Metadata } from "next";
import { Suspense } from "react";
import { VerifyDeviceClient } from "./verify-device-client";

export const metadata: Metadata = { title: "Approve device" };

export default function VerifyDevicePage() {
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
        cornerRadius={16}
        padding="32px"
        style={{ width: "100%", maxWidth: 420 }}
      >
        <Suspense fallback={null}>
          <VerifyDeviceClient />
        </Suspense>
      </GlassCard>
    </div>
  );
}
