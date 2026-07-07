import { screen, waitFor, within } from "@testing-library/react";
import { useSession } from "next-auth/react";

import DashboardPage from "@/app/dashboard/page";
import { compareDashboardOpportunities } from "@/app/dashboard/opportunity-ranking";
import {
  fetchAdminEvaluationReports,
  fetchCalendar,
  fetchMatchAnalysis,
  fetchProviderStatus,
  fetchUserBetsPnL,
} from "@/lib/api";
import { renderWithProviders } from "@/test/render";

vi.mock("@/components/dashboard/AlertsBanner", () => ({
  AlertsBanner: () => <div data-testid="alerts-banner">alerts</div>,
}));

vi.mock("@/lib/bet-slip-store", () => ({
  useBetSlip: () => ({
    items: [
      {
        id: "slip-1",
        match_id: 11,
      },
      {
        id: "slip-2",
        match_id: 12,
      },
    ],
    totalStake: 4.5,
    addItem: vi.fn(),
    isInSlip: vi.fn(() => false),
  }),
}));

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    fetchCalendar: vi.fn(),
    fetchMatchAnalysis: vi.fn(),
    fetchAdminEvaluationReports: vi.fn(),
    fetchUserBetsPnL: vi.fn(),
    fetchProviderStatus: vi.fn(),
  };
});

vi.mock("next-auth/react", () => ({
  useSession: vi.fn(),
}));

