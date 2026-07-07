# CURRENT_HANDOFF

Last updated: 2026-03-17

## Resumen ejecutivo
- El proyecto esta desplegado y sano en produccion con `api`, `web`, `refresh-worker`, `postgres`, `valkey` y `caddy`.
- La migracion `0013_refresh_job_worker_runtime` ya esta aplicada en produccion.
- El refresh admin ya no depende del proceso FastAPI ni de `app.state`; la coordinacion distribuida usa Valkey/Redis.
- El frontend ya no hace polling agresivo como camino principal para seguir jobs; usa SSE autenticado sobre `fetch`.
- El refresh ya distingue warnings tolerables de degradacion real mediante `refresh_health`; `partial` ya no significa simplemente "hubo warnings".
- `POST /api/v1/admin/refresh` sigue existiendo solo como compatibilidad legacy y esta gobernado por `ADMIN_SYNC_REFRESH_ENABLED`.
- `app/models.py` y `app/schemas.py` ya se trocearon en paquetes reales. `legacy.py` queda como shim de compatibilidad temporal.

## Arquitectura actual real
- Backend: FastAPI + SQLAlchemy 2 + Alembic + PostgreSQL en `apps/api`.
- Frontend: Next.js 14 + React Query + Auth.js en `apps/web`.
- Coordinacion operativa: Valkey/Redis para lock, heartbeat, canal de eventos y runtime distribuido de refresh jobs.
- Persistencia: PostgreSQL como fuente de verdad para historial y resultado de jobs (`refresh_jobs`) y para tablas de negocio.
- Orquestacion: Docker Compose con servicios `api`, `refresh-worker`, `web`, `postgres`, `valkey`, `caddy`.
- Runtime de background:
  - `api`: valida, crea jobs, expone consultas y SSE.
  - `refresh-worker`: ejecuta los refresh jobs y el scheduler.
- Base de datos:
  - runtime debe usar `DATABASE_URL_POOLED` cuando exista.
  - migraciones/Alembic deben usar `DATABASE_URL_DIRECT` cuando exista.

## Cambios completados en esta fase
- Runtime distribuido de refresh jobs:
  - se introdujo coordinador con backend `memory` y `redis`.
  - staging/prod deben usar `REFRESH_JOB_BACKEND=redis`.
  - estado efimero operativo sale del proceso API y pasa a Redis.
- Worker dedicado:
  - nuevo servicio `refresh-worker`.
  - el scheduler deja de vivir en la API para evitar doble ejecucion al escalar replicas.
- Seguimiento de jobs:
  - `POST /api/v1/admin/refresh-jobs`
  - `GET /api/v1/admin/refresh-jobs/{job_id}`
  - `GET /api/v1/admin/refresh-jobs/{job_id}/events`
  - el frontend usa el stream SSE para seguir el job y cerrar al terminar.
- Clasificacion de refresh:
  - `RefreshResponse` ahora expone `refresh_health`.
  - el estado final `partial` se decide por criticidad real (`competition_payload_degraded`, `mapping_coverage_low`, `provider_rate_limited`, `matches_present_but_no_odds`), no por cualquier warning.
- Drift/ops:
  - `drift-monitor` separa degradacion externa de cobertura baja real.
  - las razones nuevas permiten triage mas fino y aparecen en UI admin.
- Legacy sync refresh:
  - `POST /api/v1/admin/refresh` queda deprecado y con flag `ADMIN_SYNC_REFRESH_ENABLED`.
- Pooling de Neon:
  - runtime preparado para preferir `DATABASE_URL_POOLED`.
  - `DATABASE_URL_DIRECT` reservado para Alembic.
  - pools endurecidos para evitar agotar conexiones al subir workers.
- Modularizacion:
  - `app/models/` y `app/schemas/` ya contienen las definiciones reales por dominio.
  - `models/legacy.py` y `schemas/legacy.py` solo reexportan para compatibilidad.

## Estado real del despliegue
- Host actual: ThinkPad Debian con Docker Compose y Caddy.
- Dominio operativo: `mizzo.lol`.
- Estado validado tras despliegue:
  - `api`: `healthy`
  - `web`: `healthy`
  - `refresh-worker`: `up`
  - `postgres`: `healthy`
  - `valkey`: `healthy`
  - `caddy`: `up`
- El despliegue correcto requirio:
  - `git pull`
  - `docker compose build refresh-worker api`
  - `docker compose run --rm refresh-worker sh -lc 'alembic upgrade head'`
  - `docker compose up -d --build api refresh-worker web`

## Incidencia real resuelta en deploy
- Sintoma:
  - Alembic fallaba en produccion con `KeyError: '0012_postgres_admin_observability_indexes'`.
- Causa raiz:
  - `0013_refresh_job_worker_runtime.py` apuntaba a `down_revision='0012_postgres_admin_observability_indexes'`.
  - el `revision id` real de `0012_postgres_admin_observability_indexes.py` era `0012_admin_obs_indexes`.
