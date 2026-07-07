/**
 * The "owner" is the single super-admin who controls roles and sanctions.
 * It's identified by email (configurable via OWNER_EMAIL) rather than a DB role,
 * so it can't be granted to anyone else through the admin UI.
 */
const OWNER_EMAIL = (process.env["OWNER_EMAIL"] ?? "k22nigga@duck.com").toLowerCase();

export function getOwnerEmail(): string {
  return OWNER_EMAIL;
}

export function isOwnerEmail(email?: string | null): boolean {
  return !!email && email.toLowerCase() === OWNER_EMAIL;
}

export function isOwnerSession(
  session: { user?: { email?: string | null } } | null | undefined,
): boolean {
  return isOwnerEmail(session?.user?.email ?? null);
}
