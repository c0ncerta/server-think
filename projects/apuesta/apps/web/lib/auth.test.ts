import { describe, expect, it } from "vitest";

import { resolveCookieDomain } from "@/lib/auth";

describe("resolveCookieDomain", () => {
  it("uses a valid explicit cookie domain", () => {
    expect(resolveCookieDomain(".mizzo.lol", "https://mizzo.lol")).toBe("mizzo.lol");
  });

  it("ignores malformed explicit values and falls back to NEXTAUTH_URL", () => {
    expect(resolveCookieDomain(".  #", "https://mizzo.lol")).toBe("mizzo.lol");
    expect(resolveCookieDomain("bad domain", "https://mizzo.lol")).toBe("mizzo.lol");
  });

  it("returns undefined for localhost deployments", () => {
    expect(resolveCookieDomain("", "http://localhost:3000")).toBeUndefined();
  });
});
