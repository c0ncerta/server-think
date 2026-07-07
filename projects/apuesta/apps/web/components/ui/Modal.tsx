"use client";

import { useEffect, useRef } from "react";
import type { ReactNode } from "react";
import { XIcon } from "@/components/icons";
import { GlassPanel } from "./GlassPanel";

interface ModalProps {
  open: boolean;
  onClose: () => void;
  title?: string;
  description?: string;
  children: ReactNode;
  footer?: ReactNode;
  maxWidth?: string;
  closeLabel?: string;
}

export function Modal({
  open,
  onClose,
  title,
  description,
  children,
  footer,
  maxWidth = "max-w-lg",
  closeLabel = "Cerrar modal",
}: ModalProps) {
  const dialogRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    function handleKey(e: KeyboardEvent) {
      if (e.key === "Escape") onClose();
    }
    document.addEventListener("keydown", handleKey);
    return () => document.removeEventListener("keydown", handleKey);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 sm:p-6">
      <div
        className="absolute inset-0 bg-[var(--scrim-soft)] backdrop-blur-md"
        onClick={onClose}
      />
      <div ref={dialogRef} role="dialog" aria-modal="true" aria-label={title} className={`relative ${maxWidth} w-full animate-slide-in-up`}>
        <GlassPanel variant="strong" cornerRadius={32}>
          {title ? (
            <div className="flex items-center justify-between border-b border-white/10 px-5 py-4">
              <div className="space-y-1">
                <h2 className="text-base font-semibold tracking-tight">{title}</h2>
                {description ? <p className="text-sm text-text-secondary">{description}</p> : null}
              </div>
              <GlassPanel cornerRadius={999} className="p-1.5 text-text-muted transition-colors duration-200 hover:text-text-primary" onClick={onClose}>
                <XIcon size={18} />
              </GlassPanel>
            </div>
          ) : null}
          <div className="px-5 py-4">{children}</div>
          {footer ? (
            <div className="flex items-center justify-end gap-2 border-t border-white/10 px-5 py-3">
              {footer}
            </div>
          ) : null}
        </GlassPanel>
      </div>
    </div>
  );
}
