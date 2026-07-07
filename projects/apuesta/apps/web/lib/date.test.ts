import { parseDateInputToUtcEnd, parseDateInputToUtcStart } from "@/lib/date";

describe("date helpers", () => {
  it("parses date-only inputs into explicit UTC boundaries", () => {
    expect(parseDateInputToUtcStart("2026-03-15")).toBe("2026-03-15T00:00:00.000Z");
    expect(parseDateInputToUtcEnd("2026-03-15")).toBe("2026-03-15T23:59:59.000Z");
  });

  it("rejects invalid calendar dates", () => {
    expect(parseDateInputToUtcStart("2026-02-30")).toBeNull();
    expect(parseDateInputToUtcEnd("not-a-date")).toBeNull();
  });
});
