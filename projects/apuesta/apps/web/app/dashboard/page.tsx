"use client";

import { useMemo } from "react";
import { useQueries, useQuery } from "@tanstack/react-query";
import Link from "next/link";

import type {
  CalendarItem,
  Confidence,
} from "@shared/types";
import { fetchCalendar, fetchMatchAnalysis, fetchAdminEvaluationReports, fetchUserBetsPnL, fetchProviderStatus } from "@/lib/api";
import { useAdminSession } from "@/lib/admin-session";
import { useBetSlip } from "@/lib/bet-slip-store";
import { COMPETITIONS, DEFAULT_BOOKMAKER } from "@/lib/constants";
import { getLocalDayRange } from "@/lib/date";
import { COMP_COLORS, MARKET_LABELS, SELECTION_LABELS, CONFIDENCE_MAP, shortTeamName } from "@/lib/format";
import { buildMatchAnalysisHref } from "@/lib/match-analysis-link";
import { compareDashboardOpportunities, type OppWithMatch } from "@/app/dashboard/opportunity-ranking";
import { Card } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { EmptyState } from "@/components/ui/EmptyState";
import { Skeleton } from "@/components/ui/Skeleton";
import { AlertsBanner } from "@/components/dashboard/AlertsBanner";
import { BookmakerBrand } from "@/components/branding/BookmakerBrand";
import {
  CalendarIcon,
  PlusIcon,
  CheckIcon,
  TargetIcon,
} from "@/components/icons";

/* ── Helpers ──────────────────────────────────────────── */

const COMP_NAMES: Record<string, string> = Object.fromEntries(
  COMPETITIONS.map((item) => [item.code, item.label]),
);
const DASHBOARD_COMPETITIONS = COMPETITIONS.map((item) => item.code);

function fmtTime(iso: string): string {
  return new Date(iso).toLocaleTimeString("es-ES", { hour: "2-digit", minute: "2-digit" });
}

function fmtPct(n: number): string {
  return `${n >= 0 ? "+" : ""}${n.toFixed(1)}%`;
}

function makeDashboardAlertId(matchId: number, market: string, selection: string) {
  return `${matchId}-${market}-${selection}`;
}

function MiniExecutionStat({
  label,
  value,
  sub,
}: {
  label: string;
  value: string;
  sub?: string;
}) {
  return (
    <div className="rounded-[1rem] border border-white/[0.08] bg-white/[0.03] px-3 py-3">
      <p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-text-dim">{label}</p>
      <p className="mt-2 text-lg font-semibold text-text-primary">{value}</p>
      {sub ? <p className="mt-1 text-xs text-text-secondary">{sub}</p> : null}
    </div>
  );
}

function WorldCupPulse({
  nextKickoff,
  totalOpps,
  providerLabel,
}: {
  nextKickoff: CalendarItem | null;
  totalOpps: number;
  providerLabel: string;
}) {
  return (
    <div className="relative overflow-hidden rounded-[1.15rem] border border-gold/30 bg-[linear-gradient(135deg,rgba(255,196,64,0.16),rgba(4,196,10,0.08)_48%,rgba(25,115,252,0.10))] px-4 py-4 shadow-[0_24px_60px_rgba(0,0,0,0.24)]">
      <div className="absolute -right-10 -top-14 h-36 w-36 rounded-full border border-gold/25" />
      <div className="absolute -right-4 top-5 h-12 w-12 rounded-full border border-white/15" />
      <div className="relative flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="min-w-0">
          <p className="text-[10px] font-black uppercase tracking-[0.2em] text-gold">Modo Mundial 2026</p>
          <h2 className="mt-1 text-xl font-black tracking-tight text-white">
            {nextKickoff ? `${shortTeamName(nextKickoff.home_team)} vs ${shortTeamName(nextKickoff.away_team)}` : "Ventana mundialista preparada"}
          </h2>
          <p className="mt-1 text-sm text-text-secondary">
            {nextKickoff
              ? `Próximo kickoff ${fmtTime(nextKickoff.kickoff_utc)} · ${providerLabel}`
              : `Sin partidos hoy · ${providerLabel}`}
          </p>
        </div>
        <div className="grid grid-cols-2 gap-2 text-right sm:min-w-[220px]">
          <div className="rounded-[0.9rem] border border-white/10 bg-black/20 px-3 py-2">
            <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-text-dim">Scope</p>
            <p className="mt-1 text-base font-black text-gold">WC</p>
          </div>
          <div className="rounded-[0.9rem] border border-white/10 bg-black/20 px-3 py-2">
            <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-text-dim">Value</p>
            <p className="mt-1 text-base font-black text-white">{totalOpps}</p>
          </div>
        </div>
      </div>
    </div>
  );
}

