"use client";

import { Suspense, useEffect, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useSearchParams } from "next/navigation";
import { motion, AnimatePresence } from "framer-motion";

import type {
    BookmakerKey,
    CompetitionCode,
    Confidence,
    EnhancedMarketOpportunityItem,
    EnhancedMatchAnalysisItem,
    MatchOddsAvailability,
} from "@shared/types";
import { fetchMatchAnalysis } from "@/lib/api";
import { useAdminSession } from "@/lib/admin-session";
import { toTitleCase } from "@/lib/format";
import { ALL_DISPLAY_MARKETS, BOOKMAKERS, COMPETITIONS, DEFAULT_BOOKMAKER } from "@/lib/constants";
import { useBetSlip } from "@/lib/bet-slip-store";
import { parseDateInputToUtcEnd, parseDateInputToUtcStart } from "@/lib/date";
import { Badge } from "@/components/ui/Badge";
import { useMobileChrome } from "@/components/AppShell";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Select } from "@/components/ui/Select";
import { SkeletonCard } from "@/components/ui/Skeleton";
import { QueryError } from "@/components/ui/QueryError";
import { EmptyState } from "@/components/ui/EmptyState";
import { ProgressBar } from "@/components/ui/ProgressBar";
import { LiquidActivePill } from "@/components/ui/LiquidActivePill";
import { LiquidContentTransition } from "@/components/ui/LiquidContentTransition";
import { BookmakerBrand } from "@/components/branding/BookmakerBrand";
import { PlusIcon, ChevronUpIcon, ChevronDownIcon, StarIcon, TargetIcon, CheckIcon, ChartIcon, SettingsIcon } from "@/components/icons";
import { MatchAnalysisMobileAccessory } from "@/components/mobile/ContextualAccessories";
import { getAvailabilityBadgeLabel } from "./availability";

/* ── Constants ──────────────────────────────────────── */

const CONFIDENCE_MAP: Record<Confidence, "success" | "warning" | "neutral"> = {
    HIGH: "success",
    MEDIUM: "warning",
    LOW: "neutral",
};

const MARKET_LABELS: Record<string, string> = {
    OU_0_5: "O/U 0.5",
    OU_1_5: "O/U 1.5",
    OU_2_5: "O/U 2.5",
    OU_3_5: "O/U 3.5",
    OU_4_5: "O/U 4.5",
    MATCH_RESULT: "1X2",
    BTTS: "BTTS",
    DOUBLE_CHANCE: "DC",
};

const ALL_MARKET_KEYS: string[] = ALL_DISPLAY_MARKETS.map((m) => m.key);
const ALL_CONFIDENCES: Confidence[] = ["HIGH", "MEDIUM", "LOW"];

const COMP_LOGO_MAP: Record<string, string> = {
    WC: "/logos/world-cup.svg",
    PD: "/logos/laliga.png",
    CL: "/logos/champions-league.svg",
    EPL: "/logos/premier-league.png",
};

type SortKey = "kickoff" | "score" | "ev" | "edge" | "stake";
const SORT_OPTIONS: { key: SortKey; label: string }[] = [
    { key: "kickoff", label: "Kickoff" },
    { key: "score", label: "Score" },
    { key: "ev", label: "EV %" },
    { key: "edge", label: "Edge %" },
    { key: "stake", label: "Stake" },
];

function formatSelection(sel: string): string {
    const map: Record<string, string> = {
        OVER: "Over", UNDER: "Under", HOME: "Local",
        DRAW: "Empate", AWAY: "Visitante", YES: "Sí", NO: "No",
        HOME_DRAW: "1X", DRAW_AWAY: "X2", HOME_AWAY: "12",
    };
    return map[sel] ?? sel;
}

function formatDiagLabel(value: string): string {
    return value.replace(/_/g, " ");
}

function formatAge(minutes: number): string {
    if (minutes < 60) return `${Math.round(minutes)}m`;
    const h = Math.floor(minutes / 60);
    const m = Math.round(minutes % 60);
    return m > 0 ? `${h}h ${m}m` : `${h}h`;
}

function FreshnessDot({ ageMinutes, stale }: { ageMinutes: number | null; stale: boolean }) {
    if (ageMinutes == null) {
        return <span className="inline-block h-2 w-2 rounded-full bg-slate-600" title="Sin timestamp de snapshot" />;
    }
    const color = stale
        ? "bg-red-400"
        : ageMinutes <= 30
            ? "bg-emerald-400"
            : ageMinutes <= 120
                ? "bg-amber-400"
                : "bg-red-400";
    const label = stale ? `Snapshot antigua (${formatAge(ageMinutes)})` : `Snapshot hace ${formatAge(ageMinutes)}`;
    return <span className={`inline-block h-2 w-2 rounded-full ${color}`} title={label} />;
}

function toDateStr(d: Date): string {
    const y = d.getFullYear();
    const m = String(d.getMonth() + 1).padStart(2, "0");
    const day = String(d.getDate()).padStart(2, "0");
    return `${y}-${m}-${day}`;
}

function getBestMetric(match: EnhancedMatchAnalysisItem, sortBy: SortKey): number {
    const best = match.best_bet;
    if (!best) return -Infinity;
    switch (sortBy) {
        case "kickoff": return best.composite_score;
        case "score": return best.composite_score;
        case "ev": return best.pricing.ev_blended;
        case "edge": return best.pricing.blended_edge;
        case "stake": return best.risk.stake_units;
    }
}

function OddsAvailabilityNotice({
    availability,
    compact = false,
}: {
    availability: MatchOddsAvailability;
    compact?: boolean;
}) {
    if (availability.status === "available") return null;

    return (
        <div className={compact ? "flex min-w-0 items-center gap-2" : "space-y-2"}>
            <Badge variant="warning">{getAvailabilityBadgeLabel(availability)}</Badge>
            <p className={`text-slate-400 ${compact ? "truncate text-[11px]" : "text-sm"}`}>
                {availability.message}
            </p>
        </div>
    );
}

/* ── OpportunityRow ──────────────────────────────────── */

