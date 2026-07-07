import { fireEvent, screen, waitFor } from "@testing-library/react";

import { CalendarMobileAccessory, MatchAnalysisMobileAccessory } from "@/components/mobile/ContextualAccessories";
import { renderWithProviders } from "@/test/render";

describe("ContextualAccessories", () => {
  it("renders the calendar mobile accessory with a stable single-line month label", () => {
    const setCompetition = vi.fn();
    const setCurrent = vi.fn();
    const setHasSnapped = vi.fn();

    renderWithProviders(
      <CalendarMobileAccessory
        competition="CL"
        setCompetition={setCompetition}
        current={new Date("2026-03-18T12:00:00Z")}
        setCurrent={setCurrent}
        setHasSnapped={setHasSnapped}
      />,
    );

    expect(screen.getByTestId("calendar-mobile-accessory")).toBeInTheDocument();
    expect(screen.getByTestId("calendar-month-label")).toHaveTextContent("MAR 2026");

    fireEvent.click(screen.getByRole("button", { name: /mes anterior/i }));
    expect(setCurrent).toHaveBeenCalledTimes(1);
    const updateCurrent = setCurrent.mock.calls[0][0] as (value: Date) => Date;
    const previousMonth = updateCurrent(new Date("2026-03-18T12:00:00Z"));
    expect(previousMonth.getMonth()).toBe(1);
    expect(previousMonth.getFullYear()).toBe(2026);
    expect(setHasSnapped).toHaveBeenCalledWith(false);
  });

  it("switches the calendar accessory into competition mode with normalized choices", () => {
    renderWithProviders(
      <CalendarMobileAccessory
        competition="PD"
        setCompetition={vi.fn()}
        current={new Date("2026-03-18T12:00:00Z")}
        setCurrent={vi.fn()}
        setHasSnapped={vi.fn()}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: /^liga$/i }));

    return waitFor(() => {
      const competitionButtons = screen
        .getAllByRole("button")
        .filter((button) => ["LaLiga", "Premier League", "Champions League"].includes(button.getAttribute("aria-label") ?? ""));

      expect(competitionButtons.map((button) => button.getAttribute("aria-label"))).toEqual([
        "LaLiga",
        "Premier League",
        "Champions League",
      ]);
    });
  });

  it("renders compact bookmaker controls in the analysis accessory without text chips", () => {
    renderWithProviders(
      <MatchAnalysisMobileAccessory
        competition="PD"
        setCompetition={vi.fn()}
        bookmaker="stake"
        setBookmaker={vi.fn()}
        showFilters={false}
        setShowFilters={vi.fn()}
        activeFilterCount={2}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: /^casa$/i }));

    return waitFor(() => {
      expect(screen.queryByText(/^Stake$/i)).not.toBeInTheDocument();
      expect(screen.queryByText(/^Betfair$/i)).not.toBeInTheDocument();
      expect(screen.getByAltText(/Stake/i)).toBeInTheDocument();
      expect(screen.getByAltText(/Betfair/i)).toBeInTheDocument();
      expect(screen.getByAltText(/Winamax\.es \(manual\)/i)).toBeInTheDocument();
      expect(screen.getByRole("button", { name: /filtros/i })).toHaveClass("mobile-rail-icon");
      expect(screen.getByText("2")).toBeInTheDocument();
    });
  });
});
