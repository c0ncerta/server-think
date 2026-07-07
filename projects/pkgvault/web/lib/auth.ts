import * as schema from "@/db/schema";
import { db } from "@/lib/db";
import { sendVerificationEmail } from "@/lib/email";
import { getIpFromHeaders } from "@/lib/ip";
import bcrypt from "bcryptjs";
import { betterAuth } from "better-auth";
import { drizzleAdapter } from "better-auth/adapters/drizzle";
import { APIError, createAuthMiddleware } from "better-auth/api";
import { eq, sql } from "drizzle-orm";

// In production the site is reachable on both the apex (pkgvault.fun) and the
// `www` subdomain. A host-only session cookie set on one host isn't sent to the
// other, which reads as a surprise logout. When we're on the real domain, scope
// the cookie to `.pkgvault.fun` so the session is shared across subdomains and
// survives app rebuilds consistently.
const authUrl = process.env["BETTER_AUTH_URL"] ?? "http://localhost:3000";
const isProdDomain = authUrl.includes("pkgvault.fun");

export const auth = betterAuth({
  baseURL: authUrl,
  // Pin the secret explicitly so cookie/session signing never silently falls back
  // to a generated value — that would invalidate every session on restart.
  secret: process.env["BETTER_AUTH_SECRET"],
  database: drizzleAdapter(db, {
    provider: "pg",
    schema: {
      user: schema.users,
      session: schema.sessions,
      account: schema.accounts,
      verification: schema.verifications,
    },
  }),
  emailAndPassword: {
    enabled: true,
    requireEmailVerification: true,
    minPasswordLength: 8,
    password: {
      hash: async (password) => {
        // Cost 12: stronger than the old default of 10. Existing cost-10 hashes
        // still verify fine since bcrypt encodes the cost in the hash itself.
        return bcrypt.hash(password, 12);
      },
      verify: async ({ hash, password }) => {
        return bcrypt.compare(password, hash);
      },
    },
    sendVerificationEmail: async ({ user, url }: { user: { email: string }; url: string }) => {
      await sendVerificationEmail({ to: user.email, url });
    },
  },
  session: {
    expiresIn: 60 * 60 * 24 * 30,
    updateAge: 60 * 60 * 24,
    cookieCache: {
      enabled: true,
      maxAge: 60 * 5,
    },
  },
  user: {
    additionalFields: {
      role: {
        type: "string",
        defaultValue: "user",
        input: false,
      },
      banned: {
        type: "boolean",
        defaultValue: false,
        input: false,
      },
    },
  },
  hooks: {
    // Enforce sanctions (#8) at the auth boundary.
    before: createAuthMiddleware(async (ctx) => {
      // Block new account creation from blacklisted IPs.
      if (ctx.path === "/sign-up/email") {
        const ip = getIpFromHeaders(ctx.headers ?? new Headers());
        if (ip && ip !== "unknown") {
          const [hit] = await db
            .select({ id: schema.bannedIps.id })
            .from(schema.bannedIps)
            .where(eq(schema.bannedIps.ipAddress, ip))
            .limit(1);
          if (hit) {
            throw new APIError("FORBIDDEN", {
              message: "Account creation from this network is blocked.",
            });
          }
        }
      }

      // Block sign-in for banned accounts.
      if (ctx.path === "/sign-in/email") {
        const email = (ctx.body as { email?: string } | undefined)?.email;
        if (email) {
          const [u] = await db
            .select({ banned: schema.users.banned })
            .from(schema.users)
            .where(sql`lower(${schema.users.email}) = ${email.toLowerCase()}`)
            .limit(1);
          if (u?.banned) {
            throw new APIError("FORBIDDEN", {
              message: "This account has been suspended.",
            });
          }
        }
      }
    }),
  },
  ...(isProdDomain
    ? {
        advanced: {
          crossSubDomainCookies: {
            enabled: true,
            domain: ".pkgvault.fun",
          },
        },
      }
    : {}),
  trustedOrigins: [authUrl, "https://pkgvault.fun", "https://www.pkgvault.fun"],
});

export type Session = typeof auth.$Infer.Session;
export type User = typeof auth.$Infer.Session.user;
