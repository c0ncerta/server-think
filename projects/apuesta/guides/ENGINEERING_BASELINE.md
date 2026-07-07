# Engineering Baseline

This baseline defines the current engineering contract for `apuesta`: one canonical local workflow, one CI workflow, one shared API/UI contract, and explicit ownership boundaries between router, service, and data access.

## Canonical commands

Run the full quality gate locally:

```bash
make verify
```

Individual checks:

```bash
make check-repo-hygiene
make test-api
make test-web
make build-web
make generate-types
```

CI entrypoints:

- `.github/workflows/ci.yml`
- `scripts/ci/check_repo_hygiene.sh`
- `scripts/ci/run_api_tests.sh`
- `scripts/ci/run_web_checks.sh`

## Definition of done

A change is considered ready when:

- repo hygiene passes
- API tests pass
- web tests pass when frontend or shared contract is touched
- `next build` passes when frontend or shared contract is touched
- shared types are regenerated if FastAPI schemas/routes changed
- new admin/API behavior returns the normalized error contract
- docs are updated when the canonical workflow or runtime contract changed

## Repo hygiene rules

The repo must never track generated or local-only artifacts such as:

- `.next/`
- `node_modules/`
- `venv/` or `.venv/`
- `__pycache__/`
- `.pytest_cache/`
- `.DS_Store`

CI enforces this with `scripts/ci/check_repo_hygiene.sh`.

## API contract baseline

Critical FastAPI routes expose a normalized error shape:

```json
{
  "detail": "Human-readable message",
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Human-readable message",
    "details": []
  }
}
```

Compatibility notes:

- `detail` remains present for existing clients.
- new clients should prefer `error.message` and `error.code`.
- admin/auth/observability routes must document error responses in OpenAPI whenever they return operational `4xx` or `5xx` states.

### Current admin contract highlights

- private backend routes live under `/api/v1/admin/*`
- web access goes through Auth.js session plus short-lived signed admin token
- admin scheduler and refresh-job runtime return explicit typed responses
- observability and evaluation routes are treated as contract-sensitive because the admin UI consumes them directly

## Shared type generation

OpenAPI-derived TypeScript types are generated from the backend contract:

```bash
make generate-types
```

Current source of truth:

- FastAPI schemas and route signatures in `apps/api`
- shared TS types in `packages/shared`
- frontend consumers in `apps/web`

Rule:

- when backend payloads or error contracts change, regenerate types before merging

## Backend layering baseline

Current expected responsibility split:

- routers: HTTP-only concerns, input validation, status-code translation, dependency injection
- services: business logic, orchestration, response assembly, domain-specific queries
- models: persistence schema and index definitions
- migrations: physical database changes required by models/query patterns

### Domains already moved out of `admin.py`

- evaluation reports
- ingest diagnostics
- admin allowlist
- scheduler/runtime access
- refresh job mapping/summary
- odds-mapping debug
- drift and observability scoring helpers

Rule:

- avoid adding new domain logic back into routers when the behavior can live in a service

## Database baseline

Recent baseline optimizations now assumed by the codebase:

- partial index for active `refresh_jobs`
- signature index for `evaluation_reports` historical lookup/dedup
- consolidated aggregate query for `refresh_jobs` drift summary

Rule:

- only add new indexes when they map to real query shapes in code or measured plans

## Small-host deployment baseline

The repo now supports a reduced-footprint deployment profile for modest self-hosted hardware.

Current assumptions:

- Next.js runs in `standalone` mode for smaller runtime footprint
- the API runtime should stay on a single worker unless measured traffic proves otherwise
- `docker-compose.smallhost.yml` is the canonical override for constrained servers

Rule:

- if deployment/runtime defaults change, update `guides/SMALL_SERVER_DEPLOYMENT.md` and `.env.example` in the same change

## Frontend baseline

Reusable UI components should expose semantic variants and keep raw visual decisions out of page files.

Current baseline components:

- `Button`
- `Card`
- `Input`
- `Select`
- `Modal`
- `AdminPageHeader`
- `AdminInlineNotice`
- `AdminSummaryCard`

Rules:

- prefer semantic variants like `primary`, `secondary`, `ghost`, `danger`
- keep labels, hints, errors, and loading states inside shared UI primitives
- keep page-level styling focused on composition, not control internals
- admin pages should use shared admin framing before adding route-specific chrome

### Frontend product framing

The operator-facing frontend now assumes that high-level pages should guide prioritization, not just display data.

Current route-level expectations:

- `dashboard` should surface a prioritized focus queue before raw detail sections
- `AlertsBanner` should rank alerts by urgency/value, not just list them chronologically
- `calendar` should expose monthly summary plus selected-day pulse
- `bet-slip` should frame each tab as a distinct operating mode: preparation, live exposure, review

Rules:

- when changing these surfaces, preserve a clear "what matters now" layer near the top of the page
- prefer small reusable framing blocks over duplicating new hero/summary patterns ad hoc
- when adding new operational states, cover at least loading, empty, and one high-signal populated case in web tests

## Frontend test baseline

Critical route coverage now includes dedicated web tests for:

- `ajustes`
- `odds-manual`
- `odds-mapping-debug`
- `dashboard`
- `calendar`
- `bet-slip`
- `AlertsBanner`

Rule:

- if a change alters route-level framing, prioritization, or alert ranking behavior, update or extend the corresponding web tests before merging

## Current verification snapshot

At the time of this baseline update:

- API test suite: green
- web test suite: green
- `next build`: green

This file should be updated when those guarantees materially change.
