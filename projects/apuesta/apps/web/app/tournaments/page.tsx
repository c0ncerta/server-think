"use client";

import type { CSSProperties, PointerEvent, ReactNode, WheelEvent } from "react";
import { useEffect, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { AnimatePresence, motion } from "framer-motion";

import type { CompetitionCode, TournamentStandingGroup, TournamentStandingTeam } from "@shared/types";
import { fetchTournamentOverview } from "@/lib/api";
import { resolveTeamLogo } from "@/lib/team-logos";
import { QueryError } from "@/components/ui/QueryError";
import { Skeleton } from "@/components/ui/Skeleton";
import { TournamentIcon } from "@/components/icons";

type TournamentTheme = {
  code: CompetitionCode;
  label: string;
  description: string;
  logoSrc: string;
  accent: string;
  accentSoft: string;
  accentDeep: string;
};

const ACTIVE_TOURNAMENT: TournamentTheme = {
  code: "WC",
  label: "Mundial 2026",
  description: "Grupos, clasificación y resultados del torneo sin mezclarlo con apuestas.",
  logoSrc: "/logos/fifa-world-cup-2026.svg",
  accent: "255 196 64",
  accentSoft: "255 196 64 / 0.14",
  accentDeep: "94 57 5",
};

type TournamentView = "groups" | "thirds" | "bracket";

const TOURNAMENT_VIEWS: Array<{ id: TournamentView; label: string }> = [
  { id: "groups", label: "Grupos" },
  { id: "thirds", label: "Terceros" },
  { id: "bracket", label: "Cuadro" },
];

const BRACKET_BASE_WIDTH = 1566;
const BRACKET_BASE_HEIGHT = 1220;
const BRACKET_MIN_ZOOM = 0.4;
const BRACKET_MAX_ZOOM = 1.55;
const DEFAULT_BRACKET_ZOOM = 1;
const BRACKET_GRID_COLUMNS = "170px 150px 138px 128px 218px 128px 138px 150px 170px";
const BRACKET_GRID_ROWS = "28px repeat(8, 130px)";

type BracketRound = {
  label: string;
  matches: Array<{ id: string; left: string; right: string; meta?: string }>;
};

type BracketSide = {
  label: string;
  rounds: BracketRound[];
};

const BRACKET_ROW_PLACEMENTS = [
  Array.from({ length: 8 }, (_, index) => ({ row: index + 1, span: 1 })),
  [
    { row: 1, span: 2 },
    { row: 3, span: 2 },
    { row: 5, span: 2 },
    { row: 7, span: 2 },
  ],
  [
    { row: 2, span: 2 },
    { row: 6, span: 2 },
  ],
  [{ row: 3, span: 4 }],
] as const;

const BRACKET_SIDES: BracketSide[] = [
  {
    label: "Lado A",
    rounds: [
      {
        label: "R32",
        matches: [
          { id: "M74", left: "1E", right: "3ro A/B/C/D/F" },
          { id: "M77", left: "1I", right: "3ro C/D/F/G/H" },
          { id: "M73", left: "2A", right: "2B" },
          { id: "M75", left: "1F", right: "2C" },
          { id: "M83", left: "1H", right: "2J" },
          { id: "M84", left: "2K", right: "2L" },
          { id: "M81", left: "1G", right: "3ro A/E/H/I/J" },
          { id: "M82", left: "1D", right: "3ro B/E/F/I/J" },
        ],
      },
      {
        label: "Octavos",
        matches: [
          { id: "M89", left: "G74", right: "G77" },
          { id: "M90", left: "G73", right: "G75" },
          { id: "M93", left: "G83", right: "G84" },
          { id: "M94", left: "G81", right: "G82" },
        ],
      },
      {
        label: "Cuartos",
        matches: [
          { id: "M97", left: "G89", right: "G90" },
          { id: "M98", left: "G93", right: "G94" },
        ],
      },
      {
        label: "Semi",
        matches: [
          { id: "M101", left: "G97", right: "G98" },
        ],
      },
    ],
  },
  {
    label: "Lado B",
    rounds: [
      {
        label: "R32",
        matches: [
          { id: "M76", left: "1C", right: "2F" },
          { id: "M78", left: "2E", right: "2I" },
          { id: "M79", left: "1A", right: "3ro C/E/F/H/I" },
          { id: "M80", left: "1L", right: "3ro E/H/I/J/K" },
          { id: "M86", left: "2D", right: "2G" },
          { id: "M88", left: "1K", right: "3ro D/E/I/J/L" },
          { id: "M85", left: "1B", right: "3ro E/F/G/I/J" },
          { id: "M87", left: "1J", right: "2H" },
        ],
      },
      {
        label: "Octavos",
        matches: [
          { id: "M91", left: "G76", right: "G78" },
          { id: "M92", left: "G79", right: "G80" },
          { id: "M95", left: "G86", right: "G88" },
          { id: "M96", left: "G85", right: "G87" },
        ],
      },
      {
        label: "Cuartos",
        matches: [
          { id: "M99", left: "G91", right: "G92" },
          { id: "M100", left: "G95", right: "G96" },
        ],
      },
      {
        label: "Semi",
        matches: [
          { id: "M102", left: "G99", right: "G100" },
        ],
      },
    ],
  },
];

type BracketRoundKey = "map" | "r32" | "octavos" | "cuartos" | "semis" | "final";

const BRACKET_ROUND_FILTERS: Array<{ key: BracketRoundKey; label: string }> = [
  { key: "map", label: "Mapa" },
  { key: "r32", label: "R32" },
  { key: "octavos", label: "Octavos" },
  { key: "cuartos", label: "Cuartos" },
  { key: "semis", label: "Semis" },
  { key: "final", label: "Final" },
];

// Side-round index (in BRACKET_SIDES[].rounds) → focus key.
const BRACKET_ROUND_KEY_BY_INDEX: BracketRoundKey[] = ["r32", "octavos", "cuartos", "semis"];

// Depth from the outer edge toward the final. This is a *mirrored* bracket
// (final in the centre, every round on BOTH sides), so a round is two columns
// flanking the centre. Focusing a round keeps it AND everything deeper (the
// path to the final) and hides only the outer rings — otherwise focusing e.g.
// R32 would leave the centre empty with capsules clinging to both edges.
const BRACKET_ROUND_DEPTH: Record<BracketRoundKey, number> = {
  map: -1,
  r32: 0,
  octavos: 1,
  cuartos: 2,
  semis: 3,
  final: 4,
};

// Base-coord width the viewport fits when a round is focused. Outer rounds
// span more width (so less zoom), inner rounds less (more zoom). The bracket
// is symmetric, so every focus stays horizontally centred — the viewport just
// re-fits + re-centres and the rest of the rounds fade out.
const BRACKET_FOCUS_WIDTH: Record<BracketRoundKey, number> = {
  map: BRACKET_BASE_WIDTH,
  r32: BRACKET_BASE_WIDTH,
  octavos: 1226,
  cuartos: 894,
  semis: 606,
  final: 418,
};

type ResolvedSlot = { name: string; crest: string | null } | null;

// Trailing group letter (A–L) from a standings label: "Group E" / "Grupo E" / "E" → "E".
function bracketGroupLetter(label: string): string | null {
  const match = /([A-L])\s*$/i.exec(label.trim());
  return match ? match[1].toUpperCase() : null;
}

// All distinct best-third slot labels in the bracket ("3ro A/B/C/D/F", …).
function bracketThirdSlotLabels(): string[] {
  const labels = new Set<string>();
  for (const side of BRACKET_SIDES) {
    for (const round of side.rounds) {
      for (const match of round.matches) {
        for (const label of [match.left, match.right]) {
          if (/^3ro\s/i.test(label)) labels.add(label);
        }
      }
    }
  }
  return [...labels];
}

// Candidate group letters of a best-third slot: "3ro A/B/C/D/F" → [A,B,C,D,F].
function bracketThirdCandidates(label: string): string[] {
  return (label.replace(/^3ro\s*/i, "").match(/[A-L]/gi) ?? []).map((letter) => letter.toUpperCase());
}

// Assign each best-third slot to a group — ONLY when it's provably correct.
// Needs every group finished (to rank all 12 thirds and pick the top 8). Each
// slot can only take a third from its candidate groups, so it's a constrained
// perfect matching; we resolve it only when that matching is UNIQUE. If the
// qualifying combination allows several valid matchings, FIFA's official
// combination table decides which — we can't deduce that, so we leave those
// slots as placeholders instead of guessing a wrong fixture.
function resolveBestThirds(
  groups: TournamentStandingGroup[],
  completedByLetter: Map<string, TournamentStandingTeam[]>,
): Map<string, string> {
  const empty = new Map<string, string>();
  const letters = groups.map((g) => bracketGroupLetter(g.group)).filter((l): l is string => Boolean(l));
  if (letters.length === 0 || !letters.every((letter) => completedByLetter.has(letter))) return empty;

  const thirds: Array<{ letter: string; team: TournamentStandingTeam }> = [];
  for (const [letter, teams] of completedByLetter) {
    const third = teams.find((team) => team.position === 3) ?? teams[2];
    if (third) thirds.push({ letter, team: third });
  }
  if (thirds.length < 8) return empty;

  thirds.sort(
    (a, b) =>
      b.team.points - a.team.points ||
      b.team.goal_difference - a.team.goal_difference ||
      b.team.goals_for - a.team.goals_for ||
      a.letter.localeCompare(b.letter),
  );
  const cut = thirds[7].team;
  const next = thirds[8]?.team;
  if (next && cut.points === next.points && cut.goal_difference === next.goal_difference && cut.goals_for === next.goals_for) {
    return empty; // tie across the 8/9 cutoff — qualifiers ambiguous
  }
  const qualifying = new Set(thirds.slice(0, 8).map((entry) => entry.letter));

  const slots = bracketThirdSlotLabels().map((label) => ({
    label,
    candidates: bracketThirdCandidates(label).filter((letter) => qualifying.has(letter)),
  }));
  if (slots.length !== 8) return empty;

  let solutions = 0;
  let firstAssignment: string[] = [];
  const used = new Set<string>();
  const current: string[] = [];
  const search = (index: number): void => {
    if (solutions >= 2) return;
    if (index === slots.length) {
      solutions += 1;
      if (solutions === 1) firstAssignment = [...current];
      return;
    }
    for (const letter of slots[index].candidates) {
      if (used.has(letter)) continue;
      used.add(letter);
      current.push(letter);
      search(index + 1);
      current.pop();
      used.delete(letter);
    }
  };
  search(0);
  if (solutions !== 1) return empty; // not unique → needs the official FIFA table

  const assignment = new Map<string, string>();
  slots.forEach((slot, index) => assignment.set(slot.label, firstAssignment[index]));
  return assignment;
}

// Resolve a bracket placeholder to the actual qualified team. "1E"/"2A" use the
// finished group's standings (never a provisional leader). "3ro …" uses the
// unique best-third assignment above. Match-winner/loser slots ("G##", "P##")
// stay as placeholders until those knockout results exist. Everything fills in
// automatically as the worker syncs new results.
function buildBracketResolver(groups: TournamentStandingGroup[]): (label: string) => ResolvedSlot {
  const completedByLetter = new Map<string, TournamentStandingTeam[]>();
  for (const group of groups) {
    const letter = bracketGroupLetter(group.group);
    if (!letter || group.teams.length === 0) continue;
    const gamesPerTeam = group.teams.length - 1;
    const complete = group.teams.every((team) => team.played >= gamesPerTeam);
    if (complete) {
      completedByLetter.set(letter, [...group.teams].sort((a, b) => a.position - b.position));
    }
  }
  const thirdAssignment = resolveBestThirds(groups, completedByLetter);

  const teamSlot = (letter: string | undefined, position: number): ResolvedSlot => {
    if (!letter) return null;
    const teams = completedByLetter.get(letter);
    const team = teams?.find((entry) => entry.position === position) ?? teams?.[position - 1];
    return team ? { name: team.team, crest: team.crest } : null;
  };

  return (label: string): ResolvedSlot => {
    const trimmed = label.trim();
    const slot = /^([12])([A-L])$/.exec(trimmed);
    if (slot) return teamSlot(slot[2].toUpperCase(), Number(slot[1]));
    if (/^3ro\s/i.test(trimmed)) return teamSlot(thirdAssignment.get(trimmed), 3);
    return null;
  };
}

function themeStyle(theme: TournamentTheme): CSSProperties {
  return {
    "--tournament-accent": theme.accent,
    "--tournament-accent-soft": theme.accentSoft,
    "--tournament-accent-deep": theme.accentDeep,
  } as CSSProperties;
}

function groupShortLabel(group: string): string {
  return group.replace(/^Group\s+/i, "");
}

function TournamentMark({ theme }: { theme: TournamentTheme }) {
  return (
    <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-[1rem] border border-white/12 bg-black/20 p-1.5 shadow-[inset_0_1px_0_rgba(255,255,255,0.12)] sm:h-14 sm:w-14">
      <img src={theme.logoSrc} alt="" className="h-full w-full object-contain" />
    </div>
  );
}

function StandingsSkeleton() {
  return (
    <div className="grid gap-3 lg:grid-cols-2">
      {Array.from({ length: 4 }).map((_, index) => (
        <div key={index} className="rounded-[1.15rem] border border-white/10 bg-black/20 p-4">
          <Skeleton className="h-5 w-24" />
          <div className="mt-4 space-y-2">
            {Array.from({ length: 4 }).map((__, row) => (
              <Skeleton key={row} className="h-9 w-full" />
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}

function GroupTable({ group }: { group: TournamentStandingGroup }) {
  const label = group.group.replace(/^Group /i, "Grupo ");

  return (
    <section className="surface-content overflow-hidden rounded-[1.15rem] border-[rgb(var(--tournament-accent)/0.12)]">
      <div className="flex items-center justify-between border-b border-[rgb(var(--tournament-accent)/0.10)] bg-[rgb(var(--tournament-accent)/0.025)] px-3 py-3 sm:px-4">
        <h2 className="text-sm font-black uppercase tracking-[0.16em] text-white">{label}</h2>
        <span className="rounded-full bg-[rgb(var(--tournament-accent)/0.14)] px-2.5 py-1 text-[10px] font-bold uppercase tracking-[0.14em] text-[rgb(var(--tournament-accent))]">
          Grupo
        </span>
      </div>

      <div>
        <table className="w-full table-fixed text-[11px] sm:text-xs">
          <colgroup>
            <col className="w-7" />
            <col />
            <col className="w-7" />
            <col className="w-7" />
            <col className="w-7" />
            <col className="w-7" />
            <col className="w-7" />
            <col className="w-7" />
            <col className="w-8" />
            <col className="w-9" />
          </colgroup>
          <thead className="text-[9px] uppercase tracking-[0.08em] text-text-dim sm:text-[10px]">
            <tr className="border-b border-[rgb(var(--tournament-accent)/0.08)]">
              <th className="px-2 py-2 text-left">#</th>
              <th className="px-1 py-2 text-left">Equipo</th>
              <th className="px-1 py-2 text-right">PJ</th>
              <th className="px-1 py-2 text-right">G</th>
              <th className="px-1 py-2 text-right">E</th>
              <th className="px-1 py-2 text-right">P</th>
              <th className="px-1 py-2 text-right">GF</th>
              <th className="px-1 py-2 text-right">GC</th>
              <th className="px-1 py-2 text-right">DG</th>
              <th className="px-2 py-2 text-right">Pts</th>
            </tr>
          </thead>
          <tbody>
            {group.teams.map((team) => {
              const direct = team.position > 0 && team.position <= 2;
              const thirdPlace = team.position === 3;
              const logoSrc = resolveTeamLogo(team.team, team.crest, ACTIVE_TOURNAMENT.code);
              return (
              <tr key={team.team} className="border-b border-[rgb(var(--tournament-accent)/0.055)] last:border-0">
                <td className={`border-l-2 px-2 py-2.5 font-mono text-[11px] text-text-muted ${
                  direct
                    ? "border-l-emerald-300/70"
                    : thirdPlace
                      ? "border-l-amber-300/60"
                      : "border-l-transparent"
                }`}>
                  {team.position || "-"}
                </td>
                <td className="px-1 py-2.5">
                  <div className="flex min-w-0 items-center gap-1.5 sm:gap-2">
                    {logoSrc ? (
                      <img src={logoSrc} alt="" className="h-4 w-4 shrink-0 object-contain sm:h-5 sm:w-5" loading="lazy" />
                    ) : (
                      <span className="flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-white/10 text-[8px] font-bold sm:h-5 sm:w-5 sm:text-[9px]">
                        {team.team.charAt(0)}
                      </span>
                    )}
                    <span className="truncate font-semibold text-text-primary">{team.team}</span>
                  </div>
                </td>
                <td className="px-1 py-2.5 text-right font-mono text-text-secondary">{team.played}</td>
                <td className="px-1 py-2.5 text-right font-mono text-text-secondary">{team.won}</td>
                <td className="px-1 py-2.5 text-right font-mono text-text-secondary">{team.drawn}</td>
                <td className="px-1 py-2.5 text-right font-mono text-text-secondary">{team.lost}</td>
                <td className="px-1 py-2.5 text-right font-mono text-text-secondary">{team.goals_for}</td>
                <td className="px-1 py-2.5 text-right font-mono text-text-secondary">{team.goals_against}</td>
                <td className="px-1 py-2.5 text-right font-mono text-text-secondary">{team.goal_difference > 0 ? "+" : ""}{team.goal_difference}</td>
                <td className="px-2 py-2.5 text-right font-mono font-black text-[rgb(var(--tournament-accent))]">{team.points}</td>
              </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function ViewSwitch({ view, onViewChange }: { view: TournamentView; onViewChange: (view: TournamentView) => void }) {
  return (
    <div className="relative grid w-full grid-cols-3 overflow-hidden rounded-[1.2rem] border border-white/[0.10] bg-white/[0.045] p-1 shadow-[inset_0_1px_0_rgba(255,255,255,0.12),0_18px_45px_rgba(0,0,0,0.18)] backdrop-blur-2xl sm:w-auto">
      <div className="pointer-events-none absolute inset-0 bg-[linear-gradient(135deg,rgba(255,255,255,0.16),transparent_36%,rgba(255,255,255,0.05)_68%,transparent)] opacity-70" />
      {TOURNAMENT_VIEWS.map((item) => {
        const active = view === item.id;
        return (
          <button
            key={item.id}
            type="button"
            onClick={() => onViewChange(item.id)}
            className={`relative flex min-w-0 items-center justify-center overflow-hidden rounded-[0.95rem] px-2 py-2 text-center text-xs font-black uppercase tracking-[0.12em] transition-colors sm:w-[7.15rem] ${
              active ? "text-[#181007]" : "text-text-secondary hover:text-text-primary"
            }`}
          >
            {active ? (
              <>
                <motion.span
                  layoutId="tournament-view-pill"
                  className="absolute inset-0 rounded-[0.95rem] border border-white/35 bg-[linear-gradient(135deg,rgba(255,255,255,0.62),rgb(var(--tournament-accent))_36%,rgba(255,255,255,0.22))] shadow-[inset_0_1px_0_rgba(255,255,255,0.75),inset_0_-10px_22px_rgba(120,68,0,0.18),0_10px_28px_rgba(255,196,64,0.22)]"
                  transition={{ type: "spring", stiffness: 300, damping: 26, mass: 0.72 }}
                />
                <motion.span
                  className="absolute inset-y-0 -left-8 w-12 rotate-12 bg-white/45 blur-md"
                  initial={{ x: -24, opacity: 0 }}
                  animate={{ x: 96, opacity: [0, 0.55, 0] }}
                  transition={{ duration: 0.7, ease: [0.22, 1, 0.36, 1] }}
                />
              </>
            ) : null}
            <span className="relative z-10">{item.label}</span>
          </button>
        );
      })}
    </div>
  );
}

function BracketPanViewport({
  children,
  onZoomChange,
  fitWidth,
}: {
  children: ReactNode;
  onZoomChange: (updater: (current: number) => number) => void;
  fitWidth: number;
}) {
  const viewportRef = useRef<HTMLDivElement>(null);
  const centeredRef = useRef(false);
  const dragRef = useRef({
    dragging: false,
    startX: 0,
    startY: 0,
    scrollLeft: 0,
    scrollTop: 0,
  });

  useEffect(() => {
    requestAnimationFrame(() => {
      const viewport = viewportRef.current;
      if (!viewport) return;
      // Fit `fitWidth` (the focused region, or the whole bracket) to the
      // available width, then re-centre. account for the p-6 padding ≈ 48px.
      const usableWidth = viewport.clientWidth - 48;
      const fitZoom = Math.max(
        BRACKET_MIN_ZOOM,
        Math.min(BRACKET_MAX_ZOOM, usableWidth / fitWidth),
      );
      onZoomChange(() => fitZoom);
      const wasCentered = centeredRef.current;
      centeredRef.current = true;
      requestAnimationFrame(() => {
        const settled = viewportRef.current;
        if (!settled) return;
        settled.scrollTo({
          left: Math.max((settled.scrollWidth - settled.clientWidth) / 2, 0),
          top: Math.max((settled.scrollHeight - settled.clientHeight) / 2, 0),
          behavior: wasCentered ? "smooth" : "auto",
        });
      });
    });
  }, [fitWidth, onZoomChange]);

  function clampZoom(value: number): number {
    return Math.max(BRACKET_MIN_ZOOM, Math.min(BRACKET_MAX_ZOOM, value));
  }

  function handleWheel(event: WheelEvent<HTMLDivElement>) {
    const viewport = viewportRef.current;
    if (!viewport) return;

    if (!event.ctrlKey && !event.metaKey) {
      return;
    }

    event.preventDefault();

    const rect = viewport.getBoundingClientRect();
    const pointerX = event.clientX - rect.left;
    const pointerY = event.clientY - rect.top;
    const anchorX = (viewport.scrollLeft + pointerX) / Math.max(viewport.scrollWidth, 1);
    const anchorY = (viewport.scrollTop + pointerY) / Math.max(viewport.scrollHeight, 1);

    onZoomChange((current) => {
      const next = clampZoom(current * Math.exp(-event.deltaY * 0.003));
      if (next === current) return current;

      requestAnimationFrame(() => {
        requestAnimationFrame(() => {
          const freshViewport = viewportRef.current;
          if (!freshViewport) return;
          freshViewport.scrollLeft = anchorX * freshViewport.scrollWidth - pointerX;
          freshViewport.scrollTop = anchorY * freshViewport.scrollHeight - pointerY;
        });
      });

      return next;
    });
  }

  function handlePointerDown(event: PointerEvent<HTMLDivElement>) {
    const viewport = viewportRef.current;
    if (!viewport || event.button !== 0) return;

    dragRef.current = {
      dragging: true,
      startX: event.clientX,
      startY: event.clientY,
      scrollLeft: viewport.scrollLeft,
      scrollTop: viewport.scrollTop,
    };
    viewport.setPointerCapture(event.pointerId);
  }

  function handlePointerMove(event: PointerEvent<HTMLDivElement>) {
    const viewport = viewportRef.current;
    const drag = dragRef.current;
    if (!viewport || !drag.dragging) return;

    event.preventDefault();
    viewport.scrollLeft = drag.scrollLeft - (event.clientX - drag.startX);
    viewport.scrollTop = drag.scrollTop - (event.clientY - drag.startY);
  }

  function stopDragging(event: PointerEvent<HTMLDivElement>) {
    const viewport = viewportRef.current;
    dragRef.current.dragging = false;
    if (viewport?.hasPointerCapture(event.pointerId)) {
      viewport.releasePointerCapture(event.pointerId);
    }
  }

  return (
    <div className="relative">
      <div className="pointer-events-none absolute inset-x-0 top-0 z-20 h-8 bg-gradient-to-b from-black/35 to-transparent" />
      <div className="pointer-events-none absolute inset-x-0 bottom-0 z-20 h-8 bg-gradient-to-t from-black/35 to-transparent" />
      <div
        ref={viewportRef}
        className="h-[70vh] min-h-[560px] max-h-[780px] cursor-grab select-none overflow-auto p-6 touch-none scrollbar-none active:cursor-grabbing [overscroll-behavior:contain]"
        onWheel={handleWheel}
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={stopDragging}
        onPointerCancel={stopDragging}
      >
        {children}
      </div>
    </div>
  );
}

function ThirdPlaceView({ groups }: { groups: TournamentStandingGroup[] }) {
  const thirdTeams = groups
    .map((group) => {
      const team = group.teams.find((row) => row.position === 3);
      return team ? { ...team, group: groupShortLabel(group.group) } : null;
    })
    .filter((team): team is NonNullable<typeof team> => Boolean(team))
    .sort((a, b) => {
      if (b.points !== a.points) return b.points - a.points;
      if (b.goal_difference !== a.goal_difference) return b.goal_difference - a.goal_difference;
      if (b.goals_for !== a.goals_for) return b.goals_for - a.goals_for;
      return a.team.localeCompare(b.team);
    });

  if (!thirdTeams.length) {
    return (
      <div className="surface-content rounded-[1.15rem] p-8 text-center text-sm text-text-secondary">
        Todavia no hay terceros disponibles para comparar.
      </div>
    );
  }

  return (
    <section className="surface-content overflow-hidden rounded-[1.2rem] border-[rgb(var(--tournament-accent)/0.12)]">
      <div className="flex flex-col gap-2 border-b border-[rgb(var(--tournament-accent)/0.10)] bg-[rgb(var(--tournament-accent)/0.025)] px-4 py-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h2 className="text-lg font-black tracking-tight text-white">Repesca de terceros</h2>
          <p className="mt-1 max-w-3xl text-sm text-text-secondary">
            Pasan los 8 mejores terceros de los 12 grupos. Orden provisional por puntos, diferencia de goles y goles a favor.
          </p>
        </div>
        <span className="rounded-full border border-white/10 bg-white/[0.04] px-2.5 py-1 text-[10px] font-bold uppercase tracking-[0.12em] text-text-muted">
          8 de 12
        </span>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full min-w-[760px] table-fixed text-[11px] sm:text-xs">
          <colgroup>
            <col className="w-9" />
            <col className="w-14" />
            <col />
            <col className="w-8" />
            <col className="w-8" />
            <col className="w-8" />
            <col className="w-8" />
            <col className="w-20" />
          </colgroup>
          <thead className="text-[9px] uppercase tracking-[0.08em] text-text-dim sm:text-[10px]">
            <tr className="border-b border-[rgb(var(--tournament-accent)/0.08)]">
              <th className="px-2 py-2 text-left">#</th>
              <th className="px-1 py-2 text-left">Grupo</th>
              <th className="px-1 py-2 text-left">Equipo</th>
              <th className="px-1 py-2 text-right">Pts</th>
              <th className="px-1 py-2 text-right">DG</th>
              <th className="px-1 py-2 text-right">GF</th>
              <th className="px-1 py-2 text-right">GC</th>
              <th className="px-4 py-2 text-right">Estado</th>
            </tr>
          </thead>
          <tbody>
            {thirdTeams.map((team, index) => {
              const qualifies = index < 8;
              const logoSrc = resolveTeamLogo(team.team, team.crest, ACTIVE_TOURNAMENT.code);
              return (
                <tr key={`${team.group}-${team.team}`} className="border-b border-[rgb(var(--tournament-accent)/0.055)] last:border-0">
                  <td className={`border-l-2 px-2 py-2.5 font-mono text-[11px] ${
                    qualifies ? "border-l-emerald-300/70 text-emerald-200" : "border-l-transparent text-text-muted"
                  }`}>
                    {index + 1}
                  </td>
                  <td className="px-1 py-2.5 font-mono text-text-secondary">{team.group}</td>
                  <td className="px-1 py-2.5">
                    <div className="flex min-w-0 items-center gap-1.5 sm:gap-2">
                      {logoSrc ? (
                        <img src={logoSrc} alt="" className="h-4 w-4 shrink-0 object-contain sm:h-5 sm:w-5" loading="lazy" />
                      ) : (
                        <span className="flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-white/10 text-[8px] font-bold sm:h-5 sm:w-5 sm:text-[9px]">
                          {team.team.charAt(0)}
                        </span>
                      )}
                      <span className="truncate font-semibold text-text-primary">{team.team}</span>
                    </div>
                  </td>
                  <td className="px-1 py-2.5 text-right font-mono font-black text-[rgb(var(--tournament-accent))]">{team.points}</td>
                  <td className="px-1 py-2.5 text-right font-mono text-text-secondary">{team.goal_difference > 0 ? "+" : ""}{team.goal_difference}</td>
                  <td className="px-1 py-2.5 text-right font-mono text-text-secondary">{team.goals_for}</td>
                  <td className="px-1 py-2.5 text-right font-mono text-text-secondary">{team.goals_against}</td>
                  <td className="px-4 py-2.5 text-right">
                    <span className={`inline-flex min-w-[3.5rem] justify-center rounded-full px-2 py-1 text-[9px] font-black uppercase tracking-[0.06em] ${
                      qualifies ? "bg-emerald-300/14 text-emerald-200" : "bg-white/[0.05] text-text-dim"
                    }`}>
                      {qualifies ? "Pasa" : "Fuera"}
                    </span>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function QualificationLegend() {
  return (
    <div className="flex flex-wrap gap-2 text-[10px] font-bold uppercase tracking-[0.12em] text-text-dim">
      <span className="inline-flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full bg-emerald-300/70" /> Directo</span>
      <span className="inline-flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full bg-amber-300/60" /> Posible 3ro</span>
    </div>
  );
}

function BracketView({ groups }: { groups: TournamentStandingGroup[] }) {
  const [zoom, setZoom] = useState(DEFAULT_BRACKET_ZOOM);
  const [focus, setFocus] = useState<BracketRoundKey>("map");
  const dimThird = focus !== "map" && focus !== "final";
  const resolve = useMemo(() => buildBracketResolver(groups), [groups]);

  return (
    <section className="surface-content overflow-hidden rounded-[1.2rem]">
      <div className="flex flex-col gap-3 border-b border-[rgb(var(--tournament-accent)/0.10)] bg-[rgb(var(--tournament-accent)/0.025)] px-4 py-3">
        <div>
          <h2 className="text-lg font-black tracking-tight text-white">Cuadro del torneo</h2>
          <p className="mt-1 max-w-3xl text-sm text-text-secondary">
            {focus === "map"
              ? "Ruta oficial desde ronda de 32 hasta la final. Arrastra para moverte y Ctrl/⌘ + scroll para acercar."
              : "Enfocado en una ronda: el cuadro hace zoom y el resto se atenúa. Elige “Mapa” para volver al completo."}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          {BRACKET_ROUND_FILTERS.map((item) => {
            const active = focus === item.key;
            return (
              <button
                key={item.key}
                type="button"
                onClick={() => setFocus(item.key)}
                className={`rounded-full px-3 py-1.5 text-[11px] font-bold uppercase tracking-[0.1em] transition-colors ${active
                    ? "border border-[rgb(var(--tournament-accent)/0.45)] bg-[rgb(var(--tournament-accent)/0.16)] text-[rgb(var(--tournament-accent))]"
                    : "border border-white/10 text-text-muted hover:bg-white/[0.05] hover:text-text-primary"
                  }`}
              >
                {item.label}
              </button>
            );
          })}
        </div>
      </div>

      <BracketPanViewport onZoomChange={setZoom} fitWidth={BRACKET_FOCUS_WIDTH[focus]}>
        <div
          className="relative"
          style={{
            width: BRACKET_BASE_WIDTH * zoom,
            height: BRACKET_BASE_HEIGHT * zoom,
          }}
        >
          <div
            className="absolute left-0 top-0 grid gap-x-4 gap-y-3 rounded-[1.15rem] border border-[rgb(var(--tournament-accent)/0.10)] bg-[radial-gradient(circle_at_center,rgb(var(--tournament-accent)/0.10),transparent_34%),linear-gradient(90deg,rgb(var(--tournament-accent)/0.06),transparent_17%,transparent_83%,rgb(var(--tournament-accent)/0.06))] p-6 shadow-[inset_0_1px_0_rgba(255,255,255,0.05)]"
            style={{
              width: BRACKET_BASE_WIDTH,
              height: BRACKET_BASE_HEIGHT,
              gridTemplateColumns: BRACKET_GRID_COLUMNS,
              gridTemplateRows: BRACKET_GRID_ROWS,
              transform: `scale(${zoom})`,
              transformOrigin: "top left",
              transition: "transform 260ms cubic-bezier(0.22, 1, 0.36, 1)",
            }}
          >
            <BracketLaneLabels />
            <BracketSideView side={BRACKET_SIDES[0]} columns={[1, 2, 3, 4]} focus={focus} resolve={resolve} />

            <article
              className="z-10 flex min-h-[132px] self-center flex-col justify-center rounded-[1.15rem] border border-[rgb(var(--tournament-accent)/0.30)] bg-[linear-gradient(145deg,rgba(255,255,255,0.11),rgb(var(--tournament-accent)/0.11)_45%,rgba(0,0,0,0.10))] p-3 shadow-[inset_0_1px_0_rgba(255,255,255,0.18),0_18px_50px_rgba(0,0,0,0.24)] backdrop-blur-xl"
              style={{ gridColumn: 5, gridRow: "4 / span 2" }}
            >
              <div className="mb-2 flex items-center justify-between gap-2">
                <span className="font-mono text-[10px] font-black text-[rgb(var(--tournament-accent))]">M104</span>
                <span className="truncate text-[10px] text-text-dim">19 jul · Final</span>
              </div>
              <BracketSlot label="G101" />
              <div className="my-1 text-center text-[9px] font-bold uppercase tracking-[0.14em] text-text-dim">vs</div>
              <BracketSlot label="G102" />
            </article>

            <article
              className={`z-10 flex min-h-[124px] self-center flex-col justify-center rounded-[1rem] border border-[rgb(var(--tournament-accent)/0.14)] bg-white/[0.035] p-3 shadow-[inset_0_1px_0_rgba(255,255,255,0.08)] backdrop-blur-xl transition-all duration-300 ${dimThird ? "pointer-events-none opacity-0" : "opacity-100"}`}
              style={{ gridColumn: 5, gridRow: "7 / span 2" }}
            >
              <div className="mb-2 flex items-center justify-between gap-2">
                <span className="font-mono text-[10px] font-black text-text-muted">M103</span>
                <span className="truncate text-[10px] text-text-dim">18 jul · 3er puesto</span>
              </div>
              <BracketSlot label="P101" />
              <div className="my-1 text-center text-[9px] font-bold uppercase tracking-[0.14em] text-text-dim">vs</div>
              <BracketSlot label="P102" />
            </article>

            <BracketSideView side={BRACKET_SIDES[1]} columns={[9, 8, 7, 6]} focus={focus} resolve={resolve} />
          </div>
        </div>
      </BracketPanViewport>
    </section>
  );
}

function BracketLaneLabels() {
  return (
    <>
      {[
        { label: "Lado A · R32", col: 1 },
        { label: "Octavos", col: 2 },
        { label: "Cuartos", col: 3 },
        { label: "Semi", col: 4 },
        { label: "Finales", col: 5 },
        { label: "Semi", col: 6 },
        { label: "Cuartos", col: 7 },
        { label: "Octavos", col: 8 },
        { label: "Lado B · R32", col: 9 },
      ].map((item) => (
        <div
          key={`${item.col}-${item.label}`}
          className="pointer-events-none self-center overflow-hidden text-ellipsis whitespace-nowrap text-[9px] font-black uppercase tracking-[0.14em] text-text-dim"
          style={{ gridColumn: item.col, gridRow: 1 }}
        >
          {item.label}
        </div>
      ))}
    </>
  );
}

function BracketSideView({ side, columns, focus, resolve }: { side: BracketSide; columns: number[]; focus: BracketRoundKey; resolve: (label: string) => ResolvedSlot }) {
  return (
    <>
      {side.rounds.map((round, roundIndex) =>
        round.matches.map((match, matchIndex) => {
          const placement = BRACKET_ROW_PLACEMENTS[roundIndex]?.[matchIndex];
          if (!placement) return null;
          const roundKey = BRACKET_ROUND_KEY_BY_INDEX[roundIndex];
          const dimmed = focus !== "map" && BRACKET_ROUND_DEPTH[roundKey] < BRACKET_ROUND_DEPTH[focus];

          return (
            <BracketMatch
              key={`${side.label}-${match.id}`}
              match={match}
              sideLabel={roundIndex === 0 && matchIndex === 0 ? side.label : undefined}
              dimmed={dimmed}
              resolve={resolve}
              style={{
                gridColumn: columns[roundIndex],
                gridRow: `${placement.row + 1} / span ${placement.span}`,
              }}
            />
          );
        }),
      )}
    </>
  );
}

function BracketMatch({
  match,
  sideLabel,
  style,
  dimmed = false,
  resolve,
}: {
  match: { id: string; left: string; right: string; meta?: string };
  sideLabel?: string;
  style: CSSProperties;
  dimmed?: boolean;
  resolve?: (label: string) => ResolvedSlot;
}) {
  return (
    <article
      className={`z-10 flex min-h-[92px] min-w-0 self-center overflow-hidden rounded-[0.95rem] border border-[rgb(var(--tournament-accent)/0.14)] bg-white/[0.035] p-3 shadow-[inset_0_1px_0_rgba(255,255,255,0.08),0_10px_28px_rgba(0,0,0,0.16)] backdrop-blur-xl flex-col justify-center transition-all duration-300 ${dimmed ? "pointer-events-none opacity-0" : "opacity-100"}`}
      style={style}
    >
      <div className="mb-2 flex min-w-0 items-center justify-between gap-2">
        <span className="shrink-0 font-mono text-[10px] font-black text-text-muted">{match.id}</span>
        {sideLabel ? <span className="truncate text-[10px] font-bold text-text-dim">{sideLabel}</span> : null}
        {match.meta ? <span className="truncate text-[10px] text-text-dim">{match.meta}</span> : null}
      </div>
      <BracketSlot label={match.left} resolve={resolve} />
      <div className="my-1 text-center text-[8px] font-bold uppercase tracking-[0.14em] text-text-dim">vs</div>
      <BracketSlot label={match.right} resolve={resolve} />
    </article>
  );
}

function BracketSlot({ label, resolve }: { label: string; resolve?: (label: string) => ResolvedSlot }) {
  const resolved = resolve?.(label) ?? null;

  if (resolved) {
    const flag = resolveTeamLogo(resolved.name, resolved.crest, ACTIVE_TOURNAMENT.code);
    return (
      <div
        title={resolved.name}
        className="flex min-w-0 items-center gap-2 rounded-[0.7rem] border border-[rgb(var(--tournament-accent)/0.32)] bg-[linear-gradient(180deg,rgba(255,255,255,0.10),rgb(var(--tournament-accent)/0.06))] px-2.5 py-2 shadow-[inset_0_1px_0_rgba(255,255,255,0.12)]"
      >
        {flag ? (
          <img src={flag} alt="" className="h-4 w-4 shrink-0 object-contain" loading="lazy" />
        ) : (
          <span className="flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-white/10 text-[8px] font-bold">
            {resolved.name.charAt(0)}
          </span>
        )}
        <span className="min-w-0 truncate text-[12px] font-bold leading-none text-text-primary">{resolved.name}</span>
      </div>
    );
  }

  return (
    <div
      title={label}
      className="min-w-0 overflow-hidden text-ellipsis whitespace-nowrap rounded-[0.7rem] border border-[rgb(var(--tournament-accent)/0.12)] bg-[linear-gradient(180deg,rgba(255,255,255,0.055),rgb(var(--tournament-accent)/0.028))] px-3 py-2 font-mono text-[12px] font-bold leading-none text-text-secondary shadow-[inset_0_1px_0_rgba(255,255,255,0.08)]"
    >
      {label}
    </div>
  );
}

export default function TournamentsPage() {
  const theme = ACTIVE_TOURNAMENT;
  const [view, setView] = useState<TournamentView>("groups");
  const [viewDirection, setViewDirection] = useState(1);

  const overviewQ = useQuery({
    queryKey: ["tournament-overview", theme.code],
    queryFn: () => fetchTournamentOverview({ competition: theme.code }),
    staleTime: 10 * 60_000,
    refetchInterval: 10 * 60_000,
  });

  const matches = overviewQ.data?.matches ?? [];
  const finishedMatches = matches.filter((match) => match.status === "FINISHED").length;
  const totalTeams = overviewQ.data?.groups.reduce((total, group) => total + group.teams.length, 0) ?? 0;
  const handleViewChange = (nextView: TournamentView) => {
    if (nextView === view) return;

    const currentIndex = TOURNAMENT_VIEWS.findIndex((item) => item.id === view);
    const nextIndex = TOURNAMENT_VIEWS.findIndex((item) => item.id === nextView);
    setViewDirection(nextIndex > currentIndex ? 1 : -1);
    setView(nextView);
  };

  return (
    <div
      className="relative -mx-4 -my-5 min-h-[calc(100vh-7rem)] px-4 py-5 lg:-mx-2 lg:-my-6 lg:px-2 lg:py-6"
      style={themeStyle(theme)}
    >
      <section className="surface-content relative overflow-hidden rounded-[1.45rem] p-3.5 sm:p-4">
        <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(circle_at_14%_0%,rgb(var(--tournament-accent-soft)),transparent_34%),linear-gradient(180deg,rgb(var(--tournament-accent-deep)/0.16),transparent_50%)]" />
        <div className="relative flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex min-w-0 items-center gap-3">
            <TournamentMark theme={theme} />
            <div className="min-w-0">
              <p className="text-[9px] font-black uppercase tracking-[0.22em] text-[rgb(var(--tournament-accent))]">Torneo activo</p>
              <h1 className="text-xl font-black tracking-tight text-white sm:text-2xl">{theme.label}</h1>
            </div>
          </div>
          <div className="flex shrink-0 items-stretch gap-2">
            {[
              { label: "Grupos", value: String(overviewQ.data?.groups.length ?? "…") },
              { label: "Equipos", value: String(totalTeams || "…") },
              { label: "Partidos", value: String(matches.length || "…"), sub: `${finishedMatches} fin.` },
            ].map((stat) => (
              <div key={stat.label} className="min-w-[64px] rounded-[0.9rem] border border-white/[0.08] bg-white/[0.03] px-3 py-2 text-center">
                <p className="stat-value text-lg font-black leading-none text-white">{stat.value}</p>
                <p className="mt-1 text-[9px] font-semibold uppercase tracking-[0.14em] text-text-dim">{stat.label}</p>
                {stat.sub ? <p className="mt-0.5 text-[9px] text-text-dim">{stat.sub}</p> : null}
              </div>
            ))}
          </div>
        </div>
      </section>

      {overviewQ.isError ? (
        <div className="mt-4">
          <QueryError error={overviewQ.error} />
        </div>
      ) : null}

      <main className="mt-4">
        <div className="mb-3 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex flex-wrap items-center gap-2">
            <TournamentIcon size={18} className="text-[rgb(var(--tournament-accent))]" />
            <h2 className="text-lg font-black tracking-tight text-white">
              {view === "groups" ? "Clasificación" : view === "thirds" ? "Terceros" : "Cuadro"}
            </h2>
            {view === "groups" && overviewQ.data?.standings_source ? (
              <span className="rounded-full border border-white/10 bg-white/[0.04] px-2 py-1 text-[10px] font-semibold text-text-muted">
                {overviewQ.data.standings_source}
              </span>
            ) : null}
            {view === "groups" ? <QualificationLegend /> : null}
          </div>
          <ViewSwitch view={view} onViewChange={handleViewChange} />
        </div>

        <AnimatePresence mode="wait" initial={false} custom={viewDirection}>
          <motion.div
            key={view}
            custom={viewDirection}
            className="relative"
            variants={{
              enter: (direction: number) => ({
                opacity: 0,
                x: direction > 0 ? 34 : -34,
                y: 8,
                scale: 0.985,
              }),
              center: {
                opacity: 1,
                x: 0,
                y: 0,
                scale: 1,
              },
              exit: (direction: number) => ({
                opacity: 0,
                x: direction > 0 ? -34 : 34,
                y: -6,
                scale: 0.99,
              }),
            }}
            initial="enter"
            animate="center"
            exit="exit"
            transition={{ type: "spring", stiffness: 400, damping: 34, mass: 0.7 }}
          >
            {view === "groups" ? (
              overviewQ.isLoading ? (
                <StandingsSkeleton />
              ) : overviewQ.data?.groups.length ? (
                <div className="grid gap-3 lg:grid-cols-2">
                  {overviewQ.data.groups.map((group) => (
                    <GroupTable key={group.group} group={group} />
                  ))}
                </div>
              ) : (
                <div className="surface-content rounded-[1.15rem] p-8 text-center text-sm text-text-secondary">
                  Todavía no hay clasificación disponible para este torneo.
                </div>
              )
            ) : view === "thirds" ? (
              overviewQ.isLoading ? (
                <StandingsSkeleton />
              ) : overviewQ.data?.groups.length ? (
                <ThirdPlaceView groups={overviewQ.data.groups} />
              ) : (
                <div className="surface-content rounded-[1.15rem] p-8 text-center text-sm text-text-secondary">
                  Todavia no hay terceros disponibles para comparar.
                </div>
              )
            ) : (
              <BracketView groups={overviewQ.data?.groups ?? []} />
            )}
          </motion.div>
        </AnimatePresence>
      </main>
    </div>
  );
}

