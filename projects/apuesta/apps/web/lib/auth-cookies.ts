function isSecureCookiesEnabled(nextAuthUrl: string | undefined): boolean {
  return (nextAuthUrl || "http://localhost:3000").trim().startsWith("https://");
}

export function getSecureCookiePrefix(nextAuthUrl: string | undefined): string {
  return isSecureCookiesEnabled(nextAuthUrl) ? "__Secure-" : "";
}

export function getAdminSessionCookieName(nextAuthUrl: string | undefined): string {
  return `${getSecureCookiePrefix(nextAuthUrl)}apuesta-admin.session-token`;
}

export function getAdminSessionCookieNameCandidates(nextAuthUrl: string | undefined): string[] {
  const configured = getAdminSessionCookieName(nextAuthUrl);
  return Array.from(new Set([
    configured,
    "__Secure-apuesta-admin.session-token",
    "apuesta-admin.session-token",
  ]));
}
