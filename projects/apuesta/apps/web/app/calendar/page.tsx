"use client";

import { useState, useMemo, useCallback, useEffect, useRef } from "react";
import { useQuery, keepPreviousData } from "@tanstack/react-query";

import type { CalendarItem, CompetitionCode } from "@shared/types";
import { fetchCalendar } from "@/lib/api";
import { COMPETITIONS } from "@/lib/constants";
import { COMP_COLORS, shortTeamName } from "@/lib/format";
import { resolveTeamLogo } from "@/lib/team-logos";
import { Badge } from "@/components/ui/Badge";
import { Card } from "@/components/ui/Card";
import { SkeletonCalendar } from "@/components/ui/Skeleton";
import { EmptyState } from "@/components/ui/EmptyState";
import { QueryError } from "@/components/ui/QueryError";
import { LiquidActivePill } from "@/components/ui/LiquidActivePill";
import { LiquidContentTransition } from "@/components/ui/LiquidContentTransition";
import { useMobileChrome } from "@/components/AppShell";
import { ChevronLeftIcon, ChevronRightIcon, CalendarIcon } from "@/components/icons";
import { DayModal } from "@/components/calendar/DayModal";
import { MatchDetailModal } from "@/components/calendar/MatchDetailModal";
import { CalendarMobileAccessory } from "@/components/mobile/ContextualAccessories";

const DAY_LABELS = ["LUN", "MAR", "MIÉ", "JUE", "VIE", "SÁB", "DOM"];
const MONTH_NAMES = [
  "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
  "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre",
];
const WEEKDAY_NAMES = ["domingo", "lunes", "martes", "miércoles", "jueves", "viernes", "sábado"];
const COMPETITION_NAMES: Record<string, string> = Object.fromEntries(
  COMPETITIONS.map((competition) => [competition.code, competition.label]),
);

const COMP_LOGO_MAP: Record<string, string> = {
  WC: "/logos/world-cup.svg",
  PD: "/logos/laliga.png",
  CL: "/logos/champions-league.svg",
  EPL: "/logos/premier-league.png",
};

function startOfMonth(d: Date): Date {
  return new Date(d.getFullYear(), d.getMonth(), 1);
}

function endOfMonth(d: Date): Date {
  return new Date(d.getFullYear(), d.getMonth() + 1, 0, 23, 59, 59);
}

function mondayIndex(d: Date): number {
  return (d.getDay() + 6) % 7;
}

function isSameDay(a: Date, b: Date): boolean {
  return a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate();
}

function mobileMatchDayLabel(kickoff: Date, isFinished: boolean): string {
  if (isFinished) return "FT";

  const today = new Date();
  if (isSameDay(kickoff, today)) return "Hoy";

  return kickoff.toLocaleDateString("es-ES", {
    weekday: "short",
    day: "numeric",
  }).replace(".", "");
}

/* ── Grid icon (for toggle) ────────────── */
function GridIcon({ size = 16 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round">
      <rect x="3" y="3" width="7" height="7" />
      <rect x="14" y="3" width="7" height="7" />
      <rect x="3" y="14" width="7" height="7" />
      <rect x="14" y="14" width="7" height="7" />
    </svg>
  );
}

function ListIcon({ size = 16 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round">
      <line x1="8" y1="6" x2="21" y2="6" />
      <line x1="8" y1="12" x2="21" y2="12" />
      <line x1="8" y1="18" x2="21" y2="18" />
      <line x1="3" y1="6" x2="3.01" y2="6" />
      <line x1="3" y1="12" x2="3.01" y2="12" />
      <line x1="3" y1="18" x2="3.01" y2="18" />
    </svg>
  );
}

