"use client";

import type { ReactNode } from "react";
import { GlassCard } from "./GlassCard";

interface EmptyStateProps {
  icon?: ReactNode;
  title: string;
  description?: string;
  action?: ReactNode;
}

export function EmptyState({ icon, title, description, action }: EmptyStateProps) {
  return (
    <GlassCard cornerRadius={26} className="flex flex-col items-center justify-center border px-8 py-14 text-center">
      {icon ? (
        <div className="mb-4 text-slate-500 animate-float">{icon}</div>
      ) : (
        <svg
          className="mb-4 h-12 w-12 text-slate-600 animate-float"
          viewBox="0 0 48 48"
          fill="none"
          stroke="currentColor"
          strokeWidth={1.5}
        >
          <rect x="6" y="10" width="36" height="28" rx="4" />
          <path d="M6 18h36" />
          <circle cx="24" cy="30" r="4" />
        </svg>
      )}
      <p className="text-sm font-semibold text-text-primary">{title}</p>
      {description ? (
        <p className="mt-1.5 max-w-sm text-xs text-text-muted">{description}</p>
      ) : null}
      {action ? <div className="mt-4">{action}</div> : null}
    </GlassCard>
  );
}
