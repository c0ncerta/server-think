import type { ReactNode } from "react";

interface AdminPageHeaderProps {
  title: string;
  description: string;
  eyebrow?: string;
  actions?: ReactNode;
}

export function AdminPageHeader({
  title,
  description,
  eyebrow = "Admin",
  actions,
}: AdminPageHeaderProps) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-4">
      <div className="space-y-2">
        <p className="text-xs font-semibold uppercase tracking-[0.22em] text-text-dim">{eyebrow}</p>
        <div className="space-y-2">
          <h1 className="text-2xl font-semibold tracking-tight text-text-primary sm:text-3xl">{title}</h1>
          <p className="max-w-3xl text-sm leading-6 text-text-secondary">{description}</p>
        </div>
      </div>
      {actions ? <div className="flex flex-wrap items-end gap-3">{actions}</div> : null}
    </div>
  );
}
