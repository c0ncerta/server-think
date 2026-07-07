# Sportmonks xG Integration (Optional Layer)

This guide documents the optional Sportmonks xG enrichment added to the ingest pipeline.

## Goal

Add Sportmonks xG as an **additional** data source without replacing existing providers:

- `football-data.org` remains the source of truth for matches/results.
- `understat` remains available for `PD` if enabled.
- `sportmonks` can enrich xG for configured competitions.

## Activation

Set these env vars in `.env`:

```bash
SPORTMONKS_ENABLED=true
SPORTMONKS_XG_ENABLED=true
SPORTMONKS_API_TOKEN=your-token
```

Recommended optional config:

```bash
SPORTMONKS_XG_OVERWRITE=false
SPORTMONKS_XG_COMPETITIONS=PD,CL,EL
SPORTMONKS_INCREMENTAL_LOOKBACK_DAYS=21
SPORTMONKS_LEAGUE_FILTER_KEY=fixtureLeagues
SPORTMONKS_LEAGUE_ID_PD=564
SPORTMONKS_LEAGUE_ID_CL=2
SPORTMONKS_LEAGUE_ID_EL=5
```

`SPORTMONKS_LEAGUE_ID_*` is now effectively required for this project profile: if a configured competition has no
league ID, ingestion is skipped with a warning (`code=league_id_missing`) to avoid pulling unrelated leagues.
For Sportmonks v3 fixtures endpoints the request is sent as `filters=fixtureLeagues:<league_id>`. The provider keeps
accepting the legacy `SPORTMONKS_LEAGUE_FILTER_KEY=leagues` value for backwards compatibility, but `fixtureLeagues`
is the recommended setting.

## Runtime Behavior

Sportmonks enrichment runs inside `refresh_matches()` when:

1. Provider is enabled (`SPORTMONKS_ENABLED=true` and `SPORTMONKS_XG_ENABLED=true`).
2. Current competition is included in `SPORTMONKS_XG_COMPETITIONS`.

Details:

- Fetch window is season-based (Jul -> Jul) split in 100-day chunks.
- Runtime refresh now uses incremental fetch by default:
  - takes the latest staged kickoff for `(competition, season)`,
  - re-fetches from `latest_kickoff - SPORTMONKS_INCREMENTAL_LOOKBACK_DAYS`,
  - to keep data fresh without re-pulling the full season every time.
- Fixtures are requested with pagination handling.
- Team names are matched against canonical internal team names (exact/fuzzy).
- Match linking uses `(home_team, away_team, kickoff_date ±1 day)`.
- If `SPORTMONKS_XG_OVERWRITE=false`, rows are skipped when match already has both xG values.

For historical backfill (multiple seasons), use admin endpoint:

```bash
POST /api/v1/admin/sportmonks-backfill
```

Payload supports:
- `competitions[]`
- `season_from`, `season_to`
- `incremental` (`true/false`)
- `lookback_days`
- `overwrite_existing`

## Staging Persistence (for future markets)

During Sportmonks refresh, data is also persisted into staging tables:

- `sportmonks_fixture_raw`: raw fixture payload snapshot (+ basic match context, xG, payload hash).
- `sportmonks_metric_snapshots`: normalized metric rows (`metric_key`, `side`, `period_key`, `metric_value`, etc.).
  - Includes xG metrics and additional numeric fixture statistics when available (`statistics/scores/stats` relations),
    normalized into stable snake_case keys (for example `shots_on_target`).

This layer is additive and does not alter current pricing/picks logic. It exists to support future market expansion
(corners/cards/first-half/player-derived flows) without redesigning the core tables.

## Diagnostics

Raw source key:

- `sportmonks`

Stable summary keys:

- `sportmonks_rows_received`
- `sportmonks_rows_applied`
- `sportmonks_raw_rows_upserted`
- `sportmonks_metric_rows_upserted`
- `sportmonks_rows_without_xg`

Additional raw troubleshooting keys include:

- `finished_matches_in_db`
- `team_match_exact`
- `team_match_fuzzy`
- `team_not_found`
- `team_ambiguous`
- `match_not_found`
- `rows_skipped_no_change`
- `rows_skipped_existing`

## Notes

- Sportmonks support is additive and does not remove existing Understat flow.
- If Sportmonks request/parsing fails, refresh continues with warning traces.
