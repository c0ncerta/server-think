# AGENTS.md

## Project identity
Apuesta Pro is an existing football value-betting platform. It is not a greenfield project. Respect the current architecture and extend it carefully.

## Main objective
Improve the existing system in small safe phases to increase:
- usability,
- data quality,
- decision quality,
- evaluation quality,
without introducing paid APIs or unstable large redesigns.

## Hard constraints
- Phase 1 is already done. Do not redo it.
- Start from Phase 2 unless the user explicitly says otherwise.
- No new paid APIs.
- Current real data sources are:
  - football-data.org
  - odds-api.io
  - manual odds entry
  - scraping for supporting football stats
- Manual odds must keep priority over API odds.
- Graceful degradation matters more than theoretical elegance.
- Do not break existing endpoints or UI flows unless absolutely required.
- Work in phases with stable checkpoints.

## Existing architecture to preserve
- Backend: FastAPI
- Frontend: Next.js 14
- DB: PostgreSQL
- Orchestration: Docker Compose
- Pattern: Provider -> Service -> DB
- Existing model: independent bivariate Poisson with rolling xG
- Existing markets: OU 1.5 / 2.5 / 3.5, 1X2, BTTS

## Known implementation realities
- odds-api.io free tier is rate-limited.
- football-data.org free tier is limited.
- team mapping across sources may fail.
- scraping is a first-class part of the system, not a temporary hack.
- corners/cards may be interesting, but should be treated as experimental unless the data path is clearly robust.

## Phase policy
### Phase 2
Focus on fair odds, repricing, mispricing detection, data-quality-aware filtering, and minimal UI/API exposure of the new signals.

### Phase 3
Focus on provider hardening, scraping robustness, mapping diagnostics, and better feature quality using existing accessible data.

### Phase 4
Focus on backtesting, calibration, CLV-style evaluation and configurable thresholds.

### Phase 5
Only prepare extensibility for corners/cards or thin experimental support. Do not overbuild.

## Required workflow
For every task:
1. Inspect the repository first.
2. Summarize the relevant current architecture briefly.
3. Identify exact files to change before editing.
4. Make the smallest useful change that completes the current phase.
5. Run tests or validation commands.
6. Report what changed, what passed, what failed, and what remains.
7. Register the task closure in `md/codex/WORKLOG.md` using the mandatory documentation format.

## Mandatory Markdown closure
At the end of every task, add one entry in `md/codex/WORKLOG.md` that explicitly includes:
- objective and scope of the task,
- fixes applied,
- what was added,
- what was removed or replaced,
- why each relevant change was made,
- validation commands and outcomes,
- pending risks or follow-up actions.

If no code changes are made, still document the analysis outcome and why no change was applied.

## Editing rules
- Prefer modifying existing modules over adding new parallel abstractions.
- Reuse existing settings, schemas, services and UI patterns.
- Do not invent fields or endpoints without checking current code.
- If a schema or DB change is needed, add a proper migration.
- If UI changes are needed, keep them minimal and readable.
- Avoid noisy dashboards full of low-value metrics.

## Quality bar
Any implementation should improve practical betting workflow, not just add theory.
Prioritize:
1. cleaner fair pricing,
2. better filtering of noisy edges,
3. better trust signals for each bet,
4. measurability through backtests and CLV-style evaluation,
5. resilience to bad or missing source data.

## Output expectations
When asked to implement:
- be concise,
- show touched files,
- show commands run,
- show validation results,
- stop at a stable checkpoint if context or budget runs low.

## Avoid
- giant rewrites,
- speculative infrastructure,
- fake support for markets with weak data,
- introducing dependencies that increase cost without clear need,
- moving to a new architecture for aesthetic reasons.
