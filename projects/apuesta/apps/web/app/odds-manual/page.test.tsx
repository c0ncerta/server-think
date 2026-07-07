import { screen } from "@testing-library/react";

import OddsManualPage from "@/app/odds-manual/page";
import { fetchAppConfig, fetchCalendar, fetchManualOdds } from "@/lib/api";
import { renderWithProviders } from "@/test/render";

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    fetchAppConfig: vi.fn(),
    fetchCalendar: vi.fn(),
    fetchManualOdds: vi.fn(),
    saveManualOdds: vi.fn(),
  };
});

describe("OddsManualPage", () => {
  beforeEach(() => {
    vi.mocked(fetchAppConfig).mockReset();
    vi.mocked(fetchCalendar).mockReset();
    vi.mocked(fetchManualOdds).mockReset();
  });

  it("shows the disabled state when manual odds are off", async () => {
    vi.mocked(fetchAppConfig).mockResolvedValue({
      manual_odds_enabled: false,
      experimental_markets_enabled: false,
    });

    renderWithProviders(<OddsManualPage />);

    expect(await screen.findByText(/odds manuales desactivadas/i)).toBeInTheDocument();
  });

  it("renders upcoming matches when manual odds are enabled", async () => {
    vi.mocked(fetchAppConfig).mockResolvedValue({
      manual_odds_enabled: true,
      experimental_markets_enabled: false,
    });
    vi.mocked(fetchCalendar).mockResolvedValue({
      items: [
        {
          match_id: 1,
          external_id: "ext-1",
          competition: "PD",
          competition_name: "LaLiga",
          kickoff_utc: "2026-03-20T20:00:00Z",
          status: "SCHEDULED",
          matchday: 29,
          home_team: "Real Madrid",
          away_team: "Barcelona",
          home_goals: null,
          away_goals: null,
          home_crest: null,
          away_crest: null,
        },
      ],
    });
    vi.mocked(fetchManualOdds).mockResolvedValue({ items: [] });

    renderWithProviders(<OddsManualPage />);

    expect(await screen.findByText(/Real Madrid/i)).toBeInTheDocument();
    expect(screen.getByText(/Barcelona/i)).toBeInTheDocument();
    expect(screen.getByText(/Upcoming matches/i)).toBeInTheDocument();
  });
});
