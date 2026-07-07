import type {
  AdminAllowlistItem,
  AdminAllowlistResponse,
  AdminAllowlistUpsertRequest,
  AdminDataHealthResponse,
  AdminDriftMonitorResponse,
  AdminMarketCatalogResponse,
  AdminOddsMappingDebugResponse,
  AdminUnmappedTeamsResponse,
  AdminOpsGateResponse,
  AdminPipelineVerificationResponse,
  AdminEvaluationReportDetailResponse,
  AdminEvaluationReportsPurgeResponse,
  AdminEvaluationReportsResponse,
  AdminIngestDiagnosticsPurgeResponse,
  AdminIngestDiagnosticsRunDetailResponse,
  AdminIngestDiagnosticsRunsResponse,
  AppConfigResponse,
  AuthCodeRequest,
  AuthCodeRequestResponse,
  CalendarResponse,
  EnhancedMatchAnalysisResponse,
  H2HResponse,
  IngestDiagnosticsCatalogResponse,
  ManualOddsListResponse,
  ManualOddsRequest,
  ManualOddsResponse,
  ProviderStatus,
  RefreshRequest,
  RefreshJobCreateResponse,
  RefreshJobResponse,
  RefreshResponse,
  SchedulerStatusResponse,
  SportmonksBackfillRequest,
  SportmonksBackfillResponse,
  TeamMapCreateRequest,
  TeamMapResponse,
  TournamentOverviewResponse,
  UserBetsCreateRequest,
  UserBetsCreateResponse,
  UserBetsListResponse,
  UserBetsPnLResponse,
} from "@shared/types";
import { isProtectedApiPath } from "@/lib/protected-routes";

const IS_SERVER = typeof window === "undefined";
const API_BASE = IS_SERVER && process.env.API_INTERNAL_BASE_URL
  ? process.env.API_INTERNAL_BASE_URL.trim().replace(/\/+$/, "")
  : (process.env.NEXT_PUBLIC_API_BASE_URL ?? "").trim().replace(/\/+$/, "");
const DEFAULT_TIMEOUT_MS = 30_000;
const LONG_TIMEOUT_MS = 120_000;
let adminTokenCache: { token: string; expiresAt: number } | null = null;

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly detail: string,
    message?: string,
  ) {
    super(message ?? `API error ${status}: ${detail}`);
    this.name = "ApiError";
  }

  get isTransient(): boolean {
    return this.status >= 500 || this.status === 429;
  }
}

type ApiErrorPayload = {
  detail?: unknown;
  error?: {
    code?: unknown;
    message?: unknown;
    details?: unknown;
  };
};

export function extractApiErrorDetail(payload: unknown): string {
  if (typeof payload === "string") {
    return payload;
  }
  if (!payload || typeof payload !== "object") {
    return "Unknown error";
  }

  const value = payload as ApiErrorPayload;
  if (typeof value.error?.message === "string" && value.error.message.trim()) {
    return value.error.message;
  }
  if (typeof value.detail === "string" && value.detail.trim()) {
    return value.detail;
  }
  if (value.detail && typeof value.detail === "object") {
    const detail = value.detail as { message?: unknown };
    if (typeof detail.message === "string" && detail.message.trim()) {
      return detail.message;
    }
  }
  return JSON.stringify(payload);
}

function resolveTimeout(init?: RequestInit): number {
  const method = (init?.method ?? "GET").toUpperCase();
  return method === "POST" || method === "PUT" ? LONG_TIMEOUT_MS : DEFAULT_TIMEOUT_MS;
}

