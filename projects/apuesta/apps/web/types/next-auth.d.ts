import "next-auth";
import "next-auth/jwt";

declare module "next-auth" {
  interface Session {
    user: {
      email: string;
      role: string;
      isAdmin: boolean;
      adminAuthenticatedAt?: number;
      name?: string | null;
      image?: string | null;
    };
  }

  interface User {
    role?: string;
    isAdmin?: boolean;
    adminAuthenticatedAt?: number;
  }
}

declare module "next-auth/jwt" {
  interface JWT {
    email?: string;
    role?: string;
    isAdmin?: boolean;
    adminAuthenticatedAt?: number;
  }
}
