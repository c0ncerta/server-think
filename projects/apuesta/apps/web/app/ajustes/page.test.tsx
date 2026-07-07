import { fireEvent, screen, waitFor } from "@testing-library/react";

import SettingsPage from "@/app/ajustes/page";
import {
  fetchAdminAllowlist,
  fetchAdminSchedulerStatus,
  startAdminScheduler,
  stopAdminScheduler,
  upsertAdminAllowlistEntry,
} from "@/lib/api";
import { renderWithProviders } from "@/test/render";

vi.mock("next-auth/react", () => ({
  useSession: () => ({
    data: {
      user: {
        email: "owner@example.com",
        role: "admin",
      },
    },
  }),
}));

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    fetchAdminAllowlist: vi.fn(),
    fetchAdminSchedulerStatus: vi.fn(),
    startAdminScheduler: vi.fn(),
    stopAdminScheduler: vi.fn(),
    upsertAdminAllowlistEntry: vi.fn(),
  };
});

describe("SettingsPage", () => {
  beforeEach(() => {
    vi.mocked(fetchAdminAllowlist).mockReset();
    vi.mocked(fetchAdminSchedulerStatus).mockReset();
    vi.mocked(startAdminScheduler).mockReset();
    vi.mocked(stopAdminScheduler).mockReset();
    vi.mocked(upsertAdminAllowlistEntry).mockReset();

    vi.mocked(fetchAdminSchedulerStatus).mockResolvedValue({
      running: true,
      scope: {
        competitions: ["CL", "PD", "EPL"],
        markets: ["OU_2_5", "MATCH_RESULT"],
        season: 2025,
        auto_refresh_on_start: true,
      },
      matches: {
        running: true,
        interval_minutes: 30,
        last_run_at: "2026-03-16T08:00:00Z",
        next_run_at: "2026-03-16T08:30:00Z",
        last_error: null,
        runs_completed: 11,
      },
      odds: {
        running: true,
        interval_minutes: 20,
        last_run_at: "2026-03-16T08:10:00Z",
        next_run_at: "2026-03-16T08:30:00Z",
        last_error: "rate limited once",
        runs_completed: 13,
      },
    });
  });

  it("renders session and allowlist entries", async () => {
    vi.mocked(fetchAdminAllowlist).mockResolvedValue({
      items: [
        {
          id: null,
          email: "boot@example.com",
          role: "admin",
          active: true,
          source: "bootstrap",
          created_at: null,
        },
        {
          id: 1,
          email: "db@example.com",
          role: "admin",
          active: true,
          source: "database",
          created_at: "2026-03-01T10:00:00Z",
        },
      ],
    });

    renderWithProviders(<SettingsPage />);

    expect((await screen.findAllByText(/owner@example.com/i)).length).toBeGreaterThan(0);
    expect(await screen.findByText(/boot@example.com/i)).toBeInTheDocument();
    expect(screen.getByText(/db@example.com/i)).toBeInTheDocument();
    expect(screen.getByText(/gestionado por `ADMIN_BOOTSTRAP_EMAILS`/i)).toBeInTheDocument();
  });

  it("submits a new admin email", async () => {
    vi.mocked(fetchAdminAllowlist).mockResolvedValue({ items: [] });
    vi.mocked(upsertAdminAllowlistEntry).mockResolvedValue({
      id: 2,
      email: "nuevo@example.com",
      role: "admin",
      active: true,
      source: "database",
      created_at: "2026-03-01T10:00:00Z",
    });

    renderWithProviders(<SettingsPage />);

    fireEvent.change(await screen.findByLabelText(/nuevo admin/i), {
      target: { value: "nuevo@example.com" },
    });
    fireEvent.click(screen.getByRole("button", { name: /anadir/i }));

    await waitFor(() => {
      expect(upsertAdminAllowlistEntry).toHaveBeenCalled();
      expect(vi.mocked(upsertAdminAllowlistEntry).mock.calls[0]?.[0]).toEqual({
        email: "nuevo@example.com",
        role: "admin",
        active: true,
      });
    });
  });

  it("renders runtime controls and stops the scheduler", async () => {
    vi.mocked(fetchAdminAllowlist).mockResolvedValue({ items: [] });
    vi.mocked(stopAdminScheduler).mockResolvedValue({
      running: false,
      scope: {
        competitions: ["CL", "PD", "EPL"],
        markets: ["OU_2_5", "MATCH_RESULT"],
        season: 2025,
        auto_refresh_on_start: true,
      },
      matches: {
        running: false,
        interval_minutes: 30,
        last_run_at: "2026-03-16T08:00:00Z",
        next_run_at: null,
        last_error: null,
        runs_completed: 11,
      },
      odds: {
        running: false,
        interval_minutes: 20,
        last_run_at: "2026-03-16T08:10:00Z",
        next_run_at: null,
        last_error: null,
        runs_completed: 13,
      },
    });

    renderWithProviders(<SettingsPage />);

    expect(await screen.findByText(/Control runtime/i)).toBeInTheDocument();
    await waitFor(() => {
      expect(document.body).toHaveTextContent(/startup refresh on/i);
    });
    expect(document.body).toHaveTextContent(/Competiciones PD, EPL, CL/i);
    expect(document.body).toHaveTextContent(/Mercados OU_2_5, MATCH_RESULT/i);
    expect(screen.getByText(/Arrancar scheduler/i)).toBeInTheDocument();
    const stopButton = screen.getByRole("button", { name: /Parar scheduler/i });

    await waitFor(() => {
      expect(stopButton).toBeEnabled();
    });

    fireEvent.click(stopButton);

    await waitFor(() => {
      expect(stopAdminScheduler).toHaveBeenCalled();
    });
  });
});
