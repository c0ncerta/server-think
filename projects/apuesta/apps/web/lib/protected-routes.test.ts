import {
  DEFAULT_ADMIN_CALLBACK_URL,
  isProtectedApiPath,
  isProtectedPagePath,
  PROTECTED_PAGE_PREFIXES,
  sanitizeAdminCallbackUrl,
} from "@/lib/protected-routes";

describe("protected routes", () => {
  it("recognizes protected page prefixes", () => {
    expect(PROTECTED_PAGE_PREFIXES).toContain("/ajustes");
    expect(isProtectedPagePath("/ajustes")).toBe(true);
    expect(isProtectedPagePath("/ajustes/team")).toBe(true);
    expect(isProtectedPagePath("/dashboard")).toBe(false);
  });

  it("recognizes protected API prefixes", () => {
    expect(isProtectedApiPath("/api/v1/admin/refresh-jobs")).toBe(true);
    expect(isProtectedApiPath("/api/v1/manual-odds")).toBe(true);
    expect(isProtectedApiPath("/api/v1/user-bets", "POST")).toBe(true);
    expect(isProtectedApiPath("/api/v1/user-bets/pnl")).toBe(false);
    expect(isProtectedApiPath("/api/v1/calendar")).toBe(false);
  });

  it("keeps only safe internal admin callback urls", () => {
    expect(sanitizeAdminCallbackUrl("/ajustes")).toBe("/ajustes");
    expect(sanitizeAdminCallbackUrl("/pipeline-verification?tab=ops")).toBe("/pipeline-verification?tab=ops");
    expect(sanitizeAdminCallbackUrl("https://evil.test")).toBe(DEFAULT_ADMIN_CALLBACK_URL);
    expect(sanitizeAdminCallbackUrl("//evil.test")).toBe(DEFAULT_ADMIN_CALLBACK_URL);
    expect(sanitizeAdminCallbackUrl("///evil.test")).toBe(DEFAULT_ADMIN_CALLBACK_URL);
    expect(sanitizeAdminCallbackUrl("")).toBe(DEFAULT_ADMIN_CALLBACK_URL);
    expect(sanitizeAdminCallbackUrl(null)).toBe(DEFAULT_ADMIN_CALLBACK_URL);
  });
});
