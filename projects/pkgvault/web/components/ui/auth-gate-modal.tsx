"use client";

import { GlassPanel } from "@/components/liquid/glass";
import { IconLock, IconUser, IconX } from "@/components/ui/icons";
import Link from "next/link";
import { useEffect, useRef } from "react";
import { createPortal } from "react-dom";

interface AuthGateModalProps {
  open: boolean;
  onClose: () => void;
  /** Where to return after a successful login (defaults to the current path). */
  callbackUrl?: string;
  /** Short context line, e.g. "to submit a package". */
  reason?: string;
}

/**
 * Sign-in / register prompt shown when a logged-out visitor tries to perform an
 * action that needs an account. Visually mirrors the catalog download modal
 * (strong GlassPanel, portal, backdrop blur, Esc to close) for a consistent feel.
 */
export function AuthGateModal({ open, onClose, callbackUrl, reason }: AuthGateModalProps) {
  const closeButtonRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    closeButtonRef.current?.focus();
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") onClose();
    }
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.body.style.overflow = previousOverflow;
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [open, onClose]);

  if (!open || typeof document === "undefined") return null;

  const cb = callbackUrl ?? (typeof window !== "undefined" ? window.location.pathname : "/");
  const loginHref = `/login?callbackUrl=${encodeURIComponent(cb)}`;
  const registerHref = `/register?callbackUrl=${encodeURIComponent(cb)}`;

  return createPortal(
    <div className="fixed inset-0 z-[9999] flex items-center justify-center p-4 sm:p-6">
      <button
        type="button"
        aria-label="Close dialog"
        className="absolute inset-0 cursor-default border-0 bg-[rgba(0,0,0,0.58)] backdrop-blur-md"
        onClick={onClose}
      />

      {/* biome-ignore lint/a11y/useSemanticElements: mirrors the app modal pattern */}
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="auth-gate-title"
        className="relative w-full max-w-md animate-[modal-scale-in_var(--dur-base)_ease-out]"
      >
        <GlassPanel
          variant="strong"
          cornerRadius={30}
          padding="0"
          className="overflow-hidden"
          style={{
            boxShadow:
              "0 32px 80px rgba(0,0,0,0.52), 0 0 0 1px rgba(255,255,255,0.08), inset 0 1px 0 rgba(255,255,255,0.12)",
          }}
        >
          <div className="flex items-center justify-between gap-4 border-b border-white/10 px-5 py-4">
            <div className="min-w-0">
              <div className="mb-1 flex items-center gap-2 text-[0.68rem] font-semibold uppercase tracking-[0.14em] text-text-muted">
                <IconLock size={13} />
                Account needed
              </div>
              <h2
                id="auth-gate-title"
                className="truncate text-base font-bold tracking-[-0.02em] text-text-primary"
              >
                Sign in to continue
              </h2>
              <p className="mt-1 text-xs text-text-muted">
                {reason ? `You need an account ${reason}.` : "You need an account to do this."}
              </p>
            </div>
            <button
              ref={closeButtonRef}
              type="button"
              aria-label="Close dialog"
              onClick={onClose}
              className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-white/10 bg-white/[0.055] text-text-muted transition duration-200 hover:border-white/20 hover:bg-white/[0.085] hover:text-text-primary"
            >
              <IconX size={17} />
            </button>
          </div>

          <div className="flex flex-col gap-2.5 px-5 py-4">
            <Link
              href={loginHref}
              className="group flex w-full items-center gap-3 rounded-[1.15rem] border border-accent/30 bg-accent/15 p-3.5 text-left shadow-[inset_0_1px_0_rgba(255,255,255,0.1)] transition duration-200 hover:-translate-y-0.5 hover:bg-accent/25"
            >
              <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-[0.9rem] border border-white/10 bg-white/[0.07] text-text-primary shadow-[inset_0_1px_0_rgba(255,255,255,0.12)]">
                <IconUser size={19} />
              </span>
              <div className="min-w-0 flex-1">
                <div className="text-[0.92rem] font-semibold text-text-primary">Sign in</div>
                <div className="mt-0.5 text-xs text-text-muted">Already have an account</div>
              </div>
            </Link>

            <Link
              href={registerHref}
              className="group flex w-full items-center gap-3 rounded-[1.15rem] border border-white/10 bg-white/[0.045] p-3.5 text-left shadow-[inset_0_1px_0_rgba(255,255,255,0.1)] transition duration-200 hover:-translate-y-0.5 hover:border-white/20 hover:bg-white/[0.075]"
            >
              <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-[0.9rem] border border-white/10 bg-white/[0.07] text-accent-hover shadow-[inset_0_1px_0_rgba(255,255,255,0.12)]">
                <IconLock size={19} />
              </span>
              <div className="min-w-0 flex-1">
                <div className="text-[0.92rem] font-semibold text-text-primary">Create account</div>
                <div className="mt-0.5 text-xs text-text-muted">New to PKGVault — it's free</div>
              </div>
            </Link>
          </div>
        </GlassPanel>
      </div>
    </div>,
    document.body,
  );
}
