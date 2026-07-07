"use client";

import { useMemo, useState, useEffect } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useAdminSession } from "@/lib/admin-session";
import { useBetSlip } from "@/lib/bet-slip-store";
import type { BetSlipItem } from "@/lib/bet-slip-store";
import type { UserBetOut } from "@shared/types";
import { fetchUserBets, fetchUserBetsPnL } from "@/lib/api";
import { Card } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Modal } from "@/components/ui/Modal";
import { EmptyState } from "@/components/ui/EmptyState";
import { Skeleton } from "@/components/ui/Skeleton";
import { useToast } from "@/components/ui/Toast";
import { LiquidActivePill } from "@/components/ui/LiquidActivePill";
import { LiquidContentTransition } from "@/components/ui/LiquidContentTransition";
import { useMobileChrome } from "@/components/AppShell";
import {
  TicketIcon,
  TrashIcon,
  CheckIcon,
  XIcon,
  HistoryIcon,
  ChartIcon,
  TargetIcon,
} from "@/components/icons";
import { motion } from "framer-motion";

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

type TabKey = "slip" | "active" | "history";
type BetGroup = { confirmation_id: string; confirmed_at: string; bets: UserBetOut[] };
type ActiveDayGroup = { dayKey: string; label: string; bets: UserBetOut[] };

function fmtMarket(m: string) { return MARKET_LABELS[m] ?? m; }
function fmtSel(s: string) { return SELECTION_LABELS[s] ?? s; }
function fmtPct(n: number) { return `${n >= 0 ? "+" : ""}${n.toFixed(1)}%`; }
function fmtProfit(n: number) { return `${n >= 0 ? "+" : ""}${n.toFixed(2)}u`; }

function groupByConfirmation(bets: UserBetOut[]): BetGroup[] {
  const map = new Map<string, BetGroup>();
  for (const b of bets) {
    let g = map.get(b.confirmation_id);
    if (!g) {
      g = { confirmation_id: b.confirmation_id, confirmed_at: b.confirmed_at, bets: [] };
      map.set(b.confirmation_id, g);
    }
    g.bets.push(b);
  }
  return [...map.values()].sort((a, b) => new Date(b.confirmed_at).getTime() - new Date(a.confirmed_at).getTime());
}

function groupActiveByDay(bets: UserBetOut[]): ActiveDayGroup[] {
  const sorted = [...bets].sort(
    (a, b) => new Date(a.kickoff_utc).getTime() - new Date(b.kickoff_utc).getTime(),
  );
  const map = new Map<string, ActiveDayGroup>();
  for (const bet of sorted) {
    const kickoff = new Date(bet.kickoff_utc);
    const dayKey = kickoff.toISOString().slice(0, 10);
    const label = kickoff.toLocaleDateString(undefined, {
      weekday: "long",
      day: "numeric",
      month: "long",
    });
    let group = map.get(dayKey);
    if (!group) {
      group = { dayKey, label, bets: [] };
      map.set(dayKey, group);
    }
    group.bets.push(bet);
  }
  return [...map.values()];
}

function kickoffLabel(kickoffUtc: string): string {
  const kickoff = new Date(kickoffUtc);
  const diffMs = kickoff.getTime() - Date.now();
  if (diffMs <= 0) {
    return `Empezado · ${kickoff.toLocaleString()}`;
  }
  const hours = Math.floor(diffMs / 3_600_000);
  const minutes = Math.floor((diffMs % 3_600_000) / 60_000);
  if (hours >= 24) {
    const days = Math.floor(hours / 24);
    return `En ${days}d ${hours % 24}h · ${kickoff.toLocaleString()}`;
  }
  if (hours > 0) {
    return `En ${hours}h ${minutes}m · ${kickoff.toLocaleString()}`;
  }
  return `En ${minutes}m · ${kickoff.toLocaleString()}`;
}

function tabCopy(tab: TabKey): {
  eyebrow: string;
  title: string;
  description: string;
} {
  switch (tab) {
    case "slip":
      return {
        eyebrow: "Preparation queue",
        title: "Arma y filtra la ejecución antes de comprometer stake.",
        description: "El slip local te deja ajustar tamaño, limpiar picks débiles y confirmar solo lo que sigue dentro de ventana.",
      };
    case "active":
      return {
        eyebrow: "Open exposure",
        title: "Sigue la exposición viva por bloque de partidos.",
        description: "Aquí ves lo que ya quedó confirmado y todavía depende de liquidación automática en backend.",
      };
    case "history":
      return {
        eyebrow: "Settlement ledger",
        title: "Lee el histórico como feedback para la siguiente sesión.",
        description: "ROI, P&L y cierres por ticket para entender si el sistema está capitalizando bien el edge.",
      };
    default:
      return {
        eyebrow: "Bet slip",
        title: "Prepara y sigue apuestas.",
        description: "Gestiona preparación, exposición y cierre.",
      };
  }
}

