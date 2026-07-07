"use client";

import { createContext, useCallback, useContext, useState } from "react";
import type { ReactNode } from "react";
import { CheckIcon, AlertIcon, InfoIcon, XIcon } from "@/components/icons";
import { GlassPanel } from "./GlassPanel";

type ToastType = "success" | "error" | "warning" | "info";

interface ToastItem {
  id: number;
  type: ToastType;
  message: string;
  exiting?: boolean;
}

interface ToastContextValue {
  toast: (type: ToastType, message: string) => void;
}

const ToastContext = createContext<ToastContextValue>({
  toast: () => { },
});

export function useToast() {
  return useContext(ToastContext);
}

let nextId = 0;

const typeStyles: Record<ToastType, string> = {
  success: "border-emerald-500/22 text-emerald-300",
  error: "border-red-500/22 text-red-300",
  warning: "border-amber-500/22 text-amber-300",
  info: "border-blue-500/22 text-blue-300",
};

const typeIcons: Record<ToastType, ReactNode> = {
  success: <CheckIcon size={16} />,
  error: <AlertIcon size={16} />,
  warning: <AlertIcon size={16} />,
  info: <InfoIcon size={16} />,
};

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);

  const removeToast = useCallback((id: number) => {
    setToasts((prev) => prev.map((t) => (t.id === id ? { ...t, exiting: true } : t)));
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 200);
  }, []);

  const toast = useCallback(
    (type: ToastType, message: string) => {
      const id = ++nextId;
      setToasts((prev) => [...prev, { id, type, message }]);
      setTimeout(() => removeToast(id), 4000);
    },
    [removeToast],
  );

  return (
    <ToastContext.Provider value={{ toast }}>
      {children}
      <div className="fixed right-4 top-4 z-[100] flex flex-col gap-2 pointer-events-none">
        {toasts.map((t) => (
          <GlassPanel
            key={t.id}
            variant="strong"
            cornerRadius={18}
            className={`pointer-events-auto flex items-center gap-2.5 border px-4 py-3 text-sm shadow-2xl shadow-black/30 ${typeStyles[t.type]} ${t.exiting ? "animate-toast-out" : "animate-toast-in"}`}
          >
            <span className="shrink-0">{typeIcons[t.type]}</span>
            <span className="flex-1">{t.message}</span>
            <button
              type="button"
              onClick={() => removeToast(t.id)}
              className="shrink-0 opacity-60 hover:opacity-100 transition-opacity"
            >
              <XIcon size={14} />
            </button>
          </GlassPanel>
        ))}
      </div>
    </ToastContext.Provider>
  );
}