/* ── MatchCell (desktop grid) ────────────── */
function MatchCell({ match, onClick }: { match: CalendarItem; onClick: () => void }) {
  const isFinished = match.status === "FINISHED";
  const kickoff = new Date(match.kickoff_utc);
  const time = kickoff.toLocaleTimeString("es-ES", { hour: "2-digit", minute: "2-digit" });
  const homeLogo = resolveTeamLogo(match.home_team, match.home_crest, match.competition);
  const awayLogo = resolveTeamLogo(match.away_team, match.away_crest, match.competition);

  return (
    <button
      type="button"
      onClick={(e) => {
        e.stopPropagation();
        onClick();
      }}
      className="surface-content group relative flex w-full items-center gap-1.5 rounded-[1rem] px-2 py-1.5 text-left transition-colors duration-200 hover:border-accent/24 hover:bg-white/[0.05]"
    >
      {homeLogo ? (
        <img src={homeLogo} alt="" className="h-4 w-4 shrink-0 object-contain" loading="lazy" />
      ) : (
        <span className="flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-white/10 text-[9px] font-bold">
          {match.home_team.charAt(0)}
        </span>
      )}

      <div className="min-w-0 flex-1 text-center">
        {isFinished ? (
          <span className="text-xs font-bold text-white">{match.home_goals} - {match.away_goals}</span>
        ) : (
          <span className="text-[11px] text-slate-400">{time}</span>
        )}
      </div>

      {awayLogo ? (
        <img src={awayLogo} alt="" className="h-4 w-4 shrink-0 object-contain" loading="lazy" />
      ) : (
        <span className="flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-white/10 text-[9px] font-bold">
          {match.away_team.charAt(0)}
        </span>
      )}

      <span className={`absolute -right-1 -top-1.5 rounded px-1 text-[8px] font-bold leading-tight border ${COMP_COLORS[match.competition] ?? "border-slate-500/40 bg-slate-500/15 text-slate-400"}`}>
        {match.competition}
      </span>

      <div className="glass-regular pointer-events-none absolute bottom-full left-1/2 z-50 mb-1.5 -translate-x-1/2 whitespace-nowrap rounded-[1rem] px-3 py-2 text-xs text-slate-200 opacity-0 shadow-xl shadow-black/40 transition-all duration-200 group-hover:opacity-100 group-hover:-translate-y-0.5">
        <span className="font-semibold text-white">{shortTeamName(match.home_team)}</span>
        <span className="mx-1.5 text-slate-500">vs</span>
        <span className="font-semibold text-white">{shortTeamName(match.away_team)}</span>
        {match.matchday ? <span className="ml-2 text-slate-500">J{match.matchday}</span> : null}
      </div>
    </button>
  );
}

/* ── MobileDayMatchCard (Elevated Glass Row) ── */
function MobileDayMatchCard({ match, onClick }: { match: CalendarItem; onClick: () => void }) {
  const isFinished = match.status === "FINISHED";
  const kickoff = new Date(match.kickoff_utc);
  const time = kickoff.toLocaleTimeString("es-ES", { hour: "2-digit", minute: "2-digit" });
  const dayLabel = mobileMatchDayLabel(kickoff, isFinished);
  const homeLogo = resolveTeamLogo(match.home_team, match.home_crest, match.competition);
  const awayLogo = resolveTeamLogo(match.away_team, match.away_crest, match.competition);

  return (
    <button
      type="button"
      onClick={onClick}
      className="surface-content relative overflow-hidden flex items-center gap-3 rounded-[1.2rem] p-3.5 pl-3 text-left transition-colors duration-200 active:scale-[0.99] hover:border-white/[0.14] hover:bg-white/[0.05]"
    >
      {/* Decorative left accent line */}
      <div className="absolute left-0 top-0 bottom-0 w-[4px] bg-gradient-to-b from-accent/60 to-accent/10" />
      
      {/* Time / Status (Left block) */}
      <div className="shrink-0 flex flex-col items-center justify-center min-w-[48px] pr-3 border-r border-white/[0.06]">
        {isFinished ? (
          <span className="text-[13px] font-bold text-white tracking-wider">{match.home_goals}-{match.away_goals}</span>
        ) : (
          <span className="text-[13px] font-bold text-slate-300">{time}</span>
        )}
        <span className="text-[9px] text-slate-500 uppercase mt-0.5 font-bold tracking-wider">{dayLabel}</span>
      </div>

      {/* Teams (Middle block, stacked) */}
      <div className="flex flex-col gap-1 min-w-0 flex-1 py-0 px-1">
        <div className="flex items-center gap-2">
          {homeLogo ? (
            <img src={homeLogo} alt="" className="h-4 w-4 shrink-0 object-contain drop-shadow-sm" />
          ) : (
            <span className="flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-white/10 text-[8px] font-bold">
              {match.home_team.charAt(0)}
            </span>
          )}
          <span className="text-[13px] font-semibold text-slate-200 truncate">{shortTeamName(match.home_team)}</span>
        </div>
        <div className="flex items-center gap-2">
          {awayLogo ? (
            <img src={awayLogo} alt="" className="h-4 w-4 shrink-0 object-contain drop-shadow-sm" />
          ) : (
            <span className="flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-white/10 text-[8px] font-bold">
              {match.away_team.charAt(0)}
            </span>
          )}
          <span className="text-[13px] font-semibold text-slate-200 truncate">{shortTeamName(match.away_team)}</span>
        </div>
      </div>

      {/* Right block: Competition / Chevron */}
      <div className="shrink-0 flex flex-col items-end gap-1.5 pl-2">
        <span className={`rounded-md px-1.5 py-0.5 text-[9px] font-bold tracking-wider ${COMP_COLORS[match.competition] ?? "bg-slate-500/15 text-slate-400"}`}>
          {match.competition}
        </span>
        <ChevronRightIcon size={14} className="text-slate-500 opacity-60" />
      </div>
    </button>
  );
}