function OpportunityRow({
    opp,
    isBest,
    matchId,
    homeTeam,
    awayTeam,
    kickoffUtc,
    isAdmin,
    isFocused = false,
}: {
    opp: EnhancedMarketOpportunityItem;
    isBest: boolean;
    matchId: number;
    homeTeam: string;
    awayTeam: string;
    kickoffUtc: string;
    isAdmin: boolean;
    isFocused?: boolean;
}) {
    const [showDetails, setShowDetails] = useState(isFocused);
    const { addItem, isInSlip } = useBetSlip();
    const p = opp.pricing;
    const r = opp.risk;
    const inSlip = isInSlip(matchId, opp.market, opp.selection);

    useEffect(() => {
        if (isFocused) {
            setShowDetails(true);
        }
    }, [isFocused]);

    function handleAddToSlip(e: React.MouseEvent) {
        e.stopPropagation();
        if (inSlip) return;
        addItem({
            match_id: matchId,
            home_team: homeTeam,
            away_team: awayTeam,
            kickoff_utc: kickoffUtc,
            market: opp.market,
            selection: opp.selection,
            odds: p.best_available_odds ?? 0,
            fair_odds: p.blended_fair_odds,
            ev_pct: p.ev_blended * 100,
            edge_pct: p.blended_edge * 100,
            confidence: opp.confidence,
            suggested_stake: r.stake_units,
        });
    }

    return (
        <>
            <tr
                className={`cursor-pointer transition-colors duration-200 hover:bg-white/[0.03] ${isFocused ? "bg-accent/10 ring-1 ring-inset ring-accent/20" : isBest ? "bg-white/[0.02]" : ""}`}
                onClick={() => setShowDetails(!showDetails)}
            >
                <td className="px-3 py-2.5 font-medium">
                    <div className="flex items-center gap-1.5">
                        {isBest ? <StarIcon size={14} className="text-accent shrink-0" /> : null}
                        <span>{MARKET_LABELS[opp.market] ?? opp.market}</span>
                        {p.mispricing_score > 0.3 ? <TargetIcon size={13} className="text-amber-400 shrink-0" /> : null}
                    </div>
                </td>
                <td className="px-3 py-2.5 font-semibold">{formatSelection(opp.selection)}</td>
                <td className="px-3 py-2.5 text-right font-mono hidden md:table-cell">{(p.blended_prob * 100).toFixed(1)}%</td>
                <td className="px-3 py-2.5 text-right font-mono font-bold">{p.best_available_odds?.toFixed(2) ?? "—"}</td>
                <td className="px-3 py-2.5 text-right font-mono text-sky-300 hidden md:table-cell">{p.blended_fair_odds.toFixed(2)}</td>
                <td className="px-3 py-2.5 text-right font-mono font-bold text-emerald-400">
                    {p.ev_blended > 0 ? "+" : ""}{(p.ev_blended * 100).toFixed(1)}%
                </td>
                <td className="px-3 py-2.5 text-right font-mono hidden md:table-cell">{(p.blended_edge * 100).toFixed(1)}%</td>
                <td className="px-3 py-2.5 text-right font-mono hidden md:table-cell">
                    <span>{r.stake_units.toFixed(1)}u</span>
                    {r.market_structure_penalty > 0 ? (
                        <span className="ml-1 text-[11px] text-amber-400">-{(r.market_structure_penalty * 100).toFixed(0)}%</span>
                    ) : null}
                </td>
                <td className="px-3 py-2.5 hidden md:table-cell">
                    <div className="flex items-center gap-2">
                        <ProgressBar value={opp.composite_score * 100} size="sm" variant={opp.confidence === "HIGH" ? "accent" : opp.confidence === "MEDIUM" ? "amber" : "blue"} className="w-12" />
                        <span title={`Score: ${opp.composite_score.toFixed(2)}`} className="font-mono text-xs text-slate-300">
                            {(opp.composite_score * 100).toFixed(0)}
                        </span>
                    </div>
                </td>
                <td className="px-3 py-2.5">
                    <Badge variant={CONFIDENCE_MAP[opp.confidence]} dot pulse={opp.confidence === "HIGH"}>{opp.confidence}</Badge>
                </td>
                <td className="px-3 py-2.5 hidden md:table-cell">
                    <FreshnessDot ageMinutes={p.odds_age_minutes} stale={p.stale_odds_flag} />
                </td>
                <td className="px-3 py-2.5">
                    {isAdmin ? (
                        <Button
                            variant={inSlip ? "ghost" : "secondary"}
                            size="sm"
                            disabled={inSlip}
                            onClick={handleAddToSlip}
                            icon={inSlip ? <CheckIcon size={12} /> : <PlusIcon size={12} />}
                        >
                            {inSlip ? "En Slip" : "Slip"}
                        </Button>
                    ) : null}
                </td>
            </tr>
            {showDetails ? (
                <tr>
                    <td colSpan={12} className="bg-white/[0.02] px-4 py-3">
                        <div className="expand-enter grid grid-cols-2 gap-3 text-xs md:grid-cols-4">
                            <div className="surface-content rounded-[1rem] p-2.5">
                                <p className="text-slate-400 mb-1">Modelo</p>
                                <p className="text-slate-200">P: {(p.model_prob * 100).toFixed(1)}% · Fair: {p.model_fair_odds.toFixed(2)}</p>
                            </div>
                            <div className="surface-content rounded-[1rem] p-2.5">
                                <p className="text-slate-400 mb-1">Consenso ({p.num_bookmakers} books)</p>
                                <p className="text-slate-200">P: {p.consensus_prob ? (p.consensus_prob * 100).toFixed(1) + "%" : "—"} · Fair: {p.consensus_fair_odds?.toFixed(2) ?? "—"}</p>
                            </div>
                            <div className="surface-content rounded-[1rem] p-2.5">
                                <p className="text-slate-400 mb-1">Mispricing / Incertidumbre</p>
                                <p className="text-slate-200">{(p.mispricing_score * 100).toFixed(0)}% / {(p.uncertainty_score * 100).toFixed(0)}%</p>
                                <p className="text-[11px] text-slate-500 mt-0.5">
                                    Map {(p.mapping_confidence * 100).toFixed(0)}% · Src {(p.source_completeness * 100).toFixed(0)}%
                                </p>
                                <p className="text-[11px] text-slate-500">
                                    Fuentes {formatDiagLabel(p.odds_source_mix)} (M {p.manual_bookmakers} / API {p.api_bookmakers})
                                </p>
                                <p className="text-[11px] text-slate-500">
                                    Ref {formatDiagLabel(p.market_reference_method)} · Cons {formatDiagLabel(p.consensus_method)}
                                    {p.incomplete_market_bookmakers > 0 ? ` · 1X2 inc ${p.incomplete_market_bookmakers}` : ""}
                                </p>
                            </div>
                            <div className="surface-content rounded-[1rem] p-2.5">
                                <p className="text-slate-400 mb-1">Kelly (raw → adj → cap)</p>
                                <p className="text-slate-200">{(r.kelly_raw * 100).toFixed(2)}% → {(r.kelly_adjusted * 100).toFixed(2)}% → {(r.kelly_capped * 100).toFixed(2)}%</p>
                                {r.market_structure_penalty > 0 ? (
                                    <p className="text-[11px] text-amber-400 mt-0.5">Penalización: -{(r.market_structure_penalty * 100).toFixed(0)}%</p>
                                ) : null}
                            </div>
                        </div>
                        {p.rationale.length > 0 ? (
                            <div className="mt-2 flex flex-wrap gap-1">
                                {p.rationale.map((reason, i) => (
                                    <span key={i} className="rounded-full bg-white/[0.04] border border-white/[0.06] px-2 py-0.5 text-xs text-slate-300">
                                        {reason}
                                    </span>
                                ))}
                            </div>
                        ) : null}
                        {opp.risk_flags.length > 0 ? (
                            <div className="mt-1.5 flex flex-wrap gap-2 text-xs text-amber-400">
                                {opp.risk_flags.map((f, i) => <span key={i}>⚠ {f}</span>)}
                            </div>
                        ) : null}
                        {r.cap_reasons.length > 0 ? (
                            <p className="mt-1 text-xs text-slate-500">Caps: {r.cap_reasons.join(" · ")}</p>
                        ) : null}
                    </td>
                </tr>
            ) : null}
        </>
    );
}

