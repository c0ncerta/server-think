import { NextRequest } from "next/server";

import { getAdminSessionCookieNameCandidates } from "@/lib/auth-cookies";
import { middleware } from "@/middleware";

const getToken = vi.fn();
const logSecurityEvent = vi.fn();

vi.mock("next-auth/jwt", () => ({
  getToken: (...args: unknown[]) => getToken(...args),
}));

vi.mock("@/lib/security-audit", () => ({
  logSecurityEvent: (...args: unknown[]) => logSecurityEvent(...args),
}));

describe("middleware", () => {
  beforeEach(() => {
    getToken.mockReset();
    logSecurityEvent.mockReset();
  });

  it("allows public routes through without auth lookup", async () => {
    const request = new NextRequest("http://localhost/dashboard");

    const response = await middleware(request);

    expect(response.status).toBe(200);
    expect(getToken).not.toHaveBeenCalled();
  });

  it("redirects unauthenticated admin routes to /acceso", async () => {
    getToken.mockResolvedValue(null);
    const request = new NextRequest("http://localhost/ajustes?tab=admins");

    const response = await middleware(request);

    expect(response.status).toBe(307);
    const cookieNames = getToken.mock.calls.map(([arg]) => arg?.cookieName);
    expect(cookieNames).toEqual(getAdminSessionCookieNameCandidates(process.env.NEXTAUTH_URL));
    expect(response.headers.get("location")).toContain("/acceso");
    expect(response.headers.get("location")).toContain("callbackUrl=%2Fajustes%3Ftab%3Dadmins");
    expect(logSecurityEvent).toHaveBeenCalled();
  });

  it("allows authenticated admin sessions", async () => {
    getToken
      .mockResolvedValueOnce(null)
      .mockResolvedValueOnce({ isAdmin: true });
    const request = new NextRequest("http://localhost/ajustes");

    const response = await middleware(request);

    expect(response.status).toBe(200);
  });
});
