"use client";

import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";

import type { CompetitionCode, ManualOddsRequest, MarketKey, Selection } from "@shared/types";
import { fetchAppConfig, fetchCalendar, fetchManualOdds, saveManualOdds } from "@/lib/api";
import { COMPETITIONS, MARKETS } from "@/lib/constants";
import { AdminInlineNotice } from "@/components/features/admin/AdminInlineNotice";
import { AdminPageHeader } from "@/components/features/admin/AdminPageHeader";
import { AdminSummaryCard } from "@/components/features/admin/AdminSummaryCard";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { SkeletonTable } from "@/components/ui/Skeleton";
import { EmptyState } from "@/components/ui/EmptyState";
import { QueryError } from "@/components/ui/QueryError";
import { useToast } from "@/components/ui/Toast";
import { LiquidActivePill } from "@/components/ui/LiquidActivePill";
import { LiquidContentTransition } from "@/components/ui/LiquidContentTransition";
import { ChevronDownIcon, ChevronUpIcon, EditIcon } from "@/components/icons";

type RowState = {
  over: string;
  under: string;
  home: string;
  draw: string;
  away: string;
  yes: string;
  no: string;
  homeDraw: string;
  drawAway: string;
  homeAway: string;
  note: string;
};

type MarketInput = {
  key: keyof RowState;
  label: string;
  placeholder: string;
  selection: Selection;
};

type RowsByMatch = Record<number, Partial<Record<MarketKey, RowState>>>;
type LocksByMatch = Record<number, Partial<Record<MarketKey, boolean>>>;
type ExpandedByMatch = Record<number, boolean>;
type SavingByMarket = Record<string, boolean>;
type SavingAllByMatch = Record<number, boolean>;

const EMPTY_ROW: RowState = {
  over: "",
  under: "",
  home: "",
  draw: "",
  away: "",
  yes: "",
  no: "",
  homeDraw: "",
  drawAway: "",
  homeAway: "",
  note: "",
};

const OU_LINE_BY_MARKET: Partial<Record<MarketKey, number>> = {
  OU_1_5: 1.5,
  OU_2_5: 2.5,
  OU_3_5: 3.5,
};

const ROW_KEY_BY_SELECTION: Record<Selection, keyof RowState> = {
  OVER: "over",
  UNDER: "under",
  HOME: "home",
  DRAW: "draw",
  AWAY: "away",
  YES: "yes",
  NO: "no",
  HOME_DRAW: "homeDraw",
  DRAW_AWAY: "drawAway",
  HOME_AWAY: "homeAway",
};

function inputsByMarket(market: MarketKey): MarketInput[] {
  if (market === "MATCH_RESULT") {
    return [
      { key: "home", label: "Home", placeholder: "2.10", selection: "HOME" },
      { key: "draw", label: "Draw", placeholder: "3.30", selection: "DRAW" },
      { key: "away", label: "Away", placeholder: "3.50", selection: "AWAY" },
    ];
  }
  if (market === "BTTS") {
    return [
      { key: "yes", label: "BTTS Yes", placeholder: "1.90", selection: "YES" },
      { key: "no", label: "BTTS No", placeholder: "1.95", selection: "NO" },
    ];
  }
  return [
    { key: "over", label: "Over", placeholder: "2.00", selection: "OVER" },
    { key: "under", label: "Under", placeholder: "1.85", selection: "UNDER" },
  ];
}

function parseOdd(raw: string): number | null {
  const normalized = raw.trim().replace(",", ".");
  const value = Number(normalized);
  return Number.isFinite(value) && value > 1 ? value : null;
}

function marketLabel(market: MarketKey): string {
  return MARKETS.find((item) => item.key === market)?.label ?? market;
}

