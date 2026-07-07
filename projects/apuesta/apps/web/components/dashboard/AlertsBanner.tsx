"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import type {
  CompetitionCode,
  Confidence,
  EnhancedMarketOpportunityItem,
  EnhancedMatchAnalysisItem,
} from "@shared/types";
import { fetchMatchAnalysis } from "@/lib/api";
import {
  loadAlertSettings,
  loadDismissedAlertIds,
  saveAlertSettings,
  saveDismissedAlertIds,
  type AlertSettings,
} from "@/lib/alerts-store";
import { useAdminSession } from "@/lib/admin-session";
import { useBetSlip } from "@/lib/bet-slip-store";
import { COMPETITIONS, DEFAULT_BOOKMAKER, getBookmakerLabel } from "@/lib/constants";
import { getLocalDayRange } from "@/lib/date";
import { BookmakerBrand } from "@/components/branding/BookmakerBrand";
import { useToast } from "@/components/ui/Toast";
import { MARKET_LABELS, SELECTION_LABELS, CONFIDENCE_MAP, shortTeamName } from "@/lib/format";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import {
  BellIcon,
  PlusIcon,
  CheckIcon,
  SettingsIcon,
  AlertIcon,
  XIcon,
  ChevronDownIcon,
  ChevronUpIcon,
} from "@/components/icons";

/* ── Types ─────────────────────────────────────── */

interface AlertItem {
  id: string; // matchId-market-selection
  match_id: number;
  home_team: string;
  away_team: string;
  kickoff_utc: string;
  competition: CompetitionCode;
  market: string;
  selection: string;
  bookmaker_key: string;
  bookmaker_label: string;
  odds: number;
  fair_odds: number;
  ev_pct: number;
  edge_pct: number;
  confidence: string;
  composite_score: number;
  stake_units: number;
  priority_score: number;
  severity: "critical" | "high" | "watch";
}

const COMPS: CompetitionCode[] = COMPETITIONS.map((item) => item.code);
const POLL_INTERVAL = 2 * 60_000; // 2 minutes

/* ── Helpers ───────────────────────────────────── */

function makeAlertId(matchId: number, market: string, selection: string) {
  return `${matchId}-${market}-${selection}`;
}

function fmtTime(iso: string): string {
  return new Date(iso).toLocaleTimeString("es-ES", { hour: "2-digit", minute: "2-digit" });
}

function hoursUntilKickoff(iso: string): number {
  return (new Date(iso).getTime() - Date.now()) / 3_600_000;
}

function priorityScoreForOpportunity(
  opp: EnhancedMarketOpportunityItem,
  kickoffUtc: string,
): number {
  const evPct = opp.pricing.ev_blended * 100;
  const kickoffHours = hoursUntilKickoff(kickoffUtc);
  const urgencyBoost =
    kickoffHours <= 1 ? 22 :
    kickoffHours <= 3 ? 16 :
    kickoffHours <= 6 ? 10 :
    kickoffHours <= 12 ? 5 : 0;
  const confidenceBoost =
    opp.confidence === "HIGH" ? 12 :
    opp.confidence === "MEDIUM" ? 6 : 0;

  return (opp.composite_score * 100) + (evPct * 2.25) + urgencyBoost + confidenceBoost;
}

function severityForAlert(
  confidence: string,
  evPct: number,
  kickoffUtc: string,
): AlertItem["severity"] {
  const kickoffHours = hoursUntilKickoff(kickoffUtc);
  if (confidence === "HIGH" && evPct >= 6 && kickoffHours <= 6) {
    return "critical";
  }
  if (confidence === "HIGH" || evPct >= 4.5 || kickoffHours <= 3) {
    return "high";
  }
  return "watch";
}

function severityStyles(severity: AlertItem["severity"]) {
  if (severity === "critical") {
    return {
      row: "border-red-500/25 bg-red-500/[0.05] hover:border-red-500/35",
      badge: "danger" as const,
      label: "Critical",
    };
  }

  if (severity === "high") {
    return {
      row: "border-amber-500/20 bg-amber-500/[0.04] hover:border-amber-500/30",
      badge: "warning" as const,
      label: "High",
    };
  }

  return {
    row: "border-white/[0.08] bg-white/[0.02] hover:border-white/[0.14]",
    badge: "info" as const,
    label: "Watch",
  };
}

