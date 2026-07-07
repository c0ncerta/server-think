import { screen, waitFor } from "@testing-library/react";
import type { MatchOddsAvailability } from "@shared/types";

import MatchAnalysisPage from "@/app/match-analysis/page";
import { getAvailabilityBadgeLabel } from "@/app/match-analysis/availability";
import { fetchMatchAnalysis } from "@/lib/api";
import { renderWithProviders } from "@/test/render";

let mockSearchParams = "competition=PD&from=2026-03-15&to=2026-03-15&match_id=101&market=MATCH_RESULT&selection=HOME";
const mockUseSession = vi.fn();

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(mockSearchParams),
}));

vi.mock("next-auth/react", () => ({
  useSession: () => mockUseSession(),
}));

vi.mock("@/lib/bet-slip-store", () => ({
  useBetSlip: () => ({
    addItem: vi.fn(),
    isInSlip: vi.fn(() => false),
  }),
}));

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    fetchMatchAnalysis: vi.fn(),
  };
});

describe("MatchAnalysisPage", () => {
  beforeEach(() => {
    mockSearchParams = "competition=PD&from=2026-03-15&to=2026-03-15&match_id=101&market=MATCH_RESULT&selection=HOME";
    mockUseSession.mockReset();
    vi.mocked(fetchMatchAnalysis).mockReset();
    mockUseSession.mockReturnValue({
      data: {
        user: {
          email: "admin@example.com",
          isAdmin: true,
        },
      },
      status: "authenticated",
      update: vi.fn(),
    });
    vi.mocked(fetchMatchAnalysis).mockResolvedValue({
      model_name: "poisson",
      total_opportunities: 2,
      total_skipped: 0,
      skipped_insufficient_data: 0,
      xg_fallback_mode: "LEAGUE_AVG",
      matches: [
        {
          match_id: 101,
          competition: "PD",
          home_team: "Barcelona",
          away_team: "Valencia",
          kickoff_utc: "2026-03-15T18:00:00Z",
          model_name: "poisson",
          model: {
            basis: "team_form",
            lambda_home: 1.8,
            lambda_away: 0.9,
            lambda_total: 2.7,
          },
          odds_availability: {
            status: "available",
            requested_bookmaker: "stake",
            available_bookmakers: ["stake", "betfair"],
            available_markets: ["MATCH_RESULT"],
            message: "Cuotas disponibles para el bookmaker seleccionado.",
          },
          opportunities_count: 1,
          best_bet: {
            market: "MATCH_RESULT",
            selection: "HOME",
            confidence: "HIGH",
            composite_score: 0.94,
            pricing: {
              model_prob: 0.56,
              blended_prob: 0.58,
              model_fair_odds: 1.92,
              blended_fair_odds: 1.94,
              best_available_odds: 2.18,
              ev_blended: 0.082,
              blended_edge: 0.061,
              consensus_prob: 0.54,
              consensus_fair_odds: 2.01,
              num_bookmakers: 2,
              mispricing_score: 0.35,
              uncertainty_score: 0.12,
              mapping_confidence: 0.9,
              source_completeness: 0.85,
              odds_source_mix: "api",
              market_reference_method: "best_price",
              consensus_method: "median",
              manual_bookmakers: 0,
              api_bookmakers: 2,
              incomplete_market_bookmakers: 0,
              odds_age_minutes: 18,
              stale_odds_flag: false,
              rationale: [],
            },
            risk: {
              stake_units: 1.6,
              kelly_raw: 0.04,
              kelly_adjusted: 0.03,
              kelly_capped: 0.02,
              market_structure_penalty: 0,
              cap_reasons: [],
            },
            risk_flags: [],
          },
          opportunities: [
            {
              market: "MATCH_RESULT",
              selection: "HOME",
              confidence: "HIGH",
              composite_score: 0.94,
              pricing: {
                model_prob: 0.56,
                blended_prob: 0.58,
                model_fair_odds: 1.92,
                blended_fair_odds: 1.94,
                best_available_odds: 2.18,
                ev_blended: 0.082,
                blended_edge: 0.061,
                consensus_prob: 0.54,
                consensus_fair_odds: 2.01,
                num_bookmakers: 2,
                mispricing_score: 0.35,
                uncertainty_score: 0.12,
                mapping_confidence: 0.9,
                source_completeness: 0.85,
                odds_source_mix: "api",
                market_reference_method: "best_price",
                consensus_method: "median",
                manual_bookmakers: 0,
                api_bookmakers: 2,
                incomplete_market_bookmakers: 0,
                odds_age_minutes: 18,
                stale_odds_flag: false,
                rationale: [],
              },
              risk: {
                stake_units: 1.6,
                kelly_raw: 0.04,
                kelly_adjusted: 0.03,
                kelly_capped: 0.02,
                market_structure_penalty: 0,
                cap_reasons: [],
              },
              risk_flags: [],
            },
          ],
          skipped_opportunities: [],
        },
        {
          match_id: 102,
          competition: "PD",
          home_team: "Real Madrid",
          away_team: "Sevilla",
          kickoff_utc: "2026-03-16T18:00:00Z",
          model_name: "poisson",
          model: {
            basis: "team_form",
            lambda_home: 2.1,
            lambda_away: 0.8,
            lambda_total: 2.9,
          },
          odds_availability: {
            status: "missing_requested_bookmaker",
            requested_bookmaker: "stake",
            available_bookmakers: ["betfair"],
            available_markets: ["OU_2_5"],
            message: "Sin cuotas guardadas de Stake para este partido. Hay cuotas en: Betfair.",
          },
          opportunities_count: 0,
          best_bet: null,
          opportunities: [],
          skipped_opportunities: [],
        },
      ],
    });
  });

  it("consumes deep-link params and requests the focused match range", async () => {
    renderWithProviders(<MatchAnalysisPage />);

    await waitFor(() => {
      expect(fetchMatchAnalysis).toHaveBeenLastCalledWith({
        competition: "PD",
        bookmaker: "stake",
        from: "2026-03-15T00:00:00.000Z",
        to: "2026-03-15T23:59:59.000Z",
      });
    });

    expect(await screen.findByText(/Barcelona/i)).toBeInTheDocument();
    expect(screen.getAllByText(/1X2/i).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Local/i).length).toBeGreaterThan(0);
    expect(screen.getAllByAltText(/Stake/i).length).toBeGreaterThan(0);
    expect(screen.getAllByAltText(/Winamax\.es \(manual\)/i).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Betfair/i).length).toBeGreaterThan(0);
  });

  it("uses a flat desktop rail without segmented shells inside the main toolbar", async () => {
    renderWithProviders(<MatchAnalysisPage />);

    expect(await screen.findByText(/Barcelona/i)).toBeInTheDocument();

    const toolbar = screen.getByTestId("match-analysis-desktop-toolbar");
    expect(toolbar).toBeInTheDocument();
    expect(toolbar.querySelector(".segmented-shell")).toBeNull();
    expect(screen.getByTestId("match-analysis-desktop-competition-group")).toBeInTheDocument();
    expect(screen.getByTestId("match-analysis-desktop-bookmaker-group")).toBeInTheDocument();
    expect(screen.getByTestId("match-analysis-desktop-actions")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /filtros/i })).toHaveClass("desktop-rail-action");
  });

  it("prioritizes earlier kickoff by default and explains missing stake odds", async () => {
    const { container } = renderWithProviders(<MatchAnalysisPage />);

    expect(await screen.findByText(/Barcelona/i)).toBeInTheDocument();
    expect(screen.getByText("Sin Stake")).toBeInTheDocument();
    expect(screen.getByText(/Sin cuotas guardadas de Stake para este partido/i)).toBeInTheDocument();

    const text = container.textContent ?? "";
    expect(text.indexOf("Barcelona")).toBeLessThan(text.indexOf("Real Madrid"));
  });

  it("renders the missing bookmaker badge from the selected bookmaker label", () => {
    const availability: MatchOddsAvailability = {
      status: "missing_requested_bookmaker",
      requested_bookmaker: "betfair",
      available_bookmakers: ["stake"],
      available_markets: ["MATCH_RESULT"],
      message: "Sin cuotas guardadas de Betfair para este partido. Hay cuotas en: Stake.",
    };

    expect(getAvailabilityBadgeLabel(availability)).toBe("Sin Betfair");
  });

  it("hides slip actions for public sessions while keeping analysis visible", async () => {
    mockUseSession.mockReturnValue({
      data: null,
      status: "unauthenticated",
      update: vi.fn(),
    });

    renderWithProviders(<MatchAnalysisPage />);

    expect(await screen.findByText(/Barcelona/i)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Slip$/i })).not.toBeInTheDocument();
  });
});