describe("DashboardPage", () => {
  beforeEach(() => {
    vi.mocked(useSession).mockReturnValue({
      data: {
        user: {
          email: "admin@example.com",
          isAdmin: true,
        },
      },
      status: "authenticated",
      update: vi.fn(),
    });
    vi.mocked(fetchCalendar).mockReset();
    vi.mocked(fetchMatchAnalysis).mockReset();
    vi.mocked(fetchAdminEvaluationReports).mockReset();
    vi.mocked(fetchUserBetsPnL).mockReset();
    vi.mocked(fetchProviderStatus).mockReset();

    vi.mocked(fetchCalendar).mockImplementation(async ({ competition }) => ({
      items: competition === "PD"
        ? [
            {
              match_id: 101,
              competition: "PD",
              home_team: "Barcelona",
              away_team: "Valencia",
              kickoff_utc: "2026-03-15T18:00:00Z",
              status: "SCHEDULED",
              home_goals: null,
              away_goals: null,
              home_crest: null,
              away_crest: null,
              matchday: 28,
            },
          ]
        : [
            {
              match_id: 202,
              competition: "CL",
              home_team: "Inter",
              away_team: "Arsenal",
              kickoff_utc: "2026-03-15T20:00:00Z",
              status: "FINISHED",
              home_goals: 2,
              away_goals: 1,
              home_crest: null,
              away_crest: null,
              matchday: 0,
            },
          ],
    }));

    vi.mocked(fetchMatchAnalysis).mockImplementation(async ({ competition }) => ({
      total_opportunities: competition === "PD" ? 2 : 1,
      total_skipped: competition === "PD" ? 1 : 0,
      matches: competition === "PD"
        ? [
            {
              match_id: 101,
              competition: "PD",
              home_team: "Barcelona",
              away_team: "Valencia",
              kickoff_utc: "2026-03-15T18:00:00Z",
              opportunities: [
                {
                  market: "MATCH_RESULT",
                  selection: "HOME",
                  confidence: "HIGH",
                  composite_score: 0.94,
                  pricing: {
                    best_available_odds: 2.18,
                    blended_fair_odds: 1.94,
                    ev_blended: 0.082,
                    blended_edge: 0.061,
                  },
                  risk: {
                    stake_units: 1.6,
                  },
                },
              ],
            },
          ]
        : [
            {
              match_id: 202,
              competition: "CL",
              home_team: "Inter",
              away_team: "Arsenal",
              kickoff_utc: "2026-03-15T20:00:00Z",
              opportunities: [
                {
                  market: "BTTS",
                  selection: "YES",
                  confidence: "LOW",
                  composite_score: 0.99,
                  pricing: {
                    best_available_odds: 1.9,
                    blended_fair_odds: 1.81,
                    ev_blended: 0.304,
                    blended_edge: 0.024,
                  },
                  risk: {
                    stake_units: 0.2,
                  },
                },
              ],
            },
          ],
    }));

    vi.mocked(fetchAdminEvaluationReports).mockResolvedValue({
      items: [
        {
          report_id: 77,
          generated_at: "2026-03-14T12:00:00Z",
          picks: 12,
          hit_rate: 0.42,
          roi_pct: -3.4,
          avg_clv_proxy_pct: -0.8,
          competitions: ["PD", "CL"],
        },
      ],
      total: 1,
    });

    vi.mocked(fetchUserBetsPnL).mockResolvedValue({
      summary: {
        total_bets: 24,
        settled_bets: 20,
        pending_bets: 4,
        wins: 11,
        losses: 9,
        win_rate: 55,
        total_staked: 42.5,
        total_profit: 3.2,
        roi_pct: 7.5,
        best_profit: 4,
        worst_loss: -2,
      },
    });

    vi.mocked(fetchProviderStatus).mockResolvedValue({
      provider: "primary",
      configured: true,
      enabled: true,
      reason_disabled: null,
      rate_limited: false,
      consecutive_failures: 0,
      circuit_open: false,
      secondary_providers: [
        {
          provider: "secondary",
          configured: true,
          enabled: true,
          reason_disabled: null,
          rate_limited: true,
          consecutive_failures: 2,
          circuit_open: false,
        },
      ],
    });
  });

  it("prioritizes confidence before raw composite score for dashboard opportunities", () => {
    expect(
      compareDashboardOpportunities(
        {
          match: {
            match_id: 1,
            competition: "PD",
            home_team: "Barcelona",
            away_team: "Valencia",
            kickoff_utc: "2026-03-15T18:00:00Z",
            opportunities: [],
          },
          opp: {
            market: "MATCH_RESULT",
            selection: "HOME",
            confidence: "HIGH",
            composite_score: 0.82,
            pricing: {
              ev_blended: 0.06,
            },
            risk: {
              stake_units: 1.1,
            },
          },
        } as never,
        {
          match: {
            match_id: 2,
            competition: "CL",
            home_team: "Inter",
            away_team: "Arsenal",
            kickoff_utc: "2026-03-15T20:00:00Z",
            opportunities: [],
          },
          opp: {
            market: "BTTS",
            selection: "YES",
            confidence: "LOW",
            composite_score: 0.99,
            pricing: {
              ev_blended: 0.22,
            },
            risk: {
              stake_units: 0.2,
            },
          },
        } as never,
      ),
    ).toBeLessThan(0);
  });

  it("renders a single primary trade surface with execution context", async () => {
    renderWithProviders(<DashboardPage />);

    const primaryTrade = await screen.findByTestId("dashboard-primary-trade");
    expect(primaryTrade).toBeInTheDocument();
    expect(within(primaryTrade).getByText(/Trade of the moment/i)).toBeInTheDocument();
    await waitFor(() => {
      expect(within(primaryTrade).getByRole("heading", { name: /Barcelona vs Valencia/i })).toBeInTheDocument();
      expect(screen.getByText(/Execution context/i)).toBeInTheDocument();
      expect(screen.getByText(/4\.5u preparadas/i)).toBeInTheDocument();
    });
  });

  it("removes the old overview and telemetry-first hero sections", async () => {
    renderWithProviders(<DashboardPage />);

    expect(await screen.findByTestId("dashboard-command-strip")).toBeInTheDocument();
    expect(screen.queryByText(/hoy toca decidir rapido/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Competition pulse/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Best signal/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Model throughput/i)).not.toBeInTheDocument();
    expect(screen.getByTestId("alerts-banner")).toBeInTheDocument();
  });

  it("keeps the command strip shortcuts wired to the operator workflows", async () => {
    renderWithProviders(<DashboardPage />);

    await waitFor(() => {
      expect(screen.getAllByRole("link", { name: /Abrir análisis/i })).toHaveLength(2);
    });
    expect(screen.getAllByRole("link", { name: /Abrir análisis/i })[0]).toHaveAttribute("href", "/match-analysis");
    expect(screen.getByRole("link", { name: /Bet slip \(2\)/i })).toHaveAttribute("href", "/bet-slip");
    expect(screen.getByRole("link", { name: /Ver calendario/i })).toHaveAttribute("href", "/calendar");
    expect(screen.getAllByRole("link", { name: /Abrir análisis/i })[1]).toHaveAttribute(
      "href",
      "/match-analysis?competition=PD&from=2026-03-15&to=2026-03-15&match_id=101&market=MATCH_RESULT&selection=HOME",
    );
  });

  it("shows secondary opportunities without repeating the primary trade in that queue", async () => {
    renderWithProviders(<DashboardPage />);

    const secondaryQueue = await screen.findByTestId("dashboard-secondary-queue");
    expect(secondaryQueue).toBeInTheDocument();
    expect(within(secondaryQueue).getByText(/Siguientes oportunidades/i)).toBeInTheDocument();
    await waitFor(() => {
      expect(within(secondaryQueue).getByText(/^Inter$/)).toBeInTheDocument();
      expect(within(secondaryQueue).getByText(/^Arsenal$/)).toBeInTheDocument();
    });
    expect(within(secondaryQueue).queryByText(/Barcelona vs Valencia/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Qué merece atención ahora/i)).not.toBeInTheDocument();
  });

  it("collapses telemetry into a secondary system status panel", async () => {
    renderWithProviders(<DashboardPage />);

    expect(await screen.findByTestId("dashboard-system-status")).toBeInTheDocument();
    expect(screen.getByText(/System status/i)).toBeInTheDocument();
    expect(screen.getByText(/Contexto secundario y supervisión/i)).toBeInTheDocument();
  });

  it("does not request admin-only dashboard data for public sessions", async () => {
    vi.mocked(useSession).mockReturnValue({
      data: null,
      status: "unauthenticated",
      update: vi.fn(),
    });

    renderWithProviders(<DashboardPage />);

    expect(await screen.findByText(/Trade of the moment/i)).toBeInTheDocument();
    expect(fetchAdminEvaluationReports).not.toHaveBeenCalled();
  });

  it("hides slip mutation actions for public sessions but keeps the read-only entrypoint", async () => {
    vi.mocked(useSession).mockReturnValue({
      data: null,
      status: "unauthenticated",
      update: vi.fn(),
    });

    renderWithProviders(<DashboardPage />);

    expect(await screen.findByRole("link", { name: /^Bet slip$/i })).toHaveAttribute("href", "/bet-slip");
    expect(screen.queryByRole("button", { name: /Añadir al slip/i })).not.toBeInTheDocument();
  });
});
