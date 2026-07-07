"use client";

import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type {
  AdminEvaluationReportDetailResponse,
  EvaluationReportSummary,
} from "@shared/types";
import {
  fetchAdminEvaluationReportDetail,
  fetchAdminEvaluationReports,
  purgeAdminEvaluationReports,
} from "@/lib/api";
import { formatCompetitionCodes } from "@/lib/constants";
import { AdminInlineNotice } from "@/components/features/admin/AdminInlineNotice";
import { AdminPageHeader } from "@/components/features/admin/AdminPageHeader";
import { AdminSummaryCard } from "@/components/features/admin/AdminSummaryCard";
import { Card, CardHeader, CardTitle } from "@/components/ui/Card";
import { Select } from "@/components/ui/Select";
import { Input } from "@/components/ui/Input";
import { SkeletonTable } from "@/components/ui/Skeleton";
import { LiquidActivePill } from "@/components/ui/LiquidActivePill";
import { LiquidContentTransition } from "@/components/ui/LiquidContentTransition";
import { CalibrationCurve } from "@/components/charts/CalibrationCurve";
import { CalibrationMetricsBar } from "@/components/charts/CalibrationMetricsBar";
import { SegmentCalibrationChart } from "@/components/charts/SegmentCalibrationChart";

function formatPct(value: number, digits = 2): string {
  return `${value.toFixed(digits)}%`;
}

function formatDate(value: string): string {
  return new Date(value).toLocaleString();
}

type JsonRecord = Record<string, unknown>;
type CalibrationSignal = "blended_prob" | "model_prob";

interface CalibrationSignalSummary {
  signal: CalibrationSignal;
  samples: number;
  brier: number | null;
  ece: number | null;
  maxGap: number | null;
}

interface SegmentCalibrationRow {
  segment: string;
  picks: number;
  hitRate: number | null;
  roiPct: number | null;
  calibrationSamples: number;
  ece: number | null;
}

interface SelectionBiasSummaryRow {
  signal: CalibrationSignal;
  filteredSamples: number;
  allSamples: number;
  coveragePct: number | null;
  brierGap: number | null;
  eceGap: number | null;
  maxGapGap: number | null;
}

interface SegmentSelectionBiasRow {
  segment: string;
  filteredSamples: number;
  allSamples: number;
  coveragePct: number | null;
  brierGap: number | null;
  eceGap: number | null;
  maxGapGap: number | null;
}

interface CalibrationBinRow {
  binIndex: number;
  binLabel: string;
  rangeFrom: number | null;
  filteredCount: number;
  filteredAvgPredictedProb: number | null;
  filteredEmpiricalHitRate: number | null;
  filteredAbsGap: number | null;
  allCount: number;
  allAvgPredictedProb: number | null;
  allEmpiricalHitRate: number | null;
  allAbsGap: number | null;
  sampleCoveragePct: number | null;
}

interface SettlementSkipReasonRow {
  reason: string;
  label: string;
  count: number;
}

interface ExperimentalDryRunSummary {
  enabled: boolean;
  configuredMarkets: string[];
  matchesWithCandidates: number;
  candidates: number;
  settled: number;
  skipReasons: SettlementSkipReasonRow[];
}

function asRecord(value: unknown): JsonRecord | null {
  if (!value || typeof value !== "object" || Array.isArray(value)) return null;
  return value as JsonRecord;
}

function asNumber(value: unknown): number | null {
  if (typeof value === "number" && Number.isFinite(value)) return value;
  if (typeof value === "string" && value.trim() !== "") {
    const parsed = Number(value);
    if (Number.isFinite(parsed)) return parsed;
  }
  return null;
}

function asInt(value: unknown): number {
  const parsed = asNumber(value);
  if (parsed == null) return 0;
  return Math.max(0, Math.floor(parsed));
}

function formatRatio(value: number | null, digits = 2): string {
  if (value == null) return "—";
  return `${(value * 100).toFixed(digits)}%`;
}

function formatPctValue(value: number | null, digits = 2): string {
  if (value == null) return "—";
  return `${value.toFixed(digits)}%`;
}

function formatDecimal(value: number | null, digits = 4): string {
  if (value == null) return "—";
  return value.toFixed(digits);
}

function formatSignedDecimal(value: number | null, digits = 4): string {
  if (value == null) return "—";
  const fixed = value.toFixed(digits);
  if (value > 0) return `+${fixed}`;
  return fixed;
}

function humanizeReason(reason: string): string {
  return reason
    .trim()
    .toLowerCase()
    .replace(/_/g, " ")
    .replace(/\s+/g, " ")
    .replace(/^./, (char) => char.toUpperCase());
}

function settlementReasonLabel(reason: string): string {
  switch (reason) {
    case "experimental_market_settlement_not_implemented":
      return "Mercado experimental sin settlement implementado";
    case "missing_final_score":
      return "Partido sin marcador final";
    case "missing_or_invalid_ou_line":
      return "Línea OU ausente o inválida";
    case "unsupported_ou_selection":
      return "Selección OU no soportada";
    case "unsupported_match_result_selection":
      return "Selección 1X2 no soportada";
    case "unsupported_btts_selection":
      return "Selección BTTS no soportada";
    case "settlement_not_implemented_for_market":
      return "Settlement no implementado para mercado productivo";
    case "unsupported_market_for_settlement":
      return "Mercado no soportado para settlement";
    default:
      return humanizeReason(reason);
  }
}

function buildSettlementSkipReasonRows(
  settlementSkipReasons: unknown,
  report: Record<string, unknown> | null,
): SettlementSkipReasonRow[] {
  const root = asRecord(settlementSkipReasons) ?? asRecord(report?.settlement_skip_reasons) ?? {};
  return Object.keys(root)
    .sort()
    .map((reason) => ({
      reason,
      label: settlementReasonLabel(reason),
      count: asInt(root[reason]),
    }))
    .filter((row) => row.count > 0);
}

