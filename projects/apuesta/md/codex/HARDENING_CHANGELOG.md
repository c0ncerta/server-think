# HARDENING_CHANGELOG

Changelog consolidado del Plan de Hardening Integral.
Cada fase cierra puntos sueltos de integridad de datos, tipos y operabilidad.

## Fase 1: Constraints criticos de integridad en BD (2026-03-11)

**Migracion:** `0007_integrity_constraints.py`

- `UserBet`: UniqueConstraint `(confirmation_id, match_id, market, selection)` — previene duplicados por doble-click.
- `UserBet.market`: CHECK constraint contra valores conocidos (`OU_1_5|OU_2_5|OU_3_5|MATCH_RESULT|BTTS`).
- `UserBet.selection`: CHECK constraint contra valores conocidos (`OVER|UNDER|HOME|DRAW|AWAY|YES|NO`).
- `OddsManual`: UniqueConstraint `(match_id, bookmaker, market_key, selection, line)` — previene entradas duplicadas. Router actualizado a upsert (ON CONFLICT DO UPDATE).
- `RefreshJob.status`: CHECK constraint contra valores validos (`queued|running|succeeded|partial|failed`).
- `SportmonksFixtureRaw`: Reemplazado unique constraint roto `(provider_fixture_id, payload_hash)` con partial unique indexes que manejan NULLs correctamente. Actualizado `ingest_service.py` para usar `index_elements` en lugar de constraint name en el upsert.
- `Bankroll`: CHECK constraint `id = 1` para forzar singleton.

**Archivos:** `models.py`, `0007_integrity_constraints.py`, `manual_odds.py`, `ingest_service.py`

---

## Fase 2: Relaciones ORM y back-references (2026-03-11)

**Migracion:** `0008_unify_selection_enum.py`

- `Match` -> `OddsSnapshot`, `OddsManual`, `UserBet`: bidireccional con `back_populates`.
- `SportmonksFixtureRaw` -> `SportmonksMetricSnapshot`: bidireccional con `back_populates`.
- Unificado enum Selection: `OddsManual` ahora usa `selectiontype` (mismo que `OddsSnapshot`). Eliminado `selectionmanualtype` redundante via migracion.

**Archivos:** `models.py`, `0008_unify_selection_enum.py`

---

## Fase 3: Sincronizacion de tipos frontend-backend (2026-03-11)

- `MarketKey` (shared types): eliminados valores fantasma `OU_0_5`, `OU_4_5`, `DOUBLE_CHANCE`, `WIN_TO_NIL` que no existen en el backend. Se mantienen como display labels en `format.ts`.
- `Selection` (shared types): eliminados `HOME_DRAW`, `DRAW_AWAY`, `HOME_AWAY` (corresponden a DOUBLE_CHANCE no implementado).
- `ProviderStatus`: movido de definicion local en `api.ts` a `packages/shared/types.ts`.
- `AppConfigResponse`: nuevo tipo compartido para endpoint de config.
- `constants.ts`: `MARKETS` array reducido a 5 mercados activos. `ALL_DISPLAY_MARKETS` exportado para labels que incluyen futuros.
- `openapi-typescript` instalado como devDependency. Script `generate:types` en `package.json` para generacion automatica desde OpenAPI.

**Archivos:** `types.ts`, `api.ts`, `constants.ts`, `package.json`

---

## Fase 4: Autenticacion admin en frontend (2026-03-13)

- `Auth.js` con login por codigo email en `/acceso`.
- `middleware` protege `ajustes`, `manual odds` y paginas admin.
- `apiFetch` pide un token corto firmado por Next y lo usa como `Authorization: Bearer ...` para `/api/v1/admin/*` y `/api/v1/manual-odds`.
- `NEXT_PUBLIC_ADMIN_API_KEY` deja de formar parte del flujo normal.

**Archivos:** `api.ts`, `middleware.ts`, `lib/auth.ts`, `.env.example`, `docker-compose.yml`

---

## Fase 5: Error handling robusto en frontend (2026-03-11)

- `ApiError`: nueva clase con `status`, `detail`, propiedad `isTransient` para retry.
- `apiFetch`: timeout con `AbortController` (30s GET, 120s POST). Parseo estructurado del body de error de FastAPI (`{"detail": "..."}`).
- React Query: retry con `shouldRetry` (max 2 intentos, solo errores transitorios 5xx/429). `retryDelay` exponencial.
- `QueryError`: componente reutilizable para errores de query.
- Paginas `calendar`, `match-analysis`, `odds-manual`: migradas a usar `QueryError`.

**Archivos:** `api.ts`, `providers.tsx`, `QueryError.tsx`, `calendar/page.tsx`, `match-analysis/page.tsx`, `odds-manual/page.tsx`

---

## Fase 6: Cleanup y bugs latentes (2026-03-11)

**Migracion:** `0009_cleanup_constraints.py`

- Scheduler routes: corregido doble `/admin` — ahora `/api/v1/admin/scheduler-status` (era `/api/v1/admin/admin/scheduler-status`).
- `UserBet.create`: validacion de `kickoff_utc` contra el Match referenciado (tolerancia 60s).
- `Team.aliases`: CHECK constraint `jsonb_typeof(aliases) = 'array'` en BD.
- Seed completo: `seed_demo.py` ahora hace TRUNCATE de todas las tablas incluyendo `user_bets`, `evaluation_reports`, `ingest_diagnostics_runs`, `sportmonks_*`, `refresh_jobs`.
- Config endpoint: `GET /api/v1/config` expone `manual_odds_enabled` y `experimental_markets_enabled`.
- Odds manual toggle en frontend: la pagina `/odds-manual` consulta el config endpoint y muestra estado desactivado si `MANUAL_ODDS_ENABLED=false`.
- `UserBet.home_team/away_team`: decision de mantener como texto denormalizado (cambiar a FK romperia el flujo de bet-slip).

**Archivos:** `admin.py`, `user_bets.py`, `models.py`, `seed_demo.py`, `config.py`, `main.py`, `odds-manual/page.tsx`, `api.ts`, `types.ts`, `0009_cleanup_constraints.py`
