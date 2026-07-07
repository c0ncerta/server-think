import { SignJWT } from "jose";
import type { NextAuthOptions } from "next-auth";
import CredentialsProvider from "next-auth/providers/credentials";

import type { AuthCodeVerifyRequest, AuthCodeVerifyResponse } from "@shared/types";
import { getAdminSessionCookieName, getSecureCookiePrefix } from "@/lib/auth-cookies";

const BACKEND_BASE_URL = (
  process.env.API_INTERNAL_BASE_URL ||
  process.env.NEXT_PUBLIC_API_BASE_URL ||
  "http://localhost:8000"
).trim().replace(/\/+$/, "");

export const ADMIN_TOKEN_TTL_SECONDS = 5 * 60;
const NEXTAUTH_URL = (process.env.NEXTAUTH_URL || "http://localhost:3000").trim();
const USE_SECURE_COOKIES = NEXTAUTH_URL.startsWith("https://");
const ADMIN_WEB_SESSION_MAX_AGE_SECONDS = parsePositiveInt(process.env.ADMIN_WEB_SESSION_MAX_AGE_SECONDS, 8 * 60 * 60);
const ADMIN_WEB_SESSION_UPDATE_AGE_SECONDS = parsePositiveInt(process.env.ADMIN_WEB_SESSION_UPDATE_AGE_SECONDS, 60 * 60);
const SESSION_COOKIE_DOMAIN = resolveCookieDomain(
  process.env.ADMIN_SESSION_COOKIE_DOMAIN,
  NEXTAUTH_URL,
);
const SECURE_COOKIE_PREFIX = getSecureCookiePrefix(NEXTAUTH_URL);
const CSRF_COOKIE_PREFIX = USE_SECURE_COOKIES && !SESSION_COOKIE_DOMAIN ? "__Host-" : SECURE_COOKIE_PREFIX;
const ADMIN_SESSION_COOKIE_NAME = getAdminSessionCookieName(NEXTAUTH_URL);

function parsePositiveInt(value: string | undefined, fallback: number): number {
  const parsed = Number.parseInt(value ?? "", 10);
  return Number.isFinite(parsed) && parsed > 0 ? parsed : fallback;
}

export function resolveCookieDomain(rawDomain: string | undefined, baseUrl: string): string | undefined {
  const explicit = sanitizeCookieDomain(rawDomain);
  if (explicit) {
    return explicit;
  }

  try {
    const hostname = new URL(baseUrl).hostname.trim().toLowerCase();
    if (!hostname || hostname === "localhost" || hostname === "127.0.0.1" || hostname === "::1") {
      return undefined;
    }
    return hostname;
  } catch {
    return undefined;
  }
}

function sanitizeCookieDomain(rawDomain: string | undefined): string | undefined {
  if (!rawDomain) {
    return undefined;
  }

  const candidate = rawDomain
    .split("#", 1)[0]
    ?.trim()
    .replace(/^\./, "")
    .toLowerCase();

  if (!candidate) {
    return undefined;
  }

  if (!/^[a-z0-9.-]+$/.test(candidate)) {
    return undefined;
  }

  if (candidate.startsWith("-") || candidate.endsWith("-") || candidate.includes("..")) {
    return undefined;
  }

  return candidate;
}

function baseCookieOptions(httpOnly: boolean) {
  return {
    httpOnly,
    sameSite: "strict" as const,
    secure: USE_SECURE_COOKIES,
    path: "/",
    ...(SESSION_COOKIE_DOMAIN ? { domain: SESSION_COOKIE_DOMAIN } : {}),
  };
}

export const authOptions: NextAuthOptions = {
  secret: process.env.NEXTAUTH_SECRET,
  useSecureCookies: USE_SECURE_COOKIES,
  session: {
    strategy: "jwt",
    maxAge: ADMIN_WEB_SESSION_MAX_AGE_SECONDS,
    updateAge: Math.min(ADMIN_WEB_SESSION_UPDATE_AGE_SECONDS, ADMIN_WEB_SESSION_MAX_AGE_SECONDS),
  },
  cookies: {
    sessionToken: {
      name: ADMIN_SESSION_COOKIE_NAME,
      options: baseCookieOptions(true),
    },
    callbackUrl: {
      name: `${SECURE_COOKIE_PREFIX}apuesta-admin.callback-url`,
      options: baseCookieOptions(true),
    },
    csrfToken: {
      name: `${CSRF_COOKIE_PREFIX}apuesta-admin.csrf-token`,
      options: baseCookieOptions(true),
    },
  },
  providers: [
    CredentialsProvider({
      name: "Admin Email Code",
      credentials: {
        email: { label: "Email", type: "email" },
        code: { label: "Code", type: "text" },
      },
      async authorize(credentials) {
        const payload: AuthCodeVerifyRequest = {
          email: credentials?.email?.trim() ?? "",
          code: credentials?.code?.trim() ?? "",
        };
        if (!payload.email || !payload.code) {
          return null;
        }

        const res = await fetch(`${BACKEND_BASE_URL}/api/v1/auth/verify-code`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        if (!res.ok) {
          return null;
        }

        const identity = await res.json() as AuthCodeVerifyResponse;
        if (identity.role !== "admin") {
          return null;
        }

        return {
          id: identity.email,
          email: identity.email,
          name: identity.email,
          role: identity.role,
          isAdmin: true,
        };
      },
    }),
  ],
  callbacks: {
    async jwt({ token, user }) {
      const now = Math.floor(Date.now() / 1000);

      if (user) {
        token.email = user.email ?? undefined;
        token.role = typeof user.role === "string" ? user.role : "admin";
        token.isAdmin = Boolean(user.isAdmin ?? user.role === "admin");
        token.adminAuthenticatedAt = now;
        return token;
      }

      if (token.isAdmin === true) {
        const authenticatedAt =
          typeof token.adminAuthenticatedAt === "number" ? token.adminAuthenticatedAt : 0;
        if (!authenticatedAt || now - authenticatedAt > ADMIN_WEB_SESSION_MAX_AGE_SECONDS) {
          token.isAdmin = false;
          token.role = "guest";
          delete token.adminAuthenticatedAt;
        }
      }

      return token;
    },
    async session({ session, token }) {
      if (session.user) {
        session.user.email = token.email ?? session.user.email ?? "";
        session.user.role = typeof token.role === "string" ? token.role : "admin";
        session.user.isAdmin = token.isAdmin === true;
        session.user.adminAuthenticatedAt =
          typeof token.adminAuthenticatedAt === "number" ? token.adminAuthenticatedAt : undefined;
      }
      return session;
    },
  },
  pages: {
    signIn: "/acceso",
  },
};

export async function signAdminAccessToken(input: {
  email: string;
  role: string;
}): Promise<string> {
  const secret = process.env.ADMIN_AUTH_TOKEN_SECRET?.trim();
  if (!secret) {
    throw new Error("ADMIN_AUTH_TOKEN_SECRET is not configured.");
  }

  const now = Math.floor(Date.now() / 1000);
  return new SignJWT({
    email: input.email,
    role: input.role,
    type: "admin_access",
  })
    .setProtectedHeader({ alg: "HS256" })
    .setIssuer("apuesta-web")
    .setSubject(input.email)
    .setIssuedAt(now)
    .setExpirationTime(now + ADMIN_TOKEN_TTL_SECONDS)
    .sign(new TextEncoder().encode(secret));
}