function buildExperimentalDryRunSummary(
  report: Record<string, unknown> | null,
): ExperimentalDryRunSummary | null {
  if (!report) return null;
  const dryRun = asRecord(report.experimental_dry_run);
  if (!dryRun) return null;

  const configuredMarkets = Array.isArray(dryRun.configured_markets)
    ? dryRun.configured_markets
      .filter((item): item is string => typeof item === "string" && item.trim().length > 0)
      .map((item) => item.trim().toUpperCase())
    : [];
  const skipReasons = buildSettlementSkipReasonRows(dryRun.skip_reasons, null);
  return {
    enabled: Boolean(dryRun.enabled),
    configuredMarkets,
    matchesWithCandidates: asInt(dryRun.matches_with_candidates),
    candidates: asInt(dryRun.candidates),
    settled: asInt(dryRun.settled),
    skipReasons,
  };
}

function buildCalibrationSummary(report: Record<string, unknown> | null): CalibrationSignalSummary[] {
  if (!report) return [];
  const calibration = asRecord(report.calibration);
  if (!calibration) return [];

  const buildSignal = (signal: CalibrationSignal): CalibrationSignalSummary => {
    const row = asRecord(calibration[signal]);
    return {
      signal,
      samples: asInt(row?.samples),
      brier: asNumber(row?.brier_score),
      ece: asNumber(row?.ece),
      maxGap: asNumber(row?.max_abs_gap),
    };
  };

  return [buildSignal("blended_prob"), buildSignal("model_prob")];
}

function buildSegmentCalibrationRows(
  report: Record<string, unknown> | null,
  perfKey: "by_confidence_tier" | "by_goal_feature_quality",
  calibrationKey: "calibration_by_confidence" | "calibration_by_goal_feature_quality",
  signal: CalibrationSignal,
): SegmentCalibrationRow[] {
  if (!report) return [];

  const perf = asRecord(report[perfKey]) ?? {};
  const calibrationRoot = asRecord(report[calibrationKey]);
  const calibrationBySegment = asRecord(calibrationRoot?.[signal]) ?? {};

  const segmentKeys = new Set<string>([
    ...Object.keys(perf),
    ...Object.keys(calibrationBySegment),
  ]);

  return Array.from(segmentKeys)
    .sort()
    .map((segment) => {
      const perfStats = asRecord(perf[segment]);
      const calStats = asRecord(calibrationBySegment[segment]);
      return {
        segment,
        picks: asInt(perfStats?.picks),
        hitRate: asNumber(perfStats?.hit_rate),
        roiPct: asNumber(perfStats?.roi_pct),
        calibrationSamples: asInt(calStats?.samples),
        ece: asNumber(calStats?.ece),
      };
    })
    .filter((row) => row.picks > 0 || row.calibrationSamples > 0);
}

function buildSelectionBiasSummary(report: Record<string, unknown> | null): SelectionBiasSummaryRow[] {
  if (!report) return [];
  const selectionBias = asRecord(report.selection_bias);
  if (!selectionBias) return [];

  const buildSignal = (signal: CalibrationSignal): SelectionBiasSummaryRow => {
    const row = asRecord(selectionBias[signal]);
    return {
      signal,
      filteredSamples: asInt(row?.filtered_samples),
      allSamples: asInt(row?.all_samples),
      coveragePct: asNumber(row?.sample_coverage_pct),
      brierGap: asNumber(row?.brier_score_gap),
      eceGap: asNumber(row?.ece_gap),
      maxGapGap: asNumber(row?.max_abs_gap_gap),
    };
  };

  return [buildSignal("blended_prob"), buildSignal("model_prob")];
}

function buildSegmentSelectionBiasRows(
  report: Record<string, unknown> | null,
  biasKey: "selection_bias_by_confidence" | "selection_bias_by_goal_feature_quality",
  signal: CalibrationSignal,
): SegmentSelectionBiasRow[] {
  if (!report) return [];
  const biasRoot = asRecord(report[biasKey]);
  const biasBySegment = asRecord(biasRoot?.[signal]) ?? {};

  return Object.keys(biasBySegment)
    .sort()
    .map((segment) => {
      const stats = asRecord(biasBySegment[segment]);
      return {
        segment,
        filteredSamples: asInt(stats?.filtered_samples),
        allSamples: asInt(stats?.all_samples),
        coveragePct: asNumber(stats?.sample_coverage_pct),
        brierGap: asNumber(stats?.brier_score_gap),
        eceGap: asNumber(stats?.ece_gap),
        maxGapGap: asNumber(stats?.max_abs_gap_gap),
      };
    })
    .filter((row) => row.filteredSamples > 0 || row.allSamples > 0);
}

