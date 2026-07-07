import { Card } from "@/components/ui/Card";

type SummaryTone = "default" | "accent" | "warning" | "danger";

interface AdminSummaryCardProps {
  label: string;
  value: string;
  helper?: string;
  tone?: SummaryTone;
}

export function AdminSummaryCard({
  label,
  value,
  helper,
  tone = "default",
}: AdminSummaryCardProps) {
  return (
    <Card variant={tone === "default" ? "default" : tone} padding="sm" className="min-h-[116px]">
      <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-text-dim">{label}</p>
      <p className="mt-3 text-2xl font-semibold tracking-tight text-text-primary">{value}</p>
      {helper ? <p className="mt-2 text-xs leading-5 text-text-secondary">{helper}</p> : null}
    </Card>
  );
}