/* ── Opportunity Row ──────────────────────────────────── */

function TopOpportunityRow({
  item,
  calendar,
  rank,
  isAdmin,
}: {
  item: OppWithMatch;
  calendar: CalendarItem[];
  rank: number;
  isAdmin: boolean;
}) {
  const { opp, match } = item;
  const { addItem, isInSlip } = useBetSlip();
  const alreadyIn = isInSlip(match.match_id, opp.market, opp.selection);
  const analysisHref = buildMatchAnalysisHref({
    competition: match.competition,
    kickoffUtc: match.kickoff_utc,
    matchId: match.match_id,
    market: opp.market,
    selection: opp.selection,
  });

  const calMatch = calendar.find((c) => c.match_id === match.match_id);
  const homeCrest = calMatch?.home_crest;
  const awayCrest = calMatch?.away_crest;

  const confidenceGlow =
    opp.confidence === "HIGH"
      ? "border-accent/28 bg-accent/[0.06]"
      : opp.confidence === "MEDIUM"
        ? "border-warning/24 bg-warning/[0.05]"
        : "border-border-subtle/20 bg-white/[0.025]";

  return (
    <div className={`surface-content relative overflow-hidden flex items-center gap-2.5 rounded-[1.2rem] border p-2.5 transition-colors duration-200 hover:border-white/18 ${confidenceGlow}`}>
      {/* Decorative left accent line based on confidence */}
      <div className={`absolute left-0 top-0 bottom-0 w-[4px] bg-gradient-to-b ${
        opp.confidence === "HIGH" ? "from-accent/70 to-accent/20" : 
        opp.confidence === "MEDIUM" ? "from-amber-500/70 to-amber-500/20" : 
        "from-slate-500/70 to-slate-500/20"
      }`} />

      {/* Rank & Odds (Left block) */}
      <div className="flex flex-col items-center justify-center shrink-0 min-w-[48px] pr-2 border-r border-white/[0.06] pl-2 gap-1">
        <span className="flex h-5 w-5 items-center justify-center rounded-full bg-white/[0.08] text-[10px] font-bold text-text-muted">
          #{rank}
        </span>
        <span className="text-sm font-black text-accent tabular-nums tracking-tight">
          {(opp.pricing.best_available_odds ?? 0).toFixed(2)}
        </span>
      </div>

      {/* Teams & Market (Middle block, stacked) */}
      <Link href={analysisHref} className="flex min-w-0 flex-1 flex-col py-0 px-1">
        <div className="flex flex-col gap-0.5">
          <div className="flex items-center gap-2">
            {homeCrest ? (
              <img src={homeCrest} alt="" className="h-4 w-4 object-contain drop-shadow-sm" />
            ) : (
              <div className="h-4 w-4 rounded-full bg-card" />
            )}
            <span className="text-[13px] font-semibold text-text-primary truncate">{shortTeamName(match.home_team)}</span>
          </div>
          <div className="flex items-center gap-2">
            {awayCrest ? (
              <img src={awayCrest} alt="" className="h-4 w-4 object-contain drop-shadow-sm" />
            ) : (
              <div className="h-4 w-4 rounded-full bg-card" />
            )}
            <span className="text-[13px] font-semibold text-text-primary truncate">{shortTeamName(match.away_team)}</span>
          </div>
        </div>
        <div className="mt-2 flex items-center gap-1.5 opacity-80">
          <span className="rounded-full bg-white/[0.06] border border-white/10 px-1.5 py-0.5 text-[9px] font-bold text-slate-300 uppercase tracking-wider">
            {MARKET_LABELS[opp.market] ?? opp.market}
          </span>
          <span className="text-[10px] font-bold text-accent">
            {SELECTION_LABELS[opp.selection] ?? opp.selection}
          </span>
          <span className="rounded-full border border-white/10 bg-white/[0.03] px-2 py-1">
            <BookmakerBrand bookmakerKey={opp.pricing.best_bookmaker ?? DEFAULT_BOOKMAKER} size="sm" active />
          </span>
        </div>
      </Link>

      {/* EV, Confidence, and Slip (Right block) */}
      <div className="shrink-0 flex flex-col items-end justify-center gap-2">
        <Badge variant={CONFIDENCE_MAP[opp.confidence as Confidence]} dot pulse={opp.confidence === "HIGH"}>
          {opp.confidence}
        </Badge>
        
        <div className="flex flex-col items-end gap-1">
          <span className="hidden sm:inline text-[10px] font-bold text-accent px-1">
            EV {fmtPct(opp.pricing.ev_blended * 100)}
          </span>
          {isAdmin ? (
            <Button
              variant={alreadyIn ? "ghost" : "primary"}
              size="sm"
              icon={alreadyIn ? <CheckIcon size={12} /> : <PlusIcon size={12} />}
              disabled={alreadyIn}
              className="h-7 px-2.5 text-[10px]"
              onClick={() => {
                if (!alreadyIn) {
                  addItem({
                    match_id: match.match_id,
                    home_team: match.home_team,
                    away_team: match.away_team,
                    kickoff_utc: match.kickoff_utc,
                    market: opp.market,
                    selection: opp.selection,
                    odds: opp.pricing.best_available_odds ?? 0,
                    fair_odds: opp.pricing.blended_fair_odds,
                    ev_pct: opp.pricing.ev_blended * 100,
                    edge_pct: opp.pricing.blended_edge * 100,
                    confidence: opp.confidence,
                    suggested_stake: opp.risk.stake_units,
                  });
                }
              }}
            >
              <span className="hidden sm:inline">{alreadyIn ? "En slip" : "Slip"}</span>
            </Button>
          ) : null}
        </div>
      </div>
    </div>
  );
}