- Resolucion:
  - se corrigio `0013` para revisar `0012_admin_obs_indexes`.
  - despues hubo que reconstruir imagenes antes de correr Alembic, porque el codigo va embebido dentro de la imagen Docker.
- Leccion operativa:
  - si el codigo cambia dentro de `apps/api`, no corras migraciones con una imagen vieja; primero rebuild.

## Endpoints, flags y env importantes
- Endpoints admin de refresh:
  - `POST /api/v1/admin/refresh-jobs`
  - `GET /api/v1/admin/refresh-jobs/{job_id}`
  - `GET /api/v1/admin/refresh-jobs/{job_id}/events`
  - `POST /api/v1/admin/refresh` solo para compatibilidad legacy
- Flags/env de runtime:
  - `REFRESH_JOB_BACKEND`
  - `ADMIN_SYNC_REFRESH_ENABLED`
  - `REDIS_URL`
  - `DATABASE_URL_POOLED`
  - `DATABASE_URL_DIRECT`
  - `DB_POOL_SIZE`
  - `DB_MAX_OVERFLOW`
  - `DB_POOL_TIMEOUT_SECONDS`
  - `DB_POOL_RECYCLE_SECONDS`
- Acceso admin:
  - `ADMIN_BOOTSTRAP_EMAILS`
  - `ADMIN_GATE_USERNAME`
  - `ADMIN_GATE_BCRYPT_HASH`
  - `ADMIN_AUTH_TOKEN_SECRET`
  - `NEXTAUTH_URL`
  - `ADMIN_SESSION_COOKIE_DOMAIN`

## Workflow operativo de admin y refresh
- Entrada admin:
  - primero entrar por `/admin-gate`.
  - Caddy pide credencial perimetral y reescribe a `/acceso`.
  - luego login web por email allowlisted + codigo.
  - desde sesion web autenticada se emite token corto para llamadas a `/api/v1/admin/*`.
- Reset del gate perimetral:
  - generar nuevo hash con `docker run --rm caddy:2 caddy hash-password --plaintext 'tu-pass'`.
  - en `.env`, escapar cada `$` del hash como `$$`.
  - reiniciar `caddy`.
- Lanzar un refresh:
  - desde UI admin o con `POST /api/v1/admin/refresh-jobs`.
  - seguirlo con SSE en `/events` o con consulta puntual del job.
- Resolver mapping de odds:
  - usar `/odds-mapping-debug` para persistir `TeamMap` con `source='odds-api'`.
  - priorizar issues con mas `occurrences` y `not_found_count`.
  - tras crear el mapping, relanzar refresh y revisar `refresh_health` + `drift-monitor`.
- Scope automatico:
  - `DEFAULT_COMPETITIONS` queda como default manual amplio.
  - `SCHEDULER_DEFAULT_COMPETITIONS` gobierna scheduler y `AUTO_REFRESH_ON_START`; el default actual recomendado es `PD,EPL`.
- Verificacion de ejecucion:
  - mirar logs de `refresh-worker` para confirmar que el trabajo lo ejecuta el worker y no la API.
  - si el refresh termina `partial`, mirar primero `refresh_health.critical_reasons` y luego `drift-monitor`.

## Riesgos y deuda pendiente priorizada
1. `models/legacy.py` y `schemas/legacy.py` siguen existiendo como shim; conviene retirarlos cuando ya no haya dependencias externas.
2. Falta dejar un rollback/redeploy realmente corto e idempotente en script host ya adoptado; hoy la guia esta clara pero la automatizacion no es la fuente de verdad.
3. Conviene seguir corrigiendo `team_mapping_miss` con alias o `TeamMap` persistentes basados en datos reales.
4. CI minima para tests focalizados sigue pendiente; hoy la validacion es mayormente manual/local.

## Siguientes fases recomendadas
1. Retirar el shim `legacy.py` cuando se confirme que no queda ningun import dependiente.
2. Corregir mapping de equipos repetidos con evidencia de produccion antes de tocar fuzzy matching global.
3. Dejar script o runbook de redeploy/rollback de produccion verdaderamente adoptado.
4. Considerar CI minima con backend focalizado + tests frontend criticos.

## Comandos de verificacion utiles
```bash
docker compose ps
docker compose logs --tail=100 api refresh-worker web
docker compose run --rm refresh-worker sh -lc 'alembic upgrade head'
docker compose exec api sh -lc 'echo "$ADMIN_BOOTSTRAP_EMAILS"'
docker compose config | grep ADMIN_GATE_BCRYPT_HASH
```

## Donde seguir leyendo
- Estado tecnico resumido: `md/codex/PROJECT_STATE.md`
- Roadmap y deuda operativa: `md/codex/STABILIZATION_PLAN.md`
- Historial detallado de sesiones: `md/codex/WORKLOG.md`
- Guia de despliegue publico: `guides/HOSTING_THINKPAD_PUBLICO.md`
- Resumen operativo del repo: `README.md`
