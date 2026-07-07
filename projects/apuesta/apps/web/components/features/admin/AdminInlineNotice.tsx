import type { ReactNode } from "react";

import { Card } from "@/components/ui/Card";

type NoticeVariant = "info" | "success" | "warning" | "danger";

const variantMap: Record<NoticeVariant, { card: "default" | "accent" | "warning" | "danger"; text: string }> = {
  info: { card: "default", text: "text-text-secondary" },
  success: { card: "accent", text: "text-accent" },
  warning: { card: "warning", text: "text-warning" },
  danger: { card: "danger", text: "text-danger" },
};

interface AdminInlineNoticeProps {
  variant?: NoticeVariant;
  children: ReactNode;
}

export function AdminInlineNotice({ variant = "info", children }: AdminInlineNoticeProps) {
  const styles = variantMap[variant];
  return (
    <Card variant={styles.card} padding="sm">
      <p className={`text-sm leading-6 ${styles.text}`}>{children}</p>
    </Card>
  );
}
