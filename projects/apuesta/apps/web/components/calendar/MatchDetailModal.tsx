"use client";

import { useQueries, useQuery } from "@tanstack/react-query";
import Link from "next/link";

import type { BookmakerKey, CalendarItem, EnhancedMarketOpportunityItem, EnhancedMatchAnalysisItem } from "@shared/types";
import { fetchMatchAnalysis, fetchH2H } from "@/lib/api";
import { useAdminSession } from "@/lib/admin-session";
import { useBetSlip } from "@/lib/bet-slip-store";
import { useToast } from "@/components/ui/Toast";
import { Modal } from "@/components/ui/Modal";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Skeleton } from "@/components/ui/Skeleton";
import { PlusIcon, CheckIcon, ChartIcon } from "@/components/icons";
import { BookmakerBrand } from "@/components/branding/BookmakerBrand";
import { COMP_COLORS, MARKET_LABELS, SELECTION_LABELS, CONFIDENCE_MAP, shortTeamName } from "@/lib/format";
import { buildMatchAnalysisHref } from "@/lib/match-analysis-link";
import { resolveTeamLogo } from "@/lib/team-logos";
import { BOOKMAKERS } from "@/lib/constants";

interface MatchDetailModalProps {
  open: boolean;
  onClose: () => void;
  match: CalendarItem | null;
}

type MatchBookmakerCandidate = {
  bookmaker: BookmakerKey;
  analysisMatch: EnhancedMatchAnalysisItem;
  best: EnhancedMarketOpportunityItem;
};

const CONFIDENCE_RANK: Record<EnhancedMarketOpportunityItem["confidence"], number> = {
  HIGH: 3,
  MEDIUM: 2,
  LOW: 1,
};

function normalizeTeamName(value: string): string {
  return value
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .replace(/\b(fc|cf|club|de|madrid|hotspur)\b/gi, "")
    .replace(/[^a-z0-9]+/gi, " ")
    .trim()
    .toLowerCase();
}

function sameUtcDay(a: string, b: string): boolean {
  return a.slice(0, 10) === b.slice(0, 10);
}

function resolveAnalysisMatch(
  matches: EnhancedMatchAnalysisItem[] | undefined,
  calendarMatch: CalendarItem,
): EnhancedMatchAnalysisItem | null {
  if (!matches?.length) return null;

  const byId = matches.find((item) => item.match_id === calendarMatch.match_id);
  if (byId) return byId;

  const home = normalizeTeamName(calendarMatch.home_team);
  const away = normalizeTeamName(calendarMatch.away_team);

  return (
    matches.find((item) =>
      sameUtcDay(item.kickoff_utc, calendarMatch.kickoff_utc) &&
      normalizeTeamName(item.home_team) === home &&
      normalizeTeamName(item.away_team) === away,
    ) ?? null
  );
}

function compareHeroPicks(a: EnhancedMarketOpportunityItem, b: EnhancedMarketOpportunityItem): number {
  const confidenceDelta = CONFIDENCE_RANK[b.confidence] - CONFIDENCE_RANK[a.confidence];
  if (confidenceDelta !== 0) return confidenceDelta;

  const scoreDelta = b.composite_score - a.composite_score;
  if (scoreDelta !== 0) return scoreDelta;

  const stakeDelta = b.risk.stake_units - a.risk.stake_units;
  if (stakeDelta !== 0) return stakeDelta;

  return b.pricing.ev_blended - a.pricing.ev_blended;
}

function selectHeroPick(analysisMatch: EnhancedMatchAnalysisItem): EnhancedMarketOpportunityItem | null {
  const candidates = analysisMatch.opportunities.length > 0
    ? [...analysisMatch.opportunities]
    : analysisMatch.best_bet
      ? [analysisMatch.best_bet]
      : [];

  if (candidates.length === 0) return null;
  candidates.sort(compareHeroPicks);
  return candidates[0] ?? null;
}

