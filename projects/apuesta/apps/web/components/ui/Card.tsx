"use client";

import type { HTMLAttributes, ReactNode } from "react";
import { GlassCard } from "./GlassCard";

interface CardProps extends HTMLAttributes<HTMLDivElement> {
  children: ReactNode;
  hover?: boolean;
  padding?: "sm" | "md" | "lg" | "none";
  variant?: "default" | "accent" | "warning" | "danger" | "glass" | "highlight";
}

const paddingStyles = {
  none: "",
  sm: "p-3.5",
  md: "p-4",
  lg: "p-6",
};

const baseSurfaceMap: Record<string, string> = {
  default: "surface-content",
  accent: "surface-elevated",
  warning: "surface-elevated",
  danger: "surface-elevated",
  highlight: "surface-elevated",
};

/* Extra border/shadow styles per variant (not handled by LiquidGlass) */
const variantExtras: Record<string, string> = {
  default: "border-border-subtle/25",
  accent: "border-accent/28",
  warning: "border-warning/28",
  danger: "border-danger/28",
  glass: "border-border-subtle/25",
  highlight: "border-accent/28 shadow-[0_18px_38px_rgba(4,196,10,0.08)]",
};

export function Card({
  children,
  hover = false,
  padding = "md",
  variant = "default",
  className = "",
  ...props
}: CardProps) {
  if (variant === "glass") {
    return (
      <GlassCard
        variant="elevated"
        cornerRadius={23}
        className={`border ${variantExtras[variant]} ${paddingStyles[padding]} ${
          hover ? "transition-all duration-200 hover:-translate-y-0.5 hover:border-white/18 hover:shadow-card-hover" : ""
        } ${className}`}
      >
        {children}
      </GlassCard>
    );
  }

  return (
    <div
      className={`border ${variantExtras[variant]} ${paddingStyles[padding]} ${hover ? "transition-all duration-200 hover:-translate-y-0.5 hover:border-white/18 hover:shadow-card-hover" : ""
        } ${baseSurfaceMap[variant]} rounded-[1.45rem] ${className}`}
      {...props}
    >
      {children}
    </div>
  );
}

export function CardHeader({ children, className = "" }: { children: ReactNode; className?: string }) {
  return (
    <div className={`mb-4 flex items-center justify-between ${className}`}>{children}</div>
  );
}

export function CardTitle({ children, className = "" }: { children: ReactNode; className?: string }) {
  return (
    <h3 className={`text-sm font-semibold tracking-[-0.01em] text-text-primary ${className}`}>{children}</h3>
  );
}
