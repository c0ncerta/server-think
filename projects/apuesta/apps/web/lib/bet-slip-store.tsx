"use client";

import { createContext, useCallback, useContext, useEffect, useState } from "react";
import type { ReactNode } from "react";
import { saveUserBets } from "@/lib/api";

export interface BetSlipItem {
  id: string;
  match_id: number;
  home_team: string;
  away_team: string;
  kickoff_utc: string;
  market: string;
  selection: string;
  odds: number;
  fair_odds: number;
  ev_pct: number;
  edge_pct: number;
  confidence: string;
  suggested_stake: number;
  custom_stake: number;
  added_at: string;
}

interface BetSlipContextValue {
  items: BetSlipItem[];
  addItem: (item: Omit<BetSlipItem, "id" | "added_at" | "custom_stake">) => void;
  removeItem: (id: string) => void;
  updateStake: (id: string, stake: number) => void;
  clearAll: () => void;
  confirmBets: () => Promise<{ ok: boolean; error?: string }>;
  isInSlip: (matchId: number, market: string, selection: string) => boolean;
  totalStake: number;
  totalPotentialReturn: number;
  isConfirming: boolean;
  confirmError: string | null;
}

const BetSlipContext = createContext<BetSlipContextValue>({
  items: [],
  addItem: () => {},
  removeItem: () => {},
  updateStake: () => {},
  clearAll: () => {},
  confirmBets: async () => ({ ok: false }),
  isInSlip: () => false,
  totalStake: 0,
  totalPotentialReturn: 0,
  isConfirming: false,
  confirmError: null,
});

export function useBetSlip() {
  return useContext(BetSlipContext);
}

const STORAGE_KEY = "apuesta-pro-bet-slip";
const MAX_ITEMS = 20;

function loadFromStorage<T>(key: string, fallback: T): T {
  if (typeof window === "undefined") return fallback;
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch {
    return fallback;
  }
}

function saveToStorage(key: string, value: unknown) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // quota exceeded - silently ignore
  }
}

export function BetSlipProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<BetSlipItem[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [isConfirming, setIsConfirming] = useState(false);
  const [confirmError, setConfirmError] = useState<string | null>(null);

  // Load from localStorage on mount
  useEffect(() => {
    setItems(loadFromStorage(STORAGE_KEY, []));
    setLoaded(true);
  }, []);

  // Persist on change
  useEffect(() => {
    if (loaded) saveToStorage(STORAGE_KEY, items);
  }, [items, loaded]);

  const addItem = useCallback(
    (item: Omit<BetSlipItem, "id" | "added_at" | "custom_stake">) => {
      setItems((prev) => {
        if (prev.length >= MAX_ITEMS) return prev;
        const exists = prev.some(
          (p) => p.match_id === item.match_id && p.market === item.market && p.selection === item.selection,
        );
        if (exists) return prev;
        const newItem: BetSlipItem = {
          ...item,
          id: `${item.match_id}-${item.market}-${item.selection}-${Date.now()}`,
          custom_stake: item.suggested_stake,
          added_at: new Date().toISOString(),
        };
        return [...prev, newItem];
      });
    },
    [],
  );

  const removeItem = useCallback((id: string) => {
    setItems((prev) => prev.filter((p) => p.id !== id));
  }, []);

  const updateStake = useCallback((id: string, stake: number) => {
    setItems((prev) => prev.map((p) => (p.id === id ? { ...p, custom_stake: Math.max(0, stake) } : p)));
  }, []);

  const clearAll = useCallback(() => setItems([]), []);

  const confirmBets = useCallback(async () => {
    if (items.length === 0) {
      return { ok: false, error: "No hay apuestas en el slip." };
    }
    setIsConfirming(true);
    setConfirmError(null);
    const now = Date.now();
    const invalidStake = items.find((item) => !Number.isFinite(item.custom_stake) || item.custom_stake <= 0);
    if (invalidStake) {
      const error = "Todas las apuestas deben tener stake mayor que 0.";
      setConfirmError(error);
      setIsConfirming(false);
      return { ok: false, error };
    }
    const startedItem = items.find((item) => new Date(item.kickoff_utc).getTime() <= now);
    if (startedItem) {
      const error = `El partido ${startedItem.home_team} vs ${startedItem.away_team} ya ha empezado.`;
      setConfirmError(error);
      setIsConfirming(false);
      return { ok: false, error };
    }
    const invalidOdds = items.find((item) => !Number.isFinite(item.odds) || item.odds <= 1);
    if (invalidOdds) {
      const error = "Hay apuestas sin cuota valida para confirmar.";
      setConfirmError(error);
      setIsConfirming(false);
      return { ok: false, error };
    }

    const confirmedAt = new Date().toISOString();
    const confirmationId = typeof crypto !== "undefined" && crypto.randomUUID
      ? crypto.randomUUID()
      : `${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;

    try {
      await saveUserBets({
        confirmation_id: confirmationId,
        confirmed_at: confirmedAt,
        items: items.map((i) => ({
          match_id: i.match_id,
          home_team: i.home_team,
          away_team: i.away_team,
          kickoff_utc: i.kickoff_utc,
          market: i.market,
          selection: i.selection,
          odds: i.odds,
          fair_odds: i.fair_odds,
          ev_pct: i.ev_pct,
          edge_pct: i.edge_pct,
          confidence: i.confidence,
          stake: i.custom_stake,
        })),
      });
    } catch (err) {
      console.error("Failed to save bets to backend, saving locally:", err);
      const error = err instanceof Error ? err.message : "No se pudo guardar la apuesta.";
      setConfirmError(error);
      setIsConfirming(false);
      return { ok: false, error };
    }

    setItems([]);
    setIsConfirming(false);
    return { ok: true };
  }, [items]);

  const isInSlip = useCallback(
    (matchId: number, market: string, selection: string) =>
      items.some((p) => p.match_id === matchId && p.market === market && p.selection === selection),
    [items],
  );

  const totalStake = items.reduce((sum, i) => sum + i.custom_stake, 0);
  const totalPotentialReturn = items.reduce((sum, i) => sum + i.custom_stake * i.odds, 0);

  return (
    <BetSlipContext.Provider
      value={{
        items,
        addItem,
        removeItem,
        updateStake,
        clearAll,
        confirmBets,
        isInSlip,
        totalStake,
        totalPotentialReturn,
        isConfirming,
        confirmError,
      }}
    >
      {children}
    </BetSlipContext.Provider>
  );
}