function BestBetSection({ match }: { match: CalendarItem }) {
  const { isAdmin } = useAdminSession();
  const { addItem, isInSlip } = useBetSlip();
  const { toast } = useToast();

  const kickoff = new Date(match.kickoff_utc);
  const from = `${match.kickoff_utc.slice(0, 10)}T00:00:00.000Z`;
  const to = `${match.kickoff_utc.slice(0, 10)}T23:59:59.000Z`;

  const queries = useQueries({
    queries: BOOKMAKERS.map((bookmaker) => ({
      queryKey: ["match-analysis-detail", match.match_id, match.competition, bookmaker.key],
      queryFn: () =>
        fetchMatchAnalysis({
          competition: match.competition,
          bookmaker: bookmaker.key,
          from,
          to,
        }),
      staleTime: 5 * 60 * 1000,
    })),
  });

  if (queries.some((query) => query.isLoading)) {
    return (
      <div className="space-y-2">
        <Skeleton className="h-4 w-24" />
        <Skeleton className="h-20 w-full rounded-lg" />
      </div>
    );
  }

  const candidates = queries
    .map((query, index): MatchBookmakerCandidate | null => {
      const bookmaker = BOOKMAKERS[index]?.key;
      if (!bookmaker) return null;
      const analysisMatch = resolveAnalysisMatch(query.data?.matches, match);
      if (!analysisMatch) return null;
      const best = selectHeroPick(analysisMatch);
      if (!best) return null;
      return { bookmaker, analysisMatch, best };
    })
    .filter((item): item is MatchBookmakerCandidate => item !== null)
    .sort((a, b) => compareHeroPicks(a.best, b.best));

  const bestCandidate = candidates[0] ?? null;
  const analysisMatch = bestCandidate?.analysisMatch ?? null;
  const best = bestCandidate?.best ?? null;
  if (!best) {
    return (
      <div className="surface-content rounded-[1.2rem] p-4 text-center">
        <p className="text-sm text-slate-400">Sin value bets detectados</p>
        <p className="mt-1 text-xs text-slate-500">No se encontraron oportunidades con edge positivo entre las casas soportadas</p>
      </div>
    );
  }

  const alreadyInSlip = isInSlip(match.match_id, best.market, best.selection);
  const analysisHref = buildMatchAnalysisHref({
    competition: match.competition,
    kickoffUtc: match.kickoff_utc,
    matchId: match.match_id,
    market: best.market,
    selection: best.selection,
    bookmaker: bestCandidate?.bookmaker,
  });

  function handleAddToSlip() {
    if (!best || !analysisMatch) return;
    addItem({
      match_id: match.match_id,
      home_team: match.home_team,
      away_team: match.away_team,
      kickoff_utc: match.kickoff_utc,
      market: best.market,
      selection: best.selection,
      odds: best.pricing.best_available_odds ?? best.pricing.blended_fair_odds,
      fair_odds: best.pricing.blended_fair_odds,
      ev_pct: best.pricing.ev_blended * 100,
      edge_pct: best.pricing.blended_edge * 100,
      confidence: best.confidence,
      suggested_stake: best.risk.stake_units,
    });
    toast("success", "Apuesta añadida al slip");
  }

  return (
    <div className="space-y-3">
      <div className="surface-content rounded-[1.35rem] border-accent/18 p-3">
        <div className="flex items-center justify-between gap-2 mb-2">
          <div className="flex items-center gap-2">
            <span className="rounded-full bg-white/[0.06] px-2 py-0.5 text-xs font-medium text-slate-300">
              {MARKET_LABELS[best.market] ?? best.market}
            </span>
            <span className="text-sm font-semibold text-accent">
              {SELECTION_LABELS[best.selection] ?? best.selection}
            </span>
          </div>
          <div className="flex items-center gap-2">
            {bestCandidate?.bookmaker ? (
              <span className="rounded-full border border-white/10 bg-white/[0.04] px-2 py-1">
                <BookmakerBrand bookmakerKey={bestCandidate?.bookmaker} size="sm" active />
              </span>
            ) : null}
            <Badge variant={CONFIDENCE_MAP[best.confidence] ?? "neutral"}>
              {best.confidence}
            </Badge>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-3 text-center sm:grid-cols-3">
          <div>
            <p className="text-[11px] text-slate-500">Cuota</p>
            <p className="font-mono text-sm font-bold text-white">
              {(best.pricing.best_available_odds ?? best.pricing.blended_fair_odds).toFixed(2)}
            </p>
          </div>
          <div>
            <p className="text-[11px] text-slate-500">EV</p>
            <p className="font-mono text-sm font-bold text-emerald-400">
              +{(best.pricing.ev_blended * 100).toFixed(1)}%
            </p>
          </div>
          <div>
            <p className="text-[11px] text-slate-500">Kelly</p>
            <p className="font-mono text-sm font-bold text-white">
              {best.risk.stake_units.toFixed(2)}u
            </p>
          </div>
        </div>

        <div className="mt-3 flex items-center gap-2">
          {isAdmin ? (
            <Button
              variant={alreadyInSlip ? "ghost" : "primary"}
              size="sm"
              className="flex-1"
              icon={alreadyInSlip ? <CheckIcon size={14} /> : <PlusIcon size={14} />}
              onClick={handleAddToSlip}
              disabled={alreadyInSlip}
            >
              {alreadyInSlip ? "En el Slip" : "Añadir al Slip"}
            </Button>
          ) : null}
          <Link href={analysisHref}>
            <Button variant="ghost" size="sm" icon={<ChartIcon size={14} />}>
              Ver análisis
            </Button>
          </Link>
        </div>
      </div>
    </div>
  );
}

