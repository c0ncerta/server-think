export const PROTECTED_PAGE_PREFIXES = [
  "/ajustes",
  "/evaluation-reports",
  "/ingest-observability",
  "/odds-manual",
  "/odds-mapping-debug",
  "/pipeline-verification",
] as const;

export const DEFAULT_ADMIN_CALLBACK_URL = "/ajustes";

export function isProtectedPagePath(pathname: string): boolean {
  return PROTECTED_PAGE_PREFIXES.some((prefix) => pathname === prefix || pathname.startsWith(`${prefix}/`));
}

export function isProtectedApiPath(path: string, method = "GET"): boolean {
  const normalizedMethod = method.toUpperCase();
  if (path.startsWith("/api/v1/user-bets")) {
    return normalizedMethod !== "GET" && normalizedMethod !== "HEAD";
  }

  return path.startsWith("/api/v1/admin") || path.startsWith("/api/v1/manual-odds") || path.startsWith("/api/v1/team-map");
}

export function sanitizeAdminCallbackUrl(
  callbackUrl: string | null | undefined,
  fallback = DEFAULT_ADMIN_CALLBACK_URL,
): string {
  if (typeof callbackUrl !== "string") {
    return fallback;
  }

  const candidate = callbackUrl.trim();
  if (!candidate.startsWith("/") || candidate.startsWith("//") || candidate.includes("\\")) {
    return fallback;
  }

  try {
    const url = new URL(candidate, "https://apuesta.invalid");
    return `${url.pathname}${url.search}${url.hash}`;
  } catch {
    return fallback;
  }
}