function OpportunityMobileRow({
    opp,
    isBest,
    matchId,
    homeTeam,
    awayTeam,
    kickoffUtc,
    isAdmin,
    isFocused = false,
}: {
    opp: EnhancedMarketOpportunityItem;
    isBest: boolean;
    matchId: number;
    homeTeam: string;
    awayTeam: string;
    kickoffUtc: string;
    isAdmin: boolean;
    isFocused?: boolean;
}) {
    const [showDetails, setShowDetails] = useState(isFocused);
    const { addItem, isInSlip } = useBetSlip();
    const p = opp.pricing;
    const r = opp.risk;
    const inSlip = isInSlip(matchId, opp.market, opp.selection);

    useEffect(() => {
        if (isFocused) {
            setShowDetails(true);
        }
    }, [isFocused]);

    function handleAddToSlip(e: React.MouseEvent) {
        e.stopPropagation();
        if (inSlip) return;
        addItem({
            match_id: matchId,
            home_team: homeTeam,
            away_team: awayTeam,
            kickoff_utc: kickoffUtc,
            market: opp.market,
            selection: opp.selection,
            odds: p.best_available_odds ?? 0,
            fair_odds: p.blended_fair_odds,
            ev_pct: p.ev_blended * 100,
            edge_pct: p.blended_edge * 100,
            confidence: opp.confidence,
            suggested_stake: r.stake_units,
        });
    }

    return (
        <div
            className={`border-b border-white/[0.05] last:border-b-0 ${isFocused ? "bg-accent/8" : isBest ? "bg-white/[0.015]" : ""}`}
        >
            <div className="px-4 py-3">
                <div className="flex items-start gap-3">
                    <button
                        type="button"
                        onClick={() => setShowDetails(!showDetails)}
                        className="min-w-0 flex-1 text-left"
                    >
                        <div className="flex items-start justify-between gap-3">
                            <div className="min-w-0">
                                <div className="flex items-center gap-1.5">
                                    {isBest ? <StarIcon size={14} className="shrink-0 text-accent" /> : null}
                                    <p className="text-sm font-semibold text-text-primary">
                                        {MARKET_LABELS[opp.market] ?? opp.market}
                                    </p>
                                    {p.mispricing_score > 0.3 ? <TargetIcon size={13} className="shrink-0 text-amber-400" /> : null}
                                </div>
                                <p className="mt-1 text-sm text-text-secondary">{formatSelection(opp.selection)}</p>
                            </div>
                            <div className="shrink-0 text-right">
                                <p className="font-mono text-lg font-bold text-text-primary">
                                    {p.best_available_odds?.toFixed(2) ?? "—"}
                                </p>
                                <p className="font-mono text-sm font-semibold text-emerald-400">
                                    {p.ev_blended > 0 ? "+" : ""}{(p.ev_blended * 100).toFixed(1)}%
                                </p>
                            </div>
                        </div>

                        <div className="mt-3 flex flex-wrap items-center gap-2">
                            <Badge variant={CONFIDENCE_MAP[opp.confidence]} dot pulse={opp.confidence === "HIGH"}>
                                {opp.confidence}
                            </Badge>
                            <span className="chrome-badge px-2 py-1 font-mono text-[11px] text-text-secondary">
                                Edge {(p.blended_edge * 100).toFixed(1)}%
                            </span>
                            <span className="chrome-badge px-2 py-1 font-mono text-[11px] text-text-secondary">
                                Score {(opp.composite_score * 100).toFixed(0)}
                            </span>
                            <span className="ml-auto flex items-center gap-2 text-[11px] text-text-dim">
                                <FreshnessDot ageMinutes={p.odds_age_minutes} stale={p.stale_odds_flag} />
                                {showDetails ? <ChevronUpIcon size={14} /> : <ChevronDownIcon size={14} />}
                            </span>
                        </div>
                    </button>

                    {isAdmin ? (
                        <Button
                            variant={inSlip ? "ghost" : "secondary"}
                            size="sm"
                            disabled={inSlip}
                            onClick={handleAddToSlip}
                            icon={inSlip ? <CheckIcon size={12} /> : <PlusIcon size={12} />}
                            className="mt-0.5 min-w-[86px] shrink-0"
                        >
                            {inSlip ? "En Slip" : "Slip"}
                        </Button>
                    ) : null}
                </div>

                <AnimatePresence initial={false}>
                    {showDetails ? (
                        <motion.div
                            initial={{ height: 0, opacity: 0 }}
                            animate={{ height: "auto", opacity: 1 }}
                            exit={{ height: 0, opacity: 0 }}
                            transition={{ duration: 0.25, ease: [0.2, 0.8, 0.2, 1] }}
                            className="overflow-hidden"
                        >
                            <div className="mt-3 grid grid-cols-2 gap-2 text-[11px] md:text-xs">
                                <div className="surface-content rounded-[1rem] p-2.5">
                                    <p className="mb-1 text-slate-400">P(blend) / Fair</p>
                                    <p className="font-mono text-slate-200">
                                        {(p.blended_prob * 100).toFixed(1)}% · {p.blended_fair_odds.toFixed(2)}
                                    </p>
                                </div>
                                <div className="surface-content rounded-[1rem] p-2.5">
                                    <p className="mb-1 text-slate-400">Stake / Kelly</p>
                                    <p className="font-mono text-slate-200">
                                        {r.stake_units.toFixed(1)}u · {(r.kelly_capped * 100).toFixed(2)}%
                                    </p>
                                </div>
                                <div className="surface-content col-span-2 rounded-[1rem] p-2.5">
                                    <p className="mb-1 text-slate-400">Modelo / Consenso</p>
                                    <p className="text-slate-200">
                                        {(p.model_prob * 100).toFixed(1)}% modelo · {p.consensus_prob ? `${(p.consensus_prob * 100).toFixed(1)}% consenso` : "sin consenso"}
                                    </p>
                                    <p className="mt-1 text-[10px] md:text-[11px] text-slate-500">
                                        {formatDiagLabel(p.odds_source_mix)} · Ref {formatDiagLabel(p.market_reference_method)}
                                    </p>
                                </div>
                                {p.rationale.length > 0 ? (
                                    <div className="col-span-2 flex flex-wrap gap-1 mt-1">
                                        {p.rationale.map((reason, i) => (
                                            <span
                                                key={i}
                                                className="rounded-full border border-white/[0.06] bg-white/[0.04] px-2 py-0.5 text-[10px] md:text-[11px] text-slate-300"
                                            >
                                                {reason}
                                            </span>
                                        ))}
                                    </div>
                                ) : null}
                            </div>
                        </motion.div>
                    ) : null}
                </AnimatePresence>
            </div>
        </div>
    );
}