function H2HSection({ match }: { match: CalendarItem }) {
  const query = useQuery({
    queryKey: ["h2h", match.match_id],
    queryFn: () => fetchH2H(match.match_id, 5),
    staleTime: 10 * 60 * 1000,
  });

  if (query.isLoading) {
    return (
      <div className="space-y-2">
        <Skeleton className="h-4 w-32" />
        {Array.from({ length: 3 }).map((_, i) => (
          <Skeleton key={i} className="h-10 w-full rounded-lg" />
        ))}
      </div>
    );
  }

  const items = query.data?.items ?? [];

  if (items.length === 0) {
    return (
      <div className="surface-content rounded-[1.2rem] p-4 text-center">
        <p className="text-sm text-slate-400">Sin historial de enfrentamientos</p>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-1.5">
      {items.map((h) => {
        const d = new Date(h.kickoff_utc);
        const dateStr = d.toLocaleDateString("es-ES", { day: "numeric", month: "short", year: "2-digit" });
        const homeLogo = resolveTeamLogo(h.home_team, h.home_crest, h.competition);
        const awayLogo = resolveTeamLogo(h.away_team, h.away_crest, h.competition);

        return (
          <div
            key={h.match_id}
            className="surface-content flex items-center gap-2 rounded-[1.1rem] px-3 py-2 transition-colors duration-200 hover:border-white/[0.16]"
          >
            <span className="shrink-0 text-[11px] text-slate-500 w-16">{dateStr}</span>
            <div className="flex items-center gap-1.5 min-w-0 flex-1">
              {homeLogo ? (
                <img src={homeLogo} alt="" className="h-4 w-4 shrink-0 object-contain" />
              ) : null}
              <span className="text-xs text-slate-300 truncate">{shortTeamName(h.home_team)}</span>
            </div>
            <span className="shrink-0 font-mono text-xs font-bold text-white min-w-[32px] text-center">
              {h.home_goals} - {h.away_goals}
            </span>
            <div className="flex items-center gap-1.5 min-w-0 flex-1 justify-end">
              <span className="text-xs text-slate-300 truncate text-right">{shortTeamName(h.away_team)}</span>
              {awayLogo ? (
                <img src={awayLogo} alt="" className="h-4 w-4 shrink-0 object-contain" />
              ) : null}
            </div>
            <span className={`shrink-0 rounded-full border px-2 py-0.5 text-[9px] font-bold ${COMP_COLORS[h.competition] ?? "border-slate-500/40 bg-slate-500/15 text-slate-400"}`}>
              {h.competition}
            </span>
          </div>
        );
      })}
    </div>
  );
}

export function MatchDetailModal({ open, onClose, match }: MatchDetailModalProps) {
  if (!match) return null;

  const kickoff = new Date(match.kickoff_utc);
  const isFinished = match.status === "FINISHED";
  const isScheduled = match.status === "SCHEDULED";
  const homeLogo = resolveTeamLogo(match.home_team, match.home_crest, match.competition);
  const awayLogo = resolveTeamLogo(match.away_team, match.away_crest, match.competition);

  return (
    <Modal open={open} onClose={onClose} maxWidth="max-w-md">
      {/* Header — Teams + Score/Time */}
      <div className="mb-5 flex items-center gap-4">
        <div className="flex flex-col items-center gap-1.5 flex-1 min-w-0">
          {homeLogo ? (
            <img src={homeLogo} alt="" className="h-10 w-10 object-contain" />
          ) : (
            <span className="flex h-10 w-10 items-center justify-center rounded-full bg-white/10 text-lg font-bold">
              {match.home_team.charAt(0)}
            </span>
          )}
          <span className="text-xs font-semibold text-slate-200 text-center truncate w-full">
            {shortTeamName(match.home_team)}
          </span>
        </div>

        <div className="flex flex-col items-center gap-1 shrink-0">
          {isFinished ? (
            <span className="text-2xl font-black text-white">{match.home_goals} - {match.away_goals}</span>
          ) : (
            <span className="text-sm font-medium text-slate-400">
              {kickoff.toLocaleTimeString("es-ES", { hour: "2-digit", minute: "2-digit" })}
            </span>
          )}
          <span className="text-[11px] text-slate-500">
            {kickoff.toLocaleDateString("es-ES", { day: "numeric", month: "short" })}
          </span>
        </div>

        <div className="flex flex-col items-center gap-1.5 flex-1 min-w-0">
          {awayLogo ? (
            <img src={awayLogo} alt="" className="h-10 w-10 object-contain" />
          ) : (
            <span className="flex h-10 w-10 items-center justify-center rounded-full bg-white/10 text-lg font-bold">
              {match.away_team.charAt(0)}
            </span>
          )}
          <span className="text-xs font-semibold text-slate-200 text-center truncate w-full">
            {shortTeamName(match.away_team)}
          </span>
        </div>
      </div>

      {/* Competition + Matchday */}
      <div className="mb-5 flex items-center justify-center gap-2">
        <span className={`rounded-full border px-2 py-0.5 text-xs font-bold ${COMP_COLORS[match.competition] ?? "border-slate-500/40 bg-slate-500/15 text-slate-400"}`}>
          {match.competition}
        </span>
        {match.matchday ? (
          <span className="text-xs text-slate-500">Jornada {match.matchday}</span>
        ) : null}
      </div>

      {/* Best Bet — only for SCHEDULED */}
      {isScheduled ? (
        <div className="mb-5">
          <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
            Top pick
          </h3>
          <BestBetSection match={match} />
        </div>
      ) : null}

      {/* H2H */}
      <div>
        <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
          Últimos Encuentros
        </h3>
        <H2HSection match={match} />
      </div>
    </Modal>
  );
}