/* ── Match Row (calendar) ─────────────────────────────── */

function MatchRow({ m }: { m: CalendarItem }) {
  const isFinished = m.status === "FINISHED";
  return (
    <div className="surface-content relative overflow-hidden flex items-center gap-3 rounded-[1.2rem] border p-2.5 pl-3 transition-colors duration-200 hover:border-white/[0.16]">
      
      {/* Decorative left accent line based on Competition */}
      <div className={`absolute left-0 top-0 bottom-0 w-[3px] bg-gradient-to-b ${COMP_COLORS[m.competition] ? "from-accent/60 to-accent/10" : "from-slate-500/60 to-slate-500/10"}`} />

      {/* Time / Score (Left block) */}
      <div className="shrink-0 flex flex-col items-center justify-center min-w-[50px] pr-3 border-r border-white/[0.06]">
        {isFinished ? (
          <span className="text-sm font-bold text-white tracking-wider">{m.home_goals}-{m.away_goals}</span>
        ) : (
          <span className="text-sm font-bold text-slate-300">{fmtTime(m.kickoff_utc)}</span>
        )}
        <span className="text-[9px] text-slate-500 uppercase mt-0.5 font-medium">{isFinished ? "FT" : "Hoy"}</span>
      </div>

      {/* Teams (Middle block, stacked) */}
      <div className="flex flex-col gap-0.5 min-w-0 flex-1 py-0">
        <div className="flex items-center gap-2">
          {m.home_crest ? (
            <img src={m.home_crest} alt="" className="h-4 w-4 shrink-0 object-contain drop-shadow-sm" />
          ) : (
            <span className="flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-white/10 text-[8px] font-bold">
              {m.home_team.charAt(0)}
            </span>
          )}
          <span className={`truncate text-[13px] font-semibold ${isFinished ? "text-text-muted" : "text-text-primary"}`}>
            {shortTeamName(m.home_team)}
          </span>
        </div>
        <div className="flex items-center gap-2">
          {m.away_crest ? (
            <img src={m.away_crest} alt="" className="h-4 w-4 shrink-0 object-contain drop-shadow-sm" />
          ) : (
            <span className="flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-white/10 text-[8px] font-bold">
              {m.away_team.charAt(0)}
            </span>
          )}
          <span className={`truncate text-[13px] font-semibold ${isFinished ? "text-text-muted" : "text-text-primary"}`}>
            {shortTeamName(m.away_team)}
          </span>
        </div>
      </div>

      {/* Competition */}
      <span className={`flex-shrink-0 rounded-full border px-2 py-0.5 text-[11px] font-semibold ${COMP_COLORS[m.competition] ?? "border-border-subtle bg-card text-text-secondary"}`}>
        {COMP_NAMES[m.competition] ?? m.competition}
      </span>
    </div>
  );
}

