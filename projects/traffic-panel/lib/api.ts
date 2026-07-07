import "server-only";

import type { TrafficEventsResponse, TrafficSummaryResponse } from "@/lib/types";

const API_BASE = (process.env.API_INTERNAL_BASE_URL ?? "http://api:8000").trim().replace(/\/+$/, "");
const INTERNAL_SERVICE_TOKEN = (process.env.INTERNAL_SERVICE_TOKEN ?? "").trim();

function withQuery(path: string, params: Record<string, string | number | undefined>): string {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === "") {
      continue;
    }
    query.set(key, String(value));
  }
  const suffix = query.toString();
  return suffix ? `${path}?${suffix}` : path;
}

async function internalFetch<T>(path: string): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: {
      "Cache-Control": "no-store",
      ...(INTERNAL_SERVICE_TOKEN ? { "X-Internal-Service-Token": INTERNAL_SERVICE_TOKEN } : {}),
    },
    cache: "no-store",
  });

  if (!response.ok) {
    throw new Error(`Traffic panel API error ${response.status}`);
  }
  return response.json() as Promise<T>;
}

export function fetchTrafficSummary(siteKey: string, windowHours: number): Promise<TrafficSummaryResponse> {
  return internalFetch(withQuery("/api/v1/internal/traffic/summary", {
    site_key: siteKey,
    window_hours: windowHours,
  }));
}

export function fetchTrafficEvents(params: {
  siteKey: string;
  windowHours: number;
  event?: string;
  outcome?: string;
  pathContains?: string;
  clientIp?: string;
  limit?: number;
}): Promise<TrafficEventsResponse> {
  return internalFetch(withQuery("/api/v1/internal/traffic/events", {
    site_key: params.siteKey,
    window_hours: params.windowHours,
    event: params.event,
    outcome: params.outcome,
    path_contains: params.pathContains,
    client_ip: params.clientIp,
    limit: params.limit ?? 100,
  }));
}
