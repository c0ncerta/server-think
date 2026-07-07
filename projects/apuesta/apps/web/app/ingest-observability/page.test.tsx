import { fireEvent, screen, waitFor } from "@testing-library/react";

import IngestObservabilityPage from "@/app/ingest-observability/page";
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
import { renderWithProviders } from "@/test/render";

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    fetchAdminDataHealth: vi.fn(),
    fetchAdminDriftMonitor: vi.fn(),
    fetchAdminUnmappedTeams: vi.fn(),
    fetchAdminOpsGate: vi.fn(),
    fetchAdminPipelineVerification: vi.fn(),
    fetchAdminMarketCatalog: vi.fn(),
    fetchAdminIngestDiagnosticsCatalog: vi.fn(),
    fetchAdminIngestDiagnosticsRunDetail: vi.fn(),
    fetchAdminIngestDiagnosticsRuns: vi.fn(),
    purgeAdminIngestDiagnosticsRuns: vi.fn(),
    runRefreshJob: vi.fn(),
    runSportmonksBackfill: vi.fn(),
  };
});

describe("IngestObservabilityPage", () => {
  beforeEach(() => {
    vi.mocked(fetchAdminDataHealth).mockReset();
    vi.mocked(fetchAdminDriftMonitor).mockReset();
    vi.mocked(fetchAdminUnmappedTeams).mockReset();
    vi.mocked(fetchAdminOpsGate).mockReset();
    vi.mocked(fetchAdminPipelineVerification).mockReset();
    vi.mocked(fetchAdminMarketCatalog).mockReset();
    vi.mocked(fetchAdminIngestDiagnosticsCatalog).mockReset();
    vi.mocked(fetchAdminIngestDiagnosticsRunDetail).mockReset();
    vi.mocked(fetchAdminIngestDiagnosticsRuns).mockReset();
    vi.mocked(purgeAdminIngestDiagnosticsRuns).mockReset();
    vi.mocked(runRefreshJob).mockReset();
    vi.mocked(runSportmonksBackfill).mockReset();

    vi.mocked(fetchAdminIngestDiagnosticsRuns).mockResolvedValue({
      items: [
        {
          id: 101,
          refreshed_at: "2026-03-16T08:00:00Z",
          created_at: "2026-03-16T08:00:05Z",
          diagnostics_version: "v1",
          season: 2025,
          competitions: ["PD", "CL"],
          markets: ["MATCH_RESULT"],
          refresh_matches: true,
          refresh_odds: true,
          warnings_count: 0,
          matches_upserted_total: 12,
          odds_snapshots_inserted_total: 24,
          odds_discard_total: 3,
          odds_rate_limited_runs: 0,
        },
        {
          id: 102,
          refreshed_at: "2026-03-16T09:00:00Z",
          created_at: "2026-03-16T09:00:05Z",
          diagnostics_version: "v1",
          season: 2025,
          competitions: ["PD"],
          markets: ["OU_2_5"],
          refresh_matches: true,
          refresh_odds: true,
          warnings_count: 1,
          matches_upserted_total: 9,
          odds_snapshots_inserted_total: 16,
          odds_discard_total: 5,
          odds_rate_limited_runs: 1,
        },
      ],
    });

    vi.mocked(fetchAdminIngestDiagnosticsRunDetail).mockImplementation(async (runId) => ({
      summary: {
        id: runId,
        refreshed_at: runId === 101 ? "2026-03-16T08:00:00Z" : "2026-03-16T09:00:00Z",
        created_at: runId === 101 ? "2026-03-16T08:00:05Z" : "2026-03-16T09:00:05Z",
        diagnostics_version: "v1",
        season: 2025,
        competitions: runId === 101 ? ["PD", "CL"] : ["PD"],
        markets: runId === 101 ? ["MATCH_RESULT"] : ["OU_2_5"],
        refresh_matches: true,
        refresh_odds: true,
        warnings_count: runId === 101 ? 0 : 1,
        matches_upserted_total: runId === 101 ? 12 : 9,
        odds_snapshots_inserted_total: runId === 101 ? 24 : 16,
        odds_discard_total: runId === 101 ? 3 : 5,
        odds_rate_limited_runs: runId === 101 ? 0 : 1,
      },
      warnings: runId === 101 ? [] : ["provider degraded"],
      diagnostics_summary: {
        football_matches_upserted: runId === 101 ? 12 : 9,
        odds_discard_total: runId === 101 ? 3 : 5,
      },
      diagnostics: runId === 101
        ? {
            "football-data": {
              events_received: 12,
            },
          }
        : {
            "odds-api.io": {
              discard_rate_limited: 1,
            },
          },
    }));

    vi.mocked(fetchAdminIngestDiagnosticsCatalog).mockResolvedValue({
      diagnostics_version: "v1",
      stable_summary_keys: [
        { key: "football_matches_upserted", label: "Football matches upserted" },
        { key: "odds_discard_total", label: "Odds discards total" },
      ],
      raw_dynamic_key_patterns: [],
    });

    vi.mocked(fetchAdminMarketCatalog).mockResolvedValue({ items: [] });
    vi.mocked(fetchAdminDataHealth).mockResolvedValue({ items: [] });
    vi.mocked(fetchAdminDriftMonitor).mockResolvedValue({
      season: 2025,
      window_hours: 168,
      refresh_jobs: {
        total_jobs: 4,
        partial_jobs: 1,
        failed_jobs: 0,
        partial_ratio: 0.25,
        failed_ratio: 0,
      },
      items: [
        {
          competition: "CL",
          season: 2025,
          matches_in_window: 4,
          matches_with_odds: 0,
          previous_matches_with_odds: 5,
          delta_matches_with_odds: -5,
          delta_pct: -1,
          coverage_pct: 0,
          bookmaker_coverage: [],
          status: "WARN",
          reasons: ["competition_payload_degraded", "matches_present_but_no_odds"],
          competition_payload_degraded: true,
          mapping_coverage_low: false,
          provider_rate_limited: false,
          matches_present_but_no_odds: true,
        },
      ],
    });
    vi.mocked(fetchAdminUnmappedTeams).mockResolvedValue({
      generated_at: "2026-03-16T10:00:00Z",
      lookback_days: 14,
      items: [
        {
          source_team_name: "Bayer Leverkusen",
          occurrences: 4,
          last_seen_at: "2026-03-16T04:05:30Z",
          mapped_team_id: null,
          mapped_team_name: null,
        },
      ],
    });
    vi.mocked(fetchAdminPipelineVerification).mockResolvedValue({
      season: 2025,
      competitions: ["PD", "CL"],
      odds_lookback_hours: 48,
      overall_status: "WARN",
      phases: [],
    });
    vi.mocked(fetchAdminOpsGate).mockResolvedValue({
      season: 2025,
      competitions: ["PD", "CL"],
      overall_status: "WARN",
      reasons: ["pipeline_overall_warn"],
      recommendations: [],
      checks: [],
    });
    vi.mocked(runSportmonksBackfill).mockResolvedValue({
      started_at: "2026-03-16T10:00:00Z",
      finished_at: "2026-03-16T10:05:00Z",
      warnings: [],
      items: [],
    });
    vi.mocked(runRefreshJob).mockResolvedValue({
      job_id: 501,
      status: "succeeded",
      created_at: "2026-03-16T10:00:00Z",
      started_at: "2026-03-16T10:00:01Z",
      finished_at: "2026-03-16T10:00:30Z",
      request: {
        competitions: ["PD", "CL", "EPL"],
        season: 2025,
        markets: ["OU_2_5"],
        refresh_matches: true,
        refresh_xg: true,
        refresh_odds: true,
        persist_diagnostics: true,
      },
      result: {
        items: [],
        refreshed_at: "2026-03-16T10:00:30Z",
        warnings: ["provider=football-data.org code=payload_incomplete scope=matches competition=CL"],
        diagnostics: {},
        diagnostics_version: "v1",
        diagnostics_summary: {},
        diagnostics_run_id: 101,
        refresh_health: {
          is_partial: false,
          critical_reasons: [],
          degraded_competitions: ["CL"],
          football_data_payload_incomplete_count: 1,
          odds_mapping_miss_count: 2,
          odds_rate_limited: false,
          odds_events_in_scope: 5,
          odds_events_matched: 4,
          odds_snapshots_inserted_total: 9,
          tolerable_warning_count: 1,
        },
      },
      error: null,
    });
    vi.mocked(purgeAdminIngestDiagnosticsRuns).mockResolvedValue({
      retention_days: 30,
      cutoff_utc: "2026-02-14T00:00:00Z",
      diagnostics_version: "v1",
      dry_run: true,
      matched_rows: 7,
      deleted_rows: 0,
    });
  });

  it("keeps historical observability visible and auto-selects the first persisted run", async () => {
    renderWithProviders(<IngestObservabilityPage />);

    expect(await screen.findByText(/Histórico Persistido \(v1\)/i)).toBeInTheDocument();
    expect(screen.getByText(/Ejecuta un refresh para ver métricas resumidas/i)).toBeInTheDocument();
    expect(await screen.findByText(/Detalle de Corrida Seleccionada/i)).toBeInTheDocument();
    expect(await screen.findByText(/Sin warnings persistidos/i)).toBeInTheDocument();
    expect(screen.getByText(/Football matches upserted/i)).toBeInTheDocument();
    expect(screen.getAllByText("12").length).toBeGreaterThan(0);
  });

  it("loads the selected persisted run detail when another run is chosen", async () => {
    renderWithProviders(<IngestObservabilityPage />);

    fireEvent.click(await screen.findByRole("button", { name: /#102/i }));

    await waitFor(() => {
      expect(screen.getByText(/Warnings: provider degraded/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/odds-api\.io/i)).toBeInTheDocument();
    expect(screen.getByText(/Odds discards total/i)).toBeInTheDocument();
    expect(screen.getAllByText("5").length).toBeGreaterThan(0);
  });

  it("runs a diagnostics purge preview from the control panel", async () => {
    renderWithProviders(<IngestObservabilityPage />);

    fireEvent.click(await screen.findByRole("button", { name: /Preview purge/i }));

    await waitFor(() => {
      expect(purgeAdminIngestDiagnosticsRuns).toHaveBeenCalledWith({
        retention_days: 30,
        diagnostics_version: "v1",
        dry_run: true,
      });
    });
    expect(screen.getByText(/matched 7 · deleted 0 · preview only/i)).toBeInTheDocument();
  });

  it("shows refresh health and drift signals in the admin observability view", async () => {
    renderWithProviders(<IngestObservabilityPage />);

    fireEvent.click(await screen.findByRole("button", { name: /Run Admin Refresh/i }));

    await waitFor(() => {
      expect(screen.getByText(/Refresh quality/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/Degraded comps/i)).toBeInTheDocument();
    expect(screen.getAllByText(/CL/).length).toBeGreaterThan(0);
    expect(screen.getByText(/Provider payload degradado/i)).toBeInTheDocument();
    expect(screen.getByText(/payload degraded · matches no odds/i)).toBeInTheDocument();
  });

  it("renders unmapped teams and N/A odds coverage when no upcoming matches exist", async () => {
    vi.mocked(fetchAdminDataHealth).mockResolvedValueOnce({
      generated_at: "2026-03-16T10:00:00Z",
      season: 2025,
      competitions: ["CL"],
      odds_lookback_hours: 48,
      upcoming_window_days: 7,
      items: [
        {
          competition: "CL",
          season: 2025,
          matches_total: 176,
          finished_matches: 168,
          finished_with_xg: 126,
          xg_coverage_pct: 0.75,
          upcoming_matches: 0,
          upcoming_with_odds: 0,
          odds_coverage_pct: null,
          stale_scheduled_matches: 4,
          health_score: 0.77,
          health_status: "PASS",
          market_coverage: [],
          last_football_sync: "2026-03-16T10:06:23Z",
          last_odds_snapshot: "2026-03-16T13:38:03Z",
          last_sportmonks_ingest: null,
        },
      ],
    });

    renderWithProviders(<IngestObservabilityPage />);

    expect(await screen.findByText(/Bayer Leverkusen/i)).toBeInTheDocument();
    expect(await screen.findByText("N/A")).toBeInTheDocument();
  });
});
