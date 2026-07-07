# PROJECT_STATE

Last updated: 2026-03-17

## Arquitectura actual
- Monorepo:
  - `apps/api`: FastAPI + SQLAlchemy 2 + Alembic
  - `apps/web`: Next.js 14 + React Query + Auth.js
  - `packages/shared`: tipos TS compartidos
- Persistencia:
  - PostgreSQL como fuente de verdad para negocio, observabilidad y `refresh_jobs`
  - Valkey/Redis para estado efimero de coordinacion de jobs
- Orquestacion:
  - Docker Compose con `api`, `refresh-worker`, `web`, `postgres`, `valkey`, `caddy`
- Patron principal:
  - Provider -> Service -> DB

## Estado operativo real del refresh
- El refresh admin moderno es asincrono y distribuido.
- Endpoints activos:
  - `POST /api/v1/admin/refresh-jobs`
  - `GET /api/v1/admin/refresh-jobs/{job_id}`
  - `GET /api/v1/admin/refresh-jobs/{job_id}/events`
- Persistencia:
  - tabla `refresh_jobs` en PostgreSQL
  - columnas operativas adicionales: `worker_id`, `heartbeat_at`
- Coordinacion:
  - lock distribuido en Redis
  - heartbeat en Redis/Postgres
  - eventos de job por Pub/Sub
- Ejecucion:
  - la API crea y consulta jobs
  - `refresh-worker` ejecuta jobs y scheduler
- Compatibilidad:
  - `POST /api/v1/admin/refresh` sigue vivo como legacy, marcado como deprecated y controlado por `ADMIN_SYNC_REFRESH_ENABLED`
- Clasificacion de resultado:
  - `RefreshResponse` incluye `refresh_health`
  - `partial` solo se usa cuando hay degradacion operativa real
  - warnings tolerables pueden seguir acabando en `succeeded`

## Cambios estructurales recientes
- Polling frontend:
  - ya no es el mecanismo principal para seguir un refresh
  - el frontend usa SSE autenticado via `fetch` para escuchar el job
- Runtime de jobs:
  - ya no depende de `request.app.state` como fuente de verdad operativa
  - staging/prod deben usar `REFRESH_JOB_BACKEND=redis`
- Scheduler:
  - ya no debe vivir acoplado al proceso API en produccion
  - el worker dedicado es el runtime previsto
- Pooling de base de datos:
  - runtime preparado para `DATABASE_URL_POOLED`
  - Alembic preparado para `DATABASE_URL_DIRECT`
  - limites de pool endurecidos para no agotar Neon al multiplicar workers
- Modularizacion:
  - `app/models.py` y `app/schemas.py` fueron sustituidos por paquetes reales
  - `app/models/legacy.py` y `app/schemas/legacy.py` quedan como shim de compatibilidad

## Superficie funcional relevante
- Publico:
  - `/dashboard`
  - `/calendar`
  - `/match-analysis`
  - `/bet-slip`
- Admin/privado:
  - `/ajustes`
  - `/ingest-observability`
  - `/evaluation-reports`
  - `/pipeline-verification`
  - `/odds-mapping-debug`
  - `/odds-manual`
- Observabilidad admin:
  - `ops-gate`
  - `drift-monitor`
  - `ingest-diagnostics-runs`
  - `evaluation-reports`
  - `market-catalog`
  - `drift-monitor` ahora expone señales mas finas:
    - `competition_payload_degraded`
    - `mapping_coverage_low`
    - `provider_rate_limited`
    - `matches_present_but_no_odds`

## Proveedores de datos activos
- `football-data.org` para calendario/resultados
- `odds-api.io` como proveedor principal de cuotas
- `the-odds-api.com` como fallback opcional
- `understat` para xG historico en LaLiga
- `Sportmonks` como fuente opcional ampliada para xG e ingesta historica
- entrada manual de odds desde UI/endpoint admin

## Acceso admin real
- Entrada recomendada:
  - `/admin-gate`
- Primera barrera:
  - gate perimetral de Caddy (`ADMIN_GATE_USERNAME` + `ADMIN_GATE_BCRYPT_HASH`)
- Segunda barrera:
  - login web por email allowlisted + codigo en `/acceso`
- Autorizacion backend:
  - token corto firmado emitido por la web autenticada
- `ADMIN_API_KEY` ya no es el camino operativo normal

## Produccion validada a fecha 2026-03-17
- Host ThinkPad con dominio `mizzo.lol`
- Servicios sanos tras despliegue:
  - `api` healthy
  - `web` healthy
  - `refresh-worker` up
  - `postgres` healthy
  - `valkey` healthy
  - `caddy` up
- Migracion aplicada:
  - `0013_refresh_job_worker_runtime`
  - `0014_user_bets_ou_markets`

## Riesgos y deuda viva
- `legacy.py` sigue como shim y conviene retirarlo cuando deje de aportar compatibilidad
- falta seguir corrigiendo mapping de equipos frecuentes con datos reales de produccion
- falta un runbook corto de rollback/redeploy
- la validacion principal sigue siendo manual/local; CI minima sigue pendiente

## Fuente de continuidad recomendada
- Punto de entrada para nueva cuenta/Codex:
  - `md/codex/CURRENT_HANDOFF.md`
