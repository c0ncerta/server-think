import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

function unauthorizedResponse() {
  return new NextResponse("Traffic panel authentication required.", {
    status: 401,
    headers: {
      "WWW-Authenticate": 'Basic realm="Traffic Panel"',
    },
  });
}

function decodeBasicAuth(header: string): { username: string; password: string } | null {
  if (!header.startsWith("Basic ")) {
    return null;
  }
  try {
    const decoded = atob(header.slice(6));
    const separator = decoded.indexOf(":");
    if (separator <= 0) {
      return null;
    }
    return {
      username: decoded.slice(0, separator),
      password: decoded.slice(separator + 1),
    };
  } catch {
    return null;
  }
}

export function middleware(request: NextRequest) {
  const username = process.env.TRAFFIC_PANEL_BASIC_AUTH_USERNAME?.trim();
  const password = process.env.TRAFFIC_PANEL_BASIC_AUTH_PASSWORD?.trim();

  if (!username || !password) {
    return new NextResponse("Traffic panel credentials are not configured.", {
      status: 503,
    });
  }

  const credentials = decodeBasicAuth(request.headers.get("authorization") ?? "");
  if (!credentials || credentials.username !== username || credentials.password !== password) {
    return unauthorizedResponse();
  }

  return NextResponse.next();
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico).*)"],
};