function BetSlipMobileAccessory({
  tab,
  setTab,
  itemsCount,
  activeCount,
  historyCount,
  isAdmin,
}: {
  tab: TabKey;
  setTab: (t: TabKey) => void;
  itemsCount: number;
  activeCount?: number;
  historyCount?: number;
  isAdmin: boolean;
}) {
  return (
    <motion.div
      layout
      transition={{ type: "spring", stiffness: 360, damping: 30 }}
      className="flex items-center gap-1.5 overflow-x-auto scrollbar-none pr-1"
    >
      <div className="segmented-shell shrink-0">
        {isAdmin ? (
          <button
            type="button"
            onClick={() => setTab("slip")}
            className="segmented-pill min-w-[3.3rem] px-2 text-[11px] font-medium"
            data-active={tab === "slip"}
          >
            {tab === "slip" ? <LiquidActivePill layoutId="bet-slip-mobile-top-tab-pill" /> : null}
            Slip
            {itemsCount > 0 && <span className={`ml-1 rounded-full px-1 py-0.5 text-[9px] ${tab === "slip" ? "bg-accent/15" : "bg-white/[0.06]"}`}>{itemsCount}</span>}
          </button>
        ) : null}
        <button
          type="button"
          onClick={() => setTab("active")}
          className="segmented-pill min-w-[3.3rem] px-2 text-[11px] font-medium"
          data-active={tab === "active"}
        >
          {tab === "active" ? <LiquidActivePill layoutId="bet-slip-mobile-top-tab-pill" /> : null}
          Activas
          {activeCount != null && <span className={`ml-1 rounded-full px-1 py-0.5 text-[9px] ${tab === "active" ? "bg-accent/15" : "bg-white/[0.06]"}`}>{activeCount}</span>}
        </button>
        <button
          type="button"
          onClick={() => setTab("history")}
          className="segmented-pill min-w-[3.3rem] px-2 text-[11px] font-medium"
          data-active={tab === "history"}
        >
          {tab === "history" ? <LiquidActivePill layoutId="bet-slip-mobile-top-tab-pill" /> : null}
          Historial
          {historyCount != null && <span className={`ml-1 rounded-full px-1 py-0.5 text-[9px] ${tab === "history" ? "bg-accent/15" : "bg-white/[0.06]"}`}>{historyCount}</span>}
        </button>
      </div>
    </motion.div>
  );
}