function buildCalibrationBinComparisonRows(
  report: Record<string, unknown> | null,
  signal: CalibrationSignal,
): CalibrationBinRow[] {
  if (!report) return [];
  const filteredCalibration = asRecord(report.calibration);
  const allCalibration = asRecord(report.calibration_all_selections);
  const filteredSignalSummary = asRecord(filteredCalibration?.[signal]);
  const allSignalSummary = asRecord(allCalibration?.[signal]);

  const parseRows = (value: unknown): Map<number, JsonRecord> => {
    if (!Array.isArray(value)) return new Map();
    const parsed = new Map<number, JsonRecord>();
    value.forEach((item, idx) => {
      const row = asRecord(item);
      if (!row) return;
      const rawIndex = asNumber(row.bin_index);
      const binIndex = rawIndex == null ? idx : Math.max(0, Math.floor(rawIndex));
      parsed.set(binIndex, row);
    });
    return parsed;
  };

  const filteredRows = parseRows(filteredSignalSummary?.by_bin);
  const allRows = parseRows(allSignalSummary?.by_bin);
  const binIndexes = new Set<number>([
    ...Array.from(filteredRows.keys()),
    ...Array.from(allRows.keys()),
  ]);

  return Array.from(binIndexes)
    .sort((a, b) => a - b)
    .map((binIndex) => {
      const filteredRow = filteredRows.get(binIndex);
      const allRow = allRows.get(binIndex);
      const filteredCount = asInt(filteredRow?.count);
      const allCount = asInt(allRow?.count);
      const fallbackLabel = `bin_${binIndex}`;
      return {
        binIndex,
        binLabel:
          (typeof filteredRow?.bin_label === "string" && filteredRow.bin_label) ||
          (typeof allRow?.bin_label === "string" && allRow.bin_label) ||
          fallbackLabel,
        rangeFrom: asNumber(filteredRow?.range_from) ?? asNumber(allRow?.range_from),
        filteredCount,
        filteredAvgPredictedProb: asNumber(filteredRow?.avg_predicted_prob),
        filteredEmpiricalHitRate: asNumber(filteredRow?.empirical_hit_rate),
        filteredAbsGap: asNumber(filteredRow?.abs_gap),
        allCount,
        allAvgPredictedProb: asNumber(allRow?.avg_predicted_prob),
        allEmpiricalHitRate: asNumber(allRow?.empirical_hit_rate),
        allAbsGap: asNumber(allRow?.abs_gap),
        sampleCoveragePct: allCount > 0 ? (filteredCount / allCount) * 100 : null,
      };
    })
    .filter((row) => row.filteredCount > 0 || row.allCount > 0);
}