export default function CalendarPage() {
  const { setBottomAccessory } = useMobileChrome();
  const [competition, setCompetition] = useState<CompetitionCode>("WC");
  const [current, setCurrent] = useState(() => startOfMonth(new Date()));
  const [mobileView, setMobileView] = useState<"day" | "grid">("day");
  const [viewingDay, setViewingDay] = useState(() => new Date());

  const scrollContainerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!scrollContainerRef.current) return;
    const activeBtn = scrollContainerRef.current.querySelector('[data-active="true"]');
    if (activeBtn) {
      activeBtn.scrollIntoView({ behavior: "smooth", block: "nearest", inline: "center" });
    }
  }, [viewingDay]);

  // Modal state
  const [selectedDay, setSelectedDay] = useState<{ date: string; matches: CalendarItem[] } | null>(null);
  const [selectedMatch, setSelectedMatch] = useState<CalendarItem | null>(null);

  const rangeFrom = startOfMonth(current);
  const rangeTo = endOfMonth(current);

  const query = useQuery({
    queryKey: ["calendar", competition, rangeFrom.toISOString(), rangeTo.toISOString()],
    queryFn: () => fetchCalendar({ competition, from: rangeFrom.toISOString(), to: rangeTo.toISOString() }),
    refetchInterval: 5 * 60 * 1000,
    placeholderData: keepPreviousData,
  });

  const { cells } = useMemo(() => {
    const year = current.getFullYear();
    const month = current.getMonth();
    const firstDay = new Date(year, month, 1);
    const lastDay = new Date(year, month + 1, 0);
    const startOffset = mondayIndex(firstDay);
    const daysInMonth = lastDay.getDate();
    const weeks = Math.ceil((startOffset + daysInMonth) / 7);
    const grid: (Date | null)[] = [];
    for (let i = 0; i < weeks * 7; i++) {
      const dayNum = i - startOffset + 1;
      grid.push(dayNum < 1 || dayNum > daysInMonth ? null : new Date(year, month, dayNum));
    }
    return { cells: grid };
  }, [current]);

  const matchesByDate = useMemo(() => {
    const map = new Map<string, CalendarItem[]>();
    for (const item of query.data?.items ?? []) {
      const d = new Date(item.kickoff_utc);
      const key = `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`;
      if (!map.has(key)) map.set(key, []);
      map.get(key)!.push(item);
    }
    return map;
  }, [query.data]);

  // Sorted list of dates that have matches (for day-view navigation)
  const datesWithMatches = useMemo(() => {
    const dates: Date[] = [];
    matchesByDate.forEach((_, keyStr) => {
      const [y, m, d] = keyStr.split("-").map(Number);
      dates.push(new Date(y, m, d));
    });
    dates.sort((a, b) => a.getTime() - b.getTime());
    return dates;
  }, [matchesByDate]);

  const today = new Date();
  const totalMatches = query.data?.items?.length ?? 0;

  // Day view helpers
  const viewingDayKey = `${viewingDay.getFullYear()}-${viewingDay.getMonth()}-${viewingDay.getDate()}`;
  const viewingDayMatches = matchesByDate.get(viewingDayKey) ?? [];
  const viewingDayIdx = datesWithMatches.findIndex((d) => isSameDay(d, viewingDay));
  const monthSummary = useMemo(() => {
    const items = query.data?.items ?? [];
    const now = Date.now();
    let finishedMatches = 0;
    let inWindowMatches = 0;
    let nextMatch: CalendarItem | null = null;

    for (const item of items) {
      if (item.status === "FINISHED") {
        finishedMatches += 1;
        continue;
      }

      const kickoffTime = new Date(item.kickoff_utc).getTime();
      if (kickoffTime <= now) {
        inWindowMatches += 1;
      } else if (!nextMatch || kickoffTime < new Date(nextMatch.kickoff_utc).getTime()) {
        nextMatch = item;
      }
    }

    const viewingFinishedMatches = viewingDayMatches.filter((item) => item.status === "FINISHED").length;
    const viewingUpcomingMatches = Math.max(viewingDayMatches.length - viewingFinishedMatches, 0);

    return {
      finishedMatches,
      inWindowMatches,
      upcomingMatches: Math.max(items.length - finishedMatches, 0),
      matchDays: datesWithMatches.length,
      nextMatch,
      viewingFinishedMatches,
      viewingUpcomingMatches,
    };
  }, [datesWithMatches.length, query.data, viewingDayMatches]);

  const goToPrevMatchDay = useCallback(() => {
    if (viewingDayIdx > 0) {
      setViewingDay(datesWithMatches[viewingDayIdx - 1]);
    }
  }, [viewingDayIdx, datesWithMatches]);

  const goToNextMatchDay = useCallback(() => {
    if (viewingDayIdx < datesWithMatches.length - 1) {
      setViewingDay(datesWithMatches[viewingDayIdx + 1]);
    }
  }, [viewingDayIdx, datesWithMatches]);

  const [hasSnapped, setHasSnapped] = useState(false);
  useEffect(() => {
    if (hasSnapped || datesWithMatches.length === 0) {
      return;
    }

    const now = Date.now();
    let closest = datesWithMatches[0];
    let closestDiff = Math.abs(now - closest.getTime());

    for (const date of datesWithMatches) {
      const diff = Math.abs(now - date.getTime());
      if (diff < closestDiff) {
        closest = date;
        closestDiff = diff;
      }
    }

    setViewingDay(closest);
    setHasSnapped(true);
  }, [datesWithMatches, hasSnapped]);

  function handleDayClick(date: Date, matches: CalendarItem[]) {
    if (matches.length === 0) return;
    setSelectedDay({ date: date.toISOString(), matches });
  }

  function handleMatchClick(match: CalendarItem) {
    setSelectedMatch(match);
  }

  function handleDayMatchSelect(match: CalendarItem) {
    setSelectedDay(null);
    setSelectedMatch(match);
  }

  const mobileAccessory = useMemo(
    () => (
      <CalendarMobileAccessory
        competition={competition}
        setCompetition={setCompetition}
        current={current}
        setCurrent={setCurrent}
        setHasSnapped={setHasSnapped}
      />
    ),
    [competition, current, mobileView, setHasSnapped],
  );

  useEffect(() => {
    setBottomAccessory(mobileAccessory);
  }, [mobileAccessory, setBottomAccessory]);

  const calendarTransitionKey = `${competition}-${current.getFullYear()}-${current.getMonth()}-${mobileView}`;
  const monthProgressPct = totalMatches > 0
    ? Math.round((monthSummary.finishedMatches / totalMatches) * 100)
    : 0;

  return (
    <section>
      <div className="mb-4 md:mb-6 md:flex md:flex-wrap md:items-center md:justify-between md:gap-4">
        <div className="mb-3 md:mb-0">
          <h1 className="text-2xl font-semibold tracking-[-0.03em] drop-shadow-sm md:text-xl md:drop-shadow-none xl:text-2xl">
            <span className="text-gradient-accent">Calendario</span>
          </h1>
          <p className="mt-0.5 text-sm text-slate-500">{totalMatches} partidos este mes</p>
        </div>

        {/* Controles: Top Right Desktop */}
        <div
          className="toolbar-shell hidden items-center gap-3 overflow-x-auto px-3 py-3 scrollbar-none md:flex md:justify-end"
          data-testid="calendar-desktop-toolbar"
        >
          <div className="desktop-rail min-w-max">
            <div className="desktop-rail-group shrink-0" data-testid="calendar-desktop-competition-group">
              {COMPETITIONS.map((c) => {
                const isActive = competition === c.code;
                return (
                  <button
                    key={c.code}
                    type="button"
                    onClick={() => { setCompetition(c.code); setHasSnapped(false); }}
                    className="desktop-rail-segment min-w-[3.5rem] shrink-0"
                    data-active={isActive}
                  >
                    {isActive ? <LiquidActivePill layoutId="calendar-desktop-competition-pill" /> : null}
                    {COMP_LOGO_MAP[c.code] ? (
                      <img src={COMP_LOGO_MAP[c.code]} alt={c.label} className={`h-5 w-5 object-contain opacity-90 ${c.code === "WC" ? "" : "brightness-0 invert"}`} />
                    ) : null}
                    <span>{c.label}</span>
                  </button>
                );
              })}
            </div>

            <span className="desktop-rail-divider ml-auto" aria-hidden="true" />

            <div className="desktop-rail-group shrink-0" data-testid="calendar-desktop-month-nav">
              <button
                type="button"
                onClick={() => { setCurrent((p) => new Date(p.getFullYear(), p.getMonth() - 1, 1)); setHasSnapped(false); }}
                className="desktop-rail-segment w-[2.6rem] shrink-0 px-0 text-slate-400"
                aria-label="Mes anterior"
              >
                <ChevronLeftIcon size={16} />
              </button>
              <div className="desktop-rail-month">
                <span>{MONTH_NAMES[current.getMonth()]}</span>
                <span className="ml-1.5 text-text-secondary">{current.getFullYear()}</span>
              </div>
              <button
                type="button"
                onClick={() => { setCurrent((p) => new Date(p.getFullYear(), p.getMonth() + 1, 1)); setHasSnapped(false); }}
                className="desktop-rail-segment w-[2.6rem] shrink-0 px-0 text-slate-400"
                aria-label="Mes siguiente"
              >
                <ChevronRightIcon size={16} />
              </button>
            </div>
          </div>
        </div>
      </div>

      <LiquidContentTransition transitionKey={calendarTransitionKey}>
      {query.isLoading && !query.isFetching ? (
        <div className="flex justify-center py-20">
          <Badge variant="neutral" dot pulse>Cargando calendario...</Badge>
        </div>
      ) : null}

      {!query.isError && totalMatches > 0 ? (
        <div
          className={`mb-4 md:mb-6 transition-opacity duration-300 ${query.isFetching ? "opacity-60" : "opacity-100"}`}
          data-testid="calendar-summary-strip"
        >
          <div className="grid gap-3 lg:grid-cols-[minmax(0,1.05fr)_minmax(0,1fr)]">
            {/* ── Zona A: resumen del mes ── */}
            <div className="surface-content flex flex-col rounded-[1.4rem] border border-border-subtle/25 p-4 md:p-5">
              <div className="flex items-start justify-between gap-3">
                <div className="flex min-w-0 items-center gap-2.5">
                  <span className={`flex h-10 w-10 shrink-0 items-center justify-center overflow-hidden rounded-[0.9rem] border text-[12px] font-black ${COMP_COLORS[competition] ?? "border-slate-500/40 bg-slate-500/15 text-slate-300"}`}>
                    {COMP_LOGO_MAP[competition] ? (
                      <img src={COMP_LOGO_MAP[competition]} alt={competition} className={`h-6 w-6 object-contain ${competition === "WC" ? "" : "brightness-0 invert"}`} />
                    ) : (
                      <span>{competition}</span>
                    )}
                  </span>
                  <div className="min-w-0">
                    <p className="truncate text-sm font-bold text-white">{COMPETITION_NAMES[competition] ?? competition}</p>
                    <p className="text-xs text-slate-500">{MONTH_NAMES[current.getMonth()]} {current.getFullYear()}</p>
                  </div>
                </div>
                <div className="shrink-0 text-right">
                  <p className="stat-value text-2xl font-black leading-none tracking-tight text-white">{totalMatches}</p>
                  <p className="mt-1 text-[10px] uppercase tracking-[0.14em] text-slate-500">partidos</p>
                </div>
              </div>

              {/* Progreso del mes: cerrados / total */}
              <div className="mt-4">
                <div className="mb-1.5 flex items-center justify-between text-xs">
                  <span className="font-semibold text-slate-300">{monthSummary.finishedMatches} cerrados</span>
                  <span className="tabular-nums text-slate-500">{monthProgressPct}%</span>
                </div>
                <div className="h-2 w-full overflow-hidden rounded-full bg-white/[0.06]">
                  <div
                    className="h-full rounded-full bg-accent transition-[width] duration-500 ease-out"
                    style={{ width: `${monthProgressPct}%` }}
                  />
                </div>
              </div>

              {/* Micro-stats del mes */}
              <div className="mt-4 grid grid-cols-3 gap-2">
                <CalendarPulseStat label="Jornadas" value={String(monthSummary.matchDays)} />
                <CalendarPulseStat label="Por resolver" value={String(monthSummary.upcomingMatches)} accent={monthSummary.upcomingMatches > 0} />
                <CalendarPulseStat label="En ventana" value={String(monthSummary.inWindowMatches)} accent={monthSummary.inWindowMatches > 0} />
              </div>

              {/* Próximo partido del mes */}
              <div className="mt-4 flex items-center gap-2 border-t border-white/[0.06] pt-3">
                <span className="shrink-0 text-[10px] font-semibold uppercase tracking-[0.16em] text-slate-500">Próximo</span>
                {monthSummary.nextMatch ? (
                  <div className="flex min-w-0 flex-1 items-center justify-between gap-2">
                    <span className="truncate text-sm font-semibold text-slate-200">
                      {shortTeamName(monthSummary.nextMatch.home_team)} vs {shortTeamName(monthSummary.nextMatch.away_team)}
                    </span>
                    <span className="shrink-0 text-xs text-slate-500">
                      {new Date(monthSummary.nextMatch.kickoff_utc).toLocaleDateString("es-ES", { day: "numeric", month: "short" })}
                      {" · "}
                      {new Date(monthSummary.nextMatch.kickoff_utc).toLocaleTimeString("es-ES", { hour: "2-digit", minute: "2-digit" })}
                    </span>
                  </div>
                ) : (
                  <span className="truncate text-xs text-slate-500">Sin próximos pendientes este mes</span>
                )}
              </div>
            </div>

            {/* ── Zona B: day pulse ── */}
            <div className="surface-content flex flex-col rounded-[1.4rem] border border-border-subtle/25 p-4 md:p-5">
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-slate-500">Day pulse</p>
                  <h2 className="mt-1 truncate text-base font-black capitalize text-white">
                    {WEEKDAY_NAMES[viewingDay.getDay()]}, {viewingDay.getDate()} {MONTH_NAMES[viewingDay.getMonth()]}
                  </h2>
                </div>
                <Badge
                  variant={
                    viewingDayMatches.length === 0
                      ? "neutral"
                      : monthSummary.viewingUpcomingMatches > 0
                        ? "success"
                        : "info"
                  }
                  dot
                  pulse={monthSummary.viewingUpcomingMatches > 0}
                >
                  {viewingDayMatches.length === 0
                    ? "Quiet"
                    : monthSummary.viewingUpcomingMatches > 0
                      ? "Actionable"
                      : "Closed"}
                </Badge>
              </div>

              <p className="mt-2 text-xs text-slate-400">
                {viewingDayMatches.length > 0
                  ? "Vista rápida del día seleccionado para decidir si toca seguimiento o cierre."
                  : "Selecciona un día con partidos para seguir el pulso de esa ventana."}
              </p>

              <div className="mt-auto pt-4">
                <div className="grid grid-cols-3 gap-2">
                  <CalendarPulseStat label="Partidos" value={String(viewingDayMatches.length)} />
                  <CalendarPulseStat label="Pendientes" value={String(monthSummary.viewingUpcomingMatches)} accent={monthSummary.viewingUpcomingMatches > 0} />
                  <CalendarPulseStat label="Finalizados" value={String(monthSummary.viewingFinishedMatches)} />
                </div>

                <div className="mt-4 flex items-center gap-2 border-t border-white/[0.06] pt-3">
                  <span className="shrink-0 text-[10px] font-semibold uppercase tracking-[0.16em] text-slate-500">Foco</span>
                  <span className="truncate text-xs text-slate-500">
                    {viewingDayMatches.length > 0
                      ? `${viewingDayMatches.length} partido${viewingDayMatches.length !== 1 ? "s" : ""} · toca otro día para cambiar el foco`
                      : "Sin partidos en el día seleccionado"}
                  </span>
                </div>
              </div>
            </div>
          </div>
        </div>
      ) : null}

      {query.isLoading ? <SkeletonCalendar /> : null}

      {query.isError ? (
        <QueryError error={query.error} fallbackMessage="No se pudo cargar el calendario." />
      ) : null}

      {!query.isLoading && !query.isError ? (
        <>
          {totalMatches === 0 ? (
            <EmptyState
              icon={<CalendarIcon size={40} />}
              title="Sin partidos este mes"
              description="Cambia de competición o navega a otro mes."
            />
          ) : (
            <>
              {/* ── MOBILE DAY VIEW ─────────────────── */}
              <div className="mb-3 md:hidden">
                <div className="segmented-shell w-full">
                  <button
                    type="button"
                    onClick={() => setMobileView("day")}
                    className="segmented-pill flex-1"
                    data-active={mobileView === "day"}
                    aria-label="Vista día"
                  >
                    {mobileView === "day" ? <LiquidActivePill layoutId="calendar-mobile-view-pill" /> : null}
                    <ListIcon size={15} />
                    Día
                  </button>
                  <button
                    type="button"
                    onClick={() => setMobileView("grid")}
                    className="segmented-pill flex-1"
                    data-active={mobileView === "grid"}
                    aria-label="Vista cuadrícula"
                  >
                    {mobileView === "grid" ? <LiquidActivePill layoutId="calendar-mobile-view-pill" /> : null}
                    <GridIcon size={15} />
                    Mes
                  </button>
                </div>
              </div>

              {mobileView === "day" ? (
                <div className="md:hidden">
                  <Card variant="default" padding="sm" className="mb-3">
                    <div className="flex items-start justify-between gap-3">
                      <div>
                        <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-slate-500">Focus day</p>
                        <p className="mt-1 text-sm font-bold capitalize text-white">
                          {WEEKDAY_NAMES[viewingDay.getDay()]}, {viewingDay.getDate()} de {MONTH_NAMES[viewingDay.getMonth()]}
                        </p>
                        <p className="mt-1 text-xs text-slate-400">
                          {viewingDayMatches.length > 0
                            ? `${monthSummary.viewingUpcomingMatches} pendientes y ${monthSummary.viewingFinishedMatches} cerrados`
                            : "Sin partidos en el día seleccionado"}
                        </p>
                      </div>
                      <Badge
                        variant={viewingDayMatches.length > 0 ? "success" : "neutral"}
                        dot
                        pulse={monthSummary.viewingUpcomingMatches > 0}
                      >
                        {viewingDayMatches.length > 0 ? `${viewingDayMatches.length} on deck` : "Empty"}
                      </Badge>
                    </div>
                  </Card>

                  {/* Day navigation */}
                  <div className="mb-3 flex items-center justify-between gap-2">
                    <button
                      type="button"
                      onClick={goToPrevMatchDay}
                      disabled={viewingDayIdx <= 0}
                      className="rounded-xl border border-white/[0.08] p-2 text-slate-400 transition-all duration-200 hover:bg-white/[0.05] hover:text-white disabled:opacity-30 disabled:pointer-events-none"
                    >
                      <ChevronLeftIcon size={16} />
                    </button>
                    <div className="text-center">
                      <p className="text-sm font-bold capitalize">
                        {WEEKDAY_NAMES[viewingDay.getDay()]}, {viewingDay.getDate()}
                      </p>
                      <p className="text-xs text-slate-500">
                        {viewingDayMatches.length} partido{viewingDayMatches.length !== 1 ? "s" : ""}
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={goToNextMatchDay}
                      disabled={viewingDayIdx >= datesWithMatches.length - 1}
                      className="rounded-xl border border-white/[0.08] p-2 text-slate-400 transition-all duration-200 hover:bg-white/[0.05] hover:text-white disabled:opacity-30 disabled:pointer-events-none"
                    >
                      <ChevronRightIcon size={16} />
                    </button>
                  </div>

                  {/* Day pill strip (Redesigned as Vertical Cards) */}
                  <div 
                    ref={scrollContainerRef}
                    className="mb-4 flex gap-2.5 overflow-x-auto pb-2 scrollbar-none snap-x snap-mandatory px-4 -mx-4"
                  >
                    {datesWithMatches.map((d) => {
                      const active = isSameDay(d, viewingDay);
                      const isT = isSameDay(d, today);
                      const wkDay = WEEKDAY_NAMES[d.getDay()].substring(0, 3);
                      
                      return (
                        <button
                          key={d.getTime()}
                          type="button"
                          data-active={active}
                          onClick={() => setViewingDay(d)}
                          className={`shrink-0 snap-center flex flex-col items-center justify-center w-14 h-16 rounded-2xl transition-all duration-300 ${active
                              ? "bg-accent/[0.12] border-accent/40 shadow-[0_0_15px_rgba(34,197,94,0.15)] ring-1 ring-inset ring-accent/20"
                              : isT
                                ? "bg-white/[0.08] border-white/20"
                                : "bg-black/20 border-white/[0.06] hover:bg-white/[0.04]"
                            } border backdrop-blur-sm`}
                        >
                          <span className={`text-[10px] font-medium uppercase tracking-wider mb-0.5 ${active ? "text-accent" : "text-slate-500"}`}>{wkDay}</span>
                          <span className={`text-base font-bold ${active ? "text-white" : "text-slate-300"}`}>{d.getDate()}</span>
                          <div className={`mt-1 h-1 w-1 rounded-full ${active ? "bg-accent shadow-[0_0_5px_rgba(34,197,94,0.8)]" : "bg-white/20"}`} />
                        </button>
                      );
                    })}
                  </div>

                  {/* Match cards */}
                  {viewingDayMatches.length === 0 ? (
            <div className="surface-content rounded-[1.2rem] p-6 text-center">
                      <p className="text-sm text-slate-400">Sin partidos este día</p>
                    </div>
                  ) : (
                    <div className="flex flex-col gap-2">
                      {viewingDayMatches.map((match) => (
                        <MobileDayMatchCard
                          key={match.match_id}
                          match={match}
                          onClick={() => handleMatchClick(match)}
                        />
                      ))}
                    </div>
                  )}
                </div>
              ) : null}

              {/* ── MOBILE GRID VIEW ─────────────────── */}
              {mobileView === "grid" ? (
                 <div className="surface-content overflow-hidden rounded-[2rem] md:hidden">
                  <div className="grid grid-cols-7 border-b border-white/[0.08] bg-black/20">
                    {DAY_LABELS.map((label) => (
                      <div key={label} className="px-1 py-2 text-center text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                        {label.charAt(0)}
                      </div>
                    ))}
                  </div>
                  <div className="grid grid-cols-7">
                    {cells.map((date, idx) => {
                      if (!date) {
                        return <div key={`blank-${idx}`} className="min-h-[44px] border-b border-r border-white/[0.04] bg-black/10" />;
                      }
                      const key = `${date.getFullYear()}-${date.getMonth()}-${date.getDate()}`;
                      const matches = matchesByDate.get(key) ?? [];
                      const isToday = isSameDay(date, today);
                      const hasMatches = matches.length > 0;

                      return (
                        <button
                          key={key}
                          type="button"
                          onClick={() => {
                            if (hasMatches) {
                              setViewingDay(date);
                              setMobileView("day");
                            }
                          }}
                          className={`relative min-h-[44px] border-b border-r border-white/[0.04] p-1 text-center transition-colors ${isToday
                              ? "bg-accent/[0.06] ring-1 ring-inset ring-accent/25"
                              : hasMatches
                                ? "bg-white/[0.015] active:bg-white/[0.06]"
                                : ""
                            }`}
                        >
                          <span className={`inline-flex h-5 w-5 items-center justify-center rounded-full text-[10px] font-bold ${isToday ? "bg-accent text-black" : hasMatches ? "text-white" : "text-slate-500"}`}>
                            {date.getDate()}
                          </span>
                          {hasMatches ? (
                            <p className="mt-0.5 text-[9px] font-medium text-accent">{matches.length}</p>
                          ) : null}
                        </button>
                      );
                    })}
                  </div>
                </div>
              ) : null}

              {/* ── DESKTOP GRID ─────────────────── */}
              <div className="surface-content hidden overflow-hidden rounded-[2rem] md:block">
                <div className="grid grid-cols-7 border-b border-white/[0.08] bg-black/20">
                  {DAY_LABELS.map((label) => (
                    <div key={label} className="px-2 py-2.5 text-center text-xs font-semibold uppercase tracking-wider text-slate-500">
                      {label}
                    </div>
                  ))}
                </div>

                <div className="grid grid-cols-7">
                  {cells.map((date, idx) => {
                    if (!date) {
                      return <div key={`blank-${idx}`} className="min-h-[100px] border-b border-r border-white/[0.04] bg-black/10" />;
                    }

                    const key = `${date.getFullYear()}-${date.getMonth()}-${date.getDate()}`;
                    const matches = matchesByDate.get(key) ?? [];
                    const isToday = isSameDay(date, today);
                    const hasMatches = matches.length > 0;

                    return (
                      <div
                        key={key}
                        role={hasMatches ? "button" : undefined}
                        tabIndex={hasMatches ? 0 : undefined}
                        onClick={() => handleDayClick(date, matches)}
                        onKeyDown={(e) => {
                          if (hasMatches && (e.key === "Enter" || e.key === " ")) {
                            e.preventDefault();
                            handleDayClick(date, matches);
                          }
                        }}
                        className={`relative min-h-[100px] border-b border-r border-white/[0.04] p-1.5 transition-colors ${hasMatches ? "cursor-pointer" : ""
                          } ${isToday
                            ? "bg-accent/[0.06] ring-1 ring-inset ring-accent/25"
                            : hasMatches
                              ? "bg-white/[0.015] hover:bg-white/[0.04]"
                              : "hover:bg-white/[0.02]"
                          }`}
                      >
                        <span className={`inline-flex h-6 w-6 items-center justify-center rounded-full text-xs font-bold ${isToday ? "bg-accent text-black" : "text-slate-400"}`}>
                          {date.getDate()}
                        </span>
                        <div className="mt-1 flex flex-col gap-1">
                          {matches.slice(0, 3).map((match) => (
                            <MatchCell key={match.match_id} match={match} onClick={() => handleMatchClick(match)} />
                          ))}
                          {matches.length > 3 ? (
                            <button
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation();
                                handleDayClick(date, matches);
                              }}
                              className="pl-1 text-[11px] text-slate-500 hover:text-accent transition-colors text-left"
                            >
                              +{matches.length - 3} más
                            </button>
                          ) : null}
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>

              <div className="mt-3 flex flex-wrap items-center gap-3 text-[10px] text-slate-500 md:mt-4 md:gap-4 md:text-xs">
                <span className="flex items-center gap-1.5">
                  <span className="inline-block h-2 w-2 rounded-full bg-accent md:h-2.5 md:w-2.5" />
                  Hoy
                </span>
                {Object.entries(COMP_COLORS).map(([code, cls]) => (
                  <span key={code} className="flex items-center gap-1">
                    <span className={`inline-block rounded border px-1 text-[8px] font-bold leading-tight md:text-[9px] ${cls}`}>
                      {code}
                    </span>
                    <span className="hidden sm:inline">
                      {code === "PD" ? "LaLiga" : code === "CL" ? "Champions" : code === "EPL" ? "Premier" : code === "WC" ? "Mundial" : code}
                    </span>
                  </span>
                ))}
              </div>
            </>
          )}
        </>
      ) : null}
      </LiquidContentTransition>

      {/* Modals */}
      <DayModal
        open={selectedDay !== null}
        onClose={() => setSelectedDay(null)}
        date={selectedDay?.date ?? new Date().toISOString()}
        matches={selectedDay?.matches ?? []}
        onSelectMatch={handleDayMatchSelect}
      />
      <MatchDetailModal
        open={selectedMatch !== null}
        onClose={() => setSelectedMatch(null)}
        match={selectedMatch}
      />
    </section>
  );
}

function CalendarPulseStat({
  label,
  value,
  accent = false,
}: {
  label: string;
  value: string;
  accent?: boolean;
}) {
  return (
    <div className="rounded-[0.9rem] border border-white/[0.06] bg-black/20 px-3 py-2 text-center">
      <p className={`text-base font-black ${accent ? "text-accent" : "text-white"} stat-value`}>{value}</p>
      <p className="text-[9px] uppercase tracking-[0.14em] text-slate-500">{label}</p>
    </div>
  );
}
