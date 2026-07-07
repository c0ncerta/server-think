"use client";

import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type {
  AdminDataHealthResponse,
  AdminDriftMonitorResponse,
  AdminMarketCatalogResponse,
  AdminOpsGateResponse,
  AdminPipelineVerificationResponse,
  AdminUnmappedTeamsResponse,
  RefreshRequest,
  RefreshResponse,
} from "@shared/types";
import {
  fetchAdminDataHealth,
  fetchAdminDriftMonitor,
  fetchAdminUnmappedTeams,
  fetchAdminOpsGate,
  fetchAdminPipelineVerification,
  fetchAdminMarketCatalog,
  fetchAdminIngestDiagnosticsCatalog,
  fetchAdminIngestDiagnosticsRunDetail,
  fetchAdminIngestDiagnosticsRuns,
  purgeAdminIngestDiagnosticsRuns,
  runRefreshJob,
  runSportmonksBackfill,
} from "@/lib/api";
import { COMPETITIONS, MARKETS, formatCompetitionCodes } from "@/lib/constants";
import { AdminInlineNotice } from "@/components/features/admin/AdminInlineNotice";
import { AdminPageHeader } from "@/components/features/admin/AdminPageHeader";
import { AdminSummaryCard } from "@/components/features/admin/AdminSummaryCard";
import { Card, CardHeader, CardTitle } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import { Badge } from "@/components/ui/Badge";
import { SkeletonTable } from "@/components/ui/Skeleton";

const SUMMARY_LABELS: Record<string, string> = {
  football_matches_upserted: "Football matches upserted",
  football_matches_missing_team_names: "Football matches missing team names",
  odds_events_received: "Odds events received",
  odds_events_in_scope: "Odds events in scope",
  odds_events_matched: "Odds events matched",
  odds_team_mapping_not_found: "Odds mapping not found",
  odds_team_mapping_ambiguous: "Odds mapping ambiguous",
  odds_snapshots_inserted: "Odds snapshots inserted",
  odds_discard_total: "Odds discards total",
  odds_discard_mapping_failure: "Discard: mapping failure",
  odds_discard_match_link_missing: "Discard: match link missing",
  odds_discard_no_odds_payload: "Discard: no odds payload",
  odds_discard_no_requested_market_lines: "Discard: no requested market lines",
  odds_rate_limited_runs: "Odds rate limited runs",
  odds_markets_with_payload: "Distinct markets with payload",
  odds_markets_inserted: "Distinct markets inserted",
  odds_bookmakers_with_payload: "Distinct bookmakers with payload",
  odds_bookmakers_inserted: "Distinct bookmakers inserted",
  understat_rows_received: "Understat rows received",
  understat_rows_applied: "Understat rows applied",
};

const READINESS_GATE_LABELS: Record<"ingestion" | "pricing" | "settlement", string> = {
  ingestion: "Ingesta",
  pricing: "Pricing",
  settlement: "Settlement",
};

const REFRESH_REASON_LABELS: Record<string, string> = {
  competition_payload_degraded: "Provider payload degradado",
  mapping_coverage_low: "Mapping de equipos insuficiente",
  provider_rate_limited: "Provider rate limited",
  matches_present_but_no_odds: "Hay partidos in-scope sin odds",
};

const DRIFT_REASON_LABELS: Record<string, string> = {
  ...REFRESH_REASON_LABELS,
  low_odds_coverage: "Cobertura de odds muy baja",
  weak_odds_coverage: "Cobertura de odds débil",
  matches_with_odds_drop_gt_40pct: "Caída de odds > 40%",
  matches_with_odds_drop_gt_20pct: "Caída de odds > 20%",
  refresh_partial_ratio_high: "Ratio de partial alto",
  refresh_partial_ratio_warn: "Ratio de partial en warning",
  refresh_failed_ratio_high: "Ratio de failed alto",
  stale_scheduled_matches_present: "Hay scheduled stale",
  no_matches_in_window: "Sin partidos en la ventana",
};