async function getAdminAccessToken(): Promise<string> {
  if (IS_SERVER) {
    throw new ApiError(401, "server_protected_request", "Las llamadas protegidas requieren una sesion admin en el navegador.");
  }
  if (adminTokenCache && adminTokenCache.expiresAt > Date.now() + 10_000) {
    return adminTokenCache.token;
  }

  const res = await fetch("/api/auth/admin-token", {
    method: "GET",
    credentials: "same-origin",
  });
  if (!res.ok) {
    let detail = "Unauthorized";
    try {
      const json = await res.json();
      detail = extractApiErrorDetail(json);
    } catch {
      detail = await res.text().catch(() => "Unauthorized");
    }
    throw new ApiError(401, detail, "Acceso denegado: necesitas iniciar sesion como admin.");
  }

  const json = await res.json() as { token: string; expires_in: number };
  adminTokenCache = {
    token: json.token,
    expiresAt: Date.now() + Math.max(30, json.expires_in) * 1000,
  };
  return json.token;
}

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const url = API_BASE ? `${API_BASE}${path}` : path;
  const method = (init?.method ?? "GET").toUpperCase();
  const headers = new Headers(init?.headers);
  if (isProtectedApiPath(path, method)) {
    const token = await getAdminAccessToken();
    headers.set("Authorization", `Bearer ${token}`);
  }
  if ((method === "GET" || method === "HEAD") && !headers.has("Cache-Control")) {
    headers.set("Cache-Control", "no-cache, no-store, max-age=0");
    headers.set("Pragma", "no-cache");
  }

  const timeoutMs = resolveTimeout(init);
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  const signal = init?.signal
    ? anySignal([init.signal, controller.signal])
    : controller.signal;

  try {
    const res = await fetch(url, {
      ...init,
      headers,
      signal,
      cache: init?.cache ?? ((method === "GET" || method === "HEAD") ? "no-store" : init?.cache),
    });
    if (!res.ok) {
      let detail: string;
      try {
        const json = await res.json();
        detail = extractApiErrorDetail(json);
      } catch {
        detail = await res.text().catch(() => "Unknown error");
      }
      if (res.status === 401) {
        if (isProtectedApiPath(path, method)) {
          adminTokenCache = null;
        }
        throw new ApiError(401, detail, "Acceso denegado: necesitas iniciar sesion como admin.");
      }
      throw new ApiError(res.status, detail);
    }
    return res.json() as Promise<T>;
  } catch (err) {
    if (err instanceof ApiError) throw err;
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new ApiError(0, "timeout", `La petición a ${path} ha excedido el tiempo límite (${Math.round(timeoutMs / 1000)}s).`);
    }
    throw err;
  } finally {
    clearTimeout(timer);
  }
}

function anySignal(signals: AbortSignal[]): AbortSignal {
  const controller = new AbortController();
  for (const s of signals) {
    if (s.aborted) { controller.abort(s.reason); return controller.signal; }
    s.addEventListener("abort", () => controller.abort(s.reason), { once: true });
  }
  return controller.signal;
}

export function fetchCalendar(params: {
  competition: string;
  from?: string;
  to?: string;
}): Promise<CalendarResponse> {
  const qs = new URLSearchParams({ competition: params.competition });
  if (params.from) qs.set("from", params.from);
  if (params.to) qs.set("to", params.to);
  return apiFetch(`/api/v1/calendar?${qs}`);
}

export function fetchH2H(matchId: number, limit = 5): Promise<H2HResponse> {
  const qs = new URLSearchParams({ limit: String(limit) });
  return apiFetch(`/api/v1/matches/${matchId}/h2h?${qs}`);
}

export function fetchTournamentOverview(params: {
  competition: string;
  season?: number;
}): Promise<TournamentOverviewResponse> {
  const qs = new URLSearchParams({ competition: params.competition });
  if (params.season) qs.set("season", String(params.season));
  return apiFetch(`/api/v1/tournaments/overview?${qs}`);
}

export function fetchMatchAnalysis(params: {
  competition: string;
  bookmaker: string;
  from?: string;
  to?: string;
}): Promise<EnhancedMatchAnalysisResponse> {
  const qs = new URLSearchParams({
    competition: params.competition,
    bookmaker: params.bookmaker,
  });
  if (params.from) qs.set("from", params.from);
  if (params.to) qs.set("to", params.to);
  return apiFetch(`/api/v1/match-analysis?${qs}`);
}