/* ── MatchCard ───────────────────────────────────────── */

function MatchCard({
    match,
    showAllSelections,
    isAdmin,
    isFocused = false,
    focusedMarket = null,
    focusedSelection = null,
}: {
    match: EnhancedMatchAnalysisItem;
    showAllSelections: boolean;
    isAdmin: boolean;
    isFocused?: boolean;
    focusedMarket?: string | null;
    focusedSelection?: string | null;
}) {
    const hasOpportunities = match.opportunities_count > 0;
    const isInsufficient = match.model.basis === "insufficient_data";
    const hasNoOdds = !isInsufficient && match.odds_availability.status !== "available";

    const [expanded, setExpanded] = useState(hasOpportunities || isFocused);
    const [showSkipped, setShowSkipped] = useState(false);
    const best = match.best_bet;
    const cardRef = useRef<HTMLDivElement | null>(null);

    useEffect(() => {
        if (isFocused) {
            setExpanded(true);
            cardRef.current?.scrollIntoView?.({ block: "center", behavior: "smooth" });
        }
    }, [isFocused]);

    const variant = hasOpportunities ? "glass" as const : "default" as const;

    return (
        <div ref={cardRef}>
        <Card
            variant="default"
            padding="none"
            className={`overflow-hidden w-full max-w-full ${!hasOpportunities ? "opacity-60" : ""} ${isFocused ? "border-accent/28 shadow-glow-sm" : ""} transition-colors duration-200 hover:border-white/16`}
        >
            <button
                type="button"
                onClick={() => setExpanded(!expanded)}
                className="flex w-full flex-col justify-between gap-3 rounded-xl px-4 py-3 text-left transition-colors hover:bg-white/[0.02] md:flex-row md:items-center md:gap-0"
            >
                <div className="min-w-0 w-full md:flex-1">
                    <p className="text-[13px] font-bold tracking-wide leading-tight text-white/90">
                        {toTitleCase(match.home_team)} <span className="text-slate-600">vs</span> {toTitleCase(match.away_team)}
                    </p>
                    <p className="mt-1 text-xs text-slate-500 hidden md:block">
                        {new Date(match.kickoff_utc).toLocaleString("es-ES", { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}
                        {!isInsufficient ? (
                            <span className="ml-2 text-slate-600">
                                λ {match.model.lambda_home.toFixed(2)}/{match.model.lambda_away.toFixed(2)} · {match.model.basis}
                            </span>
                        ) : null}
                        <span className="ml-2 rounded-md bg-white/[0.06] px-1.5 py-0.5 text-[10px] font-mono text-slate-400">{match.model_name}</span>
                    </p>
                </div>
                
                <div className="flex w-full flex-wrap items-center justify-between gap-2 md:ml-3 md:w-auto md:flex-nowrap md:justify-end">
                    <p className="text-xs text-slate-500 md:hidden">
                        {new Date(match.kickoff_utc).toLocaleString("es-ES", { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}
                    </p>
                    <div className="ml-auto flex min-w-0 items-center gap-2">
                        {isInsufficient ? (
                            <Badge variant="neutral">Sin datos</Badge>
                        ) : hasNoOdds ? (
                            <OddsAvailabilityNotice availability={match.odds_availability} compact />
                        ) : best ? (
                            <div className="flex min-w-0 items-center gap-2">
                                <span className="max-w-full truncate rounded-[0.95rem] border border-accent/25 bg-accent/10 px-3 py-1.5 text-xs font-bold text-accent">
                                    {MARKET_LABELS[best.market] ?? best.market} {formatSelection(best.selection)}
                                    <span className="ml-1.5 text-accent/70">@{(best.pricing.best_available_odds ?? 0).toFixed(2)}</span>
                                </span>
                                <ProgressBar value={best.composite_score * 100} size="sm" variant="accent" className="w-10 hidden sm:block" />
                            </div>
                        ) : null}
                        {!isInsufficient && !hasNoOdds ? (
                            <Badge variant="success" dot>{match.opportunities_count}</Badge>
                        ) : null}
                        {expanded ? <ChevronUpIcon size={16} className="text-slate-400" /> : <ChevronDownIcon size={16} className="text-slate-400" />}
                    </div>
                </div>
            </button>

            <AnimatePresence initial={false}>
                {expanded && !isInsufficient ? (
                    <motion.div
                        initial={{ height: 0, opacity: 0 }}
                        animate={{ height: "auto", opacity: 1 }}
                        exit={{ height: 0, opacity: 0 }}
                        transition={{ duration: 0.35, ease: [0.2, 0.8, 0.2, 1] }}
                        className="overflow-hidden border-t border-white/[0.06]"
                    >
                        {hasNoOdds ? (
                            <div className="space-y-2 px-4 py-3 text-sm text-slate-400">
                                <p>
                                    Modelo calculado (λ total: {match.model.lambda_total.toFixed(2)}) pero sin oportunidades para la casa seleccionada.
                                </p>
                                <OddsAvailabilityNotice availability={match.odds_availability} />
                            </div>
                        ) : (
                            <>
                                <div className="md:hidden">
                                    <div className="divide-y divide-white/[0.04]">
                                        {match.opportunities.map((opp, idx) => (
                                            <OpportunityMobileRow
                                                key={`${opp.market}-${opp.selection}`}
                                                opp={opp}
                                                isBest={idx === 0}
                                                matchId={match.match_id}
                                                homeTeam={toTitleCase(match.home_team)}
                                                awayTeam={toTitleCase(match.away_team)}
                                                kickoffUtc={match.kickoff_utc}
                                                isAdmin={isAdmin}
                                                isFocused={isFocused && opp.market === focusedMarket && opp.selection === focusedSelection}
                                            />
                                        ))}
                                        {showAllSelections && match.skipped_opportunities.map((opp) => (
                                            <div key={`skip-mobile-${opp.market}-${opp.selection}`} className="px-4 py-3 opacity-55">
                                                <div className="flex items-start justify-between gap-3">
                                                    <div className="min-w-0">
                                                        <p className="text-sm font-medium text-text-primary">
                                                            {MARKET_LABELS[opp.market] ?? opp.market} {formatSelection(opp.selection)}
                                                        </p>
                                                        <p className="mt-1 text-[11px] text-red-400/80">{opp.skip_reasons.join(" · ")}</p>
                                                    </div>
                                                    <span className="font-mono text-sm text-text-secondary">
                                                        {opp.pricing.best_available_odds?.toFixed(2) ?? "—"}
                                                    </span>
                                                </div>
                                            </div>
                                        ))}
                                    </div>
                                </div>
    

                            <div className="hidden overflow-x-auto md:block">
                                <table className="min-w-full text-sm table-row-hover">
                                    <thead className="border-b border-white/[0.08] text-left text-[11px] font-semibold text-slate-500 uppercase tracking-wider">
                                        <tr>
                                            <th className="px-3 py-2.5">Mercado</th>
                                            <th className="px-3 py-2.5">Selección</th>
                                            <th className="px-3 py-2.5 text-right hidden md:table-cell">P(blend)</th>
                                            <th className="px-3 py-2.5 text-right">Cuota</th>
                                            <th className="px-3 py-2.5 text-right hidden md:table-cell">Fair</th>
                                            <th className="px-3 py-2.5 text-right">EV</th>
                                            <th className="px-3 py-2.5 text-right hidden md:table-cell">Edge</th>
                                            <th className="px-3 py-2.5 text-right hidden md:table-cell">Stake</th>
                                            <th className="px-3 py-2.5 text-center hidden md:table-cell">Score</th>
                                            <th className="px-3 py-2.5">Conf.</th>
                                            <th className="px-3 py-2.5 text-center hidden md:table-cell">Fresh</th>
                                            <th className="px-3 py-2.5"></th>
                                        </tr>
                                    </thead>
                                    <tbody className="divide-y divide-white/[0.04]">
                                        {match.opportunities.map((opp, idx) => (
                                            <OpportunityRow
                                                key={`${opp.market}-${opp.selection}`}
                                                opp={opp}
                                                isBest={idx === 0}
                                                matchId={match.match_id}
                                                homeTeam={toTitleCase(match.home_team)}
                                                awayTeam={toTitleCase(match.away_team)}
                                                kickoffUtc={match.kickoff_utc}
                                                isAdmin={isAdmin}
                                                isFocused={isFocused && opp.market === focusedMarket && opp.selection === focusedSelection}
                                            />
                                        ))}
                                        {showAllSelections && match.skipped_opportunities.map((opp) => (
                                            <tr key={`skip-${opp.market}-${opp.selection}`} className="opacity-40">
                                                <td className="px-3 py-2 font-medium">
                                                    <span>{MARKET_LABELS[opp.market] ?? opp.market}</span>
                                                </td>
                                                <td className="px-3 py-2">{formatSelection(opp.selection)}</td>
                                                <td className="px-3 py-2 text-right font-mono hidden md:table-cell">{(opp.pricing.blended_prob * 100).toFixed(1)}%</td>
                                                <td className="px-3 py-2 text-right font-mono">{opp.pricing.best_available_odds?.toFixed(2) ?? "—"}</td>
                                                <td className="px-3 py-2 text-right font-mono hidden md:table-cell">{opp.pricing.blended_fair_odds.toFixed(2)}</td>
                                                <td className="px-3 py-2 text-right font-mono text-red-400/70">
                                                    {(opp.pricing.ev_blended * 100).toFixed(1)}%
                                                </td>
                                                <td className="px-3 py-2 text-right font-mono hidden md:table-cell">{(opp.pricing.blended_edge * 100).toFixed(1)}%</td>
                                                <td colSpan={2} className="px-3 py-2 text-xs text-red-400/80 hidden md:table-cell">
                                                    {opp.skip_reasons.join(" · ")}
                                                </td>
                                                <td className="px-3 py-2">
                                                    <span className="md:hidden text-[11px] text-red-400/80">{opp.skip_reasons.join(" · ")}</span>
                                                    <span className="hidden md:inline"><Badge variant="neutral">Skip</Badge></span>
                                                </td>
                                                <td className="hidden md:table-cell" />
                                                <td />
                                            </tr>
                                        ))}
                                    </tbody>
                                </table>
                            </div>
                            {match.skipped_opportunities.length > 0 ? (
                                <div className="border-t border-white/[0.04] px-4 py-2">
                                    <button
                                        type="button"
                                        onClick={() => setShowSkipped(!showSkipped)}
                                        className="text-xs text-slate-400 hover:text-slate-200 transition-colors"
                                    >
                                        {showSkipped ? "▲ Ocultar" : "▼ Ver"} {match.skipped_opportunities.length} descartadas
                                    </button>
                                    {showSkipped ? (
                                        <div className="mt-2 space-y-1 expand-enter">
                                            {match.skipped_opportunities.map((opp) => (
                                                <div key={`${opp.market}-${opp.selection}`} className="flex items-center gap-3 rounded-lg bg-white/[0.02] border border-white/[0.04] px-3 py-1.5 text-xs">
                                                    <span className="font-medium">{MARKET_LABELS[opp.market] ?? opp.market} {formatSelection(opp.selection)}</span>
                                                    <span className="text-red-400">{opp.skip_reasons.join(" · ")}</span>
                                                </div>
                                            ))}
                                        </div>
                                    ) : null}
                                </div>
                            ) : null}
                        </>
                    )}
                    </motion.div>
                ) : null}
            </AnimatePresence>
        </Card>
        </div>
    );
}

/* ── FilterPanel ─────────────────────────────────────── */

function FilterPanel({
    dateFrom, setDateFrom,
    dateTo, setDateTo,
    bookmaker, setBookmaker,
    markets, setMarkets,
    confidences, setConfidences,
    minEvPct, setMinEvPct,
    minEdgePct, setMinEdgePct,
    sortBy, setSortBy,
    onReset,
}: {
    dateFrom: string;
    setDateFrom: (v: string) => void;
    dateTo: string;
    setDateTo: (v: string) => void;
    bookmaker: BookmakerKey;
    setBookmaker: (v: BookmakerKey) => void;
    markets: Set<string>;
    setMarkets: (v: Set<string>) => void;
    confidences: Set<Confidence>;
    setConfidences: (v: Set<Confidence>) => void;
    minEvPct: number;
    setMinEvPct: (v: number) => void;
    minEdgePct: number;
    setMinEdgePct: (v: number) => void;
    sortBy: SortKey;
    setSortBy: (v: SortKey) => void;
    onReset: () => void;
}) {
    function toggleMarket(key: string) {
        const next = new Set(markets);
        if (next.has(key)) {
            if (next.size > 1) next.delete(key);
        } else {
            next.add(key);
        }
        setMarkets(next);
    }

    function toggleAllMarkets() {
        if (markets.size === ALL_MARKET_KEYS.length) {
            setMarkets(new Set([ALL_MARKET_KEYS[0]]));
        } else {
            setMarkets(new Set(ALL_MARKET_KEYS));
        }
    }

    function toggleConfidence(c: Confidence) {
        const next = new Set(confidences);
        if (next.has(c)) {
            if (next.size > 1) next.delete(c);
        } else {
            next.add(c);
        }
        setConfidences(next);
    }

    const isDefault =
        markets.size === ALL_MARKET_KEYS.length &&
        confidences.size === ALL_CONFIDENCES.length &&
        minEvPct === 0 &&
        minEdgePct === 0 &&
        sortBy === "kickoff";

    return (
        <div className="surface-elevated rounded-[1.5rem] p-4 space-y-4 animate-scale-in">
            {/* Row 0: Dates */}
            <div className="flex flex-wrap items-end gap-4">
                <div>
                    <label htmlFor="date-from" className="mb-2 block text-xs font-bold text-slate-300">
                        Desde
                    </label>
                    <input
                        id="date-from"
                        type="date"
                        value={dateFrom}
                        onChange={(e) => setDateFrom(e.target.value)}
                        className="dense-input w-full sm:w-auto text-xs font-mono"
                    />
                </div>
                <div>
                    <label htmlFor="date-to" className="mb-2 block text-xs font-bold text-slate-300">
                        Hasta
                    </label>
                    <input
                        id="date-to"
                        type="date"
                        value={dateTo}
                        onChange={(e) => setDateTo(e.target.value)}
                        className="dense-input w-full sm:w-auto text-xs font-mono"
                    />
                </div>
                <div className="min-w-[180px]">
                    <Select
                        id="bookmaker"
                        label="Casa"
                        value={bookmaker}
                        onChange={(e) => setBookmaker(e.target.value as BookmakerKey)}
                        className="min-h-10 rounded-[1rem] py-2 text-xs"
                    >
                        {BOOKMAKERS.map((item) => (
                            <option key={item.key} value={item.key}>
                                {item.label}
                            </option>
                        ))}
                    </Select>
                </div>
            </div>
            
            <div className="section-divider" />

            {/* Row 1: Markets */}
            <div>
                <div className="mb-2 flex items-center gap-2">
                    <span className="text-xs font-bold text-slate-300">Mercados</span>
                    <button
                        type="button"
                        onClick={toggleAllMarkets}
                        className="text-[11px] text-accent hover:text-accent-hover transition-colors"
                    >
                        {markets.size === ALL_MARKET_KEYS.length ? "Limpiar" : "Todos"}
                    </button>
                </div>
                <div className="flex flex-wrap gap-1.5">
                    {ALL_DISPLAY_MARKETS.map((m) => (
                        <button
                            key={m.key}
                            type="button"
                            onClick={() => toggleMarket(m.key)}
                            className="control-action min-h-[2.35rem] rounded-full px-3 py-1.5 text-xs"
                            data-active={markets.has(m.key)}
                        >
                            {MARKET_LABELS[m.key] ?? m.key}
                        </button>
                    ))}
                </div>
            </div>

            <div className="section-divider" />

            {/* Row 2: Confidence + thresholds + sort */}
            <div className="flex flex-wrap items-end gap-4">
                <div>
                    <span className="mb-2 block text-xs font-bold text-slate-300">Confianza</span>
                    <div className="segmented-shell rounded-full">
                        {ALL_CONFIDENCES.map((c) => (
                            <button
                                key={c}
                                type="button"
                                onClick={() => toggleConfidence(c)}
                                className="segmented-pill rounded-full px-3"
                                data-active={confidences.has(c)}
                            >
                                {c}
                            </button>
                        ))}
                    </div>
                </div>

                <div>
                    <label htmlFor="min-ev" className="mb-2 block text-xs font-bold text-slate-300">
                        EV min %
                    </label>
                    <input
                        id="min-ev"
                        type="number"
                        min={0}
                        max={50}
                        step={0.5}
                        value={minEvPct}
                        onChange={(e) => setMinEvPct(Math.max(0, Number(e.target.value) || 0))}
                        className="dense-input w-20 text-xs font-mono"
                    />
                </div>

                <div>
                    <label htmlFor="min-edge" className="mb-2 block text-xs font-bold text-slate-300">
                        Edge min %
                    </label>
                    <input
                        id="min-edge"
                        type="number"
                        min={0}
                        max={50}
                        step={0.5}
                        value={minEdgePct}
                        onChange={(e) => setMinEdgePct(Math.max(0, Number(e.target.value) || 0))}
                        className="dense-input w-20 text-xs font-mono"
                    />
                </div>

                <div>
                    <label htmlFor="sort-by" className="mb-2 block text-xs font-bold text-slate-300">
                        Ordenar por
                    </label>
                    <select
                        id="sort-by"
                        value={sortBy}
                        onChange={(e) => setSortBy(e.target.value as SortKey)}
                        className="dense-input text-xs font-mono"
                    >
                        {SORT_OPTIONS.map((o) => (
                            <option key={o.key} value={o.key}>{o.label}</option>
                        ))}
                    </select>
                </div>

                {!isDefault ? (
                    <Button variant="ghost" size="sm" onClick={onReset}>
                        Reset
                    </Button>
                ) : null}
            </div>
        </div>
    );
}

/* ── Main Page ───────────────────────────────────────── */

function MatchAnalysisPageInner() {
    const { isAdmin } = useAdminSession();
    const { setBottomAccessory } = useMobileChrome();
    const searchParams = useSearchParams();
    const [competition, setCompetition] = useState<CompetitionCode>("WC");
    const [bookmaker, setBookmaker] = useState<BookmakerKey>(DEFAULT_BOOKMAKER);

    // Date range (configurable)
    const [dateFrom, setDateFrom] = useState(() => toDateStr(new Date()));
    const [dateTo, setDateTo] = useState(() => toDateStr(new Date(Date.now() + 7 * 86400000)));

    // Advanced filters
    const [showFilters, setShowFilters] = useState(false);
    const [showAllSelections, setShowAllSelections] = useState(false);
    const [markets, setMarkets] = useState(() => new Set(ALL_MARKET_KEYS));
    const [confidences, setConfidences] = useState<Set<Confidence>>(() => new Set(ALL_CONFIDENCES));
    const [minEvPct, setMinEvPct] = useState(0);
    const [minEdgePct, setMinEdgePct] = useState(0);
    const [sortBy, setSortBy] = useState<SortKey>("kickoff");
    const focusMatchId = useMemo(() => {
        const raw = searchParams.get("match_id");
        if (!raw) return null;
        const parsed = Number(raw);
        return Number.isInteger(parsed) && parsed > 0 ? parsed : null;
    }, [searchParams]);
    const focusMarket = useMemo(() => searchParams.get("market")?.trim().toUpperCase() ?? null, [searchParams]);
    const focusSelection = useMemo(() => searchParams.get("selection")?.trim().toUpperCase() ?? null, [searchParams]);

    useEffect(() => {
        const urlCompetition = searchParams.get("competition");
        if (urlCompetition && COMPETITIONS.some((item) => item.code === urlCompetition) && urlCompetition !== competition) {
            setCompetition(urlCompetition as CompetitionCode);
        }

        const urlBookmaker = searchParams.get("bookmaker");
        if (urlBookmaker && BOOKMAKERS.some((item) => item.key === urlBookmaker) && urlBookmaker !== bookmaker) {
            setBookmaker(urlBookmaker as BookmakerKey);
        }

        const urlFrom = searchParams.get("from");
        if (urlFrom && parseDateInputToUtcStart(urlFrom) && urlFrom !== dateFrom) {
            setDateFrom(urlFrom);
        }

        const urlTo = searchParams.get("to");
        if (urlTo && parseDateInputToUtcEnd(urlTo) && urlTo !== dateTo) {
            setDateTo(urlTo);
        }
    }, [bookmaker, competition, dateFrom, dateTo, searchParams]);

    function resetFilters() {
        setMarkets(new Set(ALL_MARKET_KEYS));
        setConfidences(new Set(ALL_CONFIDENCES));
        setMinEvPct(0);
        setMinEdgePct(0);
        setSortBy("kickoff");
    }

    const activeFilterCount = useMemo(() => {
        let count = 0;
        if (markets.size < ALL_MARKET_KEYS.length) count++;
        if (confidences.size < ALL_CONFIDENCES.length) count++;
        if (minEvPct > 0) count++;
        if (minEdgePct > 0) count++;
        if (sortBy !== "kickoff") count++;
        return count;
    }, [markets, confidences, minEvPct, minEdgePct, sortBy]);

    const mobileAccessory = useMemo(
        () => (
            <MatchAnalysisMobileAccessory
                competition={competition}
                setCompetition={setCompetition}
                bookmaker={bookmaker}
                setBookmaker={setBookmaker}
                showFilters={showFilters}
                setShowFilters={setShowFilters}
                activeFilterCount={activeFilterCount}
            />
        ),
        [activeFilterCount, bookmaker, competition, showFilters],
    );

    useEffect(() => {
        setBottomAccessory(mobileAccessory);
    }, [mobileAccessory, setBottomAccessory]);

    // API query with date range
    const fromISO = useMemo(
        () => parseDateInputToUtcStart(dateFrom) ?? parseDateInputToUtcStart(toDateStr(new Date())) ?? new Date().toISOString(),
        [dateFrom],
    );
    const toISO = useMemo(
        () => parseDateInputToUtcEnd(dateTo) ?? parseDateInputToUtcEnd(toDateStr(new Date(Date.now() + 7 * 86400000))) ?? new Date().toISOString(),
        [dateTo],
    );

    const query = useQuery({
        queryKey: ["match-analysis", competition, bookmaker, fromISO, toISO],
        queryFn: () => fetchMatchAnalysis({ competition, bookmaker, from: fromISO, to: toISO }),
        refetchInterval: 5 * 60 * 1000,
    });

    // Client-side filtering + sorting
    const { filteredMatches, totalOppsRaw, totalOppsFiltered } = useMemo(() => {
        if (!query.data) return { filteredMatches: [], totalOppsRaw: 0, totalOppsFiltered: 0 };

        let totalRaw = 0;
        let totalFiltered = 0;

        const mapped = query.data.matches.map((match) => {
            const isInsufficient = match.model.basis === "insufficient_data";
            if (isInsufficient) return match;

            totalRaw += match.opportunities.length;

            const filteredOpps = match.opportunities.filter((opp) => {
                if (!markets.has(opp.market)) return false;
                if (!confidences.has(opp.confidence)) return false;
                if (opp.pricing.ev_blended * 100 < minEvPct) return false;
                if (opp.pricing.blended_edge * 100 < minEdgePct) return false;
                return true;
            });

            totalFiltered += filteredOpps.length;

            return {
                ...match,
                opportunities: filteredOpps,
                opportunities_count: filteredOpps.length,
                best_bet: filteredOpps.length > 0 ? filteredOpps[0] : null,
            };
        });

        const sorted = mapped.sort((a, b) => {
            if (focusMatchId != null) {
                const aFocused = a.match_id === focusMatchId ? 1 : 0;
                const bFocused = b.match_id === focusMatchId ? 1 : 0;
                if (aFocused !== bFocused) {
                    return bFocused - aFocused;
                }
            }
            if (sortBy === "kickoff") {
                const kickoffDelta = new Date(a.kickoff_utc).getTime() - new Date(b.kickoff_utc).getTime();
                if (kickoffDelta !== 0) return kickoffDelta;
            }
            const aScore = getBestMetric(a, sortBy);
            const bScore = getBestMetric(b, sortBy);
            return bScore - aScore;
        });

        return { filteredMatches: sorted, totalOppsRaw: totalRaw, totalOppsFiltered: totalFiltered };
    }, [query.data, markets, confidences, minEvPct, minEdgePct, sortBy, focusMatchId]);

    return (
        <section>
            <div className="mb-5 flex flex-col gap-4">
                <div className="w-full">
                    <h1 className="text-2xl font-black tracking-tight leading-tight md:whitespace-nowrap">
                        <span className="text-gradient-accent">Análisis</span> Multi-Mercado
                    </h1>
                    <p className="mt-1 text-sm text-slate-500">
                        Fair odds · Repricing · Filtro compuesto · Riesgo ajustado
                    </p>
                </div>

                {/* Filters and Controls - Vertically stacked on mobile, standard flex on desktop */}
                <div
                    className="toolbar-shell mb-4 hidden items-center gap-3 px-3 py-3 md:flex md:mb-0"
                    data-testid="match-analysis-desktop-toolbar"
                >
                    <div className="desktop-rail overflow-x-auto scrollbar-none">
                        <div className="desktop-rail-group shrink-0" data-testid="match-analysis-desktop-competition-group">
                            {COMPETITIONS.map((c) => {
                                const isActive = competition === c.code;
                                return (
                                    <button
                                        key={c.code}
                                        type="button"
                                        onClick={() => setCompetition(c.code as CompetitionCode)}
                                        className="desktop-rail-segment min-w-[3.5rem] shrink-0"
                                        data-active={isActive}
                                    >
                                        {isActive ? <LiquidActivePill layoutId="match-analysis-desktop-competition-pill" /> : null}
                                        {COMP_LOGO_MAP[c.code] ? (
                                            <img src={COMP_LOGO_MAP[c.code]} alt={c.label} className={`h-5 w-5 object-contain opacity-90 ${c.code === "WC" ? "" : "brightness-0 invert"}`} />
                                        ) : null}
                                        <span>{c.label}</span>
                                    </button>
                                );
                            })}
                        </div>

                        <span className="desktop-rail-divider" aria-hidden="true" />

                        <div className="desktop-rail-group shrink-0" data-testid="match-analysis-desktop-bookmaker-group">
                            {BOOKMAKERS.map((b) => {
                                const isActive = bookmaker === b.key;
                                return (
                                    <button
                                        key={b.key}
                                        type="button"
                                        onClick={() => setBookmaker(b.key as BookmakerKey)}
                                        className="desktop-rail-segment min-w-[4.25rem] shrink-0"
                                        data-active={isActive}
                                    >
                                        {isActive ? <LiquidActivePill layoutId="match-analysis-desktop-bookmaker-pill" /> : null}
                                        <BookmakerBrand bookmakerKey={b.key} size="md" active={isActive} />
                                    </button>
                                );
                            })}
                        </div>

                        <span className="desktop-rail-divider ml-auto" aria-hidden="true" />

                        <div className="desktop-rail-group shrink-0" data-testid="match-analysis-desktop-actions">
                            <button
                                type="button"
                                onClick={() => setShowAllSelections(!showAllSelections)}
                                className="desktop-rail-action min-w-[132px]"
                                data-active={showAllSelections}
                                title="Incluir selecciones descartadas por el filtro en la tabla"
                            >
                                <TargetIcon size={14} />
                                {showAllSelections ? "Todas" : "Mostrar todas"}
                            </button>

                            <button
                                type="button"
                                onClick={() => setShowFilters(!showFilters)}
                                className="desktop-rail-action min-w-[108px]"
                                data-active={showFilters || activeFilterCount > 0}
                            >
                                <SettingsIcon size={14} />
                                Filtros
                                {activeFilterCount > 0 ? (
                                    <span className="ml-0.5 rounded-full bg-accent/30 px-1.5 py-0.5 text-[10px] font-bold text-accent">
                                        {activeFilterCount}
                                    </span>
                                ) : null}
                            </button>
                        </div>
                    </div>
                </div>
            </div>

            <LiquidContentTransition
                transitionKey={`${competition}-${bookmaker}-${dateFrom}-${dateTo}-${showAllSelections}-${activeFilterCount}`}
                className="relative"
            >
            {/* Filter panel */}
            {showFilters ? (
                <div className="mb-4">
                    <FilterPanel
                        dateFrom={dateFrom}
                        setDateFrom={setDateFrom}
                        dateTo={dateTo}
                        setDateTo={setDateTo}
                        bookmaker={bookmaker}
                        setBookmaker={setBookmaker}
                        markets={markets}
                        setMarkets={setMarkets}
                        confidences={confidences}
                        setConfidences={setConfidences}
                        minEvPct={minEvPct}
                        setMinEvPct={setMinEvPct}
                        minEdgePct={minEdgePct}
                        setMinEdgePct={setMinEdgePct}
                        sortBy={sortBy}
                        setSortBy={setSortBy}
                        onReset={resetFilters}
                    />
                </div>
            ) : null}

            {/* Loading */}
            {query.isLoading ? (
                <div className="grid gap-4">
                    <SkeletonCard />
                    <SkeletonCard />
                    <SkeletonCard />
                </div>
            ) : null}

            {/* Error */}
            {query.isError ? (
                <QueryError error={query.error} fallbackMessage="No se pudo cargar el análisis." />
            ) : null}

            {/* Stats bar */}
            {query.data ? (
                <div className="mb-5 flex flex-wrap items-center gap-2 text-[11px] md:text-xs">
                    <span className="rounded-md bg-white/[0.04] px-2 py-1 font-mono text-slate-400 border border-white/[0.06]">{query.data.model_name}</span>
                    <span className="text-slate-500">{query.data.matches.length} partidos</span>
                    {activeFilterCount > 0 ? (
                        <span className="rounded-full border border-emerald-500/30 px-2.5 py-1 font-semibold text-emerald-400 flex items-center gap-1.5">
                            <span className="h-1.5 w-1.5 rounded-full bg-emerald-500"></span>
                            {totalOppsFiltered} / {totalOppsRaw} value bets
                        </span>
                    ) : (
                        <span className="rounded-full border border-emerald-500/30 px-2.5 py-1 font-semibold text-emerald-400 flex items-center gap-1.5">
                            <span className="h-1.5 w-1.5 rounded-full bg-emerald-500"></span>
                            {query.data.total_opportunities} value bets
                        </span>
                    )}
                    <span className="rounded-full border border-amber-500/30 px-2.5 py-1 font-semibold text-amber-500 flex items-center gap-1.5">
                        <span className="h-1.5 w-1.5 rounded-full bg-amber-500"></span>
                        {query.data.total_skipped} descartados
                    </span>
                    <span className="w-full mt-1 lg:mt-0 lg:w-auto lg:ml-auto text-slate-500">
                        {query.data.total_opportunities + query.data.total_skipped} selecciones analizadas
                        <span className="mx-2 text-white/10 hidden md:inline">|</span>
                        <span className="hidden md:inline">{query.data.skipped_insufficient_data} sin datos ({query.data.xg_fallback_mode})</span>
                    </span>
                </div>
            ) : null}

            {/* Empty state */}
            {query.data && filteredMatches.length === 0 ? (
                <EmptyState
                    icon={<ChartIcon size={40} />}
                    title={activeFilterCount > 0 ? "Sin resultados con estos filtros" : "Sin partidos programados"}
                    description={activeFilterCount > 0
                        ? "Ajusta los filtros para ver más oportunidades."
                        : "No hay partidos en el rango seleccionado para esta competición."
                    }
                />
            ) : null}

            {/* Match cards */}
            <div className="grid gap-3">
                {filteredMatches.map((match) => (
                    <MatchCard
                        key={match.match_id}
                        match={match}
                        showAllSelections={showAllSelections}
                        isAdmin={isAdmin}
                        isFocused={focusMatchId === match.match_id}
                        focusedMarket={focusMatchId === match.match_id ? focusMarket : null}
                        focusedSelection={focusMatchId === match.match_id ? focusSelection : null}
                    />
                ))}
            </div>
            </LiquidContentTransition>
        </section>
    );
}

export default function MatchAnalysisPage() {
    return (
        <Suspense fallback={<section><SkeletonCard /></section>}>
            <MatchAnalysisPageInner />
        </Suspense>
    );
}