function extractAlerts(
  matches: EnhancedMatchAnalysisItem[],
  settings: AlertSettings,
): AlertItem[] {
  const results: AlertItem[] = [];

  for (const match of matches) {
    for (const opp of match.opportunities) {
      const evPct = opp.pricing.ev_blended * 100;
      if (evPct < settings.minEvPct) continue;
      if (!settings.confidenceLevels.includes(opp.confidence)) continue;

      results.push({
        id: makeAlertId(match.match_id, opp.market, opp.selection),
        match_id: match.match_id,
        home_team: match.home_team,
        away_team: match.away_team,
        kickoff_utc: match.kickoff_utc,
        competition: match.competition,
        market: opp.market,
        selection: opp.selection,
        bookmaker_key: opp.pricing.best_bookmaker ?? DEFAULT_BOOKMAKER,
        bookmaker_label: getBookmakerLabel(opp.pricing.best_bookmaker ?? DEFAULT_BOOKMAKER) ?? DEFAULT_BOOKMAKER,
        odds: opp.pricing.best_available_odds ?? 0,
        fair_odds: opp.pricing.blended_fair_odds,
        ev_pct: evPct,
        edge_pct: opp.pricing.blended_edge * 100,
        confidence: opp.confidence,
        composite_score: opp.composite_score,
        stake_units: opp.risk.stake_units,
        priority_score: priorityScoreForOpportunity(opp, match.kickoff_utc),
        severity: severityForAlert(opp.confidence, evPct, match.kickoff_utc),
      });
    }
  }

  return results.sort((a, b) => b.priority_score - a.priority_score);
}

/** Send a browser notification if the tab is not focused and permission is granted. */
function sendBrowserNotification(title: string, body: string) {
  if (typeof window === "undefined") return;
  if (!("Notification" in window)) return;
  if (Notification.permission !== "granted") return;
  if (document.hasFocus()) return;

  try {
    new Notification(title, {
      body,
      icon: "/favicon.ico",
      tag: "apuesta-alert",
    });
  } catch {
    // Notification constructor can throw in some contexts
  }
}

/** Request browser notification permission. */
async function requestNotificationPermission(): Promise<boolean> {
  if (typeof window === "undefined") return false;
  if (!("Notification" in window)) return false;
  if (Notification.permission === "granted") return true;
  if (Notification.permission === "denied") return false;

  const result = await Notification.requestPermission();
  return result === "granted";
}

/* ── Alert Row ─────────────────────────────────── */

function AlertRow({
  alert,
  onDismiss,
  isAdmin,
}: {
  alert: AlertItem;
  onDismiss: (id: string) => void;
  isAdmin: boolean;
}) {
  const { addItem, isInSlip } = useBetSlip();
  const alreadyIn = isInSlip(alert.match_id, alert.market, alert.selection);
  const severity = severityStyles(alert.severity);

  return (
    <div className={`flex items-center gap-2 rounded-lg border px-3 py-2 transition ${severity.row}`}>
      {/* Teams */}
      <div className="flex min-w-0 flex-1 items-center gap-1.5">
        <span className="text-xs font-medium text-slate-200 truncate">
          {shortTeamName(alert.home_team)} vs {shortTeamName(alert.away_team)}
        </span>
        <span className="text-[10px] text-slate-600">{fmtTime(alert.kickoff_utc)}</span>
      </div>

      {/* Market + Selection */}
      <span className="hidden sm:inline rounded bg-white/[0.06] px-1.5 py-0.5 text-[10px] font-medium text-slate-400">
        {MARKET_LABELS[alert.market] ?? alert.market}
      </span>
      <span className="text-xs font-semibold text-white">
        {SELECTION_LABELS[alert.selection] ?? alert.selection}
      </span>
      <span className="hidden md:inline rounded-full border border-white/10 bg-white/[0.03] px-2 py-1">
        <BookmakerBrand bookmakerKey={alert.bookmaker_key} size="sm" active />
      </span>

      {/* Odds */}
      <span className="text-sm font-black text-accent tabular-nums">{alert.odds.toFixed(2)}</span>

      {/* EV */}
      <span className="text-xs font-semibold text-emerald-400 tabular-nums">
        +{alert.ev_pct.toFixed(1)}%
      </span>

      {/* Confidence */}
      <Badge variant={severity.badge}>
        {severity.label}
      </Badge>
      <Badge variant={CONFIDENCE_MAP[alert.confidence as Confidence]}>
        {alert.confidence}
      </Badge>

      {/* Add to slip */}
      {isAdmin ? (
        <Button
          variant={alreadyIn ? "ghost" : "primary"}
          size="sm"
          icon={alreadyIn ? <CheckIcon size={12} /> : <PlusIcon size={12} />}
          disabled={alreadyIn}
          onClick={() => {
            if (!alreadyIn) {
              addItem({
                match_id: alert.match_id,
                home_team: alert.home_team,
                away_team: alert.away_team,
                kickoff_utc: alert.kickoff_utc,
                market: alert.market,
                selection: alert.selection,
                odds: alert.odds,
                fair_odds: alert.fair_odds,
                ev_pct: alert.ev_pct,
                edge_pct: alert.edge_pct,
                confidence: alert.confidence,
                suggested_stake: alert.stake_units,
              });
            }
          }}
        >
          <span className="hidden sm:inline">{alreadyIn ? "En slip" : "Slip"}</span>
        </Button>
      ) : null}

      {/* Dismiss */}
      <button
        type="button"
        onClick={() => onDismiss(alert.id)}
        className="shrink-0 text-slate-600 hover:text-slate-400 transition-colors"
        title="Descartar alerta"
      >
        <XIcon size={14} />
      </button>
    </div>
  );
}

