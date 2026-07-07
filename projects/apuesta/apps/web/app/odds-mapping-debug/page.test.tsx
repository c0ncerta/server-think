import { fireEvent, screen, waitFor } from "@testing-library/react";
import { QueryClient } from "@tanstack/react-query";

import OddsMappingDebugPage from "@/app/odds-mapping-debug/page";
import { createTeamMap, fetchAdminOddsMappingDebug } from "@/lib/api";
import { renderWithProviders } from "@/test/render";

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    createTeamMap: vi.fn(),
    fetchAdminOddsMappingDebug: vi.fn(),
  };
});

describe("OddsMappingDebugPage", () => {
  let invalidateQueriesSpy: ReturnType<typeof vi.spyOn>;

  beforeEach(() => {
    invalidateQueriesSpy = vi.spyOn(QueryClient.prototype, "invalidateQueries");
    vi.mocked(fetchAdminOddsMappingDebug).mockReset();
    vi.mocked(createTeamMap).mockReset();
  });

  afterEach(() => {
    invalidateQueriesSpy.mockRestore();
  });

  it("renders mapping issue diagnostics", async () => {
    vi.mocked(fetchAdminOddsMappingDebug).mockResolvedValue({
      season: 2025,
      window_days: 30,
      generated_at: "2026-03-15T10:00:00Z",
      warnings: [],
      events_requested: 100,
      events_in_scope: 80,
      events_out_of_scope: 20,
      events_mapping_failed: 5,
      events_mapping_ambiguous: 2,
      events_match_link_failed: 3,
      events_mapped_to_match: 72,
      issues: [
        {
          source_team_name: "Atletico Madrd",
          canonical_name: "atletico madrid",
          occurrences: 4,
          not_found_count: 3,
          ambiguous_count: 1,
          example_leagues: ["Spain - LaLiga"],
          candidate_teams: [
            {
              team_id: 1,
              official_name: "Atletico Madrid",
              score: 0.92,
              match_reason: "canonical_exact",
            },
          ],
          recommendation: "Añadir alias manual",
        },
      ],
      match_link_failures: [],
    });

    renderWithProviders(<OddsMappingDebugPage />);

    expect(await screen.findByText(/Atletico Madrd/i)).toBeInTheDocument();
    expect(screen.getByText(/Añadir alias manual/i)).toBeInTheDocument();
    expect(screen.getAllByText(/Atletico Madrid/i).length).toBeGreaterThan(0);
    expect(screen.getByRole("button", { name: /Crear TeamMap/i })).toBeInTheDocument();
  });

  it("prioritizes issues by occurrences, then misses, then ambiguity", async () => {
    vi.mocked(fetchAdminOddsMappingDebug).mockResolvedValue({
      season: 2025,
      window_days: 30,
      generated_at: "2026-03-15T10:00:00Z",
      warnings: [],
      events_requested: 100,
      events_in_scope: 80,
      events_out_of_scope: 20,
      events_mapping_failed: 5,
      events_mapping_ambiguous: 2,
      events_match_link_failed: 3,
      events_mapped_to_match: 72,
      issues: [
        {
          source_team_name: "Equipo C",
          canonical_name: "equipo c",
          occurrences: 3,
          not_found_count: 3,
          ambiguous_count: 2,
          example_leagues: ["Spain - LaLiga"],
          candidate_teams: [],
          recommendation: "Persistir TeamMap",
        },
        {
          source_team_name: "Equipo A",
          canonical_name: "equipo a",
          occurrences: 7,
          not_found_count: 1,
          ambiguous_count: 0,
          example_leagues: ["Spain - LaLiga"],
          candidate_teams: [],
          recommendation: "Persistir TeamMap",
        },
        {
          source_team_name: "Equipo B",
          canonical_name: "equipo b",
          occurrences: 3,
          not_found_count: 5,
          ambiguous_count: 1,
          example_leagues: ["Spain - LaLiga"],
          candidate_teams: [],
          recommendation: "Persistir TeamMap",
        },
      ],
      match_link_failures: [],
    });

    renderWithProviders(<OddsMappingDebugPage />);

    await screen.findAllByText(/Equipo A/i);

    const sourceCells = screen.getAllByRole("cell").filter((cell) => {
      const text = cell.textContent ?? "";
      return text.includes("Equipo A") || text.includes("Equipo B") || text.includes("Equipo C");
    });

    expect(sourceCells[0]).toHaveTextContent("Equipo A");
    expect(sourceCells[1]).toHaveTextContent("Equipo B");
    expect(sourceCells[2]).toHaveTextContent("Equipo C");
  });

  it("creates a team map with the default top candidate and invalidates relevant queries", async () => {
    vi.mocked(fetchAdminOddsMappingDebug).mockResolvedValue({
      season: 2025,
      window_days: 30,
      generated_at: "2026-03-15T10:00:00Z",
      warnings: [],
      events_requested: 100,
      events_in_scope: 80,
      events_out_of_scope: 20,
      events_mapping_failed: 5,
      events_mapping_ambiguous: 2,
      events_match_link_failed: 3,
      events_mapped_to_match: 72,
      issues: [
        {
          source_team_name: "Atletico Madrd",
          canonical_name: "atletico madrid",
          occurrences: 4,
          not_found_count: 3,
          ambiguous_count: 1,
          example_leagues: ["Spain - LaLiga"],
          candidate_teams: [
            {
              team_id: 1,
              official_name: "Atletico Madrid",
              score: 0.92,
              match_reason: "canonical_exact",
            },
          ],
          recommendation: "Añadir alias manual",
        },
      ],
      match_link_failures: [],
    });
    vi.mocked(createTeamMap).mockResolvedValue({
      id: 11,
      source: "odds-api",
      source_name: "Atletico Madrd",
      team_id: 1,
    });

    renderWithProviders(<OddsMappingDebugPage />);

    fireEvent.click(await screen.findByRole("button", { name: /Crear TeamMap/i }));

    await waitFor(() => {
      expect(createTeamMap).toHaveBeenCalledWith({
        source: "odds-api",
        source_name: "Atletico Madrd",
        team_id: 1,
      });
    });
    await waitFor(() => {
      expect(invalidateQueriesSpy).toHaveBeenCalledWith({ queryKey: ["admin", "drift-monitor"] });
    });
    expect(
      screen.getAllByText(/TeamMap creado para Atletico Madrd -> Atletico Madrid/i).length,
    ).toBeGreaterThan(0);
  });

  it("uses the selected candidate when multiple candidates exist", async () => {
    vi.mocked(fetchAdminOddsMappingDebug).mockResolvedValue({
      season: 2025,
      window_days: 30,
      generated_at: "2026-03-15T10:00:00Z",
      warnings: [],
      events_requested: 100,
      events_in_scope: 80,
      events_out_of_scope: 20,
      events_mapping_failed: 5,
      events_mapping_ambiguous: 2,
      events_match_link_failed: 3,
      events_mapped_to_match: 72,
      issues: [
        {
          source_team_name: "Bayern Munich",
          canonical_name: "bayern munich",
          occurrences: 4,
          not_found_count: 3,
          ambiguous_count: 1,
          example_leagues: ["UEFA Champions League"],
          candidate_teams: [
            {
              team_id: 7,
              official_name: "Bayern FC",
              score: 0.75,
              match_reason: "canonical_fuzzy",
            },
            {
              team_id: 8,
              official_name: "FC Bayern Munchen",
              score: 0.97,
              match_reason: "canonical_exact",
            },
          ],
          recommendation: "Persistir TeamMap",
        },
      ],
      match_link_failures: [],
    });
    vi.mocked(createTeamMap).mockResolvedValue({
      id: 15,
      source: "odds-api",
      source_name: "Bayern Munich",
      team_id: 8,
    });

    renderWithProviders(<OddsMappingDebugPage />);

    fireEvent.change(await screen.findByLabelText(/Seleccionar candidato Bayern Munich/i), {
      target: { value: "8" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Crear TeamMap/i }));

    await waitFor(() => {
      expect(createTeamMap).toHaveBeenCalledWith({
        source: "odds-api",
        source_name: "Bayern Munich",
        team_id: 8,
      });
    });
  });

  it("shows an inline error when creating the team map fails", async () => {
    vi.mocked(fetchAdminOddsMappingDebug).mockResolvedValue({
      season: 2025,
      window_days: 30,
      generated_at: "2026-03-15T10:00:00Z",
      warnings: [],
      events_requested: 100,
      events_in_scope: 80,
      events_out_of_scope: 20,
      events_mapping_failed: 5,
      events_mapping_ambiguous: 2,
      events_match_link_failed: 3,
      events_mapped_to_match: 72,
      issues: [
        {
          source_team_name: "Galatasaray Istanbul",
          canonical_name: "galatasaray istanbul",
          occurrences: 4,
          not_found_count: 3,
          ambiguous_count: 1,
          example_leagues: ["UEFA Champions League"],
          candidate_teams: [
            {
              team_id: 9,
              official_name: "Galatasaray",
              score: 0.98,
              match_reason: "canonical_exact",
            },
          ],
          recommendation: "Persistir TeamMap",
        },
      ],
      match_link_failures: [],
    });
    vi.mocked(createTeamMap).mockRejectedValue(new Error("Team not found."));

    renderWithProviders(<OddsMappingDebugPage />);

    fireEvent.click(await screen.findByRole("button", { name: /Crear TeamMap/i }));

    await waitFor(() => {
      expect(screen.getAllByText(/Team not found\./i).length).toBeGreaterThan(0);
    });
  });

  it("disables team map creation when an issue has no candidates", async () => {
    vi.mocked(fetchAdminOddsMappingDebug).mockResolvedValue({
      season: 2025,
      window_days: 30,
      generated_at: "2026-03-15T10:00:00Z",
      warnings: [],
      events_requested: 100,
      events_in_scope: 80,
      events_out_of_scope: 20,
      events_mapping_failed: 5,
      events_mapping_ambiguous: 2,
      events_match_link_failed: 3,
      events_mapped_to_match: 72,
      issues: [
        {
          source_team_name: "Equipo sin candidato",
          canonical_name: "equipo sin candidato",
          occurrences: 2,
          not_found_count: 2,
          ambiguous_count: 0,
          example_leagues: ["Spain - LaLiga"],
          candidate_teams: [],
          recommendation: "Revisar match-link",
        },
      ],
      match_link_failures: [],
    });

    renderWithProviders(<OddsMappingDebugPage />);

    expect((await screen.findAllByText(/Equipo sin candidato/i)).length).toBeGreaterThan(0);
    expect(screen.getByRole("button", { name: /Crear TeamMap/i })).toBeDisabled();
    expect(screen.getByText(/Sin candidatos suficientes para persistir mapping\./i)).toBeInTheDocument();
  });
});
