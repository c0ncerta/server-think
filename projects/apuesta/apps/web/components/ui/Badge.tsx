"use client";

import type { ReactNode } from "react";

type BadgeVariant = "success" | "warning" | "danger" | "info" | "neutral" | "gold";

const variantStyles: Record<BadgeVariant, string> = {
  success: "border-accent/26 bg-accent/[0.08] text-accent",
  warning: "border-warning/26 bg-warning/[0.09] text-warning",
  danger: "border-danger/26 bg-danger/[0.09] text-danger",
  info: "border-secondary/26 bg-secondary/[0.09] text-secondary",
  neutral: "border-white/10 bg-white/[0.04] text-text-secondary w-fit",
  gold: "border-gold/26 bg-gold/[0.08] text-gold",
};

const dotColors: Record<BadgeVariant, string> = {
  success: "bg-accent",
  warning: "bg-warning",
  danger: "bg-danger",
  info: "bg-secondary",
  neutral: "bg-text-muted",
  gold: "bg-gold",
};

interface BadgeProps {
  children: ReactNode;
  variant?: BadgeVariant;
  dot?: boolean;
  pulse?: boolean;
  className?: string;
}

export function Badge({
  children,
  variant = "neutral",
  dot = false,
  pulse = false,
  className = "",
}: BadgeProps) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-semibold uppercase leading-none tracking-wider shadow-[inset_0_1px_0_rgba(255,255,255,0.06)] ${variantStyles[variant]} ${className}`}
    >
      {dot ? (
        <span className="relative flex h-1.5 w-1.5">
          {pulse ? (
            <span className={`absolute inline-flex h-full w-full animate-ping rounded-full ${dotColors[variant]} opacity-50`} />
          ) : null}
          <span className={`relative inline-flex h-1.5 w-1.5 rounded-full ${dotColors[variant]}`} />
        </span>
      ) : null}
      {children}
    </span>
  );
}
