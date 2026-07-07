import type { InputHTMLAttributes } from "react";

interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  label?: string;
  error?: string;
  hint?: string;
}

export function Input({ label, error, hint, className = "", id, required, ...props }: InputProps) {
  return (
    <div className="flex flex-col gap-1.5">
      {label ? (
        <label htmlFor={id} className="text-xs font-semibold uppercase tracking-[0.14em] text-text-muted">
          {label}
          {required ? <span className="ml-1 text-accent">*</span> : null}
        </label>
      ) : null}
      <input
        id={id}
        aria-invalid={Boolean(error)}
        className={`min-h-11 rounded-[1.1rem] border border-white/12 bg-white/[0.04] px-3.5 py-2.5 text-sm text-text-primary placeholder:text-text-dim backdrop-blur-sm transition-colors duration-150 hover:border-white/18 focus:border-accent/45 focus:bg-white/[0.06] ${
          error ? "border-danger/40 text-danger" : ""
        } ${className}`}
        {...props}
      />
      {error ? <p className="text-xs text-danger">{error}</p> : hint ? <p className="text-xs text-text-dim">{hint}</p> : null}
    </div>
  );
}
