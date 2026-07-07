import { resolveTeamLogo } from "@/lib/team-logos";

describe("resolveTeamLogo", () => {
  it("resolves Turkey crest for API name variants", () => {
    expect(resolveTeamLogo("Turkey", null, "WC")).toBe("/logos/teams/world-cup-2026/turkey.svg");
    expect(resolveTeamLogo("Turkiye", null, "WC")).toBe("/logos/teams/world-cup-2026/turkey.svg");
    expect(resolveTeamLogo("Türkiye", null, "WC")).toBe("/logos/teams/world-cup-2026/turkey.svg");
  });

  it("keeps remote crests outside the World Cup context", () => {
    expect(resolveTeamLogo("Türkiye", "https://example.com/turkiye.svg", "CL")).toBe("https://example.com/turkiye.svg");
  });
});
