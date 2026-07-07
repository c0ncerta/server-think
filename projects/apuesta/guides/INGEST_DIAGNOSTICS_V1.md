# INGEST DIAGNOSTICS V1

This document defines the stable diagnostics contract returned by:

- `POST /api/v1/admin/refresh`
- `GET /api/v1/admin/ingest-diagnostics-runs`
- `GET /api/v1/admin/ingest-diagnostics-runs/{run_id}`

## Versioning

- `diagnostics_version`: `"v1"`
- `diagnostics_summary`: stable key-value metrics for operational monitoring.
- `diagnostics`: raw per-source metrics (can include dynamic keys such as `__market` / `__bookmaker`).

The stable contract for dashboards is `diagnostics_summary` under `diagnostics_version=v1`.

## Persistence (optional per refresh)

`POST /api/v1/admin/refresh` accepts:

- `persist_diagnostics` (boolean, default `false`)

When enabled, the response includes:

- `diagnostics_run_id`: persisted run identifier

Persisted history can be queried with:

- `GET /api/v1/admin/ingest-diagnostics-runs?limit=20&diagnostics_version=v1`
- `GET /api/v1/admin/ingest-diagnostics-runs/{run_id}`
- `POST /api/v1/admin/ingest-diagnostics-runs/purge`

`POST /api/v1/admin/ingest-diagnostics-runs/purge` query params:

- `retention_days` (default from settings: `INGEST_DIAGNOSTICS_RETENTION_DAYS`, current default `30`)
- `diagnostics_version` (optional filter, e.g. `v1`)
- `dry_run` (default `true`)

## Catalog metadata API

Stable catalog metadata for client integrations is available at:

- `GET /api/v1/admin/ingest-diagnostics-catalog`
- Optional query parameter: `diagnostics_version=v1`

Response includes:

- `diagnostics_version`
- `stable_summary_keys`: key + label + description for each stable metric in `diagnostics_summary`
- `raw_dynamic_key_patterns`: documented dynamic-key templates that can appear under raw `diagnostics`

## Operational baseline (retention job)

CLI helper to run retention purge periodically:

- `python -m scripts.purge_ingest_diagnostics_runs --retention-days 30 --dry-run`
- `python -m scripts.purge_ingest_diagnostics_runs --retention-days 30`

Example cron (daily at 03:30 local server time):

- `30 3 * * * cd /path/to/apps/api && /path/to/venv/bin/python -m scripts.purge_ingest_diagnostics_runs --retention-days 30`

## Stable Summary Keys (`diagnostics_summary`)

- `football_matches_upserted`: football-data matches inserted/updated in current run.
- `football_matches_missing_team_names`: football-data rows discarded due to missing team names.
- `odds_events_received`: odds-api events fetched.
- `odds_events_in_scope`: events considered after competition filtering.
- `odds_events_matched`: events linked to a scheduled match.
- `odds_team_mapping_not_found`: mapping failures where no candidate team was found.
- `odds_team_mapping_ambiguous`: mapping failures where multiple team candidates were possible.
- `odds_snapshots_inserted`: odds snapshots inserted in DB.
- `odds_discard_total`: total semantic discards in odds ingestion.
- `odds_discard_mapping_failure`: discard due to team mapping failure.
- `odds_discard_match_link_missing`: discard due to missing scheduled match link.
- `odds_discard_no_odds_payload`: discard due to empty/unavailable odds payload.
- `odds_discard_no_requested_market_lines`: discard due to payload without requested market lines.
- `odds_rate_limited_runs`: refresh runs impacted by odds API rate limiting.
- `odds_markets_with_payload`: distinct markets present in provider payload.
- `odds_markets_inserted`: distinct markets with at least one inserted line.
- `odds_bookmakers_with_payload`: distinct bookmakers present in provider payload.
- `odds_bookmakers_inserted`: distinct bookmakers with inserted lines.
- `understat_rows_received`: understat rows fetched.
- `understat_rows_applied`: understat rows applied to matches.
- `sportmonks_rows_received`: sportmonks rows fetched.
- `sportmonks_rows_applied`: sportmonks rows applied to matches.
- `sportmonks_raw_rows_upserted`: sportmonks raw staging rows inserted/updated.
- `sportmonks_metric_rows_upserted`: sportmonks normalized metric rows inserted/updated.

## Raw Diagnostics (`diagnostics`)

Raw diagnostics are grouped by source:

- `football-data.org`
- `odds-api.io`
- `understat`
- `sportmonks`

Raw diagnostics can contain additional dynamic keys for deeper troubleshooting, for example:

- `events_with_market__ou_2_5`
- `events_inserted_market__match_result`
- `odds_snapshots_inserted_bookmaker__stake`

These keys are intentionally kept in `diagnostics` and are not part of the stable summary contract.