export default function IngestObservabilityPage() {
  const queryClient = useQueryClient();
  const [persistDiagnostics, setPersistDiagnostics] = useState(true);
  const [selectedRunId, setSelectedRunId] = useState<number | null>(null);
  const [purgeRetentionDays, setPurgeRetentionDays] = useState(30);
  const [purgeDryRun, setPurgeDryRun] = useState(true);
  const currentSeason = new Date().getUTCMonth() >= 6 ? new Date().getUTCFullYear() : new Date().getUTCFullYear() - 1;
  const [backfillFromSeason, setBackfillFromSeason] = useState(currentSeason - 2);
  const [backfillToSeason, setBackfillToSeason] = useState(currentSeason);
  const [backfillIncremental, setBackfillIncremental] = useState(true);

  const refreshMutation = useMutation({
    mutationFn: async () => {
      const now = new Date();
      const season = now.getUTCMonth() >= 6 ? now.getUTCFullYear() : now.getUTCFullYear() - 1;
      const payload: RefreshRequest = {
        competitions: COMPETITIONS.map((item) => item.code),
        season,
        markets: MARKETS.map((item) => item.key),
        refresh_matches: true,
        refresh_odds: true,
        persist_diagnostics: persistDiagnostics,
      };
      return runRefreshJob(payload, { timeoutMs: 12 * 60_000 });
    },
    onSuccess: async (job) => {
      await queryClient.invalidateQueries({ queryKey: ["admin", "ingest-diagnostics-runs"] });
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["admin", "data-health"] }),
        queryClient.invalidateQueries({ queryKey: ["admin", "drift-monitor"] }),
        queryClient.invalidateQueries({ queryKey: ["admin", "pipeline-verification"] }),
        queryClient.invalidateQueries({ queryKey: ["admin", "ops-gate"] }),
        queryClient.invalidateQueries({ queryKey: ["admin", "unmapped-teams"] }),
      ]);
      if (job.result?.diagnostics_run_id) {
        setSelectedRunId(job.result.diagnostics_run_id);
      }
    },
  });

  const runsQuery = useQuery({
    queryKey: ["admin", "ingest-diagnostics-runs"],
    queryFn: () => fetchAdminIngestDiagnosticsRuns({ limit: 20, diagnostics_version: "v1" }),
  });

  const catalogQuery = useQuery({
    queryKey: ["admin", "ingest-diagnostics-catalog", "v1"],
    queryFn: () => fetchAdminIngestDiagnosticsCatalog({ diagnostics_version: "v1" }),
  });
  const marketCatalogQuery = useQuery({
    queryKey: ["admin", "market-catalog", true],
    queryFn: () => fetchAdminMarketCatalog({ include_experimental: true }),
  });
  const dataHealthQuery = useQuery({
    queryKey: ["admin", "data-health", currentSeason],
    queryFn: () =>
      fetchAdminDataHealth({
        season: currentSeason,
        competitions: COMPETITIONS.map((item) => item.code),
        odds_lookback_hours: 48,
        upcoming_window_days: 7,
      }),
  });
  const driftQuery = useQuery({
    queryKey: ["admin", "drift-monitor", currentSeason],
    queryFn: () =>
      fetchAdminDriftMonitor({
        season: currentSeason,
        competitions: COMPETITIONS.map((item) => item.code),
        window_hours: 24 * 7,
      }),
  });
  const unmappedTeamsQuery = useQuery({
    queryKey: ["admin", "unmapped-teams", 14],
    queryFn: () => fetchAdminUnmappedTeams({ lookback_days: 14 }),
  });
  const pipelineQuery = useQuery({
    queryKey: ["admin", "pipeline-verification", currentSeason],
    queryFn: () =>
      fetchAdminPipelineVerification({
        season: currentSeason,
        competitions: COMPETITIONS.map((item) => item.code),
        odds_lookback_hours: 48,
      }),
  });
  const opsGateQuery = useQuery({
    queryKey: ["admin", "ops-gate", currentSeason],
    queryFn: () =>
      fetchAdminOpsGate({
        season: currentSeason,
        competitions: COMPETITIONS.map((item) => item.code),
        odds_lookback_hours: 48,
        upcoming_window_days: 7,
        drift_window_hours: 24 * 7,
      }),
  });
  const sportmonksBackfillMutation = useMutation({
    mutationFn: () =>
      runSportmonksBackfill({
        competitions: COMPETITIONS.map((item) => item.code),
        season_from: backfillFromSeason,
        season_to: backfillToSeason,
        incremental: backfillIncremental,
        lookback_days: 21,
      }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["admin", "data-health"] });
    },
  });

  const runDetailQuery = useQuery({
    queryKey: ["admin", "ingest-diagnostics-run", selectedRunId],
    queryFn: () => fetchAdminIngestDiagnosticsRunDetail(selectedRunId as number),
    enabled: selectedRunId !== null,
  });
  const purgeMutation = useMutation({
    mutationFn: () =>
      purgeAdminIngestDiagnosticsRuns({
        retention_days: purgeRetentionDays,
        diagnostics_version: "v1",
        dry_run: purgeDryRun,
      }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["admin", "ingest-diagnostics-runs"] });
      if (!purgeDryRun) {
        await queryClient.invalidateQueries({ queryKey: ["admin", "ingest-diagnostics-run"] });
      }
    },
  });

  const refreshJob = refreshMutation.data;
  const response = refreshJob?.result;
  const refreshHealth = response?.refresh_health ?? {
    is_partial: false,
    critical_reasons: [],
    degraded_competitions: [],
    football_data_payload_incomplete_count: 0,
    odds_mapping_miss_count: 0,
    odds_rate_limited: false,
    odds_events_in_scope: 0,
    odds_events_matched: 0,
    odds_snapshots_inserted_total: 0,
    tolerable_warning_count: 0,
  };
  const summaryEntries = useSummaryEntries(response?.diagnostics_summary);
  const selectedRun = runDetailQuery.data;
  const selectedRunSummaryEntries = useSummaryEntries(selectedRun?.diagnostics_summary);
  const summaryLabels = useSummaryLabels(catalogQuery.data);
  const marketCatalogItems = useMarketCatalogItems(marketCatalogQuery.data);
  const dataHealthItems = useDataHealthItems(dataHealthQuery.data);
  const driftItems = useDriftItems(driftQuery.data);
  const unmappedTeamItems = useUnmappedTeamItems(unmappedTeamsQuery.data);
  const pipelinePhaseItems = usePipelinePhaseItems(pipelineQuery.data);
  const opsGateChecks = useOpsGateChecks(opsGateQuery.data);

  useEffect(() => {
    const firstRun = runsQuery.data?.items?.[0];
    if (!firstRun) return;
    if (selectedRunId === null) {
      setSelectedRunId(firstRun.id);
      return;
    }
    const exists = runsQuery.data?.items.some((item) => item.id === selectedRunId);
    if (!exists) {
      setSelectedRunId(firstRun.id);
    }
  }, [runsQuery.data, selectedRunId]);

  return (
    <section className="space-y-4">
      <AdminPageHeader
        eyebrow="Admin Ops"
        title="Observabilidad de ingesta"
        description="Diagnósticos de refresh admin con catálogo estable `diagnostics_summary`. Esta pantalla junta el estado live del pipeline con el histórico persistido para entender cobertura, drift y calidad de ingestión."
        actions={
          <div className="flex flex-col items-end gap-2">
          <label className="flex items-center gap-2 text-xs text-slate-300">
            <input
              type="checkbox"
              checked={persistDiagnostics}
              onChange={(event) => setPersistDiagnostics(event.target.checked)}
              className="h-3.5 w-3.5 rounded border-white/20 bg-white/5 accent-accent"
            />
            Persistir corrida en histórico
          </label>
          <Button
            variant="primary"
            size="md"
            loading={refreshMutation.isPending}
            onClick={() => refreshMutation.mutate()}
          >
            {refreshMutation.isPending ? "Refreshing..." : "Run Admin Refresh"}
          </Button>
          </div>
        }
      />

      <div className="grid gap-3 md:grid-cols-4">
        <AdminSummaryCard
          label="Latest live job"
          value={refreshJob ? `#${refreshJob.job_id}` : "—"}
          helper={refreshJob ? `Estado ${refreshJob.status}` : "Aún no has lanzado un refresh en esta sesión."}
          tone={refreshJob?.status === "failed" ? "danger" : refreshJob?.status === "partial" ? "warning" : "accent"}
        />
        <AdminSummaryCard
          label="Historic runs"
          value={String(runsQuery.data?.items.length ?? 0)}
          helper="Corridas persistidas visibles en histórico."
        />
        <AdminSummaryCard
          label="Pipeline overall"
          value={pipelineQuery.data?.overall_status ?? "—"}
          helper={pipelineQuery.data ? `Season ${pipelineQuery.data.season} · ${pipelineQuery.data.phases.length} fases` : "Esperando verificación live."}
          tone={pipelineQuery.data?.overall_status === "FAIL" ? "danger" : pipelineQuery.data?.overall_status === "WARN" ? "warning" : "accent"}
        />
        <AdminSummaryCard
          label="Ops gate"
          value={opsGateQuery.data?.overall_status ?? "—"}
          helper={opsGateQuery.data?.reasons.length ? opsGateQuery.data.reasons.join(" · ") : "Sin reasons activas."}
          tone={opsGateQuery.data?.overall_status === "FAIL" ? "danger" : opsGateQuery.data?.overall_status === "WARN" ? "warning" : "accent"}
        />
      </div>

      {refreshMutation.isError ? (
        <AdminInlineNotice variant="danger">
          Error en refresh. Revisa la sesión admin y vuelve a generar el token corto si ha expirado.
        </AdminInlineNotice>
      ) : null}

      {!response ? (
        <AdminInlineNotice>
          Ejecuta un refresh para ver métricas resumidas y detalle por fuente. El histórico persistido y el estado live siguen visibles más abajo.
        </AdminInlineNotice>
      ) : null}

      {response ? (
          <Card>
            <p className="text-xs text-slate-400">
              Job: <span className="font-mono text-slate-200">#{refreshJob?.job_id}</span> · Estado:{" "}
              <span className="font-mono text-slate-200">{refreshJob?.status}</span> ·{" "}
              Refreshed: {new Date(response.refreshed_at).toLocaleString()} · Diagnostics version:{" "}
              <span className="font-mono text-slate-200">{response.diagnostics_version}</span>
            </p>
            {response.warnings.length > 0 ? (
              <div className="mt-2 text-xs text-amber-300">
                Warnings: {response.warnings.join(" · ")}
              </div>
            ) : (
              <p className="mt-2 text-xs text-emerald-300">Sin warnings de runtime.</p>
            )}
            {response.diagnostics_run_id ? (
              <p className="mt-2 text-xs text-cyan-300">
                Corrida persistida: <span className="font-mono">#{response.diagnostics_run_id}</span>
              </p>
            ) : (
              <p className="mt-2 text-xs text-slate-400">Corrida no persistida (modo opcional).</p>
            )}
            <div className="mt-4 grid gap-3 md:grid-cols-2 xl:grid-cols-4">
              <AdminSummaryCard
                label="Refresh quality"
                value={refreshHealth.is_partial ? "Partial" : "Succeeded"}
                helper={
                  refreshHealth.critical_reasons.length
                    ? refreshHealth.critical_reasons.map(formatRefreshReason).join(" · ")
                    : "Sin causas críticas activas."
                }
                tone={refreshHealth.is_partial ? "warning" : "accent"}
              />
              <AdminSummaryCard
                label="Odds matched"
                value={`${refreshHealth.odds_events_matched}/${refreshHealth.odds_events_in_scope}`}
                helper={`Snapshots inserted ${refreshHealth.odds_snapshots_inserted_total}`}
              />
              <AdminSummaryCard
                label="Mapping misses"
                value={String(refreshHealth.odds_mapping_miss_count)}
                helper={`Warnings tolerables ${refreshHealth.tolerable_warning_count}`}
                tone={refreshHealth.odds_mapping_miss_count > 0 ? "warning" : "accent"}
              />
              <AdminSummaryCard
                label="Degraded comps"
                value={
                  refreshHealth.degraded_competitions.length
                    ? formatCompetitionCodes(refreshHealth.degraded_competitions, " · ")
                    : "—"
                }
                helper={
                  refreshHealth.odds_rate_limited
                    ? "Rate limit detectado en odds."
                    : `Payload incomplete ${refreshHealth.football_data_payload_incomplete_count}`
                }
                tone={
                  refreshHealth.degraded_competitions.length > 0 || refreshHealth.odds_rate_limited
                    ? "warning"
                    : "accent"
                }
              />
            </div>
          </Card>
      ) : null}

          <Card>
            <CardHeader>
              <CardTitle>Ops Gate (live)</CardTitle>
            </CardHeader>
            {opsGateQuery.isError ? (
              <p className="text-xs text-red-300">No se pudo cargar `admin/ops-gate`.</p>
            ) : opsGateQuery.isLoading ? (
              <SkeletonTable rows={4} cols={3} />
            ) : (
              <div className="space-y-3">
                <p className="text-xs text-slate-300">
                  Overall:{" "}
                  <Badge
                    variant={statusBadgeVariant(opsGateQuery.data?.overall_status ?? "WARN")}
                    dot
                  >
                    {opsGateQuery.data?.overall_status ?? "WARN"}
                  </Badge>{" "}
                  · Reasons:{" "}
                  {opsGateQuery.data?.reasons.length ? opsGateQuery.data.reasons.join(" · ") : "none"}
                </p>
                {opsGateQuery.data?.recommendations.length ? (
                  <p className="text-xs text-amber-300">
                    {opsGateQuery.data.recommendations.join(" · ")}
                  </p>
                ) : (
                  <p className="text-xs text-emerald-300">Sin recomendaciones activas.</p>
                )}
                <div className="table-shell">
                  <table className="min-w-full text-xs">
                    <thead className="text-left text-slate-400">
                      <tr>
                        <th className="px-2 py-1">Check</th>
                        <th className="px-2 py-1 text-center">Status</th>
                        <th className="px-2 py-1">Summary</th>
                      </tr>
                    </thead>
                    <tbody className="table-row-hover">
                      {opsGateChecks.map((item) => (
                        <tr key={`ops-gate-${item.key}`} className="border-t border-white/5">
                          <td className="px-2 py-1 font-mono text-slate-100">{item.key}</td>
                          <td className="px-2 py-1 text-center">
                            <Badge variant={statusBadgeVariant(item.status)} dot>
                              {item.status}
                            </Badge>
                          </td>
                          <td className="px-2 py-1 text-slate-300">
                            {item.summary}
                            {item.reasons.length ? ` · ${item.reasons.join(" · ")}` : ""}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Pipeline Phases (live)</CardTitle>
            </CardHeader>
            {pipelineQuery.isError ? (
              <p className="text-xs text-red-300">No se pudo cargar `admin/pipeline-verification`.</p>
            ) : pipelineQuery.isLoading ? (
              <SkeletonTable rows={6} cols={3} />
            ) : (
              <div className="space-y-3">
                <p className="text-xs text-slate-300">
                  Overall:{" "}
                  <Badge
                    variant={statusBadgeVariant(pipelineQuery.data?.overall_status ?? "WARN")}
                    dot
                  >
                    {pipelineQuery.data?.overall_status ?? "WARN"}
                  </Badge>{" "}
                  · Season <span className="font-mono">{pipelineQuery.data?.season ?? currentSeason}</span> ·
                  Odds lookback <span className="font-mono">{pipelineQuery.data?.odds_lookback_hours ?? 48}h</span>
                </p>
                <div className="table-shell">
                  <table className="min-w-full text-xs">
                    <thead className="text-left text-slate-400">
                      <tr>
                        <th className="px-2 py-1">Phase</th>
                        <th className="px-2 py-1 text-center">Status</th>
                        <th className="px-2 py-1">Summary</th>
                      </tr>
                    </thead>
                    <tbody className="table-row-hover">
                      {pipelinePhaseItems.map((item) => (
                        <tr key={`pipeline-${item.key}`} className="border-t border-white/5">
                          <td className="px-2 py-1 font-mono text-slate-100">{item.key}</td>
                          <td className="px-2 py-1 text-center">
                            <Badge variant={statusBadgeVariant(item.status)} dot>
                              {item.status}
                            </Badge>
                          </td>
                          <td className="px-2 py-1 text-slate-300">{item.summary}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Data Health (competition + market)</CardTitle>
            </CardHeader>
            {dataHealthQuery.isError ? (
              <p className="text-xs text-red-300">No se pudo cargar `admin/data-health`.</p>
            ) : dataHealthQuery.isLoading ? (
              <SkeletonTable rows={4} cols={9} />
            ) : dataHealthItems.length > 0 ? (
              <div className="space-y-3">
                <div className="table-shell">
                  <table className="min-w-full text-xs">
                    <thead className="text-left text-slate-400">
                      <tr>
                        <th className="px-2 py-1">Comp</th>
                        <th className="px-2 py-1 text-right">xG coverage</th>
                        <th className="px-2 py-1 text-right">Odds coverage</th>
                        <th className="px-2 py-1 text-right">Stale scheduled</th>
                        <th className="px-2 py-1 text-right">Health</th>
                        <th className="px-2 py-1 text-center">Status</th>
                        <th className="px-2 py-1">Football sync</th>
                        <th className="px-2 py-1">Odds snapshot</th>
                        <th className="px-2 py-1">Sportmonks ingest</th>
                      </tr>
                    </thead>
                    <tbody className="table-row-hover">
                      {dataHealthItems.map((item) => (
                        <tr key={item.competition} className="border-t border-white/5">
                          <td className="px-2 py-1 font-mono text-slate-100">{item.competition}</td>
                          <td className="px-2 py-1 text-right font-mono text-slate-100">{formatPct(item.xgCoverage)}</td>
                          <td className="px-2 py-1 text-right font-mono text-slate-100">{formatOptionalPct(item.oddsCoverage)}</td>
                          <td className="px-2 py-1 text-right font-mono text-slate-100">{item.staleScheduledMatches}</td>
                          <td className="px-2 py-1 text-right font-mono text-slate-100">{formatPct(item.healthScore)}</td>
                          <td className="px-2 py-1 text-center">
                            <Badge variant={statusBadgeVariant(item.healthStatus)} dot>
                              {item.healthStatus}
                            </Badge>
                          </td>
                          <td className="px-2 py-1 text-slate-300">{item.lastFootballSync}</td>
                          <td className="px-2 py-1 text-slate-300">{item.lastOddsSnapshot}</td>
                          <td className="px-2 py-1 text-slate-300">{item.lastSportmonksIngest}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <div className="table-shell">
                  <table className="min-w-full text-xs">
                    <thead className="text-left text-slate-400">
                      <tr>
                        <th className="px-2 py-1">Comp</th>
                        {MARKETS.map((market) => (
                          <th key={market.key} className="px-2 py-1 text-right">
                            {market.key}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody className="table-row-hover">
                      {dataHealthItems.map((item) => (
                        <tr key={`market-${item.competition}`} className="border-t border-white/5">
                          <td className="px-2 py-1 font-mono text-slate-100">{item.competition}</td>
                          {MARKETS.map((market) => (
                            <td key={`${item.competition}-${market.key}`} className="px-2 py-1 text-right font-mono text-slate-100">
                              {formatPct(item.marketCoveragePct[market.key] ?? 0)}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            ) : (
              <p className="text-xs text-slate-400">Sin datos de health para la temporada actual.</p>
            )}
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Unmapped Teams (warnings)</CardTitle>
            </CardHeader>
            {unmappedTeamsQuery.isError ? (
              <p className="text-xs text-red-300">No se pudo cargar `admin/unmapped-teams`.</p>
            ) : unmappedTeamsQuery.isLoading ? (
              <SkeletonTable rows={6} cols={4} />
            ) : unmappedTeamItems.length > 0 ? (
              <div className="table-shell">
                <table className="min-w-full text-xs">
                  <thead className="text-left text-slate-400">
                    <tr>
                      <th className="px-2 py-1">Source team</th>
                      <th className="px-2 py-1 text-right">Occ</th>
                      <th className="px-2 py-1">Last seen</th>
                      <th className="px-2 py-1">Current map</th>
                    </tr>
                  </thead>
                  <tbody className="table-row-hover">
                    {unmappedTeamItems.map((item) => (
                      <tr key={item.sourceTeamName} className="border-t border-white/5">
                        <td className="px-2 py-1 font-mono text-slate-100">{item.sourceTeamName}</td>
                        <td className="px-2 py-1 text-right font-mono text-slate-100">{item.occurrences}</td>
                        <td className="px-2 py-1 text-slate-300">{item.lastSeenAt}</td>
                        <td className="px-2 py-1 text-slate-300">
                          {item.mappedTeamName ? `${item.mappedTeamName} (#${item.mappedTeamId})` : "—"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="text-xs text-slate-400">Sin warnings de `team_mapping_miss` en la ventana.</p>
            )}
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Drift Monitor (7d)</CardTitle>
            </CardHeader>
            {driftQuery.isError ? (
              <p className="text-xs text-red-300">No se pudo cargar `admin/drift-monitor`.</p>
            ) : driftQuery.isLoading ? (
              <SkeletonTable rows={4} cols={8} />
            ) : (
              <div className="space-y-3">
                <p className="text-xs text-slate-300">
                  Refresh jobs 7d: total <span className="font-mono">{driftQuery.data?.refresh_jobs.total_jobs ?? 0}</span>{" "}
                  · partial <span className="font-mono">{formatPct(driftQuery.data?.refresh_jobs.partial_ratio ?? 0)}</span>{" "}
                  · failed <span className="font-mono">{formatPct(driftQuery.data?.refresh_jobs.failed_ratio ?? 0)}</span>
                </p>
                <div className="table-shell">
                  <table className="min-w-full text-xs">
                    <thead className="text-left text-slate-400">
                      <tr>
                        <th className="px-2 py-1">Comp</th>
                        <th className="px-2 py-1 text-right">Coverage</th>
                        <th className="px-2 py-1 text-right">Current</th>
                        <th className="px-2 py-1 text-right">Prev</th>
                        <th className="px-2 py-1 text-right">Δ</th>
                        <th className="px-2 py-1 text-right">Δ%</th>
                        <th className="px-2 py-1 text-center">Status</th>
                        <th className="px-2 py-1">Reasons</th>
                        <th className="px-2 py-1">Signals</th>
                      </tr>
                    </thead>
                    <tbody className="table-row-hover">
                      {driftItems.map((item) => (
                        <tr key={`drift-${item.competition}`} className="border-t border-white/5">
                          <td className="px-2 py-1 font-mono text-slate-100">{item.competition}</td>
                          <td className="px-2 py-1 text-right font-mono text-slate-100">{formatPct(item.coveragePct)}</td>
                          <td className="px-2 py-1 text-right font-mono text-slate-100">{item.current}</td>
                          <td className="px-2 py-1 text-right font-mono text-slate-100">{item.previous}</td>
                          <td className="px-2 py-1 text-right font-mono text-slate-100">{item.delta}</td>
                          <td className="px-2 py-1 text-right font-mono text-slate-100">{formatSignedPct(item.deltaPct)}</td>
                          <td className="px-2 py-1 text-center">
                            <Badge variant={statusBadgeVariant(item.status)} dot>
                              {item.status}
                            </Badge>
                          </td>
                          <td className="px-2 py-1 text-slate-300">
                            {item.reasons.length ? item.reasons.map(formatDriftReason).join(" · ") : "—"}
                          </td>
                          <td className="px-2 py-1 text-slate-300">
                            {formatDriftSignals(item)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Runbook corto</CardTitle>
            </CardHeader>
            <div className="space-y-3 text-xs text-slate-300">
              <p>
                Smoke test recomendado: 1) entra por <span className="font-mono">/admin-gate</span>, 2) lanza un refresh,
                3) confirma <span className="font-mono">queued → running → succeeded|partial</span>, 4) revisa
                <span className="font-mono"> refresh_health</span> y este drift monitor.
              </p>
              <p>
                Triage: primero mira <span className="font-mono">critical_reasons</span>. Si sale
                <span className="font-mono"> mapping_coverage_low</span>, corrige aliases o team maps. Si sale
                <span className="font-mono"> competition_payload_degraded</span> o
                <span className="font-mono"> provider_rate_limited</span>, no insistas con retries en bucle.
              </p>
              <p>
                Política operativa: <span className="font-mono">partial</span> ya no significa cualquier warning. Solo
                indica que la corrida quedó con pérdida real de utilidad para partidos in-scope.
              </p>
            </div>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Sportmonks Backfill (incremental)</CardTitle>
            </CardHeader>
            <div className="flex flex-wrap items-end gap-3">
              <label className="text-xs text-slate-300">
                Season from
                <input
                  type="number"
                  min={2000}
                  max={2100}
                  value={backfillFromSeason}
                  onChange={(event) => setBackfillFromSeason(Number(event.target.value))}
                  className="dense-input mt-1 w-28 px-2 py-1 font-mono text-slate-100"
                />
              </label>
              <label className="text-xs text-slate-300">
                Season to
                <input
                  type="number"
                  min={2000}
                  max={2100}
                  value={backfillToSeason}
                  onChange={(event) => setBackfillToSeason(Number(event.target.value))}
                  className="dense-input mt-1 w-28 px-2 py-1 font-mono text-slate-100"
                />
              </label>
              <label className="flex items-center gap-2 text-xs text-slate-300">
                <input
                  type="checkbox"
                  checked={backfillIncremental}
                  onChange={(event) => setBackfillIncremental(event.target.checked)}
                  className="h-3.5 w-3.5 rounded border-white/20 bg-white/5 accent-accent"
                />
                Incremental (lookback 21d)
              </label>
              <Button
                variant="secondary"
                size="md"
                loading={sportmonksBackfillMutation.isPending}
                onClick={() => sportmonksBackfillMutation.mutate()}
              >
                {sportmonksBackfillMutation.isPending ? "Running backfill..." : "Run Sportmonks Backfill"}
              </Button>
            </div>
            {sportmonksBackfillMutation.isError ? (
              <p className="mt-3 text-xs text-red-300">Backfill error. Revisa token/config de Sportmonks.</p>
            ) : null}
            {sportmonksBackfillMutation.data ? (
              <div className="mt-3 space-y-2">
                <p className="text-xs text-slate-300">
                  Ventana: {new Date(sportmonksBackfillMutation.data.started_at).toLocaleString()} →{" "}
                  {new Date(sportmonksBackfillMutation.data.finished_at).toLocaleString()} · Items:{" "}
                  <span className="font-mono">{sportmonksBackfillMutation.data.items.length}</span>
                </p>
                {sportmonksBackfillMutation.data.warnings.length > 0 ? (
                  <p className="text-xs text-amber-300">
                    Warnings: {sportmonksBackfillMutation.data.warnings.join(" · ")}
                  </p>
                ) : (
                  <p className="text-xs text-emerald-300">Backfill sin warnings de runtime.</p>
                )}
              </div>
            ) : null}
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Readiness por Mercado (catalog)</CardTitle>
            </CardHeader>
            {marketCatalogQuery.isError ? (
              <p className="text-xs text-red-300">No se pudo cargar `admin/market-catalog`.</p>
            ) : marketCatalogQuery.isLoading ? (
              <SkeletonTable rows={4} cols={9} />
            ) : marketCatalogItems.length > 0 ? (
              <div className="table-shell">
                <table className="min-w-full text-xs">
                  <thead className="text-left text-slate-400">
                    <tr>
                      <th className="px-2 py-1">Market</th>
                      <th className="px-2 py-1">Support</th>
                      <th className="px-2 py-1">Enabled</th>
                      <th className="px-2 py-1">Activation</th>
                      <th className="px-2 py-1 text-center">Ingesta</th>
                      <th className="px-2 py-1 text-center">Pricing</th>
                      <th className="px-2 py-1 text-center">Settlement</th>
                      <th className="px-2 py-1 text-center">Ready</th>
                      <th className="px-2 py-1">Blockers</th>
                    </tr>
                  </thead>
                  <tbody className="table-row-hover">
                    {marketCatalogItems.map((item) => (
                      <tr key={item.key} className="border-t border-white/5">
                        <td className="px-2 py-1 font-mono text-slate-100">{item.key}</td>
                        <td className="px-2 py-1 text-slate-300">{item.support_level}</td>
                        <td className="px-2 py-1">
                          <Badge
                            variant={item.enabled ? "success" : "warning"}
                            dot
                          >
                            {item.enabled ? "on" : "off"}
                          </Badge>
                        </td>
                        <td className="px-2 py-1 font-mono text-slate-300">{item.activation_reason ?? "n/a"}</td>
                        <td className="px-2 py-1 text-center">
                          <Badge
                            variant={item.readiness.ingestion.ready ? "success" : "warning"}
                            dot
                          >
                            {READINESS_GATE_LABELS.ingestion}
                          </Badge>
                        </td>
                        <td className="px-2 py-1 text-center">
                          <Badge
                            variant={item.readiness.pricing.ready ? "success" : "warning"}
                            dot
                          >
                            {READINESS_GATE_LABELS.pricing}
                          </Badge>
                        </td>
                        <td className="px-2 py-1 text-center">
                          <Badge
                            variant={item.readiness.settlement.ready ? "success" : "warning"}
                            dot
                          >
                            {READINESS_GATE_LABELS.settlement}
                          </Badge>
                        </td>
                        <td className="px-2 py-1 text-center">
                          <Badge
                            variant={item.readiness.ready_for_activation ? "success" : "warning"}
                            dot
                          >
                            {item.readiness.ready_for_activation ? "ready" : "blocked"}
                          </Badge>
                        </td>
                        <td className="px-2 py-1 text-slate-300">
                          {item.readiness.blockers.length > 0 ? item.readiness.blockers.join(" · ") : "—"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="text-xs text-slate-400">Sin mercados en catálogo.</p>
            )}
          </Card>

          {response ? (
            <Card>
              <CardHeader>
                <CardTitle>Summary (stable keys)</CardTitle>
              </CardHeader>
              <div className="grid grid-cols-1 gap-2 md:grid-cols-2 xl:grid-cols-3">
                {summaryEntries.map(([key, value]) => (
                  <div key={key} className="inspector-tile p-2">
                    <p className="text-xs text-slate-400">{summaryLabels[key] ?? key}</p>
                    <p className="font-mono text-sm text-slate-100">{value}</p>
                  </div>
                ))}
              </div>
            </Card>
          ) : null}

          {response ? (
            <Card>
              <CardHeader>
                <CardTitle>Diagnostics Raw By Source</CardTitle>
              </CardHeader>
              <div className="space-y-3">
                {Object.entries(response.diagnostics).map(([source, metrics]) => (
                  <div key={source} className="inspector-panel">
                    <p className="mb-2 text-xs font-semibold text-slate-300">{source}</p>
                    <div className="table-shell">
                      <table className="min-w-full text-xs">
                        <thead className="text-left text-slate-400">
                          <tr>
                            <th className="px-2 py-1">Metric</th>
                            <th className="px-2 py-1 text-right">Value</th>
                          </tr>
                        </thead>
                        <tbody className="table-row-hover">
                          {Object.entries(metrics)
                            .sort((a, b) => a[0].localeCompare(b[0]))
                            .map(([metricKey, metricValue]) => (
                              <tr key={metricKey} className="border-t border-white/5">
                                <td className="px-2 py-1 font-mono text-slate-300">{metricKey}</td>
                                <td className="px-2 py-1 text-right font-mono text-slate-100">{metricValue}</td>
                              </tr>
                            ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                ))}
              </div>
            </Card>
          ) : null}

          <Card>
            <CardHeader>
              <CardTitle>Retention y purge histórico</CardTitle>
            </CardHeader>
            <div className="flex flex-wrap items-end gap-3">
              <label className="text-xs text-slate-300">
                Retention days
                <input
                  type="number"
                  min={1}
                  max={3650}
                  value={purgeRetentionDays}
                  onChange={(event) => setPurgeRetentionDays(Math.max(1, Number(event.target.value) || 1))}
                  className="dense-input mt-1 w-28 px-2 py-1 font-mono text-slate-100"
                />
              </label>
              <label className="flex items-center gap-2 text-xs text-slate-300">
                <input
                  type="checkbox"
                  checked={purgeDryRun}
                  onChange={(event) => setPurgeDryRun(event.target.checked)}
                  className="h-3.5 w-3.5 rounded border-white/20 bg-white/5 accent-accent"
                />
                Dry run
              </label>
              <Button
                variant={purgeDryRun ? "secondary" : "danger"}
                size="md"
                loading={purgeMutation.isPending}
                onClick={() => purgeMutation.mutate()}
              >
                {purgeDryRun ? "Preview purge" : "Apply purge"}
              </Button>
            </div>
            <p className="text-xs text-slate-400">
              Usa dry run para medir cuántas corridas quedarían fuera del retention window antes de borrar histórico real.
            </p>
            {purgeMutation.isError ? (
              <AdminInlineNotice variant="danger">
                {purgeMutation.error instanceof Error ? purgeMutation.error.message : "No se pudo ejecutar el purge."}
              </AdminInlineNotice>
            ) : null}
            {purgeMutation.data ? (
              <AdminInlineNotice variant={purgeMutation.data.deleted_rows > 0 && !purgeMutation.data.dry_run ? "warning" : "info"}>
                Cutoff {new Date(purgeMutation.data.cutoff_utc).toLocaleString()} · matched {purgeMutation.data.matched_rows} · deleted {purgeMutation.data.deleted_rows}
                {purgeMutation.data.dry_run ? " · preview only" : " · historial actualizado"}
              </AdminInlineNotice>
            ) : null}
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Histórico Persistido (v1)</CardTitle>
            </CardHeader>
            {runsQuery.isError ? (
              <p className="text-xs text-red-300">No se pudo cargar el histórico persistido.</p>
            ) : runsQuery.isLoading ? (
              <SkeletonTable rows={5} cols={6} />
            ) : runsQuery.data && runsQuery.data.items.length > 0 ? (
              <div className="table-shell">
                <table className="min-w-full text-xs">
                  <thead className="text-left text-slate-400">
                    <tr>
                      <th className="px-2 py-1">Run</th>
                      <th className="px-2 py-1">Refreshed</th>
                      <th className="px-2 py-1 text-right">M upsert</th>
                      <th className="px-2 py-1 text-right">Odds snap</th>
                      <th className="px-2 py-1 text-right">Discards</th>
                      <th className="px-2 py-1 text-right">Warnings</th>
                    </tr>
                  </thead>
                  <tbody className="table-row-hover">
                    {runsQuery.data.items.map((item) => (
                      <tr
                        key={item.id}
                        className={
                          selectedRunId === item.id
                            ? "border-t border-accent/20 bg-accent/[0.08]"
                            : "border-t border-white/5"
                        }
                      >
                        <td className="px-2 py-1">
                          <button
                            type="button"
                            onClick={() => setSelectedRunId(item.id)}
                            className="font-mono text-cyan-300 hover:underline"
                          >
                            #{item.id}
                          </button>
                        </td>
                        <td className="px-2 py-1 text-slate-300">
                          {new Date(item.refreshed_at).toLocaleString()}
                        </td>
                        <td className="px-2 py-1 text-right font-mono text-slate-100">
                          {item.matches_upserted_total}
                        </td>
                        <td className="px-2 py-1 text-right font-mono text-slate-100">
                          {item.odds_snapshots_inserted_total}
                        </td>
                        <td className="px-2 py-1 text-right font-mono text-slate-100">
                          {item.odds_discard_total}
                        </td>
                        <td className="px-2 py-1 text-right font-mono text-slate-100">
                          {item.warnings_count}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="text-xs text-slate-400">Sin corridas persistidas todavía.</p>
            )}
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Detalle de Corrida Seleccionada</CardTitle>
            </CardHeader>
            {selectedRunId === null ? (
              <p className="text-xs text-slate-400">Selecciona una corrida del histórico para ver detalle.</p>
            ) : runDetailQuery.isError ? (
              <p className="text-xs text-red-300">No se pudo cargar el detalle de la corrida.</p>
            ) : runDetailQuery.isLoading ? (
              <SkeletonTable rows={5} cols={2} />
            ) : selectedRun ? (
              <div className="space-y-3">
                {selectedRun.warnings.length > 0 ? (
                  <p className="text-xs text-amber-300">Warnings: {selectedRun.warnings.join(" · ")}</p>
                ) : (
                  <p className="text-xs text-emerald-300">Sin warnings persistidos.</p>
                )}
                <div className="grid grid-cols-1 gap-2 md:grid-cols-2 xl:grid-cols-3">
                  {selectedRunSummaryEntries.map(([key, value]) => (
                    <div key={key} className="inspector-tile p-2">
                      <p className="text-xs text-slate-400">{summaryLabels[key] ?? key}</p>
                      <p className="font-mono text-sm text-slate-100">{value}</p>
                    </div>
                  ))}
                </div>
                <div className="space-y-3">
                  {Object.entries(selectedRun.diagnostics).map(([source, metrics]) => (
                    <div key={source} className="inspector-panel">
                      <p className="mb-2 text-xs font-semibold text-slate-300">{source}</p>
                      <div className="table-shell">
                        <table className="min-w-full text-xs">
                          <thead className="text-left text-slate-400">
                            <tr>
                              <th className="px-2 py-1">Metric</th>
                              <th className="px-2 py-1 text-right">Value</th>
                            </tr>
                          </thead>
                          <tbody className="table-row-hover">
                            {Object.entries(metrics)
                              .sort((a, b) => a[0].localeCompare(b[0]))
                              .map(([metricKey, metricValue]) => (
                                <tr key={metricKey} className="border-t border-white/5">
                                  <td className="px-2 py-1 font-mono text-slate-300">{metricKey}</td>
                                  <td className="px-2 py-1 text-right font-mono text-slate-100">{metricValue}</td>
                                </tr>
                              ))}
                          </tbody>
                        </table>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            ) : (
              <p className="text-xs text-slate-400">Detalle no disponible.</p>
            )}
          </Card>
    </section>
  );
}

function useSummaryEntries(summary: RefreshResponse["diagnostics_summary"] | undefined): Array<[string, number]> {
  return useMemo(() => {
    return Object.entries(summary ?? {}).sort((a, b) => a[0].localeCompare(b[0]));
  }, [summary]);
}

function useSummaryLabels(
  catalog: {
    stable_summary_keys: Array<{ key: string; label: string }>;
  } | undefined,
): Record<string, string> {
  return useMemo(() => {
    const labels: Record<string, string> = { ...SUMMARY_LABELS };
    for (const item of catalog?.stable_summary_keys ?? []) {
      if (item.key && item.label) {
        labels[item.key] = item.label;
      }
    }
    return labels;
  }, [catalog]);
}

function useMarketCatalogItems(
  catalog: AdminMarketCatalogResponse | undefined,
): AdminMarketCatalogResponse["items"] {
  return useMemo(() => {
    return [...(catalog?.items ?? [])].sort((a, b) => a.key.localeCompare(b.key));
  }, [catalog]);
}

function useDataHealthItems(data: AdminDataHealthResponse | undefined): Array<{
  competition: string;
  xgCoverage: number;
  oddsCoverage: number | null;
  healthScore: number;
  healthStatus: "PASS" | "WARN" | "FAIL";
  staleScheduledMatches: number;
  marketCoveragePct: Record<string, number>;
  lastFootballSync: string;
  lastOddsSnapshot: string;
  lastSportmonksIngest: string;
}> {
  return useMemo(() => {
    return (data?.items ?? [])
      .map((item) => ({
        competition: item.competition,
        xgCoverage: item.xg_coverage_pct,
        oddsCoverage: item.odds_coverage_pct,
        healthScore: item.health_score,
        healthStatus: item.health_status,
        staleScheduledMatches: item.stale_scheduled_matches,
        marketCoveragePct: Object.fromEntries(
          (item.market_coverage ?? []).map((market) => [market.market, market.coverage_pct]),
        ),
        lastFootballSync: item.last_football_sync ? new Date(item.last_football_sync).toLocaleString() : "—",
        lastOddsSnapshot: item.last_odds_snapshot ? new Date(item.last_odds_snapshot).toLocaleString() : "—",
        lastSportmonksIngest: item.last_sportmonks_ingest
          ? new Date(item.last_sportmonks_ingest).toLocaleString()
          : "—",
      }))
      .sort((a, b) => a.competition.localeCompare(b.competition));
  }, [data]);
}

function useUnmappedTeamItems(data: AdminUnmappedTeamsResponse | undefined): Array<{
  sourceTeamName: string;
  occurrences: number;
  lastSeenAt: string;
  mappedTeamId: number | null;
  mappedTeamName: string | null;
}> {
  return useMemo(() => {
    return (data?.items ?? []).map((item) => ({
      sourceTeamName: item.source_team_name,
      occurrences: item.occurrences,
      lastSeenAt: new Date(item.last_seen_at).toLocaleString(),
      mappedTeamId: item.mapped_team_id,
      mappedTeamName: item.mapped_team_name,
    }));
  }, [data]);
}

function useDriftItems(data: AdminDriftMonitorResponse | undefined): Array<{
  competition: string;
  coveragePct: number;
  current: number;
  previous: number;
  delta: number;
  deltaPct: number;
  status: "PASS" | "WARN" | "FAIL";
  reasons: string[];
  competitionPayloadDegraded: boolean;
  mappingCoverageLow: boolean;
  providerRateLimited: boolean;
  matchesPresentButNoOdds: boolean;
}> {
  return useMemo(() => {
    return (data?.items ?? [])
      .map((item) => ({
        competition: item.competition,
        coveragePct: item.coverage_pct,
        current: item.matches_with_odds,
        previous: item.previous_matches_with_odds,
        delta: item.delta_matches_with_odds,
        deltaPct: item.delta_pct,
        status: item.status,
        reasons: item.reasons ?? [],
        competitionPayloadDegraded: item.competition_payload_degraded ?? false,
        mappingCoverageLow: item.mapping_coverage_low ?? false,
        providerRateLimited: item.provider_rate_limited ?? false,
        matchesPresentButNoOdds: item.matches_present_but_no_odds ?? false,
      }))
      .sort((a, b) => a.competition.localeCompare(b.competition));
  }, [data]);
}

function useOpsGateChecks(data: AdminOpsGateResponse | undefined): Array<{
  key: string;
  status: "PASS" | "WARN" | "FAIL";
  summary: string;
  reasons: string[];
}> {
  return useMemo(() => {
    return (data?.checks ?? []).map((item) => ({
      key: item.key,
      status: item.status,
      summary: item.summary,
      reasons: item.reasons ?? [],
    }));
  }, [data]);
}

function usePipelinePhaseItems(data: AdminPipelineVerificationResponse | undefined): Array<{
  key: string;
  status: "PASS" | "WARN" | "FAIL";
  summary: string;
}> {
  return useMemo(() => {
    return (data?.phases ?? []).map((phase) => ({
      key: phase.key,
      status: phase.status,
      summary: phase.summary,
    }));
  }, [data]);
}

function statusBadgeVariant(status: "PASS" | "WARN" | "FAIL"): "success" | "warning" | "danger" {
  if (status === "PASS") return "success";
  if (status === "WARN") return "warning";
  return "danger";
}

function formatRefreshReason(reason: string): string {
  return REFRESH_REASON_LABELS[reason] ?? reason;
}

function formatDriftReason(reason: string): string {
  return DRIFT_REASON_LABELS[reason] ?? reason;
}

function formatDriftSignals(item: {
  competitionPayloadDegraded: boolean;
  mappingCoverageLow: boolean;
  providerRateLimited: boolean;
  matchesPresentButNoOdds: boolean;
}): string {
  const flags: string[] = [];
  if (item.competitionPayloadDegraded) flags.push("payload degraded");
  if (item.mappingCoverageLow) flags.push("mapping low");
  if (item.providerRateLimited) flags.push("rate limited");
  if (item.matchesPresentButNoOdds) flags.push("matches no odds");
  return flags.length ? flags.join(" · ") : "—";
}

function formatPct(value: number): string {
  return `${(Math.max(0, value) * 100).toFixed(1)}%`;
}

function formatOptionalPct(value: number | null): string {
  if (value == null) return "N/A";
  return formatPct(value);
}

function formatSignedPct(value: number): string {
  const pct = value * 100;
  const prefix = pct > 0 ? "+" : "";
  return `${prefix}${pct.toFixed(1)}%`;
}
