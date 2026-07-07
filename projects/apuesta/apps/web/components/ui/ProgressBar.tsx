import type { HTMLAttributes } from "react";

interface ProgressBarProps extends HTMLAttributes<HTMLDivElement> {
  value: number; // 0–100
  max?: number; // default 100
  label?: string;
  showValue?: boolean;
  size?: "sm" | "md";
  variant?: "accent" | "blue" | "amber" | "red" | "gold";
}

const barColors: Record<string, string> = {
  accent: "from-accent to-accent-hover",
  blue: "from-secondary to-info",
  amber: "from-warning to-warning",
  red: "from-danger to-danger",
  gold: "from-gold to-warning",
};

const trackSizes = { sm: "h-1.5", md: "h-2.5" };

export function ProgressBar({
  value,
  max = 100,
  label,
  showValue = false,
  size = "sm",
  variant = "accent",
  className = "",
  ...props
}: ProgressBarProps) {
  const pct = Math.min(100, Math.max(0, (value / max) * 100));

  return (
    <div className={`w-full ${className}`} {...props}>
      {label || showValue ? (
        <div className="mb-1 flex items-center justify-between text-[11px]">
          {label ? <span className="text-text-secondary">{label}</span> : <span />}
          {showValue ? <span className="font-mono text-text-primary">{pct.toFixed(0)}%</span> : null}
        </div>
      ) : null}
      <div className={`overflow-hidden rounded-full bg-white/[0.08] ${trackSizes[size]}`}>
        <div
          className={`${trackSizes[size]} rounded-full bg-gradient-to-r ${barColors[variant]} transition-all duration-700 ease-out`}
          style={{ width: `${pct}%` }}
        />
      </div>
    </div>
  );
}
