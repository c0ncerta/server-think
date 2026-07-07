# Small Server Deployment

This profile is for a single self-hosted machine in the class of:

- Intel i5-6300U
- 8 GB RAM
- 500 GB SSD

## Can this stack run there?

Yes, for low-to-moderate private usage it is a sensible target.

The current stack is lightweight enough if you avoid waste:

- `web`: Next.js standalone runtime
- `api`: single-worker FastAPI/Uvicorn
- `postgres`: tuned for small shared memory
- `valkey`: capped cache for auth/rate-limit state
- `caddy`: reverse proxy + admin perimeter gate

What this box is good at:

- personal or small-team traffic
- admin usage with a few concurrent sessions
- scheduled refresh jobs at controlled intervals
- historical observability/reporting storage

What this box is not good at:

- heavy public traffic spikes
- multiple simultaneous backfills plus live browsing
- oversized provider refresh windows
- running builds repeatedly under active production load

## Recommended compose profile

Use the canonical compose stack directly:

```bash
docker compose up -d --build
```

## What the override does

`docker-compose.yml` now includes these small-host optimizations by default:

- Postgres memory tuned down to a small-host profile
- Valkey capped to `192 MB`
- API forced to `1` worker with bounded keep-alive / concurrency
- web runtime capped with `NODE_OPTIONS=--max-old-space-size=512`
- mobile navbar v2 enabled by default for better small-screen operation
- observability/evaluation retention defaults shortened to keep disk growth slower

## Practical operating advice

- Keep `SCHEDULER_ENABLED=false` until you have the rest of the stack stable.
- Prefer manual refreshes or long intervals over frequent polling loops.
- Keep `ODDS_API_IO_MAX_EVENTS_PER_REFRESH` conservative.
- Do not enable every provider unless you actually need them.
- Run heavy rebuilds or migrations during low-traffic windows.
- Keep backups rotated; SSD is fast, but local disk is still a single point of failure.

## Rough resource expectation

This is a practical, not benchmarked, expectation for steady state:

- Caddy: `~30-80 MB`
- web: `~180-450 MB`
- API: `~200-450 MB`
- Postgres: `~250-700 MB`
- Valkey: `~20-200 MB`

Typical steady-state total should stay comfortably below the machine limit, but bursty work can still push memory and CPU if you combine:

- refresh jobs
- rebuilds
- backups
- multiple admin pages with polling

## Best deployment posture for this hardware

Recommended defaults:

- one API worker
- one web container
- scheduler off by default
- no public DB/API ports
- Caddy as the only public entrypoint
- retention windows trimmed unless business needs require longer history

If usage grows, the first things to move off this machine should be:

1. Postgres
2. web build pipeline
3. heavy refresh/scheduler jobs