export default function BetSlipPage() {
  const { isAdmin } = useAdminSession();
  const {
    items,
    removeItem,
    updateStake,
    clearAll,
    confirmBets,
    totalStake,
    totalPotentialReturn,
    isConfirming,
    confirmError,
  } = useBetSlip();
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const { setBottomAccessory } = useMobileChrome();
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [tab, setTab] = useState<TabKey>("slip");
  const activeTab: TabKey = isAdmin ? tab : tab === "history" ? "history" : "active";

  const activeQ = useQuery({
    queryKey: ["user-bets", "pending"],
    queryFn: () => fetchUserBets({ limit: 200, status: "pending" }),
    staleTime: 30_000,
    refetchInterval: 30_000,
    enabled: activeTab === "active",
  });
  const historyQ = useQuery({
    queryKey: ["user-bets", "settled"],
    queryFn: () => fetchUserBets({ limit: 200, status: "settled" }),
    staleTime: 30_000,
    enabled: activeTab === "history",
  });
  const pnlQ = useQuery({
    queryKey: ["user-bets-pnl"],
    queryFn: () => fetchUserBetsPnL(),
    staleTime: 30_000,
    enabled: activeTab === "history",
  });

  // Mobile Accessory Sync
  useEffect(() => {
    setBottomAccessory(
      <BetSlipMobileAccessory
        tab={activeTab}
        setTab={setTab}
        itemsCount={items.length}
        activeCount={activeQ.data?.total}
        historyCount={historyQ.data?.total}
        isAdmin={isAdmin}
      />
    );
    return () => setBottomAccessory(null);
  }, [activeTab, historyQ.data?.total, activeQ.data?.total, isAdmin, items.length, setBottomAccessory]);


  const activeItems = useMemo(() => activeQ.data?.items ?? [], [activeQ.data]);
  const activeGroups = useMemo(() => groupActiveByDay(activeItems), [activeItems]);
  const historyGroups = useMemo(() => groupByConfirmation(historyQ.data?.items ?? []), [historyQ.data]);
  const slipReadyCount = useMemo(
    () => items.filter((item) => new Date(item.kickoff_utc).getTime() > Date.now()).length,
    [items],
  );
  const slipAverageEdge = items.length > 0 ? items.reduce((sum, i) => sum + i.edge_pct, 0) / items.length : 0;
  const activeStake = activeItems.reduce((sum, bet) => sum + bet.stake, 0);
  const activePotentialReturn = activeItems.reduce((sum, bet) => sum + (bet.stake * bet.odds), 0);
  const summary = pnlQ.data?.summary ?? null;
  const copy = tabCopy(activeTab);
  const heroMetrics = useMemo(() => {
    if (activeTab === "active") {
      return [
        { label: "Pendientes", value: String(activeQ.data?.total ?? 0), sub: `${activeGroups.length} bloques abiertos` },
        { label: "Stake expuesto", value: `${activeStake.toFixed(1)}u`, sub: "Capital esperando settlement" },
        { label: "Retorno abierto", value: `${activePotentialReturn.toFixed(1)}u`, sub: "Escenario bruto si todo cobra", accent: true },
        {
          label: "Cuota media",
          value: activeItems.length > 0 ? activeItems.reduce((sum, bet) => sum + bet.odds, 0).toFixed(2) : "—",
          sub: activeItems.length > 0 ? "Precio medio ya tomado" : "Sin tickets activos",
        },
      ];
    }

    if (activeTab === "history") {
      return [
        { label: "Tickets", value: summary ? String(summary.total_bets) : "—", sub: summary ? `${summary.settled_bets} settled` : "Carga el histórico" },
        { label: "Win rate", value: summary ? `${summary.win_rate.toFixed(1)}%` : "—", sub: summary ? `${summary.wins}W / ${summary.losses}L` : "Aún sin datos", accent: summary ? summary.win_rate >= 50 : false },
        { label: "ROI", value: summary ? fmtPct(summary.roi_pct) : "—", sub: summary ? "Eficiencia neta del histórico" : "Sin resumen cargado", accent: summary ? summary.roi_pct >= 0 : false, negative: summary ? summary.roi_pct < 0 : false },
        { label: "P&L", value: summary ? fmtProfit(summary.total_profit) : "—", sub: summary ? `${summary.total_staked.toFixed(1)}u apostadas` : "Sin P&L disponible", accent: summary ? summary.total_profit >= 0 : false, negative: summary ? summary.total_profit < 0 : false },
      ];
    }

    return [
      { label: "Picks en slip", value: String(items.length), sub: slipReadyCount === items.length ? "Todo dentro de ventana" : `${items.length - slipReadyCount} fuera de ventana` },
      { label: "Listas ahora", value: String(slipReadyCount), sub: slipReadyCount > 0 ? "Listas para confirmación" : "Sin picks accionables", accent: slipReadyCount > 0 },
      { label: "Stake total", value: `${totalStake.toFixed(1)}u`, sub: "Capital preparado para ejecutar" },
      { label: "Retorno potencial", value: `${totalPotentialReturn.toFixed(1)}u`, sub: items.length > 0 ? `Edge medio ${fmtPct(slipAverageEdge)}` : "Añade picks desde análisis", accent: items.length > 0 },
    ];
  }, [
    activeGroups.length,
    activeItems,
    activePotentialReturn,
    activeQ.data?.total,
    activeStake,
    items,
    slipAverageEdge,
    slipReadyCount,
    summary,
    activeTab,
    totalPotentialReturn,
    totalStake,
  ]);

  async function handleConfirm() {
    const result = await confirmBets();
    if (!result.ok) {
      toast("error", result.error ?? "No se pudieron confirmar las apuestas.");
      return;
    }
    setConfirmOpen(false);
    setTab("active");
    toast("success", "Apuestas confirmadas correctamente.");
    queryClient.invalidateQueries({ queryKey: ["user-bets"] });
    queryClient.invalidateQueries({ queryKey: ["user-bets-pnl"] });
    queryClient.invalidateQueries({ queryKey: ["pnl-dash"] });
  }

  return (
    <section className="relative space-y-6">
      <LiquidContentTransition transitionKey={activeTab} mode="popLayout" crossfade className="space-y-6">
      <Card variant="default" className="relative overflow-hidden p-5 sm:p-6">
        <div className="absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-white/20 to-transparent" />
        <div className="relative flex flex-col gap-6 xl:flex-row xl:items-end xl:justify-between">
          <div className="max-w-2xl">
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant="success" dot pulse>
                {copy.eyebrow}
              </Badge>
              <Badge variant={activeTab === "history" ? "gold" : activeTab === "active" ? "warning" : "info"}>
                {activeTab === "history" ? "Review mode" : activeTab === "active" ? "Live exposure" : "Execution prep"}
              </Badge>
            </div>

            <h1 className="mt-4 text-3xl font-semibold tracking-[-0.03em] text-white sm:text-4xl">
              Bet Slip
            </h1>
            <p className="mt-3 text-base text-slate-300">{copy.title}</p>
            <p className="mt-2 max-w-xl text-sm text-slate-500">{copy.description}</p>

            <div className="toolbar-shell mt-5 flex flex-wrap gap-2 p-2">
              <Link
                href="/match-analysis"
                className="inline-flex items-center rounded-[1rem] border border-accent/36 bg-accent px-4 py-2 text-sm font-semibold text-[#041205] shadow-[0_12px_28px_rgba(4,196,10,0.16),inset_0_1px_0_rgba(255,255,255,0.2)] transition-colors hover:border-accent-hover hover:bg-accent-hover"
              >
                Buscar picks
              </Link>
              <Link
                href="/dashboard"
                className="glass-regular inline-flex items-center rounded-[1rem] px-4 py-2 text-sm font-semibold text-slate-200 transition-colors hover:text-white"
              >
                Ver dashboard
              </Link>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:min-w-[440px]">
            {heroMetrics.map((metric) => (
              <HeroMetricCard
                key={metric.label}
                label={metric.label}
                value={metric.value}
                sub={metric.sub}
                accent={metric.accent}
                negative={metric.negative}
              />
            ))}
          </div>
        </div>
      </Card>

      <div className="-mx-1 overflow-x-auto pb-1 hidden lg:block">
        <div className="segmented-shell min-w-max">
        {isAdmin ? (
          <TabButton
            active={activeTab === "slip"}
            label="Slip"
            count={items.length}
            onClick={() => setTab("slip")}
            icon={<TicketIcon size={14} />}
          />
        ) : null}
        <TabButton
          active={activeTab === "active"}
          label="Activas"
          count={activeQ.data?.total}
          onClick={() => setTab("active")}
          icon={<TargetIcon size={14} />}
        />
        <TabButton
          active={activeTab === "history"}
          label="Historial"
          count={historyQ.data?.total}
          onClick={() => setTab("history")}
          icon={<HistoryIcon size={14} />}
        />
        </div>
      </div>

      {activeTab === "slip" ? (
        <>
          <SectionLead
            eyebrow="Execution queue"
            title="Prepara stake, limpia picks flojos y confirma solo lo que sigue vivo."
            description="La confirmación mueve el lote a seguimiento activo y deja trazabilidad por ticket."
          />

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 md:grid-cols-4">
            <PnLStatCard label="Picks en slip" value={String(items.length)} icon={<TicketIcon size={18} />} />
            <PnLStatCard label="Stake total" value={`${totalStake.toFixed(1)}u`} icon={<ChartIcon size={18} />} />
            <PnLStatCard label="Ret. potencial" value={`${totalPotentialReturn.toFixed(1)}u`} icon={<ChartIcon size={18} />} accent />
            <PnLStatCard
              label="Edge promedio"
              value={items.length > 0 ? fmtPct(slipAverageEdge) : "—"}
              icon={<TargetIcon size={18} />}
              accent
            />
          </div>

          {confirmError ? (
            <Card variant="danger" className="p-3 text-sm text-red-300">
              {confirmError}
            </Card>
          ) : null}

          <div className="space-y-4">
            {items.length === 0 ? (
              <EmptyState
                icon={<TicketIcon size={40} />}
                title="Slip vacio"
                description="Añade apuestas desde Análisis de Mercado para prepararlas antes de confirmar."
              />
            ) : (
              <>
                <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
                  {items.map((item) => (
                    <SlipBetCard key={item.id} item={item} onRemove={removeItem} onUpdateStake={updateStake} />
                  ))}
                </div>
                <Card variant="default" padding="md">
                  <div className="flex flex-wrap items-center justify-between gap-4">
                    <div className="flex items-center gap-6">
                      <div>
                        <p className="text-xs text-slate-500">Stake total</p>
                        <p className="font-mono text-lg font-bold">{totalStake.toFixed(2)}u</p>
                      </div>
                      <div>
                        <p className="text-xs text-slate-500">Retorno potencial</p>
                        <p className="font-mono text-lg font-bold text-accent">{totalPotentialReturn.toFixed(2)}u</p>
                      </div>
                    </div>
                    <div className="flex items-center gap-2">
                      <Button variant="ghost" onClick={clearAll} icon={<TrashIcon size={14} />}>
                        Limpiar
                      </Button>
                      <Button
                        variant="primary"
                        size="lg"
                        icon={<CheckIcon size={16} />}
                        loading={isConfirming}
                        onClick={() => setConfirmOpen(true)}
                      >
                        Confirmar {items.length}
                      </Button>
                    </div>
                  </div>
                </Card>
              </>
            )}
          </div>
        </>
      ) : null}

      {activeTab === "active" ? (
        <>
          <SectionLead
            eyebrow="Open monitoring"
            title="Sigue el riesgo vivo por jornada y no por apuesta aislada."
            description="Agrupar por día ayuda a detectar sobreexposición, ventanas concentradas y retorno pendiente real."
          />

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 md:grid-cols-4">
            <PnLStatCard label="Apuestas pendientes" value={String(activeQ.data?.total ?? 0)} icon={<TargetIcon size={18} />} />
            <PnLStatCard label="Stake expuesto" value={`${activeStake.toFixed(1)}u`} icon={<ChartIcon size={18} />} />
            <PnLStatCard label="Retorno abierto" value={`${activePotentialReturn.toFixed(1)}u`} icon={<ChartIcon size={18} />} accent />
            <PnLStatCard
              label="Cuota media"
              value={activeItems.length > 0 ? activeItems.reduce((sum, bet) => sum + bet.odds, 0).toFixed(2) : "—"}
              icon={<TicketIcon size={18} />}
            />
          </div>

          {activeQ.isLoading ? (
            <div className="space-y-3">
              {Array.from({ length: 3 }).map((_, i) => <Skeleton key={i} className="h-32 w-full" />)}
            </div>
          ) : activeGroups.length === 0 ? (
            <EmptyState
              icon={<TargetIcon size={40} />}
              title="No hay apuestas activas confirmadas"
              description={isAdmin
                ? "Cuando confirmes picks desde el slip apareceran aqui hasta que el backend las liquide."
                : "Las apuestas confirmadas apareceran aqui hasta que el backend las liquide."}
            />
          ) : (
            <div className="space-y-5">
              {activeGroups.map((group) => (
                <div key={group.dayKey} className="space-y-3">
                  <div className="flex items-center justify-between">
                    <h2 className="text-sm font-bold capitalize text-slate-200">{group.label}</h2>
                    <span className="text-xs text-slate-500">{group.bets.length} apuesta(s)</span>
                  </div>
                  <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
                    {group.bets.map((bet) => (
                      <ActiveConfirmedBetCard key={bet.id} bet={bet} />
                    ))}
                  </div>
                </div>
              ))}
            </div>
          )}
        </>
      ) : null}

      {activeTab === "history" ? (
        <>
          <SectionLead
            eyebrow="Post-session read"
            title="Usa el histórico como feedback, no solo como archivo."
            description="Cada ticket cerrado te dice si el edge, el stake y el timing están funcionando como sistema."
          />

          {summary ? (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 md:grid-cols-4">
              <PnLStatCard label="Total apuestas" value={String(summary.total_bets)} sub={`${summary.settled_bets} settled · ${summary.pending_bets} pendientes`} icon={<TicketIcon size={18} />} />
              <PnLStatCard label="Total apostado" value={`${summary.total_staked.toFixed(1)}u`} icon={<ChartIcon size={18} />} />
              <PnLStatCard label="Win Rate" value={`${summary.win_rate.toFixed(1)}%`} sub={`${summary.wins}W / ${summary.losses}L`} icon={<TargetIcon size={18} />} accent={summary.win_rate >= 50} />
              <PnLStatCard label="P&L Neto" value={fmtProfit(summary.total_profit)} sub={`ROI: ${fmtPct(summary.roi_pct)}`} icon={<ChartIcon size={18} />} accent={summary.total_profit >= 0} negative={summary.total_profit < 0} />
            </div>
          ) : historyQ.isLoading ? (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 md:grid-cols-4">
              {Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-24 w-full" />)}
            </div>
          ) : null}

          {historyQ.isLoading ? (
            <div className="space-y-3">
              {Array.from({ length: 3 }).map((_, i) => <Skeleton key={i} className="h-32 w-full" />)}
            </div>
          ) : historyGroups.length === 0 ? (
            <EmptyState
              icon={<HistoryIcon size={40} />}
              title="Sin historial"
              description="Las apuestas liquidadas automaticamente apareceran aqui con su P&L."
            />
          ) : (
            <div className="space-y-4">
              {historyGroups.map((g, idx) => (
                <SettledGroupCard key={g.confirmation_id} group={g} index={historyGroups.length - idx} />
              ))}
            </div>
          )}
        </>
      ) : null}
      </LiquidContentTransition>

      {isAdmin ? (
        <Modal
          open={confirmOpen}
          onClose={() => setConfirmOpen(false)}
          title="Confirmar Apuestas"
          footer={
            <>
              <Button variant="ghost" onClick={() => setConfirmOpen(false)}>Cancelar</Button>
              <Button variant="primary" loading={isConfirming} onClick={handleConfirm}>
                Confirmar {items.length}
              </Button>
            </>
          }
        >
          <div className="space-y-2">
            {items.map((item) => (
              <div key={item.id} className="surface-content flex items-center justify-between rounded-[1rem] px-3 py-2 text-sm">
                <div>
                  <p className="font-medium text-slate-200">{fmtMarket(item.market)} – {fmtSel(item.selection)}</p>
                  <p className="text-xs text-slate-400">{item.home_team} vs {item.away_team}</p>
                  <p className="text-[11px] text-slate-500">{kickoffLabel(item.kickoff_utc)}</p>
                </div>
                <div className="text-right">
                  <p className="font-mono font-semibold">{item.custom_stake.toFixed(2)}u</p>
                  <p className="text-xs text-slate-400">@ {item.odds.toFixed(2)}</p>
                </div>
              </div>
            ))}
          </div>
          <div className="mt-4 flex justify-between rounded-[1rem] border border-accent/20 bg-accent/10 p-3 text-sm">
            <span className="font-medium text-accent">Total</span>
            <span className="font-mono font-bold text-accent">{totalStake.toFixed(2)}u → {totalPotentialReturn.toFixed(2)}u</span>
          </div>
        </Modal>
      ) : null}
    </section>
  );
}

function SectionLead({
  eyebrow,
  title,
  description,
}: {
  eyebrow: string;
  title: string;
  description: string;
}) {
  return (
    <div className="space-y-1">
      <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-slate-500">{eyebrow}</p>
      <h2 className="text-lg font-semibold text-white">{title}</h2>
      <p className="max-w-3xl text-sm text-slate-500">{description}</p>
    </div>
  );
}

function HeroMetricCard({
  label,
  value,
  sub,
  accent = false,
  negative = false,
}: {
  label: string;
  value: string;
  sub: string;
  accent?: boolean;
  negative?: boolean;
}) {
  const valueClass = negative ? "text-red-400" : accent ? "text-accent" : "text-white";

  return (
    <div className="surface-elevated rounded-[1.4rem] px-4 py-3">
      <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-slate-500">{label}</p>
      <p className={`mt-2 text-2xl font-semibold tracking-tight stat-value ${valueClass}`}>{value}</p>
      <p className="mt-1 text-xs text-slate-500">{sub}</p>
    </div>
  );
}

function TabButton({
  active,
  label,
  count,
  icon,
  onClick,
}: {
  active: boolean;
  label: string;
  count?: number;
  icon: React.ReactNode;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`segmented-pill shrink-0 gap-1.5 px-4 py-1.5 text-sm font-medium ${
        active ? "text-accent" : "text-slate-400 hover:text-slate-200"
      }`}
      data-active={active}
    >
      {active ? <LiquidActivePill layoutId="bet-slip-filter-tab-pill" /> : null}
      {icon}
      {label}
      {typeof count === "number" ? (
        <span className={`ml-1 rounded-full px-1.5 py-0.5 text-xs ${active ? "bg-accent/15" : "bg-white/[0.06]"}`}>{count}</span>
      ) : null}
    </button>
  );
}