/* ── Settings Panel ───────────────────────────── */

function SettingsPanel({
  settings,
  onChange,
  onClose,
}: {
  settings: AlertSettings;
  onChange: (s: AlertSettings) => void;
  onClose: () => void;
}) {
  return (
    <div className="mt-2 rounded-lg border border-white/10 bg-white/[0.03] p-3 space-y-3">
      <div className="flex items-center justify-between">
        <span className="text-xs font-semibold text-slate-300">Configurar Alertas</span>
        <button type="button" onClick={onClose} className="text-slate-500 hover:text-slate-300">
          <XIcon size={14} />
        </button>
      </div>

      {/* EV Threshold */}
      <div className="flex items-center gap-3">
        <label className="text-[11px] text-slate-400 w-28 shrink-0">EV mínimo (%)</label>
        <input
          type="number"
          min={0}
          max={50}
          step={0.5}
          value={settings.minEvPct}
          onChange={(e) => {
            const val = Number.parseFloat(e.target.value);
            if (!Number.isNaN(val)) onChange({ ...settings, minEvPct: val });
          }}
          className="w-20 rounded-md border border-white/10 bg-white/[0.04] px-2 py-1 text-xs text-white focus:border-accent focus:outline-none"
        />
      </div>

      {/* Confidence */}
      <div className="flex items-center gap-3">
        <span className="text-[11px] text-slate-400 w-28 shrink-0">Confianza</span>
        <div className="flex gap-2">
          {(["HIGH", "MEDIUM", "LOW"] as const).map((level) => {
            const active = settings.confidenceLevels.includes(level);
            return (
              <button
                key={level}
                type="button"
                onClick={() => {
                  const next = active
                    ? settings.confidenceLevels.filter((l) => l !== level)
                    : [...settings.confidenceLevels, level];
                  if (next.length > 0) onChange({ ...settings, confidenceLevels: next });
                }}
                className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold transition ${
                  active
                    ? "border-accent/50 bg-accent/15 text-accent"
                    : "border-white/10 bg-white/[0.03] text-slate-500 hover:text-slate-300"
                }`}
              >
                {level}
              </button>
            );
          })}
        </div>
      </div>

      {/* Browser notifications toggle */}
      <div className="flex items-center gap-3">
        <label className="text-[11px] text-slate-400 w-28 shrink-0">Notificaciones</label>
        <button
          type="button"
          onClick={async () => {
            if (!settings.browserNotifications) {
              const granted = await requestNotificationPermission();
              onChange({ ...settings, browserNotifications: granted });
            } else {
              onChange({ ...settings, browserNotifications: false });
            }
          }}
          className={`relative h-5 w-9 rounded-full transition ${
            settings.browserNotifications ? "bg-accent" : "bg-white/10"
          }`}
        >
          <span
            className={`absolute top-0.5 h-4 w-4 rounded-full bg-white transition-transform ${
              settings.browserNotifications ? "translate-x-4" : "translate-x-0.5"
            }`}
          />
        </button>
        <span className="text-[10px] text-slate-600">
          {settings.browserNotifications ? "Activas" : "Desactivadas"}
        </span>
      </div>
    </div>
  );
}

/* ── Main Banner ──────────────────────────────── */

export function AlertsBanner({ excludedAlertIds = [] }: { excludedAlertIds?: string[] }) {
  const { isAdmin } = useAdminSession();
  const { toast } = useToast();
  const [settings, setSettings] = useState<AlertSettings>(loadAlertSettings);
  const [showSettings, setShowSettings] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [severityFilter, setSeverityFilter] = useState<"all" | AlertItem["severity"]>("all");
  const [dismissedIds, setDismissedIds] = useState<Set<string>>(() => new Set(loadDismissedAlertIds()));
  const seenIdsRef = useRef<Set<string>>(new Set());
  const initialLoadRef = useRef(true);
  const excludedSet = useMemo(() => new Set(excludedAlertIds), [excludedAlertIds]);

  // Persist settings whenever they change
  const updateSettings = useCallback((next: AlertSettings) => {
    setSettings(next);
    saveAlertSettings(next);
  }, []);

  const { from, to } = useMemo(() => getLocalDayRange(), []);

  // One query per competition, all with 2-min polling
  const anPD = useQuery({
    queryKey: ["alert-an", "PD", from],
    queryFn: () => fetchMatchAnalysis({ competition: "PD", bookmaker: DEFAULT_BOOKMAKER, from, to }),
    staleTime: POLL_INTERVAL,
    refetchInterval: POLL_INTERVAL,
    enabled: settings.enabled,
  });
  const anCL = useQuery({
    queryKey: ["alert-an", "CL", from],
    queryFn: () => fetchMatchAnalysis({ competition: "CL", bookmaker: DEFAULT_BOOKMAKER, from, to }),
    staleTime: POLL_INTERVAL,
    refetchInterval: POLL_INTERVAL,
    enabled: settings.enabled,
  });
  const loading = anPD.isLoading || anCL.isLoading;

  // Extract alerts from all competition data
  const alerts = useMemo(() => {
    if (!settings.enabled) return [];
    const allMatches: EnhancedMatchAnalysisItem[] = [];
    for (const data of [anPD.data, anCL.data]) {
      if (data) allMatches.push(...data.matches);
    }
    return extractAlerts(allMatches, settings).filter((alert) => !excludedSet.has(alert.id));
  }, [anPD.data, anCL.data, excludedSet, settings]);

  // Detect NEW alerts and fire toast / browser notification
  useEffect(() => {
    if (loading || !settings.enabled) return;

    // On first load, just seed the seen set — don't toast
    if (initialLoadRef.current) {
      initialLoadRef.current = false;
      for (const a of alerts) seenIdsRef.current.add(a.id);
      return;
    }

    const newAlerts = alerts.filter((a) => !seenIdsRef.current.has(a.id));
    for (const a of newAlerts) {
      seenIdsRef.current.add(a.id);

      const label = `${shortTeamName(a.home_team)} vs ${shortTeamName(a.away_team)} · ${
        MARKET_LABELS[a.market] ?? a.market
      } ${SELECTION_LABELS[a.selection] ?? a.selection} · ${a.bookmaker_label} · +${a.ev_pct.toFixed(1)}% EV`;

      toast("warning", label);

      if (settings.browserNotifications) {
        sendBrowserNotification(
          "Value Bet Detectada",
          label,
        );
      }
    }
  }, [alerts, loading, settings, toast]);

  // Filter out dismissed alerts
  const visibleAlerts = useMemo(
    () => alerts.filter((a) => !dismissedIds.has(a.id) && !excludedSet.has(a.id)),
    [alerts, dismissedIds, excludedSet],
  );
  const dismissedVisibleCount = useMemo(
    () => alerts.filter((a) => dismissedIds.has(a.id)).length,
    [alerts, dismissedIds],
  );
  const filteredAlerts = useMemo(
    () => (severityFilter === "all" ? visibleAlerts : visibleAlerts.filter((alert) => alert.severity === severityFilter)),
    [severityFilter, visibleAlerts],
  );

  const handleDismiss = useCallback((id: string) => {
    setDismissedIds((prev) => new Set(prev).add(id));
  }, []);

  const handleRestoreDismissed = useCallback(() => {
    setDismissedIds(new Set());
  }, []);

  useEffect(() => {
    saveDismissedAlertIds(dismissedIds);
  }, [dismissedIds]);

  // Don't render if disabled or no alerts
  if (!settings.enabled || (visibleAlerts.length === 0 && !showSettings)) return null;

  return (
    <section>
      {/* Header */}
      <div className="mb-2 flex items-center justify-between">
        <button
          type="button"
          onClick={() => setCollapsed((p) => !p)}
          className="flex items-center gap-2 text-sm font-bold text-amber-300 hover:text-amber-200 transition-colors"
        >
          <BellIcon size={16} className="text-amber-400" />
          Excepciones operativas
          <Badge variant="warning" dot>
            {visibleAlerts.length}
          </Badge>
          {collapsed ? <ChevronDownIcon size={14} /> : <ChevronUpIcon size={14} />}
        </button>

        <div className="flex items-center gap-2">
          {dismissedVisibleCount > 0 ? (
            <button
              type="button"
              onClick={handleRestoreDismissed}
              className="text-[11px] font-medium text-slate-400 transition-colors hover:text-slate-200"
            >
              Recuperar descartadas ({dismissedVisibleCount})
            </button>
          ) : null}
          <button
            type="button"
            onClick={() => setShowSettings((p) => !p)}
            className={`rounded-md p-1 transition ${
              showSettings ? "bg-white/10 text-accent" : "text-slate-500 hover:text-slate-300"
            }`}
            title="Configurar alertas"
          >
            <SettingsIcon size={14} />
          </button>
          <Link
            href="/match-analysis"
            className="text-xs font-medium text-accent hover:underline"
          >
            Ver análisis →
          </Link>
        </div>
      </div>

      {/* Settings panel */}
      {showSettings ? (
        <SettingsPanel
          settings={settings}
          onChange={updateSettings}
          onClose={() => setShowSettings(false)}
        />
      ) : null}

      {!collapsed && visibleAlerts.length > 0 ? (
        <>
          <div className="mb-3 rounded-[1rem] border border-white/[0.08] bg-white/[0.03] px-3 py-3 text-xs text-text-secondary">
            Solo se muestran excepciones fuera del trade principal: kickoff cercano, señales secundarias con urgencia o alertas que merecen revisión aparte.
          </div>
          <div className="mb-3 flex flex-wrap items-center gap-2">
            {[
              ["all", `Todas (${visibleAlerts.length})`],
              ["critical", `Critical (${visibleAlerts.filter((alert) => alert.severity === "critical").length})`],
              ["high", `High (${visibleAlerts.filter((alert) => alert.severity === "high").length})`],
              ["watch", `Watch (${visibleAlerts.filter((alert) => alert.severity === "watch").length})`],
            ].map(([value, label]) => (
              <button
                key={value}
                type="button"
                aria-pressed={severityFilter === value}
                onClick={() => setSeverityFilter(value as "all" | AlertItem["severity"])}
                className={`rounded-full border px-2.5 py-1 text-[11px] font-semibold transition ${
                  severityFilter === value
                    ? "border-accent/40 bg-accent/12 text-accent"
                    : "border-white/10 bg-white/[0.03] text-slate-500 hover:text-slate-200"
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        </>
      ) : null}

      {/* Alert rows */}
      {!collapsed && filteredAlerts.length > 0 ? (
        <div className="space-y-1.5">
          {filteredAlerts.map((alert) => (
            <AlertRow key={alert.id} alert={alert} onDismiss={handleDismiss} isAdmin={isAdmin} />
          ))}
        </div>
      ) : null}

      {!collapsed && visibleAlerts.length === 0 && !showSettings ? (
        <div className="py-1">
          <p className="text-xs text-slate-600">Sin alertas activas.</p>
          {dismissedVisibleCount > 0 ? (
            <button
              type="button"
              onClick={handleRestoreDismissed}
              className="mt-1 text-xs font-medium text-accent transition-colors hover:text-accent-hover"
            >
              Mostrar descartadas
            </button>
          ) : null}
        </div>
      ) : null}

      {!collapsed && visibleAlerts.length > 0 && filteredAlerts.length === 0 ? (
        <div className="rounded-2xl border border-white/[0.08] bg-white/[0.03] px-3 py-3 text-sm text-slate-400">
          No hay alertas visibles para este filtro.
          <button
            type="button"
            onClick={() => setSeverityFilter("all")}
            className="ml-2 font-medium text-accent transition-colors hover:text-accent-hover"
          >
            Ver todas
          </button>
        </div>
      ) : null}
    </section>
  );
}
