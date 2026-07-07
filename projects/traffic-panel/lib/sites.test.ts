import { parseTrafficSites } from "@/lib/sites";

describe("parseTrafficSites", () => {
  it("supports key:label pairs and trims entries", () => {
    expect(parseTrafficSites(" apuesta:Apuesta , blog:Blog ")).toEqual([
      { key: "apuesta", label: "Apuesta" },
      { key: "blog", label: "Blog" },
    ]);
  });

  it("falls back to the default site", () => {
    expect(parseTrafficSites("")).toEqual([{ key: "apuesta", label: "Apuesta" }]);
  });
});
