import type { SelectHTMLAttributes } from "react";

interface SelectProps extends SelectHTMLAttributes<HTMLSelectElement> {
  label?: string;
  error?: string;
  hint?: string;
}

export function Select({ label, error, hint, className = "", id, required, children, ...props }: SelectProps) {
  return (
    <div className="flex flex-col gap-1.5">
      {label ? (
        <label htmlFor={id} className="text-xs font-semibold uppercase tracking-[0.14em] text-text-muted">
          {label}
          {required ? <span className="ml-1 text-accent">*</span> : null}
        </label>
      ) : null}
      <select
        id={id}
        aria-invalid={Boolean(error)}
        className={`min-h-11 appearance-none rounded-[1.1rem] border border-white/12 bg-white/[0.04] px-3.5 py-2.5 pr-10 text-sm text-text-primary backdrop-blur-sm transition-colors duration-150 hover:border-white/18 focus:border-accent/45 focus:bg-white/[0.06] bg-[url('data:image/svg+xml;charset=utf-8,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20width%3D%2212%22%20height%3D%2212%22%20viewBox%3D%220%200%2024%2024%22%20fill%3D%22none%22%20stroke%3D%22%23c8d0dc%22%20stroke-width%3D%222%22%3E%3Cpath%20d%3D%22m6%209%206%206%206-6%22%2F%3E%3C%2Fsvg%3E')] bg-[length:12px] bg-[right_14px_center] bg-no-repeat ${error ? "border-danger/40" : ""} ${className}`}
        {...props}
      >
        {children}
      </select>
      {error ? <p className="text-xs text-danger">{error}</p> : hint ? <p className="text-xs text-text-dim">{hint}</p> : null}
    </div>
  );
}