export default function EvaluationReportsPage() {
  const queryClient = useQueryClient();
  const [reportType, setReportType] = useState("structure_penalty_eval");
  const [limit, setLimit] = useState(20);
  const [selectedReportId, setSelectedReportId] = useState<number | null>(null);
  const [purgeRetentionDays, setPurgeRetentionDays] = useState(90);
  const [purgeReportType, setPurgeReportType] = useState("structure_penalty_eval");
  const [purgeDryRun, setPurgeDryRun] = useState(true);

  const listQuery = useQuery({
    queryKey: ["admin-evaluation-reports", reportType, limit],
    queryFn: () => fetchAdminEvaluationReports({ report_type: reportType, limit }),
    refetchInterval: 2 * 60 * 1000,
  });

  const detailQuery = useQuery<AdminEvaluationReportDetailResponse>({
    queryKey: ["admin-evaluation-report-detail", selectedReportId],
    queryFn: () => fetchAdminEvaluationReportDetail(selectedReportId as number),
    enabled: selectedReportId !== null,
  });

  const purgeMutation = useMutation({
    mutationFn: () =>
      purgeAdminEvaluationReports({
        retention_days: purgeRetentionDays,
        report_type: purgeReportType.trim() || undefined,
        dry_run: purgeDryRun,
      }),
    onSuccess: async (result) => {
      await queryClient.invalidateQueries({ queryKey: ["admin-evaluation-reports"] });
      if (!result.dry_run) {
        setSelectedReportId(null);
        await queryClient.invalidateQueries({ queryKey: ["admin-evaluation-report-detail"] });
      }
    },
  });

  useEffect(() => {
    const first = listQuery.data?.items?.[0];
    if (!first) return;
    if (selectedReportId === null) {
      setSelectedReportId(first.id);
      return;
    }
    const exists = listQuery.data?.items.some((item) => item.id === selectedReportId);
    if (!exists) {
      setSelectedReportId(first.id);
    }
  }, [listQuery.data, selectedReportId]);

  const items = listQuery.data?.items ?? [];
  const selectedSummary = items.find((item) => item.id === selectedReportId) ?? null;
  const detailReport = asRecord(detailQuery.data?.report ?? null);
  const settlementSkipReasons = detailQuery.data?.settlement_skip_reasons ?? null;

  return (
    <section className="space-y-5">
      <AdminPageHeader
        eyebrow="Admin Analytics"
        title="Histórico de evaluación"
        description="Corridas persistidas de backtest y CLV para comparación operativa. Úsalo para detectar si la calidad de selección o calibración se está degradando entre ventanas."
        actions={
          <div className="flex w-full flex-col items-stretch gap-2 sm:w-auto sm:flex-row sm:flex-wrap sm:items-end">
            <Input
              id="eval-report-type"
              label="Tipo"
              value={reportType}
              onChange={(event) => setReportType(event.target.value)}
              className="w-full sm:w-52"
              placeholder="structure_penalty_eval"
            />
            <Select
              id="eval-limit-select"
              label="Límite"
              value={limit}
              onChange={(event) => setLimit(Number(event.target.value))}
            >
              <option value={10}>10</option>
              <option value={20}>20</option>
              <option value={50}>50</option>
            </Select>
          </div>
        }
      />

      <div className="grid gap-3 md:grid-cols-4">
        <AdminSummaryCard
          label="Reports loaded"
          value={String(items.length)}
          helper="Corridas visibles con el filtro actual."
        />
        <AdminSummaryCard
          label="Selected picks"
          value={selectedSummary ? String(selectedSummary.picks) : "—"}
          helper="Picks de la corrida seleccionada."
        />
        <AdminSummaryCard
          label="Selected ROI"
          value={selectedSummary ? formatPct(selectedSummary.roi_pct) : "—"}
          helper="Retorno agregado de la corrida seleccionada."
          tone={selectedSummary && selectedSummary.roi_pct < 0 ? "danger" : "accent"}
        />
        <AdminSummaryCard
          label="Selected CLV"
          value={selectedSummary ? formatPct(selectedSummary.avg_clv_proxy_pct) : "—"}
          helper="CLV medio proxy de la corrida seleccionada."
        />
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Retention y purge histórico</CardTitle>
        </CardHeader>
        <div className="flex flex-col items-stretch gap-3 sm:flex-row sm:flex-wrap sm:items-end">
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
          <Input
            id="eval-purge-report-type"
            label="Report type target"
            value={purgeReportType}
            onChange={(event) => setPurgeReportType(event.target.value)}
            className="w-full sm:w-56"
            placeholder="structure_penalty_eval"
          />
          <label className="flex items-center gap-2 text-xs text-slate-300">
            <input
              type="checkbox"
              checked={purgeDryRun}
              onChange={(event) => setPurgeDryRun(event.target.checked)}
              className="h-3.5 w-3.5 rounded border-white/20 bg-white/5 accent-accent"
            />
            Dry run
          </label>
          <button
            type="button"
            onClick={() => purgeMutation.mutate()}
            disabled={purgeMutation.isPending}
            className={`inline-flex items-center rounded-xl border px-4 py-2 text-sm font-semibold transition ${
              purgeDryRun
                ? "border-white/15 bg-white/5 text-slate-100 hover:bg-white/10"
                : "border-red-500/35 bg-red-500/10 text-red-100 hover:bg-red-500/15"
            } disabled:cursor-not-allowed disabled:opacity-60`}
          >
            {purgeMutation.isPending ? "Running purge..." : purgeDryRun ? "Preview purge" : "Apply purge"}
          </button>
        </div>
        <p className="text-xs text-slate-400">
          Usa dry run antes de borrar histórico real. El filtro de tipo te permite limpiar una familia de reportes sin tocar el resto.
        </p>
        {purgeMutation.isError ? (
          <AdminInlineNotice variant="danger">
            {purgeMutation.error instanceof Error ? purgeMutation.error.message : "No se pudo ejecutar el purge."}
          </AdminInlineNotice>
        ) : null}
        {purgeMutation.data ? (
          <AdminInlineNotice variant={purgeMutation.data.deleted_rows > 0 && !purgeMutation.data.dry_run ? "warning" : "info"}>
            Cutoff {new Date(purgeMutation.data.cutoff_utc).toLocaleString()} · matched {purgeMutation.data.matched_rows} · deleted {purgeMutation.data.deleted_rows}
            {purgeMutation.data.report_type ? ` · type ${purgeMutation.data.report_type}` : " · all report types"}
            {purgeMutation.data.dry_run ? " · preview only" : " · histórico actualizado"}
          </AdminInlineNotice>
        ) : null}
      </Card>

      {listQuery.isLoading ? <SkeletonTable rows={5} cols={6} /> : null}
      {listQuery.isError ? (
        <AdminInlineNotice variant="danger">
          No se pudo cargar el histórico. Revisa la sesión admin y vuelve a intentarlo si el token corto ha expirado.
        </AdminInlineNotice>
      ) : null}

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[1.25fr_1fr]">
        <Card padding="sm" className="overflow-hidden p-0">
          <div className="border-b border-white/[0.06] px-4 py-3">
            <h2 className="text-sm font-bold text-slate-200">
              Últimas corridas ({items.length})
            </h2>
          </div>
          <div className="space-y-3 p-3 md:hidden">
            {items.map((item) => (
              <MobileReportCard
                key={item.id}
                item={item}
                selected={item.id === selectedReportId}
                onSelect={setSelectedReportId}
              />
            ))}
          </div>
          <div className="hidden overflow-x-auto md:block">
            <table className="min-w-full text-sm">
              <thead className="border-b border-white/10 text-left text-xs uppercase tracking-wider text-slate-400">
                <tr>
                  <th className="px-3 py-2">Fecha</th>
                  <th className="px-3 py-2 text-right">Picks</th>
                  <th className="px-3 py-2 text-right">Hit</th>
                  <th className="px-3 py-2 text-right">ROI</th>
                  <th className="px-3 py-2 text-right">CLV</th>
                  <th className="px-3 py-2">Comp.</th>
                </tr>
              </thead>
              <tbody className="table-row-hover divide-y divide-white/5">
                {items.map((item) => (
                  <ReportRow
                    key={item.id}
                    item={item}
                    selected={item.id === selectedReportId}
                    onSelect={setSelectedReportId}
                  />
                ))}
              </tbody>
            </table>
          </div>
        </Card>

        <Card className="space-y-3">
          <CardHeader>
            <CardTitle>Detalle corrida</CardTitle>
          </CardHeader>
          {selectedSummary ? (
            <div className="grid grid-cols-1 gap-2 text-xs sm:grid-cols-2">
              <Metric label="Report ID" value={String(selectedSummary.id)} />
              <Metric label="Tipo" value={selectedSummary.report_type} />
              <Metric label="Generado" value={formatDate(selectedSummary.generated_at)} />
              <Metric label="Creado" value={formatDate(selectedSummary.created_at)} />
              <Metric label="Picks" value={String(selectedSummary.picks)} />
              <Metric label="Partidos" value={String(selectedSummary.matches_considered)} />
              <Metric label="Hit rate" value={formatPct(selectedSummary.hit_rate * 100)} />
              <Metric label="ROI" value={formatPct(selectedSummary.roi_pct)} />
              <Metric label="Avg CLV" value={formatPct(selectedSummary.avg_clv_proxy_pct)} />
              <Metric
                label="Entry cutoff"
                value={`${selectedSummary.entry_hours_before_kickoff.toFixed(1)}h`}
              />
              <Metric
                label="Ventana"
                value={`${new Date(selectedSummary.window_from).toLocaleDateString()} → ${new Date(selectedSummary.window_to).toLocaleDateString()}`}
                span="full"
              />
              <Metric
                label="Competiciones"
                value={formatCompetitionCodes(selectedSummary.competitions)}
                span="full"
              />
            </div>
          ) : (
            <p className="text-sm text-slate-400">Selecciona una corrida para ver detalle.</p>
          )}

          <CalibrationSummaryPanel
            report={detailReport}
            settlementSkipReasons={settlementSkipReasons}
            isLoading={detailQuery.isLoading}
            isError={detailQuery.isError}
          />

          <Card padding="sm" className="surface-content border-white/[0.08]">
            <p className="mb-2 text-xs font-semibold text-slate-300">Payload JSON</p>
            {detailQuery.isLoading ? (
              <p className="text-xs text-slate-400">Cargando payload...</p>
            ) : detailQuery.isError ? (
              <p className="text-xs text-red-300">No se pudo cargar el payload.</p>
            ) : (
              <pre className="max-h-[380px] overflow-auto whitespace-pre-wrap break-all text-xs text-slate-200">
                {JSON.stringify(detailQuery.data?.report ?? {}, null, 2)}
              </pre>
            )}
          </Card>
        </Card>
      </div>
    </section>
  );
}

