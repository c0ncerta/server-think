"use client";

import { useState } from "react";
import { useBetSlip } from "@/lib/bet-slip-store";
import { useAdminSession } from "@/lib/admin-session";
import { XIcon, TrashIcon, CheckIcon } from "@/components/icons";
import { Button } from "@/components/ui/Button";
import { Modal } from "@/components/ui/Modal";
import { useToast } from "@/components/ui/Toast";

const MARKET_LABELS: Record<string, string> = {
  OU_1_5: "O/U 1.5",
  OU_2_5: "O/U 2.5",
  OU_3_5: "O/U 3.5",
  MATCH_RESULT: "1X2",
  BTTS: "BTTS",
};

const SELECTION_LABELS: Record<string, string> = {
  OVER: "Over",
  UNDER: "Under",
  HOME: "Local",
  DRAW: "Empate",
  AWAY: "Visitante",
  YES: "Sí",
  NO: "No",
};

interface BetSlipPanelProps {
  open: boolean;
  onClose: () => void;
}

export function BetSlipPanel({ open, onClose }: BetSlipPanelProps) {
  const { isAdmin } = useAdminSession();
  const { items, removeItem, updateStake, clearAll, confirmBets, totalStake, totalPotentialReturn } = useBetSlip();
  const { toast } = useToast();
  const [confirmOpen, setConfirmOpen] = useState(false);

  if (!isAdmin) {
    return null;
  }

  async function handleConfirm() {
    const result = await confirmBets();
    if (!result.ok) {
      toast("error", result.error ?? "No se pudieron confirmar las apuestas.");
      return;
    }
    setConfirmOpen(false);
    onClose();
    toast("success", `${items.length} apuesta(s) confirmada(s)`);
  }

  return (
    <>
      {/* Backdrop */}
      {open ? (
        <div
          className="fixed inset-0 z-50 bg-[var(--scrim-soft)] backdrop-blur-md"
          onClick={onClose}
        />
      ) : null}

      {/* Panel */}
      <div
        className={`fixed inset-y-0 right-0 z-50 w-full max-w-sm glass-regular-strong transition-transform duration-300 ease-out ${open ? "translate-x-0" : "translate-x-full"
          }`}
      >
        <div className="flex h-full flex-col">
          {/* Header */}
          <div className="flex items-center justify-between border-b border-white/10 px-4 py-4">
              <h2 className="text-sm font-semibold tracking-tight">
              Slip rapido{" "}
              {items.length > 0 ? (
                <span className="ml-1 rounded-full bg-accent/18 px-2 py-0.5 text-xs text-accent">
                  {items.length}
                </span>
              ) : null}
            </h2>
            <div className="flex items-center gap-1">
              {items.length > 0 ? (
                <button
                  type="button"
                  onClick={clearAll}
                  className="glass-regular rounded-[0.9rem] p-1.5 text-slate-400 transition-colors duration-200 hover:text-red-400"
                  title="Limpiar todo"
                >
                  <TrashIcon size={16} />
                </button>
              ) : null}
              <button
                type="button"
                onClick={onClose}
                className="glass-regular rounded-[0.9rem] p-1.5 text-slate-400 transition-colors duration-200 hover:text-white"
              >
                <XIcon size={18} />
              </button>
            </div>
          </div>

          {/* Items list */}
          <div className="flex-1 overflow-y-auto p-3">
            {items.length === 0 ? (
              <div className="flex flex-col items-center justify-center py-16 text-center">
                <svg
                  className="mb-3 h-10 w-10 text-slate-600 animate-float"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth={1.5}
                >
                  <path d="M2 9a3 3 0 0 1 0 6v2a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-2a3 3 0 0 1 0-6V7a2 2 0 0 0-2-2H4a2 2 0 0 0-2 2Z" />
                  <path d="M13 5v2M13 17v2M13 11v2" />
                </svg>
                <p className="text-sm text-slate-400">Sin apuestas en el slip</p>
                <p className="mt-1 text-xs text-slate-500">
                  Añade picks antes de confirmar
                </p>
              </div>
            ) : (
              <div className="flex flex-col gap-2">
                {items.map((item) => (
                  <div
                    key={item.id}
                    className="animate-fade-in surface-content rounded-[1.35rem] p-3"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0 flex-1">
                        <p className="text-xs font-semibold text-text-primary truncate">
                          {item.home_team} vs {item.away_team}
                        </p>
                        <div className="mt-1 flex items-center gap-1.5">
                          <span className="rounded-full bg-white/[0.06] px-2 py-0.5 text-[11px] font-medium text-text-secondary">
                            {MARKET_LABELS[item.market] ?? item.market}
                          </span>
                          <span className="text-xs text-accent font-medium">
                            {SELECTION_LABELS[item.selection] ?? item.selection}
                          </span>
                        </div>
                      </div>
                      <button
                        type="button"
                        onClick={() => removeItem(item.id)}
                        className="shrink-0 rounded-lg p-1 text-slate-500 transition-colors duration-200 hover:text-red-400"
                      >
                        <XIcon size={14} />
                      </button>
                    </div>

                    <div className="mt-2 flex items-center gap-3">
                      <div className="text-xs">
                        <span className="text-slate-500">Cuota: </span>
                        <span className="font-mono font-semibold text-white">{item.odds.toFixed(2)}</span>
                      </div>
                      <div className="text-xs">
                        <span className="text-slate-500">EV: </span>
                        <span className="font-mono text-emerald-400">+{item.ev_pct.toFixed(1)}%</span>
                      </div>
                    </div>

                    <div className="mt-2 flex items-center gap-2">
                      <label className="text-xs text-slate-500" htmlFor={`stake-${item.id}`}>Stake:</label>
                      <input
                        id={`stake-${item.id}`}
                        type="number"
                        min="0"
                        step="0.1"
                        value={item.custom_stake}
                        onChange={(e) => updateStake(item.id, parseFloat(e.target.value) || 0)}
                        className="w-20 rounded-[0.9rem] border border-white/10 bg-white/[0.05] px-2 py-1 text-right font-mono text-sm text-white transition-colors focus:border-accent/50 focus:outline-none focus:ring-2 focus:ring-accent/25"
                      />
                      <span className="text-xs text-slate-500">u</span>
                      <span className="ml-auto text-xs text-slate-400">
                        Ret: <span className="font-mono text-white">{(item.custom_stake * item.odds).toFixed(2)}u</span>
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Footer totals */}
          {items.length > 0 ? (
            <div className="border-t border-white/10 p-4">
              <div className="mb-3 flex justify-between text-sm">
                <span className="text-slate-400">Total stake</span>
                <span className="font-mono font-semibold">{totalStake.toFixed(2)}u</span>
              </div>
              <div className="mb-4 flex justify-between text-sm">
                <span className="text-slate-400">Retorno potencial</span>
                <span className="font-mono font-semibold text-accent">{totalPotentialReturn.toFixed(2)}u</span>
              </div>
              <Button
                variant="primary"
                size="lg"
                className="w-full"
                icon={<CheckIcon size={16} />}
                onClick={() => setConfirmOpen(true)}
              >
                Confirmar Apuestas
              </Button>
            </div>
          ) : null}
        </div>
      </div>

      {/* Confirmation Modal */}
      <Modal
        open={confirmOpen}
        onClose={() => setConfirmOpen(false)}
        title="Confirmar Apuestas"
        footer={
          <>
            <Button variant="ghost" onClick={() => setConfirmOpen(false)}>
              Cancelar
            </Button>
            <Button variant="primary" onClick={handleConfirm}>
              Confirmar {items.length} apuesta(s)
            </Button>
          </>
        }
      >
        <div className="space-y-2">
          {items.map((item) => (
            <div
              key={item.id}
              className="surface-content flex items-center justify-between rounded-[1rem] px-3 py-2 text-sm"
            >
              <div>
                <p className="font-medium text-slate-200">
                  {MARKET_LABELS[item.market] ?? item.market} – {SELECTION_LABELS[item.selection] ?? item.selection}
                </p>
                <p className="text-xs text-slate-400">
                  {item.home_team} vs {item.away_team}
                </p>
              </div>
              <div className="text-right">
                <p className="font-mono font-semibold">{item.custom_stake.toFixed(2)}u</p>
                <p className="text-xs text-slate-400">@ {item.odds.toFixed(2)}</p>
              </div>
            </div>
          ))}
        </div>
        <div className="mt-4 flex justify-between rounded-[1rem] bg-accent/12 p-3 text-sm">
          <span className="font-medium text-accent">Total</span>
          <span className="font-mono font-bold text-accent">{totalStake.toFixed(2)}u → {totalPotentialReturn.toFixed(2)}u</span>
        </div>
      </Modal>
    </>
  );
}
