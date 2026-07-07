import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import EvaluationReportsPage from "@/app/evaluation-reports/page";
import {
  fetchAdminEvaluationReportDetail,
  fetchAdminEvaluationReports,
  purgeAdminEvaluationReports,
} from "@/lib/api";
import { renderWithProviders } from "@/test/render";

vi.mock("@/components/charts/CalibrationCurve", () => ({
  CalibrationCurve: ({ signalLabel }: { signalLabel: string }) => (
    <div data-testid="calibration-curve">{signalLabel}</div>
  ),
}));

vi.mock("@/components/charts/CalibrationMetricsBar", () => ({
  CalibrationMetricsBar: () => <div data-testid="calibration-metrics">metrics</div>,
}));

vi.mock("@/components/charts/SegmentCalibrationChart", () => ({
  SegmentCalibrationChart: ({ title }: { title: string }) => <div>{title}</div>,
}));

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    fetchAdminEvaluationReports: vi.fn(),
    fetchAdminEvaluationReportDetail: vi.fn(),
    purgeAdminEvaluationReports: vi.fn(),
  };
});

describe("EvaluationReportsPage", () => {
  beforeEach(() => {
    vi.mocked(fetchAdminEvaluationReports).mockReset();
    vi.mocked(fetchAdminEvaluationReportDetail).mockReset();
    vi.mocked(purgeAdminEvaluationReports).mockReset();

    vi.mocked(fetchAdminEvaluationReports).mockResolvedValue({
      items: [
        {
          id: 201,
          report_type: "structure_penalty_eval",
          generated_at: "2026-03-16T08:00:00Z",
          created_at: "2026-03-16T08:05:00Z",
          window_from: "2026-02-01T00:00:00Z",
          window_to: "2026-03-01T00:00:00Z",
          entry_hours_before_kickoff: 6,
          competitions: ["PD", "CL"],
          matches_considered: 40,
          picks: 12,
          hit_rate: 0.5,
          roi_pct: 8.4,
          avg_clv_proxy_pct: 1.5,
        },
        {
          id: 202,
          report_type: "structure_penalty_eval",
          generated_at: "2026-03-15T08:00:00Z",
          created_at: "2026-03-15T08:05:00Z",
          window_from: "2026-01-01T00:00:00Z",
          window_to: "2026-02-01T00:00:00Z",
          entry_hours_before_kickoff: 8,
          competitions: ["PD"],
          matches_considered: 32,
          picks: 7,
          hit_rate: 0.43,
          roi_pct: -2.5,
          avg_clv_proxy_pct: -0.4,
        },
      ],
      total: 2,
    });

    vi.mocked(fetchAdminEvaluationReportDetail).mockImplementation(async (reportId) => ({
      summary: {
        id: reportId,
        report_type: "structure_penalty_eval",
        generated_at: reportId === 201 ? "2026-03-16T08:00:00Z" : "2026-03-15T08:00:00Z",
        created_at: reportId === 201 ? "2026-03-16T08:05:00Z" : "2026-03-15T08:05:00Z",
        window_from: reportId === 201 ? "2026-02-01T00:00:00Z" : "2026-01-01T00:00:00Z",
        window_to: reportId === 201 ? "2026-03-01T00:00:00Z" : "2026-02-01T00:00:00Z",
        entry_hours_before_kickoff: reportId === 201 ? 6 : 8,
        competitions: reportId === 201 ? ["PD", "CL"] : ["PD"],
        matches_considered: reportId === 201 ? 40 : 32,
        picks: reportId === 201 ? 12 : 7,
        hit_rate: reportId === 201 ? 0.5 : 0.43,
        roi_pct: reportId === 201 ? 8.4 : -2.5,
        avg_clv_proxy_pct: reportId === 201 ? 1.5 : -0.4,
      },
      settlement_skip_reasons: reportId === 201
        ? { missing_final_score: 2 }
        : { experimental_market_settlement_not_implemented: 3 },
      report: {
        calibration: {
          blended_prob: {
            samples: reportId === 201 ? 12 : 7,
            brier_score: 0.15,
            ece: 0.05,
            max_abs_gap: 0.1,
            by_bin: [
              {
                bin_index: 0,
                bin_label: "0.00-0.50",
                range_from: 0,
                count: 2,
                avg_predicted_prob: 0.4,
                empirical_hit_rate: 0.5,
                abs_gap: 0.1,
              },
            ],
          },
          model_prob: {
            samples: reportId === 201 ? 12 : 7,
            brier_score: 0.18,
            ece: 0.07,
            max_abs_gap: 0.12,
            by_bin: [
              {
                bin_index: 0,
                bin_label: "0.00-0.50",
                range_from: 0,
                count: 2,
                avg_predicted_prob: 0.38,
                empirical_hit_rate: 0.45,
                abs_gap: 0.07,
              },
            ],
          },
        },
        calibration_all_selections: {
          blended_prob: {
            brier_score: 0.2,
            ece: 0.08,
            max_abs_gap: 0.12,
            by_bin: [],
          },
          model_prob: {
            brier_score: 0.21,
            ece: 0.09,
            max_abs_gap: 0.14,
            by_bin: [],
          },
        },
        by_confidence_tier: {
          HIGH: {
            picks: reportId === 201 ? 8 : 3,
            hit_rate: 0.62,
            roi_pct: reportId === 201 ? 9.4 : -1.2,
          },
        },
        calibration_by_confidence: {
          blended_prob: {
            HIGH: {
              samples: reportId === 201 ? 8 : 3,
              ece: 0.04,
            },
          },
          model_prob: {
            HIGH: {
              samples: reportId === 201 ? 8 : 3,
              ece: 0.06,
            },
          },
        },
        selection_bias: {
          blended_prob: {
            filtered_samples: reportId === 201 ? 12 : 7,
            all_samples: reportId === 201 ? 20 : 14,
            sample_coverage_pct: 60,
            brier_score_gap: -0.02,
            ece_gap: -0.01,
            max_abs_gap_gap: -0.02,
          },
          model_prob: {
            filtered_samples: reportId === 201 ? 12 : 7,
            all_samples: reportId === 201 ? 20 : 14,
            sample_coverage_pct: 60,
            brier_score_gap: -0.03,
            ece_gap: -0.02,
            max_abs_gap_gap: -0.03,
          },
        },
        report_name: reportId === 201 ? "primary-report" : "secondary-report",
      },
    }));
  });

  it("auto-selects the first report and renders its calibration detail", async () => {
    renderWithProviders(<EvaluationReportsPage />);

    expect(await screen.findByText(/Últimas corridas \(2\)/i)).toBeInTheDocument();
    expect(await screen.findByText(/missing_final_score/i)).toBeInTheDocument();
    expect(screen.getByTestId("calibration-curve")).toHaveTextContent("blended_prob");
    expect(screen.getByText(/primary-report/i)).toBeInTheDocument();
  });

  it("updates the selected report detail when another row is chosen", async () => {
    renderWithProviders(<EvaluationReportsPage />);

    expect(await screen.findByText(/Últimas corridas \(2\)/i)).toBeInTheDocument();
    const reportsTable = screen.getAllByRole("table")[0]!;
    const reportRows = within(reportsTable).getAllByRole("row");
    fireEvent.click(reportRows[2]!);

    await waitFor(() => {
      expect(screen.getByText(/experimental_market_settlement_not_implemented/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/secondary-report/i)).toBeInTheDocument();
    expect(screen.getByText(/Selected ROI/i)).toBeInTheDocument();
    expect(screen.getAllByText(/-2.50%/i).length).toBeGreaterThan(0);
  });

  it("runs an evaluation purge preview from the control panel", async () => {
    vi.mocked(purgeAdminEvaluationReports).mockResolvedValue({
      retention_days: 90,
      cutoff_utc: "2025-12-16T00:00:00Z",
      report_type: "structure_penalty_eval",
      dry_run: true,
      matched_rows: 5,
      deleted_rows: 0,
    });

    renderWithProviders(<EvaluationReportsPage />);

    fireEvent.click(await screen.findByRole("button", { name: /Preview purge/i }));

    await waitFor(() => {
      expect(purgeAdminEvaluationReports).toHaveBeenCalledWith({
        retention_days: 90,
        report_type: "structure_penalty_eval",
        dry_run: true,
      });
    });

    expect(await screen.findByText(/preview only/i)).toBeInTheDocument();
    expect(screen.getByText(/matched 5/i)).toBeInTheDocument();
  });
});
