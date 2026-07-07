import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import CalendarPage from "@/app/calendar/page";
import { MatchDetailModal } from "@/components/calendar/MatchDetailModal";
import { fetchCalendar, fetchH2H, fetchMatchAnalysis } from "@/lib/api";
import { renderWithProviders } from "@/test/render";

const mockUseSession = vi.fn();

vi.mock("@/lib/bet-slip-store", () => ({
  useBetSlip: () => ({
    addItem: vi.fn(),
    isInSlip: vi.fn(() => false),
  }),
}));

vi.mock("next-auth/react", () => ({
  useSession: () => mockUseSession(),
}));

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    fetchCalendar: vi.fn(),
    fetchMatchAnalysis: vi.fn(),
    fetchH2H: vi.fn(),
  };
});

function buildOpportunity({
  market,
  selection,
  confidence,
  composite_score,
  odds,
  fair_odds,
  ev_blended,
  blended_edge,
  stake_units,
}: {
  market: string;
  selection: string;
  confidence: "HIGH" | "MEDIUM" | "LOW";
  composite_score: number;
  odds: number;
  fair_odds: number;
  ev_blended: number;
  blended_edge: number;
  stake_units: number;
}) {
  return {
    market,
    selection,
    confidence,
    composite_score,
    pricing: {
      best_available_odds: odds,
      blended_fair_odds: fair_odds,
      ev_blended,
      blended_edge,
    },
    risk: {
      stake_units,
    },
  };
}

function buildAnalysisMatch(opportunities: ReturnType<typeof buildOpportunity>[]) {
  return {
    match_id: 1,
    competition: "PD",
    home_team: "Barcelona",
    away_team: "Sevilla",
    kickoff_utc: "2026-03-15T18:00:00Z",
    odds_availability: {
      status: "available",
      requested_bookmaker: "stake",
      available_bookmakers: ["stake"],
      available_markets: opportunities.map((item) => item.market),
      message: "Cuotas disponibles para el bookmaker seleccionado.",
    },
    opportunities,
    skipped_opportunities: [],
    opportunities_count: opportunities.length,
    model_name: "poisson",
    model: {
      basis: "team_form",
      lambda_home: 1.8,
      lambda_away: 0.9,
      lambda_total: 2.7,
    },
    best_bet: opportunities[0] ?? null,
  };
}

function buildCalendarMatch() {
  return {
    match_id: 1,
    external_id: "fixture-1",
    competition: "PD" as const,
    competition_name: "LaLiga",
    home_team: "Barcelona",
    away_team: "Sevilla",
    kickoff_utc: "2026-03-15T18:00:00Z",
    status: "SCHEDULED" as const,
    home_goals: null,
    away_goals: null,
    home_crest: null,
    away_crest: null,
    matchday: 28,
  };
}

