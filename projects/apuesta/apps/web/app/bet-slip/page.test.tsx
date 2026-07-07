import { fireEvent, screen } from "@testing-library/react";

import BetSlipPage from "@/app/bet-slip/page";
import { fetchUserBets, fetchUserBetsPnL } from "@/lib/api";
import { renderWithProviders } from "@/test/render";

const useBetSlipMock = vi.fn();
const mockUseSession = vi.fn();

vi.mock("@/lib/bet-slip-store", () => ({
  useBetSlip: () => useBetSlipMock(),
}));

vi.mock("next-auth/react", () => ({
  useSession: () => mockUseSession(),
}));

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    fetchUserBets: vi.fn(),
    fetchUserBetsPnL: vi.fn(),
  };
});

describe("BetSlipPage", () => {
  beforeEach(() => {
    useBetSlipMock.mockReset();
    mockUseSession.mockReset();
    vi.mocked(fetchUserBets).mockReset();
    vi.mocked(fetchUserBetsPnL).mockReset();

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

    useBetSlipMock.mockReturnValue({
      items: [
        {
          id: "slip-1",
          match_id: 1,
          home_team: "Barcelona",
          away_team: "Sevilla",
          kickoff_utc: "2099-03-15T18:00:00Z",
          market: "MATCH_RESULT",
          selection: "HOME",
          odds: 2.2,
          fair_odds: 2,
          ev_pct: 7.1,
          edge_pct: 5.4,
          confidence: "HIGH",
          custom_stake: 1.5,
        },
      ],
      removeItem: vi.fn(),
      updateStake: vi.fn(),
      clearAll: vi.fn(),
      confirmBets: vi.fn(async () => ({ ok: true })),
      totalStake: 1.5,
      totalPotentialReturn: 3.3,
      isConfirming: false,
      confirmError: null,
    });

    vi.mocked(fetchUserBets).mockImplementation(async ({ status }) => {
      if (status === "pending") {
        return {
          total: 1,
          items: [
            {
              id: 21,
              confirmation_id: "abc",
              match_id: 7,
              home_team: "Inter",
              away_team: "Arsenal",
              kickoff_utc: "2099-03-16T20:00:00Z",
              market: "BTTS",
              selection: "YES",
              odds: 1.95,
              fair_odds: 1.8,
              ev_pct: 4.5,
              edge_pct: 3.2,
              confidence: "MEDIUM",
              stake: 2,
              confirmed_at: "2099-03-15T12:00:00Z",
              settled: false,
              won: null,
              home_goals: null,
              away_goals: null,
              settled_at: null,
              profit: null,
              skip_reason: null,
            },
          ],
        };
      }

      return {
        total: 1,
        items: [
          {
            id: 31,
            confirmation_id: "hist-1",
            match_id: 8,
            home_team: "Napoli",
            away_team: "Milan",
            kickoff_utc: "2099-03-12T20:00:00Z",
            market: "MATCH_RESULT",
            selection: "HOME",
            odds: 2.05,
            fair_odds: 1.9,
            ev_pct: 5.2,
            edge_pct: 3.8,
            confidence: "HIGH",
            stake: 1.5,
            confirmed_at: "2099-03-10T12:00:00Z",
            settled: true,
            won: true,
            home_goals: 2,
            away_goals: 1,
            settled_at: "2099-03-12T22:00:00Z",
            profit: 1.57,
            skip_reason: null,
          },
        ],
      };
    });

    vi.mocked(fetchUserBetsPnL).mockResolvedValue({
      summary: {
        total_bets: 1,
        settled_bets: 1,
        pending_bets: 0,
        wins: 1,
        losses: 0,
        win_rate: 100,
        total_staked: 1.5,
        total_profit: 1.57,
        roi_pct: 104.7,
        best_profit: 1.57,
        worst_loss: 0,
      },
    });
  });

  it("renders the execution hero and slip context", async () => {
    renderWithProviders(<BetSlipPage />);

    expect(screen.getByText(/Arma y filtra la ejecución antes de comprometer stake/i)).toBeInTheDocument();
    expect(screen.getByText(/Preparation queue/i)).toBeInTheDocument();
    expect(screen.getByText(/Execution queue/i)).toBeInTheDocument();
    expect(screen.getByText(/Barcelona vs Sevilla/i)).toBeInTheDocument();
    expect(screen.getAllByText(/Retorno potencial/i).length).toBeGreaterThan(0);
  });

  it("switches to active mode and renders grouped confirmed bets", async () => {
    renderWithProviders(<BetSlipPage />);

    fireEvent.click(screen.getByRole("button", { name: /Activas/i }));

    expect(await screen.findByText(/Open monitoring/i)).toBeInTheDocument();
    expect(await screen.findByText(/Inter vs Arsenal/i)).toBeInTheDocument();
    expect(screen.getAllByText(/Pendiente/i).length).toBeGreaterThan(0);
  });

  it("switches to history mode and renders the settled ticket summary", async () => {
    renderWithProviders(<BetSlipPage />);

    fireEvent.click(screen.getByRole("button", { name: /Historial/i }));

    expect(await screen.findByText(/Settlement ledger/i)).toBeInTheDocument();
    expect((await screen.findAllByText(/Napoli vs Milan/i)).length).toBeGreaterThan(0);
    expect((await screen.findAllByText(/\+1.57u/i)).length).toBeGreaterThan(0);
    expect(await screen.findByText(/ROI: \+104.7%/i)).toBeInTheDocument();
  });

  it("renders a public read-only view starting in active mode", async () => {
    mockUseSession.mockReturnValue({
      data: null,
      status: "unauthenticated",
      update: vi.fn(),
    });

    renderWithProviders(<BetSlipPage />);

    expect(await screen.findByText(/Open exposure/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Activas/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Historial/i })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Slip$/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Confirmar/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Limpiar/i })).not.toBeInTheDocument();
    expect(await screen.findByText(/Inter vs Arsenal/i)).toBeInTheDocument();
  });

  it("lets public sessions switch to history without exposing slip editing", async () => {
    mockUseSession.mockReturnValue({
      data: null,
      status: "unauthenticated",
      update: vi.fn(),
    });

    renderWithProviders(<BetSlipPage />);

    fireEvent.click(screen.getByRole("button", { name: /Historial/i }));

    expect(await screen.findByText(/Settlement ledger/i)).toBeInTheDocument();
    expect(screen.queryByLabelText(/Stake:/i)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Confirmar/i })).not.toBeInTheDocument();
  });
});