function CalibrationSummaryPanel({
  report,
  settlementSkipReasons,
  isLoading,
  isError,
}: {
  report: Record<string, unknown> | null;
  settlementSkipReasons: Record<string, number> | null;
  isLoading: boolean;
  isError: boolean;
}) {
  const [segmentSignal, setSegmentSignal] = useState<CalibrationSignal>("blended_prob");

  useEffect(() => {
    setSegmentSignal("blended_prob");
  }, [report]);

  if (isLoading) {
    return <SkeletonTable rows={3} cols={5} />;
  }
  if (isError) {
    return (
      <Card variant="danger" padding="sm">
        <p className="text-xs text-red-300">
          No se pudo cargar la calibración del reporte.
        </p>
      </Card>
    );
  }
  if (!report) {
    return null;
  }

  const calibrationSignals = buildCalibrationSummary(report);
  const byConfidence = buildSegmentCalibrationRows(
    report,
    "by_confidence_tier",
    "calibration_by_confidence",
    segmentSignal,
  );
  const byFeatureQuality = buildSegmentCalibrationRows(
    report,
    "by_goal_feature_quality",
    "calibration_by_goal_feature_quality",
    segmentSignal,
  );
  const selectionBias = buildSelectionBiasSummary(report);
  const selectionBiasByConfidence = buildSegmentSelectionBiasRows(
    report,
    "selection_bias_by_confidence",
    segmentSignal,
  );
  const selectionBiasByFeatureQuality = buildSegmentSelectionBiasRows(
    report,
    "selection_bias_by_goal_feature_quality",
    segmentSignal,
  );
  const calibrationBins = buildCalibrationBinComparisonRows(report, segmentSignal);
  const settlementSkips = buildSettlementSkipReasonRows(settlementSkipReasons, report);
  const experimentalDryRun = buildExperimentalDryRunSummary(report);

  const allCalibration = asRecord(report.calibration_all_selections);
  const metricsComparison = calibrationSignals
    .filter((s) => s.signal === segmentSignal)
    .map((s) => {
      const allSignal = asRecord(allCalibration?.[s.signal]);
      return {
        signal: s.signal,
        filteredBrier: s.brier,
        filteredEce: s.ece,
        filteredMaxGap: s.maxGap,
        allBrier: asNumber(allSignal?.brier_score),
        allEce: asNumber(allSignal?.ece),
        allMaxGap: asNumber(allSignal?.max_abs_gap),
      };
    });

  const thresholds = asRecord(report.thresholds);
  const confidenceThresholds = asRecord(thresholds?.confidence);
  const penaltyThresholds = asRecord(thresholds?.penalty_tier);

  return (
    <Card padding="sm" className="surface-content space-y-3 border-white/[0.08]">
      <p className="text-xs font-semibold text-slate-300">Snapshot calibración</p>

      {calibrationSignals.length > 0 ? (
        <div className="table-shell">
          <table className="min-w-full text-xs">
            <thead className="border-b border-white/10 text-left uppercase tracking-wide text-slate-400">
              <tr>
                <th className="px-2 py-1.5">Signal</th>
                <th className="px-2 py-1.5 text-right">Samples</th>
                <th className="px-2 py-1.5 text-right">Brier</th>
                <th className="px-2 py-1.5 text-right">ECE</th>
                <th className="px-2 py-1.5 text-right">Max gap</th>
              </tr>
            </thead>
            <tbody className="table-row-hover divide-y divide-white/5">
              {calibrationSignals.map((row) => (
                <tr key={row.signal}>
                  <td className="px-2 py-1.5 font-mono text-slate-200">{row.signal}</td>
                  <td className="px-2 py-1.5 text-right font-mono">{row.samples}</td>
                  <td className="px-2 py-1.5 text-right font-mono">{formatDecimal(row.brier)}</td>
                  <td className="px-2 py-1.5 text-right font-mono">{formatDecimal(row.ece)}</td>
                  <td className="px-2 py-1.5 text-right font-mono">{formatDecimal(row.maxGap)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="text-xs text-slate-400">El reporte no contiene bloque de calibración.</p>
      )}

      {calibrationBins.length > 0 ? (
        <CalibrationCurve bins={calibrationBins} signalLabel={segmentSignal} />
      ) : null}

      {metricsComparison.length > 0 ? (
        <CalibrationMetricsBar data={metricsComparison} />
      ) : null}

      <LiquidContentTransition transitionKey={`segment-charts-${segmentSignal}`} className="space-y-3">
      {byConfidence.length > 0 ? (
        <>
          <SegmentCalibrationChart
            rows={byConfidence}
            title={`ECE por confianza (${segmentSignal})`}
          />
          <SegmentCalibrationTable title={`Por confianza (${segmentSignal})`} rows={byConfidence} />
        </>
      ) : null}
      {byFeatureQuality.length > 0 ? (
        <>
          <SegmentCalibrationChart
            rows={byFeatureQuality}
            title={`ECE por goal feature quality (${segmentSignal})`}
          />
          <SegmentCalibrationTable
            title={`Por goal feature quality (${segmentSignal})`}
            rows={byFeatureQuality}
          />
        </>
      ) : null}
      </LiquidContentTransition>

      <div className="flex items-center gap-2">
        <span className="text-xs text-slate-400">Signal segmentado:</span>
        <div className="segmented-shell">
          {(["blended_prob", "model_prob"] as CalibrationSignal[]).map((signal) => (
            <button
              key={signal}
              type="button"
              onClick={() => setSegmentSignal(signal)}
              className={`segmented-pill px-3 py-1 text-xs font-mono ${segmentSignal === signal ? "is-active" : ""}`}
              data-active={segmentSignal === signal}
            >
              {segmentSignal === signal ? <LiquidActivePill layoutId="evaluation-signal-pill" /> : null}
              {signal}
            </button>
          ))}
        </div>
      </div>

      <LiquidContentTransition transitionKey={`segment-tables-${segmentSignal}`} className="space-y-3">
      {selectionBias.length > 0 ? (
        <div className="table-shell">
          <p className="border-b border-white/10 px-2 py-1.5 text-xs font-semibold text-slate-300">
            Sesgo selección global (filtered vs all)
          </p>
          <table className="min-w-full text-xs">
            <thead className="border-b border-white/10 text-left uppercase tracking-wide text-slate-400">
              <tr>
                <th className="px-2 py-1.5">Signal</th>
                <th className="px-2 py-1.5 text-right">Filtered</th>
                <th className="px-2 py-1.5 text-right">All</th>
                <th className="px-2 py-1.5 text-right">Coverage</th>
                <th className="px-2 py-1.5 text-right">ΔBrier</th>
                <th className="px-2 py-1.5 text-right">ΔECE</th>
                <th className="px-2 py-1.5 text-right">ΔMax gap</th>
              </tr>
            </thead>
            <tbody className="table-row-hover divide-y divide-white/5">
              {selectionBias.map((row) => (
                <tr key={row.signal}>
                  <td className="px-2 py-1.5 font-mono text-slate-200">{row.signal}</td>
                  <td className="px-2 py-1.5 text-right font-mono">{row.filteredSamples}</td>
                  <td className="px-2 py-1.5 text-right font-mono">{row.allSamples}</td>
                  <td className="px-2 py-1.5 text-right font-mono">{formatPctValue(row.coveragePct)}</td>
                  <td className="px-2 py-1.5 text-right font-mono">{formatSignedDecimal(row.brierGap)}</td>
                  <td className="px-2 py-1.5 text-right font-mono">{formatSignedDecimal(row.eceGap)}</td>
                  <td className="px-2 py-1.5 text-right font-mono">{formatSignedDecimal(row.maxGapGap)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}

      {selectionBiasByConfidence.length > 0 ? (
        <SelectionBiasSegmentTable
          title={`Sesgo por confianza (${segmentSignal})`}
          rows={selectionBiasByConfidence}
        />
      ) : null}
      {selectionBiasByFeatureQuality.length > 0 ? (
        <SelectionBiasSegmentTable
          title={`Sesgo por goal feature quality (${segmentSignal})`}
          rows={selectionBiasByFeatureQuality}
        />
      ) : null}
      {calibrationBins.length > 0 ? (
        <CalibrationBinComparisonTable
          title={`Bins calibración filtered vs all (${segmentSignal})`}
          rows={calibrationBins}
        />
      ) : null}
      {settlementSkips.length > 0 ? (
        <SettlementSkipReasonsTable rows={settlementSkips} />
      ) : null}
      {experimentalDryRun ? (
        <ExperimentalDryRunTable summary={experimentalDryRun} />
      ) : null}
      </LiquidContentTransition>

      {(confidenceThresholds || penaltyThresholds) ? (
        <div className="grid grid-cols-2 gap-2 text-xs">
          <Metric
            label="Conf HIGH"
            value={`edge>=${formatDecimal(asNumber(confidenceThresholds?.high_edge), 2)} / p>=${formatDecimal(asNumber(confidenceThresholds?.high_prob), 2)}`}
          />
          <Metric
            label="Conf MEDIUM"
            value={`edge>=${formatDecimal(asNumber(confidenceThresholds?.medium_edge), 2)} o p>=${formatDecimal(asNumber(confidenceThresholds?.medium_prob), 2)}`}
          />
          <Metric
            label="Penalty LOW max"
            value={formatDecimal(asNumber(penaltyThresholds?.low_max), 3)}
          />
          <Metric
            label="Penalty MEDIUM max"
            value={formatDecimal(asNumber(penaltyThresholds?.medium_max), 3)}
          />
        </div>
      ) : null}
    </Card>
  );
}

function CalibrationBinComparisonTable({
  title,
  rows,
}: {
  title: string;
  rows: CalibrationBinRow[];
}) {
  return (
    <div className="table-shell">
      <p className="border-b border-white/10 px-2 py-1.5 text-xs font-semibold text-slate-300">
        {title}
      </p>
      <table className="min-w-full text-xs">
        <thead className="border-b border-white/10 text-left uppercase tracking-wide text-slate-400">
          <tr>
            <th className="px-2 py-1.5">Bin</th>
            <th className="px-2 py-1.5 text-right">Filtered n</th>
            <th className="px-2 py-1.5 text-right">Filtered p</th>
            <th className="px-2 py-1.5 text-right">Filtered hit</th>
            <th className="px-2 py-1.5 text-right">Filtered |gap|</th>
            <th className="px-2 py-1.5 text-right">All n</th>
            <th className="px-2 py-1.5 text-right">All p</th>
            <th className="px-2 py-1.5 text-right">All hit</th>
            <th className="px-2 py-1.5 text-right">All |gap|</th>
            <th className="px-2 py-1.5 text-right">Coverage</th>
          </tr>
        </thead>
        <tbody className="table-row-hover divide-y divide-white/5">
          {rows.map((row) => (
            <tr key={`${row.binIndex}-${row.binLabel}`}>
              <td className="px-2 py-1.5 font-mono text-slate-200">
                {row.binLabel}
                {row.rangeFrom != null ? (
                  <span className="ml-1 text-xs text-slate-500">({row.rangeFrom.toFixed(2)}+)</span>
                ) : null}
              </td>
              <td className="px-2 py-1.5 text-right font-mono">{row.filteredCount}</td>
              <td className="px-2 py-1.5 text-right font-mono">{formatDecimal(row.filteredAvgPredictedProb)}</td>
              <td className="px-2 py-1.5 text-right font-mono">{formatRatio(row.filteredEmpiricalHitRate)}</td>
              <td className="px-2 py-1.5 text-right font-mono">{formatDecimal(row.filteredAbsGap)}</td>
              <td className="px-2 py-1.5 text-right font-mono">{row.allCount}</td>
              <td className="px-2 py-1.5 text-right font-mono">{formatDecimal(row.allAvgPredictedProb)}</td>
              <td className="px-2 py-1.5 text-right font-mono">{formatRatio(row.allEmpiricalHitRate)}</td>
              <td className="px-2 py-1.5 text-right font-mono">{formatDecimal(row.allAbsGap)}</td>
              <td className="px-2 py-1.5 text-right font-mono">{formatPctValue(row.sampleCoveragePct)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function SettlementSkipReasonsTable({
  rows,
}: {
  rows: SettlementSkipReasonRow[];
}) {
  return (
    <div className="table-shell">
      <p className="border-b border-white/10 px-2 py-1.5 text-xs font-semibold text-slate-300">
        Settlement no liquidable (reasons)
      </p>
      <table className="min-w-full text-xs">
        <thead className="border-b border-white/10 text-left uppercase tracking-wide text-slate-400">
          <tr>
            <th className="px-2 py-1.5">Reason</th>
            <th className="px-2 py-1.5">Etiqueta</th>
            <th className="px-2 py-1.5 text-right">Count</th>
          </tr>
        </thead>
        <tbody className="table-row-hover divide-y divide-white/5">
          {rows.map((row) => (
            <tr key={row.reason}>
              <td className="px-2 py-1.5 font-mono text-slate-200">{row.reason}</td>
              <td className="px-2 py-1.5 text-slate-300">{row.label}</td>
              <td className="px-2 py-1.5 text-right font-mono">{row.count}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ExperimentalDryRunTable({
  summary,
}: {
  summary: ExperimentalDryRunSummary;
}) {
  if (!summary.enabled && summary.candidates <= 0 && summary.skipReasons.length <= 0) {
    return null;
  }

  return (
    <div className="table-shell">
      <p className="border-b border-white/10 px-2 py-1.5 text-xs font-semibold text-slate-300">
        Experimental dry run (sin picks)
      </p>
      <div className="grid grid-cols-2 gap-2 border-b border-white/10 p-2 text-xs">
        <Metric label="Enabled" value={summary.enabled ? "true" : "false"} />
        <Metric label="Configured markets" value={summary.configuredMarkets.join(", ") || "—"} />
        <Metric label="Matches with candidates" value={String(summary.matchesWithCandidates)} />
        <Metric label="Candidates" value={String(summary.candidates)} />
        <Metric label="Settled" value={String(summary.settled)} />
      </div>
      <table className="min-w-full text-xs">
        <thead className="border-b border-white/10 text-left uppercase tracking-wide text-slate-400">
          <tr>
            <th className="px-2 py-1.5">Skip reason</th>
            <th className="px-2 py-1.5">Etiqueta</th>
            <th className="px-2 py-1.5 text-right">Count</th>
          </tr>
        </thead>
        <tbody className="table-row-hover divide-y divide-white/5">
          {summary.skipReasons.length > 0 ? (
            summary.skipReasons.map((row) => (
              <tr key={`experimental-${row.reason}`}>
                <td className="px-2 py-1.5 font-mono text-slate-200">{row.reason}</td>
                <td className="px-2 py-1.5 text-slate-300">{row.label}</td>
                <td className="px-2 py-1.5 text-right font-mono">{row.count}</td>
              </tr>
            ))
          ) : (
            <tr>
              <td className="px-2 py-1.5 text-slate-400" colSpan={3}>
                Sin razones de skip registradas.
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}

function SegmentCalibrationTable({
  title,
  rows,
}: {
  title: string;
  rows: SegmentCalibrationRow[];
}) {
  return (
    <div className="table-shell">
      <p className="border-b border-white/10 px-2 py-1.5 text-xs font-semibold text-slate-300">
        {title}
      </p>
      <table className="min-w-full text-xs">
        <thead className="border-b border-white/10 text-left uppercase tracking-wide text-slate-400">
          <tr>
            <th className="px-2 py-1.5">Segmento</th>
            <th className="px-2 py-1.5 text-right">Picks</th>
            <th className="px-2 py-1.5 text-right">Hit</th>
            <th className="px-2 py-1.5 text-right">ROI</th>
            <th className="px-2 py-1.5 text-right">ECE</th>
            <th className="px-2 py-1.5 text-right">Calib samples</th>
          </tr>
        </thead>
        <tbody className="table-row-hover divide-y divide-white/5">
          {rows.map((row) => (
            <tr key={row.segment}>
              <td className="px-2 py-1.5 font-mono text-slate-200">{row.segment}</td>
              <td className="px-2 py-1.5 text-right font-mono">{row.picks}</td>
              <td className="px-2 py-1.5 text-right font-mono">{formatRatio(row.hitRate)}</td>
              <td className="px-2 py-1.5 text-right font-mono">{formatPctValue(row.roiPct)}</td>
              <td className="px-2 py-1.5 text-right font-mono">{formatDecimal(row.ece)}</td>
              <td className="px-2 py-1.5 text-right font-mono">{row.calibrationSamples}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function SelectionBiasSegmentTable({
  title,
  rows,
}: {
  title: string;
  rows: SegmentSelectionBiasRow[];
}) {
  return (
    <div className="table-shell">
      <p className="border-b border-white/10 px-2 py-1.5 text-xs font-semibold text-slate-300">
        {title}
      </p>
      <table className="min-w-full text-xs">
        <thead className="border-b border-white/10 text-left uppercase tracking-wide text-slate-400">
          <tr>
            <th className="px-2 py-1.5">Segmento</th>
            <th className="px-2 py-1.5 text-right">Filtered</th>
            <th className="px-2 py-1.5 text-right">All</th>
            <th className="px-2 py-1.5 text-right">Coverage</th>
            <th className="px-2 py-1.5 text-right">ΔBrier</th>
            <th className="px-2 py-1.5 text-right">ΔECE</th>
            <th className="px-2 py-1.5 text-right">ΔMax gap</th>
          </tr>
        </thead>
        <tbody className="table-row-hover divide-y divide-white/5">
          {rows.map((row) => (
            <tr key={row.segment}>
              <td className="px-2 py-1.5 font-mono text-slate-200">{row.segment}</td>
              <td className="px-2 py-1.5 text-right font-mono">{row.filteredSamples}</td>
              <td className="px-2 py-1.5 text-right font-mono">{row.allSamples}</td>
              <td className="px-2 py-1.5 text-right font-mono">{formatPctValue(row.coveragePct)}</td>
              <td className="px-2 py-1.5 text-right font-mono">{formatSignedDecimal(row.brierGap)}</td>
              <td className="px-2 py-1.5 text-right font-mono">{formatSignedDecimal(row.eceGap)}</td>
              <td className="px-2 py-1.5 text-right font-mono">{formatSignedDecimal(row.maxGapGap)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ReportRow({
  item,
  selected,
  onSelect,
}: {
  item: EvaluationReportSummary;
  selected: boolean;
  onSelect: (id: number) => void;
}) {
  return (
    <tr
      className={`cursor-pointer transition hover:bg-white/[0.03] ${selected ? "bg-accent/[0.08]" : ""}`}
      onClick={() => onSelect(item.id)}
    >
      <td className="px-3 py-2">{formatDate(item.generated_at)}</td>
      <td className="px-3 py-2 text-right font-mono">{item.picks}</td>
      <td className="px-3 py-2 text-right font-mono">{formatPct(item.hit_rate * 100)}</td>
      <td
        className={`px-3 py-2 text-right font-mono ${item.roi_pct >= 0 ? "text-emerald-400" : "text-red-300"}`}
      >
        {formatPct(item.roi_pct)}
      </td>
      <td className="px-3 py-2 text-right font-mono">{formatPct(item.avg_clv_proxy_pct)}</td>
      <td className="px-3 py-2 text-xs text-slate-400">{formatCompetitionCodes(item.competitions)}</td>
    </tr>
  );
}

function Metric({
  label,
  value,
  span = "half",
}: {
  label: string;
  value: string;
  span?: "half" | "full";
}) {
  return (
    <div className={`inspector-tile p-2 ${span === "full" ? "sm:col-span-2" : ""}`}>
      <p className="text-xs text-slate-400">{label}</p>
      <p className="mt-0.5 text-xs text-slate-200">{value || "—"}</p>
    </div>
  );
}

function MobileReportCard({
  item,
  selected,
  onSelect,
}: {
  item: EvaluationReportSummary;
  selected: boolean;
  onSelect: (id: number) => void;
}) {
  return (
    <button
      type="button"
      onClick={() => onSelect(item.id)}
      className={`w-full rounded-[1.35rem] border p-3 text-left transition ${
        selected
          ? "border-accent/35 bg-accent/10"
          : "surface-content border-white/[0.08] hover:border-white/[0.14] hover:bg-white/[0.04]"
      }`}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-xs font-semibold uppercase tracking-[0.16em] text-slate-500">{item.report_type}</p>
          <h3 className="mt-1 text-sm font-bold text-slate-100">{formatDate(item.generated_at)}</h3>
          <p className="mt-1 text-xs text-slate-400">{formatCompetitionCodes(item.competitions) || "Sin competiciones"}</p>
        </div>
        <span className={`shrink-0 rounded-full px-2 py-1 text-[11px] font-semibold ${item.roi_pct >= 0 ? "bg-emerald-500/12 text-emerald-300" : "bg-red-500/12 text-red-300"}`}>
          {formatPct(item.roi_pct)}
        </span>
      </div>
      <div className="mt-3 grid grid-cols-2 gap-2">
        <div className="inspector-tile">
          <p className="text-[10px] uppercase tracking-[0.14em] text-slate-500">Picks</p>
          <p className="mt-1 font-mono text-sm font-bold text-white">{item.picks}</p>
        </div>
        <div className="inspector-tile">
          <p className="text-[10px] uppercase tracking-[0.14em] text-slate-500">Hit</p>
          <p className="mt-1 font-mono text-sm font-bold text-white">{formatPct(item.hit_rate * 100)}</p>
        </div>
        <div className="inspector-tile">
          <p className="text-[10px] uppercase tracking-[0.14em] text-slate-500">CLV</p>
          <p className="mt-1 font-mono text-sm font-bold text-white">{formatPct(item.avg_clv_proxy_pct)}</p>
        </div>
        <div className="inspector-tile">
          <p className="text-[10px] uppercase tracking-[0.14em] text-slate-500">Ventana</p>
          <p className="mt-1 text-xs font-medium text-slate-200">
            {new Date(item.window_from).toLocaleDateString()} → {new Date(item.window_to).toLocaleDateString()}
          </p>
        </div>
      </div>
    </button>
  );
}
