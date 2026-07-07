import { COMPETITIONS, compareCompetitionCodes, formatCompetitionCodes, sortCompetitionCodes } from "@/lib/constants";

describe("competition ordering", () => {
  it("keeps the World Cup first during the temporary tournament window", () => {
    expect(COMPETITIONS.map((item) => item.code)).toEqual(["WC", "PD", "EPL", "CL"]);
  });

  it("sorts payload competition codes using the shared display order", () => {
    expect(sortCompetitionCodes(["CL", "PD", "WC", "EPL"])).toEqual(["WC", "PD", "EPL", "CL"]);
    expect(formatCompetitionCodes(["CL", "PD", "WC", "EPL"])).toBe("WC, PD, EPL, CL");
    expect(compareCompetitionCodes("EPL", "CL")).toBeLessThan(0);
    expect(compareCompetitionCodes("WC", "PD")).toBeLessThan(0);
  });
});