function SlipBetCard({
  item,
  onRemove,
  onUpdateStake,
}: {
  item: BetSlipItem;
  onRemove: (id: string) => void;
  onUpdateStake: (id: string, stake: number) => void;
}) {
  const started = new Date(item.kickoff_utc).getTime() <= Date.now();
  return (
    <Card variant="default" hover className="animate-fade-in">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0 flex-1">
          <p className="text-sm font-semibold text-slate-200 truncate">{item.home_team} vs {item.away_team}</p>
          <p className="mt-0.5 text-xs text-slate-500">{kickoffLabel(item.kickoff_utc)}</p>
        </div>
        <button
          type="button"
          onClick={() => onRemove(item.id)}
          className="shrink-0 rounded-md p-1 text-slate-500 transition hover:bg-white/5 hover:text-red-400"
        >
          <XIcon size={16} />
        </button>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <Badge variant="info">{fmtMarket(item.market)}</Badge>
        <Badge variant="success">{fmtSel(item.selection)}</Badge>
        <Badge variant="neutral">{item.confidence}</Badge>
        {started ? <Badge variant="danger">Fuera de ventana</Badge> : null}
      </div>
      <div className="mt-3 grid grid-cols-1 gap-2 text-center sm:grid-cols-3">
        <div className="rounded-[1rem] bg-white/[0.04] py-1.5">
          <p className="text-xs text-slate-500">Cuota</p>
          <p className="font-mono text-sm font-semibold">{item.odds.toFixed(2)}</p>
        </div>
        <div className="rounded-[1rem] bg-white/[0.04] py-1.5">
          <p className="text-xs text-slate-500">EV</p>
          <p className="font-mono text-sm font-semibold text-emerald-400">+{item.ev_pct.toFixed(1)}%</p>
        </div>
        <div className="rounded-[1rem] bg-white/[0.04] py-1.5">
          <p className="text-xs text-slate-500">Edge</p>
          <p className="font-mono text-sm font-semibold text-accent">{item.edge_pct.toFixed(1)}%</p>
        </div>
      </div>
      <div className="mt-3 flex items-center gap-2 border-t border-white/[0.06] pt-3">
        <label className="text-xs text-slate-500" htmlFor={`page-stake-${item.id}`}>Stake:</label>
        <input
          id={`page-stake-${item.id}`}
          type="number"
          min="0"
          step="0.1"
          value={item.custom_stake}
          onChange={(e) => onUpdateStake(item.id, parseFloat(e.target.value) || 0)}
          className="w-20 rounded-[0.9rem] border border-white/[0.08] bg-white/[0.04] px-2 py-1 text-right font-mono text-sm text-white transition-colors focus:border-accent/50 focus:outline-none focus:ring-2 focus:ring-accent/30"
        />
        <span className="text-xs text-slate-500">u</span>
        <span className="ml-auto text-xs text-slate-400">
          Ret: <span className="font-mono font-medium text-white">{(item.custom_stake * item.odds).toFixed(2)}u</span>
        </span>
      </div>
    </Card>
  );
}

