import { fireEvent, screen, waitFor } from "@testing-library/react";

import { AlertsBanner } from "@/components/dashboard/AlertsBanner";
import { fetchMatchAnalysis } from "@/lib/api";
import {
  loadAlertSettings,
  loadDismissedAlertIds,
  saveAlertSettings,
  saveDismissedAlertIds,
} from "@/lib/alerts-store";
import { renderWithProviders } from "@/test/render";

const addItemMock = vi.fn();
const mockUseSession = vi.fn();

vi.mock("@/lib/bet-slip-store", () => ({
  useBetSlip: () => ({
    addItem: addItemMock,
    isInSlip: vi.fn(() => false),
  }),
}));

vi.mock("next-auth/react", () => ({
  useSession: () => mockUseSession(),
}));

vi.mock("@/lib/alerts-store", async () => {
  const actual = await vi.importActual<typeof import("@/lib/alerts-store")>("@/lib/alerts-store");
  return {
    ...actual,
    loadAlertSettings: vi.fn(),
    loadDismissedAlertIds: vi.fn(),
    saveAlertSettings: vi.fn(),
    saveDismissedAlertIds: vi.fn(),
  };
});

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    fetchMatchAnalysis: vi.fn(),
  };
});

describe("AlertsBanner", () => {
  beforeEach(() => {
    mockUseSession.mockReset();
    vi.mocked(fetchMatchAnalysis).mockReset();
    vi.mocked(loadAlertSettings).mockReset();
    vi.mocked(loadDismissedAlertIds).mockReset();
    vi.mocked(saveAlertSettings).mockReset();
    vi.mocked(saveDismissedAlertIds).mockReset();
    addItemMock.mockReset();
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

    const criticalKickoff = new Date(Date.now() + (2 * 60 * 60 * 1000)).toISOString();
    const highKickoff = new Date(Date.now() + (10 * 60 * 60 * 1000)).toISOString();

    vi.mocked(loadAlertSettings).mockReturnValue({
      enabled: true,
      browserNotifications: false,
      minEvPct: 3,
      confidenceLevels: ["HIGH", "MEDIUM"],
    });
    vi.mocked(loadDismissedAlertIds).mockReturnValue([]);

    vi.mocked(fetchMatchAnalysis).mockImplementation(async ({ competition }) => ({
      matches: competition === "PD"
        ? [
            {
              match_id: 10,
              competition: "PD",
              home_team: "Barcelona",
              away_team: "Sevilla",
              kickoff_utc: criticalKickoff,
              opportunities: [
                {
                  market: "MATCH_RESULT",
                  selection: "HOME",
                  confidence: "HIGH",
                  composite_score: 0.95,
                  pricing: {
                    best_available_odds: 2.2,
                    blended_fair_odds: 1.95,
                    best_bookmaker: "winamax_es",
                    ev_blended: 0.081,
                    blended_edge: 0.063,
                  },
                  risk: {
                    stake_units: 1.7,
                  },
                },
              ],
            },
          ]
        : [
            {
              match_id: 20,
              competition: "CL",
              home_team: "Inter",
              away_team: "Arsenal",
              kickoff_utc: highKickoff,
              opportunities: [
                {
                  market: "BTTS",
                  selection: "YES",
                  confidence: "MEDIUM",
                  composite_score: 0.74,
                  pricing: {
                    best_available_odds: 1.88,
                    blended_fair_odds: 1.8,
                    best_bookmaker: "stake",
                    ev_blended: 0.044,
                    blended_edge: 0.028,
                  },
                  risk: {
                    stake_units: 0.8,
                  },
                },
              ],
            },
          ],
    }));
  });

  it("renders operational exceptions as a compact list instead of a lead hero panel", async () => {
    renderWithProviders(<AlertsBanner />);

    expect(await screen.findByText(/Excepciones operativas/i)).toBeInTheDocument();
    expect(screen.getAllByText(/Barcelona vs Sevilla/i).length).toBeGreaterThan(0);
    expect(screen.getAllByAltText(/Winamax\.es \(manual\)/i).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Critical/i).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/High/i).length).toBeGreaterThan(0);
    expect(screen.queryByText(/Priority alert/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Avg EV/i)).not.toBeInTheDocument();
  });

  it("dismisses alerts from both the list and the priority panel", async () => {
    renderWithProviders(<AlertsBanner />);

    expect(await screen.findByText(/Excepciones operativas/i)).toBeInTheDocument();
    fireEvent.click(screen.getAllByTitle(/Descartar alerta/i)[0]);

    await waitFor(() => {
      expect(screen.queryByText(/Barcelona vs Sevilla/i)).not.toBeInTheDocument();
    });
    expect(screen.getAllByText(/Inter vs Arsenal/i).length).toBeGreaterThan(0);
  });

  it("persists dismissals and allows restoring the hidden alerts", async () => {
    renderWithProviders(<AlertsBanner />);

    fireEvent.click(await screen.findAllByTitle(/Descartar alerta/i).then((buttons) => buttons[0]!));

    await waitFor(() => {
      expect(saveDismissedAlertIds).toHaveBeenLastCalledWith(expect.any(Set));
    });
    expect(screen.getByRole("button", { name: /Recuperar descartadas \(1\)/i })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Recuperar descartadas \(1\)/i }));

    await waitFor(() => {
      expect(saveDismissedAlertIds).toHaveBeenLastCalledWith(expect.any(Set));
      expect(screen.getAllByText(/Barcelona vs Sevilla/i).length).toBeGreaterThan(0);
    });
  });

  it("filters the visible alerts by severity and keeps the lead action available", async () => {
    renderWithProviders(<AlertsBanner />);

    fireEvent.click(await screen.findByRole("button", { name: /Critical \(1\)/i }));

    expect(screen.getAllByText(/Barcelona vs Sevilla/i).length).toBeGreaterThan(0);
    expect(screen.queryByText(/Inter vs Arsenal/i)).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Slip/i })).toBeInTheDocument();
  });

  it("adds an exception row directly to the slip", async () => {
    renderWithProviders(<AlertsBanner />);

    fireEvent.click((await screen.findAllByRole("button", { name: /Slip/i }))[0]!);

    expect(addItemMock).toHaveBeenCalledWith(
      expect.objectContaining({
        match_id: 10,
        home_team: "Barcelona",
        away_team: "Sevilla",
        market: "MATCH_RESULT",
        selection: "HOME",
      }),
    );
  });

  it("starts with dismissed alerts hidden when the stored state is loaded", async () => {
    vi.mocked(loadDismissedAlertIds).mockReturnValue(["10-MATCH_RESULT-HOME"]);

    renderWithProviders(<AlertsBanner />);

    expect(await screen.findByText(/Excepciones operativas/i)).toBeInTheDocument();
    expect(screen.queryByText(/Barcelona vs Sevilla/i)).not.toBeInTheDocument();
    expect(screen.getAllByText(/Inter vs Arsenal/i).length).toBeGreaterThan(0);
  });

  it("excludes the dashboard primary trade when excluded ids are passed", async () => {
    renderWithProviders(<AlertsBanner excludedAlertIds={["10-MATCH_RESULT-HOME"]} />);

    expect(await screen.findByText(/Excepciones operativas/i)).toBeInTheDocument();
    expect(screen.queryByText(/Barcelona vs Sevilla/i)).not.toBeInTheDocument();
    expect(screen.getAllByText(/Inter vs Arsenal/i).length).toBeGreaterThan(0);
  });

  it("persists settings changes when the alert configuration is edited", async () => {
    renderWithProviders(<AlertsBanner />);

    fireEvent.click(await screen.findByTitle(/Configurar alertas/i));
    fireEvent.change(screen.getByDisplayValue("3"), {
      target: { value: "6" },
    });

    await waitFor(() => {
      expect(saveAlertSettings).toHaveBeenCalledWith({
        enabled: true,
        browserNotifications: false,
        minEvPct: 6,
        confidenceLevels: ["HIGH", "MEDIUM"],
      });
    });
  });

  it("hides slip actions for public sessions", async () => {
    mockUseSession.mockReturnValue({
      data: null,
      status: "unauthenticated",
      update: vi.fn(),
    });

    renderWithProviders(<AlertsBanner />);

    expect(await screen.findByText(/Excepciones operativas/i)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Slip/i })).not.toBeInTheDocument();
  });
});