/* ── Page ─────────────────────────────────────────────── */

export default function DashboardPage() {
  const { isAdmin } = useAdminSession();
  const { from, to } = getLocalDayRange();
  const betSlip = useBetSlip();

  /* Calendar queries — one per active competition, auto-refresh every 5 min */
  const calendarQueries = useQueries({
    queries: DASHBOARD_COMPETITIONS.map((competition) => ({
      queryKey: ["cal-dash", competition, from],
      queryFn: () => fetchCalendar({ competition, from, to }),
      staleTime: 5 * 60_000,
      refetchInterval: 5 * 60_000,
    })),
  });

  const calendarLoading = calendarQueries.some((query) => query.isLoading);
  const allMatches = useMemo(() => {
    const seenMatchIds = new Set<number>();
    const items = calendarQueries.flatMap((query) => query.data?.items ?? []).filter((match) => {
      if (seenMatchIds.has(match.match_id)) {
        return false;
      }
      seenMatchIds.add(match.match_id);
      return true;
    });
    return items.sort((a, b) => new Date(a.kickoff_utc).getTime() - new Date(b.kickoff_utc).getTime());
  }, [calendarQueries]);

  /* Analysis queries — one per active competition, auto-refresh every 5 min */
  const analysisQueries = useQueries({
    queries: DASHBOARD_COMPETITIONS.map((competition) => ({
      queryKey: ["an-dash", competition, from],
      queryFn: () => fetchMatchAnalysis({ competition, bookmaker: DEFAULT_BOOKMAKER, from, to }),
      staleTime: 5 * 60_000,
      refetchInterval: 5 * 60_000,
    })),
  });

  const analysisLoading = analysisQueries.some((query) => query.isLoading);

  const rankedOpps = useMemo(() => {
    const all: OppWithMatch[] = [];
    const seenOpportunityIds = new Set<string>();
    for (const data of analysisQueries.map((query) => query.data)) {
      if (!data) continue;
      for (const match of data.matches) {
        for (const opp of match.opportunities) {
          const id = makeDashboardAlertId(match.match_id, opp.market, opp.selection);
          if (seenOpportunityIds.has(id)) {
            continue;
          }
          seenOpportunityIds.add(id);
          all.push({ opp, match });
        }
      }
    }
    return all.sort(compareDashboardOpportunities);
  }, [analysisQueries]);

  const totalOpps = analysisQueries.reduce((sum, query) => sum + (query.data?.total_opportunities ?? 0), 0);
  const totalSkipped = analysisQueries.reduce((sum, query) => sum + (query.data?.total_skipped ?? 0), 0);
  const totalAnalyzed = totalOpps + totalSkipped;
  const upcomingMatches = allMatches.filter((m) => m.status === "SCHEDULED");
  const primaryTrade = rankedOpps[0] ?? null;
  const secondaryOpps = primaryTrade ? rankedOpps.slice(1, 5) : rankedOpps.slice(0, 4);

  /* Evaluation report */
  const evalQ = useQuery({
    queryKey: ["eval-dash", isAdmin],
    queryFn: () => fetchAdminEvaluationReports({ limit: 1 }),
    enabled: isAdmin,
    staleTime: 30 * 60_000,
  });
  const lastReport = evalQ.data?.items?.[0] ?? null;

  /* P&L real */
  const pnlQ = useQuery({
    queryKey: ["pnl-dash"],
    queryFn: () => fetchUserBetsPnL(),
    staleTime: 5 * 60_000,
  });
  const pnl = pnlQ.data?.summary ?? null;

  /* Provider health */
  const providerQ = useQuery({
    queryKey: ["provider-status"],
    queryFn: () => fetchProviderStatus(),
    staleTime: 30_000,
    refetchInterval: 60_000,
  });
  const ps = providerQ.data;
  const providerItems = ps ? [ps, ...(ps.secondary_providers ?? [])] : [];
  const enabledProviders = providerItems.filter((item) => item.enabled);
  const healthyProviders = enabledProviders.filter((item) => !item.rate_limited && !item.circuit_open).length;
  const degradedProviders = enabledProviders.length - healthyProviders;
  const unavailableProviders = providerItems.length - enabledProviders.length;

  const providerState = ps
    ? enabledProviders.length === 0
      ? { label: "Providers not configured", tone: "text-text-muted", dot: "bg-text-dim" }
      : degradedProviders > 0
        ? { label: "Providers degraded", tone: "text-warning", dot: "bg-warning" }
      : { label: "Providers healthy", tone: "text-accent", dot: "bg-accent" }
    : { label: "Checking providers", tone: "text-text-muted", dot: "bg-text-dim" };
  const nextKickoff = upcomingMatches[0] ?? null;
  const primaryTradeHref = primaryTrade
    ? buildMatchAnalysisHref({
        competition: primaryTrade.match.competition,
        kickoffUtc: primaryTrade.match.kickoff_utc,
        matchId: primaryTrade.match.match_id,
        market: primaryTrade.opp.market,
        selection: primaryTrade.opp.selection,
      })
    : "/match-analysis";
  const primaryTradeInSlip = primaryTrade
    ? betSlip.isInSlip(primaryTrade.match.match_id, primaryTrade.opp.market, primaryTrade.opp.selection)
    : false;
  const excludedAlertIds = primaryTrade
    ? [makeDashboardAlertId(primaryTrade.match.match_id, primaryTrade.opp.market, primaryTrade.opp.selection)]
    : [];

  return (
    <div className="space-y-5">
      <Card variant="default" padding="sm" className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between" data-testid="dashboard-command-strip">
        <div className="min-w-0">
          <p className="text-[10px] font-semibold uppercase tracking-[0.18em] text-text-dim">Command strip</p>
          <div className="mt-2 flex flex-wrap items-center gap-2 text-sm text-text-secondary">
            <span className="chrome-badge px-3 py-1.5">
              {new Date().toLocaleDateString("es-ES", { weekday: "short", day: "numeric", month: "short" })}
            </span>
            <span>{calendarLoading ? "…" : `${upcomingMatches.length} partidos vivos`}</span>
            <span className="text-white/10">•</span>
            <span>{analysisLoading ? "…" : `${totalOpps} oportunidades operables`}</span>
            <span className="text-white/10">•</span>
            <span className={providerState.tone}>{providerState.label}</span>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Link
            href="/match-analysis"
            className="inline-flex h-9 items-center justify-center rounded-full border border-accent/40 bg-accent px-4 text-xs font-bold tracking-wide text-[#071207] transition-colors duration-200 hover:border-accent-hover hover:bg-accent-hover"
          >
            Abrir análisis
          </Link>
          <Link
            href="/bet-slip"
            className="inline-flex h-9 items-center justify-center rounded-full border border-white/10 bg-white/[0.04] px-4 text-xs font-bold tracking-wide text-text-secondary transition-colors duration-200 hover:border-white/16 hover:bg-white/[0.08] hover:text-text-primary"
          >
            {isAdmin ? `Bet slip (${betSlip.items.length})` : "Bet slip"}
          </Link>
          <Link
            href="/calendar"
            className="inline-flex h-9 items-center justify-center rounded-full border border-white/10 bg-white/[0.04] px-4 text-xs font-bold tracking-wide text-text-secondary transition-colors duration-200 hover:border-white/16 hover:bg-white/[0.08] hover:text-text-primary"
          >
            Ver calendario
          </Link>
        </div>
      </Card>

      <WorldCupPulse nextKickoff={nextKickoff} totalOpps={totalOpps} providerLabel={providerState.label} />

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1.7fr)_minmax(320px,0.9fr)]">
        <Card variant="default" padding="lg" className="relative overflow-hidden" data-testid="dashboard-primary-trade">
          <div className="absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-accent/50 to-transparent" />
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <p className="text-[10px] font-semibold uppercase tracking-[0.18em] text-text-dim">Trade of the moment</p>
              <h2 className="mt-2 text-xl font-bold tracking-tight text-white sm:text-2xl">
                {primaryTrade
                  ? `${shortTeamName(primaryTrade.match.home_team)} vs ${shortTeamName(primaryTrade.match.away_team)}`
                  : "Sin trade líder ahora mismo"}
              </h2>
              <p className="mt-1 text-sm text-text-secondary">
                {primaryTrade
                  ? `${MARKET_LABELS[primaryTrade.opp.market] ?? primaryTrade.opp.market} · ${SELECTION_LABELS[primaryTrade.opp.selection] ?? primaryTrade.opp.selection}`
                  : "No hay value bet dominante en la ventana actual."}
              </p>
            </div>
            {primaryTrade ? (
              <Badge variant={CONFIDENCE_MAP[primaryTrade.opp.confidence as Confidence]} dot pulse={primaryTrade.opp.confidence === "HIGH"}>
                {primaryTrade.opp.confidence}
              </Badge>
            ) : null}
          </div>

          {primaryTrade ? (
            <>
              <div className="mt-5 grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
                <div className="rounded-[1rem] border border-white/[0.08] bg-white/[0.03] px-3 py-3">
                  <p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-text-dim">Bookmaker</p>
                  <div className="mt-3 inline-flex rounded-full border border-white/10 bg-white/[0.03] px-2.5 py-1.5">
                    <BookmakerBrand bookmakerKey={primaryTrade.opp.pricing.best_bookmaker ?? DEFAULT_BOOKMAKER} size="sm" active />
                  </div>
                </div>
                <MiniExecutionStat label="Cuota" value={(primaryTrade.opp.pricing.best_available_odds ?? 0).toFixed(2)} />
                <MiniExecutionStat label="Fair" value={primaryTrade.opp.pricing.blended_fair_odds.toFixed(2)} />
                <MiniExecutionStat label="EV" value={fmtPct(primaryTrade.opp.pricing.ev_blended * 100)} />
                <MiniExecutionStat label="Stake" value={`${primaryTrade.opp.risk.stake_units.toFixed(2)}u`} sub={fmtTime(primaryTrade.match.kickoff_utc)} />
              </div>

              <div className="mt-3 rounded-[1rem] border border-white/[0.08] bg-white/[0.03] px-3 py-3">
                <div className="flex flex-wrap items-center gap-2 text-xs text-text-secondary">
                  <span>Casa</span>
                  <span className="rounded-full border border-white/10 bg-white/[0.03] px-2 py-1">
                    <BookmakerBrand bookmakerKey={primaryTrade.opp.pricing.best_bookmaker ?? DEFAULT_BOOKMAKER} size="sm" active />
                  </span>
                  <span className="text-white/10">•</span>
                  <span>Edge {fmtPct(primaryTrade.opp.pricing.blended_edge * 100)}</span>
                  <span className="text-white/10">•</span>
                  <span>Kickoff {fmtTime(primaryTrade.match.kickoff_utc)}</span>
                </div>
              </div>

              <div className="mt-5 flex flex-wrap gap-2">
                {isAdmin ? (
                  <Button
                    variant={primaryTradeInSlip ? "ghost" : "primary"}
                    icon={primaryTradeInSlip ? <CheckIcon size={12} /> : <PlusIcon size={12} />}
                    disabled={primaryTradeInSlip}
                    onClick={() => {
                      if (!primaryTradeInSlip) {
                        betSlip.addItem({
                          match_id: primaryTrade.match.match_id,
                          home_team: primaryTrade.match.home_team,
                          away_team: primaryTrade.match.away_team,
                          kickoff_utc: primaryTrade.match.kickoff_utc,
                          market: primaryTrade.opp.market,
                          selection: primaryTrade.opp.selection,
                          odds: primaryTrade.opp.pricing.best_available_odds ?? 0,
                          fair_odds: primaryTrade.opp.pricing.blended_fair_odds,
                          ev_pct: primaryTrade.opp.pricing.ev_blended * 100,
                          edge_pct: primaryTrade.opp.pricing.blended_edge * 100,
                          confidence: primaryTrade.opp.confidence,
                          suggested_stake: primaryTrade.opp.risk.stake_units,
                        });
                      }
                    }}
                  >
                    {primaryTradeInSlip ? "Ya en slip" : "Añadir al slip"}
                  </Button>
                ) : null}
                <Link
                  href={primaryTradeHref}
                  className="inline-flex h-9 items-center justify-center rounded-[0.95rem] border border-white/10 bg-white/[0.04] px-4 text-xs font-semibold text-text-secondary transition-colors hover:border-white/16 hover:bg-white/[0.08] hover:text-text-primary"
                >
                  Abrir análisis
                </Link>
              </div>
            </>
          ) : (
            <div className="mt-5">
              <EmptyState
                icon={<TargetIcon size={36} />}
                title="Sin value bet principal"
                description="No hay una señal dominante que merezca ejecución inmediata."
              />
            </div>
          )}
        </Card>

        <Card variant="default" padding="lg" className="space-y-4" data-testid="dashboard-execution-context">
          <div>
            <p className="text-[10px] font-semibold uppercase tracking-[0.18em] text-text-dim">Execution context</p>
            <h3 className="mt-1 text-lg font-semibold text-text-primary">Estado operativo útil</h3>
          </div>

          <MiniExecutionStat
            label="Slip"
            value={String(betSlip.items.length)}
            sub={betSlip.items.length > 0 ? `${betSlip.totalStake.toFixed(1)}u preparadas` : "Sin picks cargados"}
          />
          <MiniExecutionStat
            label="Providers"
            value={providerItems.length > 0 ? `${healthyProviders}/${enabledProviders.length || providerItems.length}` : "—"}
            sub={ps ? `${healthyProviders} healthy · ${degradedProviders} degradados · ${unavailableProviders} inactivos` : "Esperando heartbeat"}
          />
          <MiniExecutionStat
            label="Próxima ventana"
            value={nextKickoff ? `${shortTeamName(nextKickoff.home_team)} vs ${shortTeamName(nextKickoff.away_team)}` : "Sin partidos pendientes"}
            sub={nextKickoff ? `${fmtTime(nextKickoff.kickoff_utc)} · ${upcomingMatches.length} partidos por jugar` : "La jornada ya no tiene partidos programados"}
          />

          {pnl ? (
            <div className="rounded-[1rem] border border-white/[0.08] bg-white/[0.03] px-3 py-3">
              <p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-text-dim">Track record</p>
              <p className={`mt-2 text-lg font-semibold ${pnl.roi_pct >= 0 ? "text-accent" : "text-danger"}`}>{fmtPct(pnl.roi_pct)}</p>
              <p className="mt-1 text-xs text-text-secondary">
                {pnl.total_bets} apuestas · {pnl.pending_bets} pendientes
              </p>
            </div>
          ) : null}
        </Card>
      </div>

      <section data-testid="dashboard-secondary-queue">
        <div className="mb-3 flex items-center justify-between">
          <div>
            <p className="text-[10px] font-semibold uppercase tracking-[0.18em] text-text-dim">Secondary queue</p>
            <h3 className="mt-1 text-sm font-bold text-text-primary">Siguientes oportunidades</h3>
          </div>
          <Link
            href="/match-analysis"
            className="text-xs font-medium text-accent transition-colors hover:text-accent-hover"
          >
            Ver análisis →
          </Link>
        </div>

        {analysisLoading ? (
          <div className="space-y-2">
            {Array.from({ length: 3 }).map((_, i) => (
              <Skeleton key={i} className="h-14 w-full rounded-xl" />
            ))}
          </div>
        ) : secondaryOpps.length === 0 ? (
          <Card variant="default" padding="sm">
            <p className="text-sm font-semibold text-text-primary">No hay segunda cola útil.</p>
            <p className="mt-1 text-xs text-text-secondary">Todo el foco operativo está en el pick principal o no hay más oportunidades limpias.</p>
          </Card>
        ) : (
          <div className="space-y-2">
            {secondaryOpps.map((item, i) => (
              <TopOpportunityRow
                key={`${item.match.match_id}-${item.opp.market}-${item.opp.selection}-${i}`}
                item={item}
                calendar={allMatches}
                rank={i + 1}
                isAdmin={isAdmin}
              />
            ))}
          </div>
        )}
      </section>

      <AlertsBanner excludedAlertIds={excludedAlertIds} />

      <details className="group rounded-[1.25rem] border border-white/[0.08] bg-white/[0.02] px-4 py-3" data-testid="dashboard-system-status">
        <summary className="flex cursor-pointer list-none items-center justify-between gap-3">
          <div>
            <p className="text-[10px] font-semibold uppercase tracking-[0.18em] text-text-dim">System status</p>
            <p className="mt-1 text-sm font-semibold text-text-primary">Contexto secundario y supervisión</p>
          </div>
          <span className="text-xs font-medium text-text-secondary transition-colors group-open:text-text-primary">
            {providerState.label}
          </span>
        </summary>

        <div className="mt-4 grid gap-5 lg:grid-cols-[minmax(0,1fr)_320px]">
          <section>
            <div className="mb-3 flex items-center justify-between">
              <h3 className="flex items-center gap-2 text-sm font-bold text-text-primary">
                <CalendarIcon size={16} className="text-secondary" />
                Partidos del día
              </h3>
              <Link href="/calendar" className="text-xs font-medium text-accent transition-colors hover:text-accent-hover">
                Calendario →
              </Link>
            </div>

            {calendarLoading ? (
              <div className="space-y-2">
                {Array.from({ length: 4 }).map((_, i) => (
                  <Skeleton key={i} className="h-12 w-full rounded-xl" />
                ))}
              </div>
            ) : allMatches.length === 0 ? (
              <EmptyState
                icon={<CalendarIcon size={32} />}
                title="Sin partidos hoy"
                description="No hay partidos programados hoy."
              />
            ) : (
              <div className="space-y-2.5 max-h-[420px] overflow-y-auto pr-1">
                {allMatches.map((m) => (
                  <MatchRow key={m.match_id} m={m} />
                ))}
              </div>
            )}
          </section>

          <aside className="space-y-3">
            <MiniExecutionStat
              label="Throughput"
              value={analysisLoading ? "…" : String(totalAnalyzed)}
              sub={analysisLoading ? "Analizando..." : `${totalOpps} oportunidades · ${totalSkipped} descartadas`}
            />
            {lastReport ? (
              <MiniExecutionStat
                label="Último reporte"
                value={fmtPct(lastReport.roi_pct)}
                sub={`${lastReport.picks} picks · CLV ${fmtPct(lastReport.avg_clv_proxy_pct)}`}
              />
            ) : null}
            {pnl ? (
              <MiniExecutionStat
                label="Rendimiento real"
                value={`${pnl.total_profit >= 0 ? "+" : ""}${pnl.total_profit.toFixed(2)}u`}
                sub={`${pnl.wins}W / ${pnl.losses}L · ROI ${fmtPct(pnl.roi_pct)}`}
              />
            ) : null}
            {lastReport ? (
              <Link href="/evaluation-reports" className="inline-flex text-xs font-medium text-accent transition-colors hover:text-accent-hover">
                Ver reportes →
              </Link>
            ) : null}
          </aside>
        </div>
      </details>
    </div>
  );
}