function ActiveConfirmedBetCard({ bet }: { bet: UserBetOut }) {
  return (
    <Card variant="default" hover className="animate-fade-in">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0 flex-1">
          <p className="text-sm font-semibold text-slate-200 truncate">{bet.home_team} vs {bet.away_team}</p>
          <p className="mt-0.5 text-xs text-slate-500">{kickoffLabel(bet.kickoff_utc)}</p>
        </div>
        <Badge variant="neutral">Pendiente</Badge>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <Badge variant="info">{fmtMarket(bet.market)}</Badge>
        <Badge variant="success">{fmtSel(bet.selection)}</Badge>
      </div>
      <div className="mt-3 grid grid-cols-1 gap-2 text-center sm:grid-cols-3">
        <div className="rounded-[1rem] bg-white/[0.04] py-1.5">
          <p className="text-xs text-slate-500">Cuota tomada</p>
          <p className="font-mono text-sm font-semibold">{bet.odds.toFixed(2)}</p>
        </div>
        <div className="rounded-[1rem] bg-white/[0.04] py-1.5">
          <p className="text-xs text-slate-500">Stake</p>
          <p className="font-mono text-sm font-semibold">{bet.stake.toFixed(2)}u</p>
        </div>
        <div className="rounded-[1rem] bg-white/[0.04] py-1.5">
          <p className="text-xs text-slate-500">Retorno</p>
          <p className="font-mono text-sm font-semibold text-accent">{(bet.stake * bet.odds).toFixed(2)}u</p>
        </div>
      </div>
      <div className="mt-3 border-t border-white/[0.06] pt-3 text-xs text-slate-500">
        Confirmada el {new Date(bet.confirmed_at).toLocaleString()}
      </div>
    </Card>
  );
}

