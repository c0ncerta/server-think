import type { NextRequest } from "next/server";

/** Extract the client IP from a Headers object (handles Cloudflare + proxies). */
export function getIpFromHeaders(headers: Headers): string {
  const cf = headers.get("cf-connecting-ip");
  if (cf) return cf.trim();
  const xff = headers.get("x-forwarded-for");
  if (xff) {
    return xff.split(",")[0]?.trim() ?? "unknown";
  }
  const realIp = headers.get("x-real-ip");
  if (realIp) return realIp.trim();
  return "unknown";
}

export function getNextJsRequestIp(req: NextRequest): string {
  return getIpFromHeaders(req.headers);
}
