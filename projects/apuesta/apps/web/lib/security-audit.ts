type RequestLike = {
  headers: Headers;
  method?: string;
  url?: string;
};

type SecurityAuditInput = {
  event: string;
  outcome: string;
  request?: RequestLike;
  email?: string;
  reason?: string;
} & Record<string, unknown>;

const INTERNAL_API_BASE = (process.env.API_INTERNAL_BASE_URL ?? "").trim().replace(/\/+$/, "");
const INTERNAL_SERVICE_TOKEN = (process.env.INTERNAL_SERVICE_TOKEN ?? "").trim();

function clientIpFromHeaders(headers: Headers): string | null {
  const forwardedFor = headers.get("x-forwarded-for")?.trim();
  if (forwardedFor) {
    return forwardedFor.split(",")[0]?.trim() || null;
  }

  const realIp = headers.get("x-real-ip")?.trim();
  if (realIp) {
    return realIp;
  }

  return null;
}

function userAgentFromHeaders(headers: Headers, maxLength = 160): string | null {
  const userAgent = headers.get("user-agent")?.trim();
  if (!userAgent) {
    return null;
  }
  return userAgent.length <= maxLength ? userAgent : `${userAgent.slice(0, maxLength - 3)}...`;
}

function perimeterGateActive(headers: Headers): boolean {
  return Boolean(headers.get("x-admin-gate")?.trim());
}

function resolveSecurityEventsUrl(request: RequestLike | undefined): string | null {
  if (INTERNAL_API_BASE) {
    return `${INTERNAL_API_BASE}/api/v1/internal/security-events`;
  }
  if (!request?.url) {
    return null;
  }
  try {
    return new URL("/api/v1/internal/security-events", request.url).toString();
  } catch {
    return null;
  }
}

export async function logSecurityEvent(input: SecurityAuditInput): Promise<void> {
  const payload: Record<string, string | number | boolean> = {
    timestamp: new Date().toISOString(),
    site_key: "apuesta",
    source: "web",
    event: input.event,
    outcome: input.outcome,
    perimeter_gate: input.request ? perimeterGateActive(input.request.headers) : false,
  };

  if (input.request?.method) {
    payload.method = input.request.method;
  }

  if (input.request?.url) {
    try {
      payload.path = new URL(input.request.url).pathname;
    } catch {
      payload.path = input.request.url;
    }
  }

  const clientIp = input.request ? clientIpFromHeaders(input.request.headers) : null;
  if (clientIp) {
    payload.client_ip = clientIp;
  }

  const userAgent = input.request ? userAgentFromHeaders(input.request.headers) : null;
  if (userAgent) {
    payload.user_agent = userAgent;
  }

  if (input.email) {
    payload.email = input.email.trim().toLowerCase();
  }

  if (input.reason) {
    payload.reason = input.reason;
  }

  for (const [key, value] of Object.entries(input)) {
    if (["event", "outcome", "request", "email", "reason"].includes(key) || value == null) {
      continue;
    }
    if (typeof value === "string" || typeof value === "number" || typeof value === "boolean") {
      payload[key] = value;
    }
  }

  console.info(JSON.stringify(payload));
  const url = resolveSecurityEventsUrl(input.request);
  if (!url || !INTERNAL_SERVICE_TOKEN) {
    return;
  }

  try {
    const res = await fetch(url, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Internal-Service-Token": INTERNAL_SERVICE_TOKEN,
      },
      body: JSON.stringify({
        site_key: "apuesta",
        source: "web",
        event: String(payload.event),
        outcome: String(payload.outcome),
        timestamp: String(payload.timestamp),
        method: typeof payload.method === "string" ? payload.method : undefined,
        path: typeof payload.path === "string" ? payload.path : undefined,
        client_ip: typeof payload.client_ip === "string" ? payload.client_ip : undefined,
        user_agent: typeof payload.user_agent === "string" ? payload.user_agent : undefined,
        email: typeof payload.email === "string" ? payload.email : undefined,
        status_code: typeof payload.status_code === "number" ? payload.status_code : undefined,
        perimeter_gate: Boolean(payload.perimeter_gate),
        meta: Object.fromEntries(
          Object.entries(payload).filter(([key]) =>
            ![
              "timestamp",
              "site_key",
              "source",
              "event",
              "outcome",
              "method",
              "path",
              "client_ip",
              "user_agent",
              "email",
              "status_code",
              "perimeter_gate",
            ].includes(key),
          ),
        ),
      }),
      cache: "no-store",
    });
    if (!res.ok) {
      console.warn(`security_event_ingest_failed:${res.status}`);
    }
  } catch (error) {
    console.warn("security_event_ingest_error", error);
  }
}