function SettledGroupCard({ group, index }: { group: BetGroup; index: number }) {
  const totalStake = group.bets.reduce((s, b) => s + b.stake, 0);
  const totalProfit = group.bets.reduce((s, b) => s + (b.profit ?? 0), 0);
  const allSettled = group.bets.every((b) => b.settled);

  return (
    <Card variant="default" className={`border-l-2 ${totalProfit >= 0 && allSettled ? 'border-l-emerald-500' : allSettled ? 'border-l-red-500' : 'border-l-slate-500'}`}>
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-center gap-2">
          <span className="rounded-full bg-accent/15 px-2 py-0.5 text-xs font-bold text-accent">#{index}</span>
          <span className="text-xs text-slate-400">{new Date(group.confirmed_at).toLocaleString()}</span>
        </div>
        <div className="flex flex-wrap items-center gap-3 text-xs">
          <span className="text-slate-400">{group.bets.length} apuesta(s)</span>
          <span className="font-mono font-semibold">{totalStake.toFixed(2)}u</span>
          {allSettled ? (
            <span className={`font-mono font-bold ${totalProfit >= 0 ? "text-emerald-400" : "text-red-400"}`}>
              {fmtProfit(totalProfit)}
            </span>
          ) : (
            <Badge variant="neutral">Pendiente</Badge>
          )}
        </div>
      </div>

      <div className="mt-3 space-y-1">
        {group.bets.map((bet) => (
          <div
            key={bet.id}
            className="surface-content flex flex-col gap-2 rounded-[1rem] px-2 py-2 text-xs sm:flex-row sm:items-center sm:justify-between"
          >
            <div className="flex min-w-0 flex-1 flex-wrap items-center gap-2">
              {bet.won === true ? (
                <span className="shrink-0 rounded-full bg-emerald-500/15 px-1.5 py-0.5 text-[10px] font-bold text-emerald-400">W</span>
              ) : bet.won === false ? (
                <span className="shrink-0 rounded-full bg-red-500/15 px-1.5 py-0.5 text-[10px] font-bold text-red-400">L</span>
              ) : (
                <span className="shrink-0 rounded-full bg-white/10 px-1.5 py-0.5 text-[10px] font-bold text-slate-500">?</span>
              )}
              <span className="truncate text-slate-400">{bet.home_team} vs {bet.away_team}</span>
              {bet.home_goals != null && bet.away_goals != null ? (
                <span className="shrink-0 font-mono font-medium text-slate-300">{bet.home_goals}–{bet.away_goals}</span>
              ) : null}
              <span className="shrink-0 text-slate-500">{fmtMarket(bet.market)}</span>
              <span className="shrink-0 font-medium text-accent">{fmtSel(bet.selection)}</span>
            </div>
            <div className="flex shrink-0 flex-wrap items-center gap-2 sm:justify-end">
              <span className="font-mono text-slate-300">@{bet.odds.toFixed(2)}</span>
              <span className="font-mono text-slate-200">{bet.stake.toFixed(2)}u</span>
              {bet.profit != null ? (
                <span className={`font-mono font-semibold ${bet.profit >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                  {fmtProfit(bet.profit)}
                </span>
              ) : bet.skip_reason ? (
                <span className="text-[11px] text-amber-400">{bet.skip_reason}</span>
              ) : null}
            </div>
          </div>
        ))}
      </div>
    </Card>
  );
}

function PnLStatCard({
  icon,
  label,
  value,
  sub,
  accent = false,
  negative = false,
}: {
  icon: React.ReactNode;
  label: string;
  value: string;
  sub?: string;
  accent?: boolean;
  negative?: boolean;
}) {
  const color = negative ? "bg-red-500/15 text-red-400" : accent ? "bg-accent/15 text-accent" : "bg-white/[0.06] text-slate-400";
  const valColor = negative ? "text-red-400" : accent ? "text-accent" : "text-slate-100";
  return (
    <Card variant="default" padding="sm" hover>
      <div className="flex items-center gap-3">
        <div className={`rounded-[1rem] p-2.5 ${color}`}>{icon}</div>
        <div>
          <p className="text-[11px] font-medium text-slate-500">{label}</p>
          <p className={`font-mono text-lg font-semibold stat-value ${valColor}`}>{value}</p>
          {sub ? <p className="text-[10px] text-slate-600">{sub}</p> : null}
        </div>
      </div>
    </Card>
  );
}
