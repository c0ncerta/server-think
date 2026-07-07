import type { ButtonHTMLAttributes, ReactNode } from "react";

type Variant = "primary" | "secondary" | "ghost" | "danger";
type Size = "sm" | "md" | "lg";

const variantStyles: Record<Variant, string> = {
  primary:
    "border border-accent/30 bg-accent text-[#041205] font-semibold shadow-[0_12px_30px_rgba(4,196,10,0.18),inset_0_1px_0_rgba(255,255,255,0.24)] hover:border-accent/40 hover:bg-accent-hover",
  secondary:
    "rounded-full text-text-secondary hover:text-text-primary",
  ghost:
    "border border-transparent bg-transparent rounded-full text-text-secondary hover:bg-white/[0.05] hover:text-text-primary",
  danger:
    "border border-danger/32 bg-danger/14 text-danger shadow-[0_10px_24px_rgba(255,79,0,0.08)] hover:bg-danger/22 hover:text-white",
};

const sizeStyles: Record<Size, string> = {
  sm: "h-8 gap-1.5 rounded-full px-4 text-xs",
  md: "h-10 gap-2 rounded-full px-5 text-sm",
  lg: "h-11 gap-2 rounded-full px-6 text-sm",
};

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  size?: Size;
  loading?: boolean;
  icon?: ReactNode;
  fullWidth?: boolean;
}

export function Button({
  variant = "primary",
  size = "md",
  loading = false,
  icon,
  fullWidth = false,
  children,
  disabled,
  className = "",
  ...props
}: ButtonProps) {
  return (
    <button
      type="button"
      disabled={disabled || loading}
      aria-busy={loading}
      data-variant={variant}
      className={`inline-flex items-center justify-center whitespace-nowrap tracking-[0.01em] transition-[background-color,border-color,color,box-shadow,transform] duration-200 active:scale-[0.985] disabled:pointer-events-none disabled:opacity-45 ${fullWidth ? "w-full" : ""} ${variantStyles[variant]} ${sizeStyles[size]} ${className}`}
      {...props}
    >
      {loading ? (
        <span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-current border-t-transparent" />
      ) : icon ? (
        <span className="shrink-0">{icon}</span>
      ) : null}
      {children}
    </button>
  );
}
