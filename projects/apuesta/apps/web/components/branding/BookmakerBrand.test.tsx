import { screen } from "@testing-library/react";

import { BookmakerBrand } from "@/components/branding/BookmakerBrand";
import { renderWithProviders } from "@/test/render";

describe("BookmakerBrand", () => {
  it("renders stake as logo-only without duplicating the label", () => {
    renderWithProviders(<BookmakerBrand bookmakerKey="stake" active />);

    const logo = screen.getByAltText(/Stake/i);
    expect(logo).toBeInTheDocument();
    expect(logo).toHaveAttribute("src", "/logos/stake-wordmark-white.svg");
    expect(logo).toHaveAttribute("data-bookmaker-logo", "stake");
    expect(screen.queryByText(/^Stake$/i)).not.toBeInTheDocument();
  });

  it("uses the wider compact stake sizing without collapsing the wordmark", () => {
    renderWithProviders(<BookmakerBrand bookmakerKey="stake" size="compact" active />);

    expect(screen.getByAltText(/Stake/i)).toHaveClass("max-w-[2.8rem]");
  });

  it("renders betfair as icon plus label", () => {
    renderWithProviders(<BookmakerBrand bookmakerKey="betfair" active />);

    expect(screen.getByAltText(/Betfair/i)).toBeInTheDocument();
    expect(screen.getByText(/Betfair/i)).toBeInTheDocument();
  });

  it("renders betfair as icon-only in compact mode", () => {
    renderWithProviders(<BookmakerBrand bookmakerKey="betfair" size="compact" active />);

    expect(screen.getByAltText(/Betfair/i)).toBeInTheDocument();
    expect(screen.queryByText(/^Betfair$/i)).not.toBeInTheDocument();
  });

  it("falls back to text when the bookmaker is unknown", () => {
    renderWithProviders(<BookmakerBrand bookmakerKey={"custom_house"} active />);

    expect(screen.getByText(/custom_house/i)).toBeInTheDocument();
  });
});