function kickoffLabel(kickoffUtc: string): string {
  return new Date(kickoffUtc).toLocaleString("es-ES", {
    weekday: "short",
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export default function OddsManualPage() {
  const { toast } = useToast();
  const [competition, setCompetition] = useState<CompetitionCode>("WC");
  const [rows, setRows] = useState<RowsByMatch>({});
  const [lockedMarkets, setLockedMarkets] = useState<LocksByMatch>({});
  const [expandedMatches, setExpandedMatches] = useState<ExpandedByMatch>({});
  const [savingMarkets, setSavingMarkets] = useState<SavingByMarket>({});
  const [savingAllByMatch, setSavingAllByMatch] = useState<SavingAllByMatch>({});

  const configQuery = useQuery({
    queryKey: ["app-config"],
    queryFn: fetchAppConfig,
    staleTime: 60_000,
  });
  const manualOddsEnabled = configQuery.data?.manual_odds_enabled === true;
  const manualOddsDisabled = configQuery.isSuccess && configQuery.data.manual_odds_enabled === false;

  const [dateRange] = useState(() => ({
    from: new Date().toISOString(),
    to: new Date(Date.now() + 14 * 24 * 60 * 60 * 1000).toISOString(),
  }));

  const calendarQuery = useQuery({
    queryKey: ["manual-calendar", competition, dateRange.from, dateRange.to],
    queryFn: () => fetchCalendar({ competition, from: dateRange.from, to: dateRange.to }),
    refetchInterval: 5 * 60 * 1000,
    enabled: manualOddsEnabled,
  });

  const manualOddsQuery = useQuery({
    queryKey: ["manual-odds-existing", competition, dateRange.from, dateRange.to],
    queryFn: () =>
      fetchManualOdds({
        competition,
        from: dateRange.from,
        to: dateRange.to,
        bookmaker: "winamax_es",
      }),
    staleTime: 60_000,
    enabled: manualOddsEnabled,
  });

  const upcoming = (calendarQuery.data?.items ?? []).filter((item) => item.status === "SCHEDULED");
  const savedMarketsAcrossMatches = upcoming.reduce((total, match) => total + savedCountForMatch(match.match_id), 0);
  const fullyCoveredMatches = upcoming.filter((match) => savedCountForMatch(match.match_id) === MARKETS.length).length;

  useEffect(() => {
    const items = manualOddsQuery.data?.items ?? [];
    if (items.length === 0) return;

    const seededRows: RowsByMatch = {};
    const seededLocks: LocksByMatch = {};

    for (const item of items) {
      const key = ROW_KEY_BY_SELECTION[item.selection];
      const matchRows = (seededRows[item.match_id] ??= {});
      const row = (matchRows[item.market_key] ??= { ...EMPTY_ROW });
      row[key] = String(item.odds_decimal);
      if (item.note) row.note = item.note;
    }

    for (const [matchIdRaw, marketRows] of Object.entries(seededRows)) {
      const matchId = Number(matchIdRaw);
      const marketLocks = (seededLocks[matchId] ??= {});
      for (const market of Object.keys(marketRows) as MarketKey[]) {
        const row = marketRows[market];
        if (!row) continue;
        const allFilled = inputsByMarket(market).every((input) => (row[input.key] ?? "").trim() !== "");
        if (allFilled) marketLocks[market] = true;
      }
    }

    setRows((current) => {
      const next: RowsByMatch = { ...current };
      for (const [matchIdRaw, marketRows] of Object.entries(seededRows)) {
        const matchId = Number(matchIdRaw);
        for (const market of Object.keys(marketRows) as MarketKey[]) {
          if (next[matchId]?.[market]) continue;
          next[matchId] = {
            ...(next[matchId] ?? {}),
            [market]: { ...EMPTY_ROW, ...(marketRows[market] ?? {}) },
          };
        }
      }
      return next;
    });

    setLockedMarkets((current) => {
      const next: LocksByMatch = { ...current };
      for (const [matchIdRaw, marketLocks] of Object.entries(seededLocks)) {
        const matchId = Number(matchIdRaw);
        for (const market of Object.keys(marketLocks) as MarketKey[]) {
          if (next[matchId]?.[market] !== undefined) continue;
          next[matchId] = {
            ...(next[matchId] ?? {}),
            [market]: true,
          };
        }
      }
      return next;
    });
  }, [manualOddsQuery.data]);

  function resetLocalState() {
    setRows({});
    setLockedMarkets({});
    setExpandedMatches({});
    setSavingMarkets({});
    setSavingAllByMatch({});
  }

  function rowFor(matchId: number, market: MarketKey): RowState {
    return { ...EMPTY_ROW, ...(rows[matchId]?.[market] ?? {}) };
  }

  function isLocked(matchId: number, market: MarketKey): boolean {
    return lockedMarkets[matchId]?.[market] === true;
  }

  function isSavingMarket(matchId: number, market: MarketKey): boolean {
    return savingMarkets[`${matchId}-${market}`] === true;
  }

  function setMarketLocked(matchId: number, market: MarketKey, value: boolean) {
    setLockedMarkets((current) => ({
      ...current,
      [matchId]: {
        ...(current[matchId] ?? {}),
        [market]: value,
      },
    }));
  }

  function setMarketSaving(matchId: number, market: MarketKey, value: boolean) {
    const key = `${matchId}-${market}`;
    setSavingMarkets((current) => ({ ...current, [key]: value }));
  }

  function setMatchSavingAll(matchId: number, value: boolean) {
    setSavingAllByMatch((current) => ({ ...current, [matchId]: value }));
  }

  function updateRow(matchId: number, market: MarketKey, patch: Partial<RowState>) {
    setRows((current) => ({
      ...current,
      [matchId]: {
        ...(current[matchId] ?? {}),
        [market]: { ...EMPTY_ROW, ...(current[matchId]?.[market] ?? {}), ...patch },
      },
    }));
  }

  function toggleExpanded(matchId: number) {
    setExpandedMatches((current) => ({ ...current, [matchId]: !current[matchId] }));
  }

  function savedCountForMatch(matchId: number): number {
    return MARKETS.filter((marketItem) => isLocked(matchId, marketItem.key)).length;
  }

  function buildPayload(matchId: number, market: MarketKey): {
    payload: ManualOddsRequest | null;
    error: string | null;
    empty: boolean;
  } {
    const row = rowFor(matchId, market);
    const inputs = inputsByMarket(market);
    const hasAnyInput = inputs.some((input) => row[input.key].trim() !== "");
    if (!hasAnyInput) {
      return { payload: null, error: null, empty: true };
    }

    const entries: Array<{ selection: Selection; odds_decimal: number }> = [];
    for (const input of inputs) {
      const parsed = parseOdd(row[input.key] ?? "");
      if (parsed === null) {
        return {
          payload: null,
          error: `${marketLabel(market)}: completa ${input.label} con cuota > 1.`,
          empty: false,
        };
      }
      entries.push({ selection: input.selection, odds_decimal: parsed });
    }

    const payload: ManualOddsRequest = {
      match_id: matchId,
      bookmaker: "winamax_es",
      market_key: market,
      entries,
      note: row.note.trim() || undefined,
    };
    const line = OU_LINE_BY_MARKET[market];
    if (line !== undefined) payload.line = line;

    return { payload, error: null, empty: false };
  }

  async function saveSingleMarket(matchId: number, market: MarketKey) {
    if (isLocked(matchId, market)) return;
    const built = buildPayload(matchId, market);

    if (built.empty) {
      toast("warning", `Introduce cuotas para ${marketLabel(market)} antes de guardar.`);
      return;
    }
    if (built.error || !built.payload) {
      toast("warning", built.error ?? "No se pudo construir el payload.");
      return;
    }

    setMarketSaving(matchId, market, true);
    try {
      await saveManualOdds(built.payload);
      setMarketLocked(matchId, market, true);
      toast("success", `${marketLabel(market)} guardado.`);
    } catch {
      toast("error", `No se pudo guardar ${marketLabel(market)}.`);
    } finally {
      setMarketSaving(matchId, market, false);
    }
  }

  async function saveAllMarkets(matchId: number) {
    if (savingAllByMatch[matchId]) return;

    const payloads: Array<{ market: MarketKey; payload: ManualOddsRequest }> = [];
    for (const marketItem of MARKETS) {
      const market = marketItem.key;
      if (isLocked(matchId, market)) continue;

      const built = buildPayload(matchId, market);
      if (built.error) {
        toast("warning", built.error);
        return;
      }
      if (!built.empty && built.payload) {
        payloads.push({ market, payload: built.payload });
      }
    }

    if (payloads.length === 0) {
      toast("warning", "No hay mercados nuevos para guardar en este partido.");
      return;
    }

    setMatchSavingAll(matchId, true);
    let saved = 0;
    try {
      for (const item of payloads) {
        await saveManualOdds(item.payload);
        setMarketLocked(matchId, item.market, true);
        saved += 1;
      }
      toast("success", `Guardados ${saved} mercado(s) del partido.`);
    } catch {
      toast("error", `Se guardaron ${saved} mercado(s), pero hubo un error en el resto.`);
    } finally {
      setMatchSavingAll(matchId, false);
    }
  }

  return (
    <section className="space-y-4">
      <AdminPageHeader
        eyebrow="Admin Trading"
        title="Cuotas manuales Winamax"
        description="Abre un partido, rellena mercados y guarda por mercado o con “Guardar todo”. Esta vista sirve para completar gaps de cobertura sin salir del panel operativo."
        actions={
          <div className="segmented-shell">
          {COMPETITIONS.map((c) => (
            <button
              key={c.code}
              type="button"
              onClick={() => {
                setCompetition(c.code);
                resetLocalState();
              }}
              className="segmented-pill md:px-3"
              data-active={competition === c.code}
            >
              {competition === c.code ? <LiquidActivePill layoutId="odds-manual-competition-pill" /> : null}
              <span className="hidden sm:inline">{c.label}</span>
              <span className="sm:hidden">{c.code}</span>
            </button>
          ))}
          </div>
        }
      />

      <LiquidContentTransition transitionKey={competition} className="space-y-4">
      <div className="grid gap-3 md:grid-cols-4">
        <AdminSummaryCard
          label="Upcoming matches"
          value={String(upcoming.length)}
          helper={`Competición activa: ${competition}`}
        />
        <AdminSummaryCard
          label="Saved markets"
          value={String(savedMarketsAcrossMatches)}
          helper={`Sobre ${upcoming.length * MARKETS.length} huecos posibles.`}
        />
        <AdminSummaryCard
          label="Matches complete"
          value={String(fullyCoveredMatches)}
          helper="Partidos con todos los mercados guardados."
          tone={fullyCoveredMatches > 0 ? "accent" : "default"}
        />
        <AdminSummaryCard
          label="Manual odds status"
          value={configQuery.data?.manual_odds_enabled === false ? "OFF" : "ON"}
          helper="Controlado desde configuración del servidor."
          tone={configQuery.data?.manual_odds_enabled === false ? "warning" : "accent"}
        />
      </div>

      {manualOddsDisabled ? (
        <>
          <AdminInlineNotice variant="warning">
            La entrada manual de odds está desactivada en la configuración del servidor (`MANUAL_ODDS_ENABLED=false`).
          </AdminInlineNotice>
          <EmptyState
            icon={<EditIcon size={40} />}
            title="Odds manuales desactivadas"
            description="Activa la configuración del servidor para usar esta pantalla."
          />
        </>
      ) : null}

      {!manualOddsDisabled && calendarQuery.isLoading ? <SkeletonTable rows={4} cols={5} /> : null}
      {calendarQuery.isError ? (
        <QueryError error={calendarQuery.error} fallbackMessage="No se pudieron cargar partidos." />
      ) : null}
      {manualOddsQuery.isError ? (
        <AdminInlineNotice variant="warning">
          No se pudieron precargar cuotas manuales previas. Puedes seguir introduciendo datos manualmente.
        </AdminInlineNotice>
      ) : null}

      {!manualOddsDisabled && !calendarQuery.isLoading && !calendarQuery.isError ? (
        upcoming.length === 0 ? (
          <EmptyState
            icon={<EditIcon size={40} />}
            title="Sin partidos programados"
            description="No hay partidos próximos en esta competición."
          />
        ) : (
          <div className="space-y-3">
            {upcoming.map((match) => {
              const expanded = expandedMatches[match.match_id] === true;
              const savedCount = savedCountForMatch(match.match_id);
              const savingAll = savingAllByMatch[match.match_id] === true;
              return (
                <Card key={match.match_id} variant="default" padding="none" className="overflow-hidden">
                  <button
                    type="button"
                    onClick={() => toggleExpanded(match.match_id)}
                    className="flex w-full items-center justify-between px-4 py-3 text-left transition-colors hover:bg-white/[0.03]"
                  >
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-bold text-text-primary">
                        {match.home_team} <span className="text-text-dim">vs</span> {match.away_team}
                      </p>
                      <p className="mt-0.5 text-xs text-text-muted">{kickoffLabel(match.kickoff_utc)}</p>
                    </div>
                    <div className="ml-3 flex shrink-0 items-center gap-2">
                      {savedCount > 0 ? (
                        <Badge variant="success">
                          {savedCount}/{MARKETS.length} guardados
                        </Badge>
                      ) : (
                        <Badge variant="neutral">Pendiente</Badge>
                      )}
                      {expanded ? (
                        <ChevronUpIcon size={16} className="text-text-muted" />
                      ) : (
                        <ChevronDownIcon size={16} className="text-text-muted" />
                      )}
                    </div>
                  </button>

                  {expanded ? (
                    <div className="space-y-3 border-t border-border-subtle/80 p-4">
                      {MARKETS.map((marketItem) => {
                        const market = marketItem.key;
                        const inputs = inputsByMarket(market);
                        const row = rowFor(match.match_id, market);
                        const locked = isLocked(match.match_id, market);
                        const saving = isSavingMarket(match.match_id, market);
                        const disabled = locked || saving || savingAll;

                        return (
                          <div
                            key={market}
                            className={`rounded-xl border p-3 ${
                              locked
                                ? "border-accent/30 bg-accent/10"
                                : "surface-content border-white/10"
                            }`}
                          >
                            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                              <p className="text-sm font-semibold text-text-primary">{marketItem.label}</p>
                              <div className="flex items-center gap-2">
                                {locked ? <Badge variant="success">Guardado</Badge> : null}
                                {locked ? (
                                  <Button
                                    variant="ghost"
                                    size="sm"
                                    icon={<EditIcon size={14} />}
                                    onClick={() => setMarketLocked(match.match_id, market, false)}
                                  >
                                    Editar
                                  </Button>
                                ) : (
                                  <Button
                                    variant="primary"
                                    size="sm"
                                    loading={saving}
                                    onClick={() => void saveSingleMarket(match.match_id, market)}
                                  >
                                    Guardar
                                  </Button>
                                )}
                              </div>
                            </div>

                            <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
                              {inputs.map((input) => (
                                <label key={input.selection} className="space-y-1">
                                  <span className="block text-[11px] font-medium text-text-muted">{input.label}</span>
                                  <input
                                    value={row[input.key]}
                                    onChange={(e) =>
                                      updateRow(match.match_id, market, {
                                        [input.key]: e.target.value,
                                      } as Partial<RowState>)
                                    }
                                    disabled={disabled}
                                    className="dense-input disabled:cursor-not-allowed disabled:opacity-60"
                                    placeholder={input.placeholder}
                                  />
                                </label>
                              ))}

                              <label className="space-y-1 sm:col-span-2 lg:col-span-1">
                                <span className="block text-[11px] font-medium text-text-muted">Nota</span>
                                <input
                                  value={row.note}
                                  onChange={(e) => updateRow(match.match_id, market, { note: e.target.value })}
                                  disabled={disabled}
                                  className="dense-input disabled:cursor-not-allowed disabled:opacity-60"
                                  placeholder="opcional"
                                />
                              </label>
                            </div>
                          </div>
                        );
                      })}

                      <div className="flex items-center justify-end border-t border-border-subtle/70 pt-3">
                        <Button
                          variant="primary"
                          size="md"
                          loading={savingAll}
                          onClick={() => void saveAllMarkets(match.match_id)}
                        >
                          Guardar todo
                        </Button>
                      </div>
                    </div>
                  ) : null}
                </Card>
              );
            })}
          </div>
        )
      ) : null}
      </LiquidContentTransition>
    </section>
  );
}