describe("CalendarPage", () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-03-10T12:00:00Z"));

    mockUseSession.mockReset();
    vi.mocked(fetchCalendar).mockReset();
    vi.mocked(fetchMatchAnalysis).mockReset();
    vi.mocked(fetchH2H).mockReset();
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
    Object.defineProperty(HTMLElement.prototype, "scrollIntoView", {
      configurable: true,
      value: vi.fn(),
    });

    vi.mocked(fetchMatchAnalysis).mockResolvedValue({
      matches: [
        buildAnalysisMatch([
          buildOpportunity({
            market: "MATCH_RESULT",
            selection: "HOME",
            confidence: "HIGH",
            composite_score: 0.92,
            odds: 2.12,
            fair_odds: 1.95,
            ev_blended: 0.075,
            blended_edge: 0.056,
            stake_units: 1.4,
          }),
        ]),
      ],
      total_opportunities: 1,
      total_skipped: 0,
    });

    vi.mocked(fetchH2H).mockResolvedValue({
      items: [
        {
          match_id: 301,
          competition: "PD",
          home_team: "Barcelona",
          away_team: "Sevilla",
          kickoff_utc: "2025-10-01T18:00:00Z",
          home_goals: 2,
          away_goals: 1,
          home_crest: null,
          away_crest: null,
        },
      ],
    });
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("renders a compact summary strip with the selected day pulse", async () => {
    vi.mocked(fetchCalendar).mockResolvedValue({
      items: [
        {
          match_id: 1,
          competition: "PD",
          home_team: "Barcelona",
          away_team: "Sevilla",
          kickoff_utc: "2026-03-15T18:00:00Z",
          status: "SCHEDULED",
          home_goals: null,
          away_goals: null,
          home_crest: null,
          away_crest: null,
          matchday: 28,
        },
        {
          match_id: 2,
          competition: "PD",
          home_team: "Atletico",
          away_team: "Betis",
          kickoff_utc: "2026-03-16T20:00:00Z",
          status: "FINISHED",
          home_goals: 2,
          away_goals: 0,
          home_crest: null,
          away_crest: null,
          matchday: 28,
        },
      ],
    });

    renderWithProviders(<CalendarPage />);

    const summaryStrip = await screen.findByTestId("calendar-summary-strip");
    expect(summaryStrip).toBeInTheDocument();
    expect(within(summaryStrip).getByText(/^Competición$/i)).toBeInTheDocument();
    expect(within(summaryStrip).getByText(/Day pulse/i)).toBeInTheDocument();
    expect(within(summaryStrip).getByText(/Next handoff/i)).toBeInTheDocument();
    expect(within(summaryStrip).getByText(/1 cerrados · 1 por resolverse/i)).toBeInTheDocument();
  });

  it("uses a flat desktop rail for competition and month navigation", async () => {
    vi.mocked(fetchCalendar).mockResolvedValue({
      items: [
        {
          match_id: 1,
          competition: "PD",
          home_team: "Barcelona",
          away_team: "Sevilla",
          kickoff_utc: "2026-03-15T18:00:00Z",
          status: "SCHEDULED",
          home_goals: null,
          away_goals: null,
          home_crest: null,
          away_crest: null,
          matchday: 28,
        },
      ],
    });

    renderWithProviders(<CalendarPage />);

    expect(await screen.findByTestId("calendar-summary-strip")).toBeInTheDocument();

    const toolbar = screen.getByTestId("calendar-desktop-toolbar");
    expect(toolbar).toBeInTheDocument();
    expect(toolbar.querySelector(".segmented-shell")).toBeNull();
    expect(screen.getByTestId("calendar-desktop-competition-group")).toBeInTheDocument();
    expect(screen.getByTestId("calendar-desktop-month-nav")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /mes anterior/i })).toHaveClass("desktop-rail-segment");
    expect(screen.getByRole("button", { name: /mes siguiente/i })).toHaveClass("desktop-rail-segment");
  });

  it("shows the empty state when the month has no matches", async () => {
    vi.mocked(fetchCalendar).mockResolvedValue({ items: [] });

    renderWithProviders(<CalendarPage />);

    expect(await screen.findByText(/Sin partidos este mes/i)).toBeInTheDocument();
    expect(screen.getByText(/Cambia de competición o navega a otro mes/i)).toBeInTheDocument();
  });

  it("opens the day modal and then the match detail modal from the overflow action", async () => {
    vi.mocked(fetchCalendar).mockResolvedValue({
      items: [
        {
          match_id: 1,
          competition: "PD",
          home_team: "Barcelona",
          away_team: "Sevilla",
          kickoff_utc: "2026-03-15T18:00:00Z",
          status: "SCHEDULED",
          home_goals: null,
          away_goals: null,
          home_crest: null,
          away_crest: null,
          matchday: 28,
        },
        {
          match_id: 2,
          competition: "PD",
          home_team: "Atletico",
          away_team: "Betis",
          kickoff_utc: "2026-03-15T20:00:00Z",
          status: "SCHEDULED",
          home_goals: null,
          away_goals: null,
          home_crest: null,
          away_crest: null,
          matchday: 28,
        },
        {
          match_id: 3,
          competition: "PD",
          home_team: "Real Madrid",
          away_team: "Villarreal",
          kickoff_utc: "2026-03-15T21:00:00Z",
          status: "SCHEDULED",
          home_goals: null,
          away_goals: null,
          home_crest: null,
          away_crest: null,
          matchday: 28,
        },
        {
          match_id: 4,
          competition: "PD",
          home_team: "Osasuna",
          away_team: "Mallorca",
          kickoff_utc: "2026-03-15T22:00:00Z",
          status: "SCHEDULED",
          home_goals: null,
          away_goals: null,
          home_crest: null,
          away_crest: null,
          matchday: 28,
        },
      ],
    });

    renderWithProviders(<CalendarPage />);

    fireEvent.click((await screen.findAllByRole("button", { name: /\+1 más/i }))[0]);

    const dayDialog = await screen.findByRole("dialog");
    expect(within(dayDialog).getByText(/Barcelona/i)).toBeInTheDocument();

    fireEvent.click(within(dayDialog).getByRole("button", { name: /Barcelona/i }));

    await waitFor(() => expect(screen.getByText(/Top pick/i)).toBeInTheDocument());
    expect(await screen.findByText(/Añadir al Slip/i)).toBeInTheDocument();
    expect(screen.getByText(/Últimos Encuentros/i)).toBeInTheDocument();
  });

  it("switches from the mobile grid back to the focused day when a match day is selected", async () => {
    vi.mocked(fetchCalendar).mockResolvedValue({
      items: [
        {
          match_id: 1,
          competition: "PD",
          home_team: "Barcelona",
          away_team: "Sevilla",
          kickoff_utc: "2026-03-15T18:00:00Z",
          status: "SCHEDULED",
          home_goals: null,
          away_goals: null,
          home_crest: null,
          away_crest: null,
          matchday: 28,
        },
      ],
    });

    renderWithProviders(<CalendarPage />);

    fireEvent.click(await screen.findByRole("button", { name: /Vista cuadrícula/i }));

    const gridDayButton = (await screen.findAllByRole("button")).find((button) => button.textContent?.trim() === "151");
    expect(gridDayButton).toBeDefined();

    fireEvent.click(gridDayButton!);

    await waitFor(() => {
      expect(screen.getByText(/Focus day/i)).toBeInTheDocument();
      expect(screen.getAllByText(/Barcelona/i).length).toBeGreaterThan(0);
    });
  });

  it("prioritizes HIGH confidence over LOW hero picks across bookmakers", async () => {
    vi.mocked(fetchCalendar).mockResolvedValue({
      items: [
        {
          match_id: 1,
          competition: "PD",
          home_team: "Barcelona",
          away_team: "Sevilla",
          kickoff_utc: "2026-03-15T18:00:00Z",
          status: "SCHEDULED",
          home_goals: null,
          away_goals: null,
          home_crest: null,
          away_crest: null,
          matchday: 28,
        },
      ],
    });

    vi.mocked(fetchMatchAnalysis).mockImplementation(async ({ bookmaker }) => {
      if (bookmaker === "winamax_es") {
        return {
          matches: [
            buildAnalysisMatch([
              buildOpportunity({
                market: "MATCH_RESULT",
                selection: "AWAY",
                confidence: "LOW",
                composite_score: 0.99,
                odds: 7.75,
                fair_odds: 5.1,
                ev_blended: 0.521,
                blended_edge: 0.09,
                stake_units: 0.92,
              }),
            ]),
          ],
          total_opportunities: 1,
          total_skipped: 0,
        };
      }

      if (bookmaker === "stake") {
        return {
          matches: [
            buildAnalysisMatch([
              buildOpportunity({
                market: "OU_2_5",
                selection: "OVER",
                confidence: "HIGH",
                composite_score: 0.51,
                odds: 1.75,
                fair_odds: 1.62,
                ev_blended: 0.081,
                blended_edge: 0.046,
                stake_units: 0.9,
              }),
            ]),
          ],
          total_opportunities: 1,
          total_skipped: 0,
        };
      }

      return { matches: [], total_opportunities: 0, total_skipped: 0 };
    });

    renderWithProviders(<MatchDetailModal open onClose={vi.fn()} match={buildCalendarMatch()} />);

    expect(await screen.findByText(/Top pick/i)).toBeInTheDocument();
    expect(await screen.findByText(/Añadir al Slip/i)).toBeInTheDocument();
    expect(screen.getByText(/Over/i)).toBeInTheDocument();
    expect(screen.getByAltText(/Stake/i)).toBeInTheDocument();
    expect(screen.getByText(/HIGH/i)).toBeInTheDocument();
    expect(screen.queryByText(/Winamax\.es \(manual\)/i)).not.toBeInTheDocument();
  });

  it("breaks ties within the same confidence by score, then stake, then EV", async () => {
    vi.mocked(fetchCalendar).mockResolvedValue({
      items: [
        {
          match_id: 1,
          competition: "PD",
          home_team: "Barcelona",
          away_team: "Sevilla",
          kickoff_utc: "2026-03-15T18:00:00Z",
          status: "SCHEDULED",
          home_goals: null,
          away_goals: null,
          home_crest: null,
          away_crest: null,
          matchday: 28,
        },
      ],
    });

    vi.mocked(fetchMatchAnalysis).mockImplementation(async ({ bookmaker }) => {
      if (bookmaker === "betfair") {
        return {
          matches: [
            buildAnalysisMatch([
              buildOpportunity({
                market: "OU_3_5",
                selection: "UNDER",
                confidence: "MEDIUM",
                composite_score: 0.63,
                odds: 1.98,
                fair_odds: 1.88,
                ev_blended: 0.05,
                blended_edge: 0.03,
                stake_units: 0.4,
              }),
            ]),
          ],
          total_opportunities: 1,
          total_skipped: 0,
        };
      }

      if (bookmaker === "stake") {
        return {
          matches: [
            buildAnalysisMatch([
              buildOpportunity({
                market: "BTTS",
                selection: "YES",
                confidence: "MEDIUM",
                composite_score: 0.7,
                odds: 1.9,
                fair_odds: 1.82,
                ev_blended: 0.03,
                blended_edge: 0.02,
                stake_units: 0.4,
              }),
            ]),
          ],
          total_opportunities: 1,
          total_skipped: 0,
        };
      }

      return {
        matches: [
          buildAnalysisMatch([
            buildOpportunity({
              market: "MATCH_RESULT",
              selection: "HOME",
              confidence: "MEDIUM",
              composite_score: 0.7,
              odds: 2.2,
              fair_odds: 2.0,
              ev_blended: 0.08,
              blended_edge: 0.04,
              stake_units: 0.3,
            }),
          ]),
        ],
        total_opportunities: 1,
        total_skipped: 0,
      };
    });

    renderWithProviders(<MatchDetailModal open onClose={vi.fn()} match={buildCalendarMatch()} />);

    expect(await screen.findByText(/Top pick/i)).toBeInTheDocument();
    expect(await screen.findByText(/Añadir al Slip/i)).toBeInTheDocument();
    expect(screen.getByText(/BTTS/i)).toBeInTheDocument();
    expect(screen.getByAltText(/Stake/i)).toBeInTheDocument();
    expect(screen.getByText(/MEDIUM/i)).toBeInTheDocument();
  });

  it("selects the best in-bookmaker opportunity using stake and EV tie-breakers", async () => {
    vi.mocked(fetchCalendar).mockResolvedValue({
      items: [
        {
          match_id: 1,
          competition: "PD",
          home_team: "Barcelona",
          away_team: "Sevilla",
          kickoff_utc: "2026-03-15T18:00:00Z",
          status: "SCHEDULED",
          home_goals: null,
          away_goals: null,
          home_crest: null,
          away_crest: null,
          matchday: 28,
        },
      ],
    });

    vi.mocked(fetchMatchAnalysis).mockImplementation(async ({ bookmaker }) => {
      if (bookmaker !== "stake") {
        return { matches: [], total_opportunities: 0, total_skipped: 0 };
      }

      return {
        matches: [
          buildAnalysisMatch([
            buildOpportunity({
              market: "MATCH_RESULT",
              selection: "HOME",
              confidence: "MEDIUM",
              composite_score: 0.7,
              odds: 2.0,
              fair_odds: 1.92,
              ev_blended: 0.05,
              blended_edge: 0.03,
              stake_units: 0.4,
            }),
            buildOpportunity({
              market: "OU_2_5",
              selection: "OVER",
              confidence: "MEDIUM",
              composite_score: 0.7,
              odds: 1.9,
              fair_odds: 1.83,
              ev_blended: 0.05,
              blended_edge: 0.03,
              stake_units: 0.8,
            }),
            buildOpportunity({
              market: "BTTS",
              selection: "YES",
              confidence: "MEDIUM",
              composite_score: 0.7,
              odds: 2.1,
              fair_odds: 1.95,
              ev_blended: 0.08,
              blended_edge: 0.03,
              stake_units: 0.8,
            }),
          ]),
        ],
        total_opportunities: 3,
        total_skipped: 0,
      };
    });

    renderWithProviders(<MatchDetailModal open onClose={vi.fn()} match={buildCalendarMatch()} />);

    expect(await screen.findByText(/Top pick/i)).toBeInTheDocument();
    expect(await screen.findByText(/Añadir al Slip/i)).toBeInTheDocument();
    expect(screen.getByText(/Sí/i)).toBeInTheDocument();
    expect(screen.getByText(/BTTS/i)).toBeInTheDocument();
  });

  it("keeps the modal in read-only mode for public sessions", async () => {
    mockUseSession.mockReturnValue({
      data: null,
      status: "unauthenticated",
      update: vi.fn(),
    });

    renderWithProviders(<MatchDetailModal open onClose={vi.fn()} match={buildCalendarMatch()} />);

    expect(await screen.findByText(/Top pick/i)).toBeInTheDocument();
    expect(screen.queryByText(/Añadir al Slip/i)).not.toBeInTheDocument();
    expect(await screen.findByRole("link", { name: /Ver análisis/i })).toBeInTheDocument();
  });
});