export function refreshData(payload: RefreshRequest): Promise<RefreshResponse> {
  return apiFetch("/api/v1/admin/refresh", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function createRefreshJob(payload: RefreshRequest): Promise<RefreshJobCreateResponse> {
  return apiFetch("/api/v1/admin/refresh-jobs", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function fetchRefreshJob(jobId: number): Promise<RefreshJobResponse> {
  return apiFetch(`/api/v1/admin/refresh-jobs/${jobId}`);
}

function parseRefreshStreamBlock(block: string): { event: string; job: RefreshJobResponse } | null {
  const trimmed = block.trim();
  if (!trimmed || trimmed.startsWith(":")) {
    return null;
  }

  let eventName = "message";
  const dataLines: string[] = [];
  for (const line of trimmed.split(/\r?\n/)) {
    if (line.startsWith("event:")) {
      eventName = line.slice("event:".length).trim() || "message";
      continue;
    }
    if (line.startsWith("data:")) {
      dataLines.push(line.slice("data:".length).trim());
    }
  }

  if (dataLines.length === 0) {
    return null;
  }

  return {
    event: eventName,
    job: JSON.parse(dataLines.join("\n")) as RefreshJobResponse,
  };
}

async function waitForRefreshJobEvents(
  jobId: number,
  options?: {
    timeoutMs?: number;
  },
): Promise<RefreshJobResponse> {
  const timeoutMs = Math.max(10_000, options?.timeoutMs ?? 10 * 60_000);
  const token = await getAdminAccessToken();
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);

  try {
    const res = await fetch(`${API_BASE}/api/v1/admin/refresh-jobs/${jobId}/events`, {
      method: "GET",
      headers: {
        Authorization: `Bearer ${token}`,
        Accept: "text/event-stream",
        "Cache-Control": "no-cache, no-store, max-age=0",
      },
      signal: controller.signal,
      cache: "no-store",
    });

    if (!res.ok) {
      let detail = "Unknown error";
      try {
        detail = extractApiErrorDetail(await res.json());
      } catch {
        detail = await res.text().catch(() => "Unknown error");
      }
      throw new ApiError(res.status, detail);
    }

    if (!res.body) {
      throw new Error("Refresh job stream is unavailable.");
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let latestJob: RefreshJobResponse | null = null;

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const blocks = buffer.split(/\r?\n\r?\n/);
      buffer = blocks.pop() ?? "";

      for (const block of blocks) {
        const parsed = parseRefreshStreamBlock(block);
        if (!parsed) continue;
        latestJob = parsed.job;
        if (
          latestJob.status === "succeeded" ||
          latestJob.status === "partial" ||
          latestJob.status === "failed"
        ) {
          if (latestJob.status === "failed") {
            const error = latestJob.error ? `Refresh job failed: ${latestJob.error}` : "Refresh job failed.";
            throw new Error(error);
          }
          return latestJob;
        }
      }
    }

    const trailingBlock = parseRefreshStreamBlock(buffer);
    if (trailingBlock) {
      latestJob = trailingBlock.job;
      if (latestJob.status === "failed") {
        const error = latestJob.error ? `Refresh job failed: ${latestJob.error}` : "Refresh job failed.";
        throw new Error(error);
      }
      if (latestJob.status === "succeeded" || latestJob.status === "partial") {
        return latestJob;
      }
    }

    if (latestJob) {
      if (latestJob.status === "failed") {
        const error = latestJob.error ? `Refresh job failed: ${latestJob.error}` : "Refresh job failed.";
        throw new Error(error);
      }
      if (latestJob.status === "succeeded" || latestJob.status === "partial") {
        return latestJob;
      }
    }

    const fallbackJob = await fetchRefreshJob(jobId);
    if (fallbackJob.status === "failed") {
      const error = fallbackJob.error ? `Refresh job failed: ${fallbackJob.error}` : "Refresh job failed.";
      throw new Error(error);
    }
    if (fallbackJob.status === "succeeded" || fallbackJob.status === "partial") {
      return fallbackJob;
    }
    throw new Error("Refresh job stream ended before completion.");
  } catch (err) {
    if (err instanceof ApiError) throw err;
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new ApiError(0, "timeout", `La petición a /api/v1/admin/refresh-jobs/${jobId}/events ha excedido el tiempo límite (${Math.round(timeoutMs / 1000)}s).`);
    }
    throw err;
  } finally {
    clearTimeout(timer);
  }
}

export async function runRefreshJob(
  payload: RefreshRequest,
  options?: {
    timeoutMs?: number;
  },
): Promise<RefreshJobResponse> {
  const created = await createRefreshJob(payload);
  return waitForRefreshJobEvents(created.job_id, { timeoutMs: options?.timeoutMs });
}

export function runSportmonksBackfill(payload: SportmonksBackfillRequest): Promise<SportmonksBackfillResponse> {
  return apiFetch("/api/v1/admin/sportmonks-backfill", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function fetchAdminDataHealth(params?: {
  season?: number;
  competitions?: string[];
  odds_lookback_hours?: number;
  upcoming_window_days?: number;
}): Promise<AdminDataHealthResponse> {
  const qs = new URLSearchParams();
  if (params?.season != null) qs.set("season", String(params.season));
  if (params?.competitions?.length) {
    for (const code of params.competitions) {
      qs.append("competitions", code);
    }
  }
  if (params?.odds_lookback_hours != null) qs.set("odds_lookback_hours", String(params.odds_lookback_hours));
  if (params?.upcoming_window_days != null) qs.set("upcoming_window_days", String(params.upcoming_window_days));
  const suffix = qs.toString();
  const path = suffix ? `/api/v1/admin/data-health?${suffix}` : "/api/v1/admin/data-health";
  return apiFetch(path);
}

export function fetchAdminDriftMonitor(params?: {
  season?: number;
  competitions?: string[];
  window_hours?: number;
}): Promise<AdminDriftMonitorResponse> {
  const qs = new URLSearchParams();
  if (params?.season != null) qs.set("season", String(params.season));
  if (params?.competitions?.length) {
    for (const code of params.competitions) {
      qs.append("competitions", code);
    }
  }
  if (params?.window_hours != null) qs.set("window_hours", String(params.window_hours));
  const suffix = qs.toString();
  const path = suffix ? `/api/v1/admin/drift-monitor?${suffix}` : "/api/v1/admin/drift-monitor";
  return apiFetch(path);
}

export function fetchAdminUnmappedTeams(params?: {
  lookback_days?: number;
}): Promise<AdminUnmappedTeamsResponse> {
  const qs = new URLSearchParams();
  if (params?.lookback_days != null) qs.set("lookback_days", String(params.lookback_days));
  const suffix = qs.toString();
  const path = suffix ? `/api/v1/admin/unmapped-teams?${suffix}` : "/api/v1/admin/unmapped-teams";
  return apiFetch(path);
}

export function fetchAdminEvaluationReports(params?: {
  limit?: number;
  report_type?: string;
}): Promise<AdminEvaluationReportsResponse> {
  const qs = new URLSearchParams();
  if (params?.limit != null) qs.set("limit", String(params.limit));
  if (params?.report_type) qs.set("report_type", params.report_type);
  const suffix = qs.toString();
  const path = suffix ? `/api/v1/admin/evaluation-reports?${suffix}` : "/api/v1/admin/evaluation-reports";
  return apiFetch(path);
}

export function fetchAdminEvaluationReportDetail(
  reportId: number,
): Promise<AdminEvaluationReportDetailResponse> {
  return apiFetch(`/api/v1/admin/evaluation-reports/${reportId}`);
}

export function purgeAdminEvaluationReports(params?: {
  retention_days?: number;
  report_type?: string;
  dry_run?: boolean;
}): Promise<AdminEvaluationReportsPurgeResponse> {
  const qs = new URLSearchParams();
  if (params?.retention_days != null) qs.set("retention_days", String(params.retention_days));
  if (params?.report_type) qs.set("report_type", params.report_type);
  if (params?.dry_run != null) qs.set("dry_run", String(params.dry_run));
  const suffix = qs.toString();
  const path = suffix
    ? `/api/v1/admin/evaluation-reports/purge?${suffix}`
    : "/api/v1/admin/evaluation-reports/purge";
  return apiFetch(path, { method: "POST" });
}

export function fetchAdminIngestDiagnosticsRuns(params?: {
  limit?: number;
  diagnostics_version?: string;
}): Promise<AdminIngestDiagnosticsRunsResponse> {
  const qs = new URLSearchParams();
  if (params?.limit != null) qs.set("limit", String(params.limit));
  if (params?.diagnostics_version) qs.set("diagnostics_version", params.diagnostics_version);
  const suffix = qs.toString();
  const path = suffix
    ? `/api/v1/admin/ingest-diagnostics-runs?${suffix}`
    : "/api/v1/admin/ingest-diagnostics-runs";
  return apiFetch(path);
}

export function fetchAdminIngestDiagnosticsRunDetail(
  runId: number,
): Promise<AdminIngestDiagnosticsRunDetailResponse> {
  return apiFetch(`/api/v1/admin/ingest-diagnostics-runs/${runId}`);
}

export function purgeAdminIngestDiagnosticsRuns(params?: {
  retention_days?: number;
  diagnostics_version?: string;
  dry_run?: boolean;
}): Promise<AdminIngestDiagnosticsPurgeResponse> {
  const qs = new URLSearchParams();
  if (params?.retention_days != null) qs.set("retention_days", String(params.retention_days));
  if (params?.diagnostics_version) qs.set("diagnostics_version", params.diagnostics_version);
  if (params?.dry_run != null) qs.set("dry_run", String(params.dry_run));
  const suffix = qs.toString();
  const path = suffix
    ? `/api/v1/admin/ingest-diagnostics-runs/purge?${suffix}`
    : "/api/v1/admin/ingest-diagnostics-runs/purge";
  return apiFetch(path, { method: "POST" });
}

export function fetchAdminIngestDiagnosticsCatalog(params?: {
  diagnostics_version?: string;
}): Promise<IngestDiagnosticsCatalogResponse> {
  const qs = new URLSearchParams();
  if (params?.diagnostics_version) qs.set("diagnostics_version", params.diagnostics_version);
  const suffix = qs.toString();
  const path = suffix
    ? `/api/v1/admin/ingest-diagnostics-catalog?${suffix}`
    : "/api/v1/admin/ingest-diagnostics-catalog";
  return apiFetch(path);
}

export function fetchAdminMarketCatalog(params?: {
  include_experimental?: boolean;
}): Promise<AdminMarketCatalogResponse> {
  const qs = new URLSearchParams();
  if (params?.include_experimental != null) {
    qs.set("include_experimental", String(params.include_experimental));
  }
  const suffix = qs.toString();
  const path = suffix
    ? `/api/v1/admin/market-catalog?${suffix}`
    : "/api/v1/admin/market-catalog";
  return apiFetch(path);
}

export function fetchAdminPipelineVerification(params?: {
  season?: number;
  competitions?: string[];
  odds_lookback_hours?: number;
}): Promise<AdminPipelineVerificationResponse> {
  const qs = new URLSearchParams();
  if (params?.season != null) qs.set("season", String(params.season));
  if (params?.odds_lookback_hours != null) {
    qs.set("odds_lookback_hours", String(params.odds_lookback_hours));
  }
  if (params?.competitions) {
    for (const competition of params.competitions) {
      if (competition) qs.append("competitions", competition);
    }
  }
  const suffix = qs.toString();
  const path = suffix
    ? `/api/v1/admin/pipeline-verification?${suffix}`
    : "/api/v1/admin/pipeline-verification";
  return apiFetch(path);
}

export function fetchAdminOpsGate(params?: {
  season?: number;
  competitions?: string[];
  odds_lookback_hours?: number;
  upcoming_window_days?: number;
  drift_window_hours?: number;
}): Promise<AdminOpsGateResponse> {
  const qs = new URLSearchParams();
  if (params?.season != null) qs.set("season", String(params.season));
  if (params?.odds_lookback_hours != null) qs.set("odds_lookback_hours", String(params.odds_lookback_hours));
  if (params?.upcoming_window_days != null) qs.set("upcoming_window_days", String(params.upcoming_window_days));
  if (params?.drift_window_hours != null) qs.set("drift_window_hours", String(params.drift_window_hours));
  if (params?.competitions) {
    for (const competition of params.competitions) {
      if (competition) qs.append("competitions", competition);
    }
  }
  const suffix = qs.toString();
  const path = suffix
    ? `/api/v1/admin/ops-gate?${suffix}`
    : "/api/v1/admin/ops-gate";
  return apiFetch(path);
}

export function fetchAdminSchedulerStatus(): Promise<SchedulerStatusResponse> {
  return apiFetch("/api/v1/admin/scheduler-status");
}

export function startAdminScheduler(): Promise<SchedulerStatusResponse> {
  return apiFetch("/api/v1/admin/scheduler/start", {
    method: "POST",
  });
}

export function stopAdminScheduler(): Promise<SchedulerStatusResponse> {
  return apiFetch("/api/v1/admin/scheduler/stop", {
    method: "POST",
  });
}

export function fetchAdminOddsMappingDebug(params?: {
  season?: number;
  competitions?: string[];
  window_days?: number;
  events_limit?: number;
  issues_limit?: number;
  match_link_samples?: number;
}): Promise<AdminOddsMappingDebugResponse> {
  const qs = new URLSearchParams();
  if (params?.season != null) qs.set("season", String(params.season));
  if (params?.window_days != null) qs.set("window_days", String(params.window_days));
  if (params?.events_limit != null) qs.set("events_limit", String(params.events_limit));
  if (params?.issues_limit != null) qs.set("issues_limit", String(params.issues_limit));
  if (params?.match_link_samples != null) qs.set("match_link_samples", String(params.match_link_samples));
  if (params?.competitions) {
    for (const competition of params.competitions) {
      if (competition) qs.append("competitions", competition);
    }
  }
  const suffix = qs.toString();
  const path = suffix
    ? `/api/v1/admin/odds-mapping-debug?${suffix}`
    : "/api/v1/admin/odds-mapping-debug";
  return apiFetch(path);
}

export function createTeamMap(payload: TeamMapCreateRequest): Promise<TeamMapResponse> {
  return apiFetch("/api/v1/team-map", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function requestAuthCode(payload: AuthCodeRequest): Promise<AuthCodeRequestResponse> {
  return apiFetch("/api/v1/auth/request-code", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function saveManualOdds(payload: ManualOddsRequest): Promise<ManualOddsResponse> {
  return apiFetch("/api/v1/manual-odds", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function fetchManualOdds(params: {
  competition?: string;
  from?: string;
  to?: string;
  bookmaker?: string;
  match_id?: number;
}): Promise<ManualOddsListResponse> {
  const qs = new URLSearchParams();
  if (params.competition) qs.set("competition", params.competition);
  if (params.from) qs.set("from", params.from);
  if (params.to) qs.set("to", params.to);
  if (params.bookmaker) qs.set("bookmaker", params.bookmaker);
  if (params.match_id != null) qs.set("match_id", String(params.match_id));
  const suffix = qs.toString();
  const path = suffix ? `/api/v1/manual-odds?${suffix}` : "/api/v1/manual-odds";
  return apiFetch(path);
}

export function saveUserBets(payload: UserBetsCreateRequest): Promise<UserBetsCreateResponse> {
  return apiFetch("/api/v1/user-bets", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function fetchUserBets(params?: {
  limit?: number;
  offset?: number;
  status?: "all" | "pending" | "settled";
}): Promise<UserBetsListResponse> {
  const qs = new URLSearchParams();
  if (params?.limit != null) qs.set("limit", String(params.limit));
  if (params?.offset != null) qs.set("offset", String(params.offset));
  if (params?.status) qs.set("status", params.status);
  const suffix = qs.toString();
  const path = suffix ? `/api/v1/user-bets?${suffix}` : "/api/v1/user-bets";
  return apiFetch(path);
}

export function fetchUserBetsPnL(): Promise<UserBetsPnLResponse> {
  return apiFetch("/api/v1/user-bets/pnl");
}

export function fetchProviderStatus(): Promise<ProviderStatus> {
  return apiFetch("/api/v1/provider-status");
}

export function fetchAppConfig(): Promise<AppConfigResponse> {
  return apiFetch("/api/v1/config");
}

export function fetchAdminAllowlist(): Promise<AdminAllowlistResponse> {
  return apiFetch("/api/v1/admin/access-allowlist");
}

export function upsertAdminAllowlistEntry(
  payload: AdminAllowlistUpsertRequest,
): Promise<AdminAllowlistItem> {
  return apiFetch("/api/v1/admin/access-allowlist", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}
