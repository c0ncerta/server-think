import { createTeamMap, extractApiErrorDetail, fetchCalendar, runRefreshJob, saveUserBets } from "@/lib/api";

describe("extractApiErrorDetail", () => {
  it("prefers the normalized API error message", () => {
    expect(
      extractApiErrorDetail({
        detail: "legacy",
        error: {
          code: "UNAUTHORIZED",
          message: "Missing admin bearer token.",
          details: [],
        },
      }),
    ).toBe("Missing admin bearer token.");
  });

  it("falls back to string detail for legacy responses", () => {
    expect(extractApiErrorDetail({ detail: "Codigo invalido." })).toBe("Codigo invalido.");
  });

  it("uses nested detail.message when detail is an object", () => {
    expect(
      extractApiErrorDetail({
        detail: {
          message: "Another refresh job is already running.",
          active_job_id: 7,
        },
      }),
    ).toBe("Another refresh job is already running.");
  });
});

describe("apiFetch caching", () => {
  it("forces no-store for dynamic GET requests", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ items: [] }),
    });
    vi.stubGlobal("fetch", fetchMock);

    await fetchCalendar({ competition: "PD" });

    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining("/api/v1/calendar?competition=PD"),
      expect.objectContaining({
        cache: "no-store",
        headers: expect.any(Headers),
      }),
    );

    const headers = fetchMock.mock.calls[0]?.[1]?.headers as Headers;
    expect(headers.get("Cache-Control")).toBe("no-cache, no-store, max-age=0");
    expect(headers.get("Pragma")).toBe("no-cache");

    vi.unstubAllGlobals();
  });
});

describe("runRefreshJob", () => {
  it("waits for the SSE stream instead of polling the job endpoint", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url === "/api/auth/admin-token") {
        return new Response(JSON.stringify({ token: "admin-token", expires_in: 300 }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      if (url.endsWith("/api/v1/admin/refresh-jobs")) {
        return new Response(
          JSON.stringify({
            job_id: 77,
            status: "queued",
            created_at: "2026-03-16T10:00:00Z",
          }),
          {
            status: 202,
            headers: { "Content-Type": "application/json" },
          },
        );
      }
      if (url.endsWith("/api/v1/admin/refresh-jobs/77/events")) {
        const stream = new ReadableStream({
          start(controller) {
            controller.enqueue(
              new TextEncoder().encode(
                [
                  'event: snapshot',
                  'data: {"job_id":77,"status":"queued","created_at":"2026-03-16T10:00:00Z","started_at":null,"finished_at":null,"request":{"competitions":["PD"],"season":2025,"markets":["OU_2_5"],"refresh_matches":true,"refresh_xg":true,"refresh_odds":true,"persist_diagnostics":false},"result":null,"error":null}',
                  "",
                  'event: succeeded',
                  'data: {"job_id":77,"status":"succeeded","created_at":"2026-03-16T10:00:00Z","started_at":"2026-03-16T10:00:01Z","finished_at":"2026-03-16T10:00:04Z","request":{"competitions":["PD"],"season":2025,"markets":["OU_2_5"],"refresh_matches":true,"refresh_xg":true,"refresh_odds":true,"persist_diagnostics":false},"result":{"items":[],"refreshed_at":"2026-03-16T10:00:04Z","warnings":[],"diagnostics":{},"diagnostics_version":"v1","diagnostics_summary":{},"diagnostics_run_id":null,"refresh_health":{"is_partial":false,"critical_reasons":[],"degraded_competitions":[],"football_data_payload_incomplete_count":0,"odds_mapping_miss_count":0,"odds_rate_limited":false,"odds_events_in_scope":0,"odds_events_matched":0,"odds_snapshots_inserted_total":0,"tolerable_warning_count":0}},"error":null}',
                  "",
                ].join("\n"),
              ),
            );
            controller.close();
          },
        });
        return new Response(stream, {
          status: 200,
          headers: { "Content-Type": "text/event-stream" },
        });
      }
      throw new Error(`Unexpected fetch: ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);

    const result = await runRefreshJob({
      competitions: ["PD"],
      season: 2025,
      markets: ["OU_2_5"],
      refresh_matches: true,
      refresh_xg: true,
      refresh_odds: true,
      persist_diagnostics: false,
    });

    expect(result.job_id).toBe(77);
    expect(result.status).toBe("succeeded");
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining("/api/v1/admin/refresh-jobs/77/events"),
      expect.objectContaining({
        headers: expect.objectContaining({
          Authorization: "Bearer admin-token",
          Accept: "text/event-stream",
        }),
      }),
    );
    const directStatusFetch = fetchMock.mock.calls.find(
      ([url]) => String(url) === "/api/v1/admin/refresh-jobs/77",
    );
    expect(directStatusFetch).toBeUndefined();

    vi.unstubAllGlobals();
  });
});

describe("createTeamMap", () => {
  it("sends the admin bearer token to the protected team-map endpoint", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url === "/api/auth/admin-token") {
        return new Response(JSON.stringify({ token: "admin-token", expires_in: 300 }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      if (url === "/api/v1/team-map") {
        expect(init?.headers).toBeInstanceOf(Headers);
        const headers = init?.headers as Headers;
        expect(headers.get("Authorization")).toBe("Bearer admin-token");
        return new Response(
          JSON.stringify({
            id: 12,
            source: "odds-api",
            source_name: "Galatasaray Istanbul",
            team_id: 7,
          }),
          {
            status: 200,
            headers: { "Content-Type": "application/json" },
          },
        );
      }
      throw new Error(`Unexpected fetch: ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);

    const result = await createTeamMap({
      source: "odds-api",
      source_name: "Galatasaray Istanbul",
      team_id: 7,
    });

    expect(result.id).toBe(12);
    vi.unstubAllGlobals();
  });
});

describe("saveUserBets", () => {
  it("sends the admin bearer token to protected user-bets writes", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url === "/api/auth/admin-token") {
        return new Response(JSON.stringify({ token: "admin-token", expires_in: 300 }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      if (url === "/api/v1/user-bets") {
        expect(init?.headers).toBeInstanceOf(Headers);
        const headers = init?.headers as Headers;
        expect(headers.get("Authorization")).toBe("Bearer admin-token");
        return new Response(
          JSON.stringify({
            confirmation_id: "ticket-1",
            created_count: 1,
            confirmed_at: "2026-03-21T20:00:00Z",
          }),
          {
            status: 200,
            headers: { "Content-Type": "application/json" },
          },
        );
      }
      throw new Error(`Unexpected fetch: ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);

    const result = await saveUserBets({
      confirmation_id: "ticket-1",
      confirmed_at: "2026-03-21T20:00:00Z",
      items: [
        {
          match_id: 11,
          home_team: "Barcelona",
          away_team: "Valencia",
          kickoff_utc: "2026-03-22T18:00:00Z",
          market: "MATCH_RESULT",
          selection: "HOME",
          odds: 2.1,
          fair_odds: 1.95,
          ev_pct: 6.0,
          edge_pct: 4.2,
          confidence: "HIGH",
          stake: 1.4,
        },
      ],
    });

    expect(result.created_count).toBe(1);
    vi.unstubAllGlobals();
  });
});
