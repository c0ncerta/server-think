# WORKLOG

## Plantilla obligatoria (cierre de tarea)

Usar este formato al cerrar cada tarea:

## YYYY-MM-DD — Titulo corto de la tarea
- Objetivo de la sesion:
- Scope de trabajo:

- Fixes aplicados:
- Que se ha anadido:
- Que se ha quitado o reemplazado:
- Motivo de los cambios (por que):

- Archivos tocados:
- Validacion ejecutada y resultado:
- Riesgos pendientes / siguientes pasos:

## 2026-03-12 — Estandar de documentacion de cierre por tarea
- Objetivo de la sesion:
- Forzar un registro consistente en Markdown al final de cada tarea para mejorar trazabilidad.
- Scope de trabajo:
- Documentacion operativa del repositorio (sin cambios de logica de negocio).

- Fixes aplicados:
- Se incorporo una regla formal de cierre documental en `md/codex/AGENTS.md`.
- Se anadio una plantilla de cierre reutilizable en `md/codex/WORKLOG.md`.

- Que se ha anadido:
- Seccion `Mandatory Markdown closure` en `md/codex/AGENTS.md`.
- Paso 7 en el workflow para registrar siempre el cierre en `WORKLOG.md`.
- Plantilla obligatoria de entrada en `md/codex/WORKLOG.md`.

- Que se ha quitado o reemplazado:
- No se han eliminado archivos.
- El workflow previo de 6 pasos se reemplaza por version de 7 pasos para incluir registro documental.

- Motivo de los cambios (por que):
- Estandarizar como se documentan fixes, altas, bajas y razones tecnicas.
- Reducir ambiguedad entre tareas y facilitar auditoria de cambios.

- Archivos tocados:
- `md/codex/AGENTS.md`
- `md/codex/WORKLOG.md`

- Validacion ejecutada y resultado:
- Revision manual de formato y consistencia del contenido: OK.

- Riesgos pendientes / siguientes pasos:
- Mantener disciplina de uso en cada cierre de tarea para que el historial no se degrade.

## 2026-03-12 — Estabilización de filtro real + trazabilidad Docker/env

- Objetivo de la sesión:
- Mantener la estrategia de filtro menos estricta (uso real) pero dejarla explícita, configurable y consistente entre local/Docker/tests/docs.

- Cambios aplicados:
- Filtro compuesto configurable por entorno:
  - `FILTER_MIN_MAPPING_CONFIDENCE` (default `0.10`)
  - `FILTER_MIN_SOURCE_COMPLETENESS` (default `0.15`)
  - `FILTER_REJECT_STALE_SINGLE_BOOK` (default `false`)
  - `match-analysis-v2` pasa estos knobs de `settings` a `evaluate_filter`.
- `evaluate_filter`:
  - mantiene lógica de `risk_flag` para `stale + single-book` por defecto.
  - permite hard reject opcional cuando `reject_stale_single_book=true`.
  - defaults alineados con entorno actual (`min_data_quality=0.15`, `stale_hours=12.0`).
- Propagación runtime:
  - `.env` y `.env.example` actualizados con nuevos knobs.
  - `docker-compose.yml` exporta nuevas variables en `api.environment`.
- Limpieza de consistencia:
  - `admin.py` corrige texto operativo `PD/CL/EL` -> `PD/CL`.
  - `README.md` alineado con competiciones activas (sin `EL`) y comandos de refresh/diagnóstico.
  - `README.md` añade comando de verificación de variables dentro del contenedor.
  - `apps/web/lib/format.ts` elimina color legacy de `EL`.

- Verificación:
- Suite backend en verde tras alinear tests del filtro con política actual (menos estricta por defecto y estricta opcional).
- Verificación Docker/env de variables nuevas dentro del contenedor API.

## 2026-03-11 — Fix error 500 al arrancar + correccion boton Refresh

- Objetivo de la sesion:
- Resolver error 500 que impedia el uso de la API (servidor bloqueado en startup) y corregir inconsistencias del boton de Refresh del frontend.

- Cambios aplicados:

- Fix startup blocking (`apps/api/app/main.py`):
  - `_startup_refresh()` se ejecutaba de forma sincrona dentro del `lifespan` de FastAPI, bloqueando el servidor hasta que terminaran las llamadas a football-data.org y odds-api.io (minutos).
  - Ahora se lanza en un `threading.Thread(daemon=True)`, permitiendo que el servidor arranque inmediatamente y los datos se refresquen en background.
  - Todas las peticiones HTTP devolvian 500 porque Uvicorn nunca llegaba a `Application startup complete`.

- Fix boton Refresh (`apps/web/components/AppShell.tsx`):
  - `competitions` estaba hardcoded a `["PD"]` — faltaba Champions League (`"CL"`).
  - `markets` solo tenia 5 mercados — faltaban `OU_0_5` y `OU_4_5` que se anadieron al backend.
  - Texto del modal de confirmacion actualizado para reflejar ambas competiciones.
  - Badge de CL anadido al modal.

- Fix tipos compartidos (`packages/shared/types.ts`):
  - `MarketKey` no incluia `OU_0_5` ni `OU_4_5`, lo que impedia compilar el frontend.

- Fix constantes frontend (`apps/web/lib/constants.ts`):
  - `MARKETS` actualizado con los 7 mercados completos.
  - `ALL_DISPLAY_MARKETS` limpiado para evitar duplicados.

- Resultado:
  - API arranca en <2s (vs minutos bloqueada antes).
  - Boton Refresh envia las 2 competiciones y los 7 mercados.
  - Build Docker exitoso sin errores de tipos.

## 2026-03-11 — Separacion de ciclos de refresh (partidos vs odds)

- Objetivo de la sesion:
- Maximizar la cobertura de odds dentro de los limites del free tier separando el refresh de partidos (lento, usa football-data.org) del refresh de odds (rapido, usa odds-api.io).

- Cambios aplicados:

- Scheduler con ciclos independientes:
  - `RefreshScheduler` refactorizado de 1 thread a 2 threads daemon independientes.
  - Thread `refresh-matches`: ejecuta solo `refresh_matches` cada 6h (`SCHEDULER_INTERVAL_MINUTES=360`).
  - Thread `refresh-odds`: ejecuta solo `refresh_odds_stake` cada 30min (`SCHEDULER_ODDS_INTERVAL_MINUTES=30`).
  - `status` ahora expone estado separado por ciclo (`matches` y `odds` sub-dicts).
  - Motivo: los partidos cambian poco (1x/dia suficiente), las odds cambian constantemente. Antes ambos estaban atados al mismo intervalo de 2h.

- Settings actualizados:
  - `AUTO_REFRESH_ON_START`: false -> true (datos inmediatos al arrancar Docker).
  - `SCHEDULER_INTERVAL_MINUTES`: 120 -> 360 (ahora solo controla partidos).
  - Nuevo: `SCHEDULER_ODDS_INTERVAL_MINUTES: int = 30`.

- Propagacion:
  - `.env.example` y `docker-compose.yml` actualizados con las nuevas variables.

## 2026-03-11 — Correcciones Frontend y Pipeline de Datos

- Objetivo de la sesion:
- Resolver problemas funcionales del frontend (dashboard sin actualizar, partidos solapados) y desbloquear el pipeline de odds que rechazaba todas las oportunidades.

- Cambios aplicados:

- Fase 1 — Eliminacion de Europa League:
  - Eliminado `EL` de `CompetitionCode` en shared types, backend schemas, settings, y constantes frontend.
  - Eliminadas queries `calEL`/`anEL` del dashboard y AlertsBanner.
  - Eliminado de providers (the_odds_api, sportmonks), ingest_service, admin router, .env.example, docker-compose.yml, seed_demo.py y tests.
  - Motivo: EL no aporta datos utiles y consumia cuota del cap de eventos.

- Fase 2 — Desbloqueo del pipeline de odds:
  - `ODDS_API_IO_MAX_EVENTS_PER_REFRESH`: 15 -> 50 (cuello de botella principal).
  - `SCHEDULER_INTERVAL_MINUTES`: 240 -> 120 (refresh cada 2h en vez de 4h).
  - Motivo: con 15 eventos max y 3 competiciones, la mayoria de partidos no recibian odds.

- Fase 3 — Recalibracion de filtros:
  - `FILTER_STALE_HOURS`: 4.0 -> 12.0 (con scheduler cada 2-4h, 4h era insuficiente).
  - `FILTER_MIN_DATA_QUALITY`: 0.2 -> 0.15.
  - `min_mapping_confidence` default: 0.3 -> 0.1.
  - `min_source_completeness` default: 0.3 -> 0.15.
  - Eliminado hard reject por "stale + 1 bookmaker" — convertido a risk_flag.
  - Motivo: con 1-2 bookmakers, los filtros rechazaban 80%+ de oportunidades validas.
  - Frontend: toggle "Mostrar todas" en match-analysis que muestra skipped_opportunities inline con skip_reasons.
  - Dashboard: contador de selecciones analizadas en stat card de oportunidades.

- Fase 4 — Dashboard auto-refresh y layout:
  - Agregado `refetchInterval: 5min` a queries de calendario y analisis.
  - Spacing: `space-y-1.5` -> `space-y-2.5`, `max-h-[400px]` -> `max-h-[480px]`.
  - Team names: `truncate` class para evitar desbordamiento.
  - Badge competicion: `flex-shrink-0` para evitar compresion.

- Fase 5 — Limpieza de DEFAULT_MARKETS:
  - Eliminados `DOUBLE_CHANCE` y `WIN_TO_NIL` de `DEFAULT_MARKETS` (ningun provider los devuelve).

## 2026-03-11 — Hardening de configuración y continuidad del fallback

- Objetivo de la sesión:
- Retomar implementación tras corte y cerrar flecos de configuración para que el fallback secundario sea operable sin fugas de credenciales.

- Cambios aplicados:
- Saneo de credenciales en ejemplos:
  - `.env.example` ahora elimina tokens reales que estaban pegados en comentarios de:
    - `FOOTBALL_DATA_TOKEN`
    - `ODDS_API_IO_KEY`
    - `THE_ODDS_API_KEY`
    - `SPORTMONKS_API_TOKEN`
- Alineación de entorno local:
  - `.env` actualiza/añade claves operativas para odds:
    - `ODDS_API_IO_BOOKMAKERS`
    - `ODDS_API_IO_MAX_EVENTS_PER_REFRESH`
    - `THE_ODDS_API_ENABLED`
    - `THE_ODDS_API_BASE_URL`
    - `THE_ODDS_API_KEY`
    - `THE_ODDS_API_REGIONS`
    - `THE_ODDS_API_SPORT_KEY_PD|CL|EL`
- Propagación al runtime Docker:
  - `docker-compose.yml` añade las variables nuevas en `api.environment` para que el contenedor reciba `THE_ODDS_API_*` y `ODDS_API_IO_MAX_EVENTS_PER_REFRESH`.
- Fix de fallback The Odds API (`422`):
  - `fetch_events` migra a endpoint correcto `GET /v4/sports/{sport_key}/events`.
  - filtro por competiciones solicitadas para no pedir ligas fuera de la corrida.
  - `commenceTimeFrom` pasa a formato UTC esperado por API (`YYYY-MM-DDTHH:MM:SSZ`), evitando `INVALID_COMMENCE_TIME_FROM`.

- Verificación:
- Test rápido backend del fallback (`test_the_odds_api_provider.py`, `test_ingest_service_diagnostics.py`) en verde.
- `provider-status` API operativo tras reinicio de servicios.
- Refresh manual `PD` con odds: sin warnings y `fallback_events_received > 0` en diagnósticos.

## 2026-03-11 — Fallback de odds multi-provider (`odds-api.io` -> `the-odds-api.com`)

- Objetivo de la sesión:
- Dejar de depender de una sola API de cuotas y activar fallback automático por evento/mercado sin romper el pipeline existente.

- Cambios aplicados:
- Nuevo provider secundario:
  - `apps/api/app/providers/the_odds_api_provider.py`
  - soporta `fetch_events(...)` y `fetch_all_odds_for_event(...)` con parsing de `h2h`, `totals`, `btts`.
  - resiliencia alineada con providers actuales: retries/backoff, cooldown de rate-limit y circuit-breaker básico.
- Integración en `IngestService`:
  - nuevo parámetro `odds_fallback_provider`.
  - `refresh_odds_stake` intenta primario y, si faltan cuotas por evento/bookmaker, intenta fallback para el mismo partido.
  - soporte de modo fallback-only cuando el primario no devuelve eventos.
  - snapshots persisten `source` real por línea (`odds-api.io` o `the-odds-api.com`).
- Integración en dependencias/settings:
  - `dependencies.py` crea fallback provider cuando `THE_ODDS_API_ENABLED=true` y hay key.
  - settings nuevos: `THE_ODDS_API_*` (base url, key, region, sport keys por competición).
- Admin/observabilidad:
  - consultas de estado/health de odds en admin ahora agregan ambas fuentes de snapshot.
  - compatibilidad mantenida en `diagnostics_summary` estable.

- Config nueva documentada:
- `.env.example`:
  - `THE_ODDS_API_ENABLED`
  - `THE_ODDS_API_BASE_URL`
  - `THE_ODDS_API_KEY`
  - `THE_ODDS_API_REGIONS`
  - `THE_ODDS_API_SPORT_KEY_PD|CL|EL`
- `README.md` actualizado con uso de fallback secundario.

- Tests añadidos/actualizados:
- Nuevo `apps/api/tests/test_the_odds_api_provider.py` (parseo de eventos y mercados por bookmaker).
- `apps/api/tests/test_ingest_service_diagnostics.py` añade tests de matching de evento fallback.
- Suite validada en verde tras cambios.

---

## 2026-03-11 — Diagnóstico cuello odds + optimización de cuota por mercado

- Objetivo de la sesión:
- Confirmar por qué faltan odds en partidos próximos y reducir presión de cuota sobre `odds-api.io` sin romper arquitectura actual.

- Diagnóstico en vivo (API):
- `provider-status`: `rate_limited=false`, `consecutive_failures=0`, `circuit_open=false` (no bloqueo persistente del provider en ese momento).
- `pipeline-verification`: `overall_status=WARN`.
- `drift-monitor`: `PD` en `FAIL` por `low_odds_coverage` (ventana 7d con partidos próximos sin odds), `CL` `PASS`, `EL` `WARN` sin partidos.
- `ops-gate`: `overall_status=FAIL`.
- `odds-mapping-debug`: de `13` eventos in-scope, `9` fallan por mapping y solo `4` quedan mapeados a partido.

- Cambios aplicados:
- `OddsApiIOProvider.fetch_all_odds_for_event(...)` ahora acepta `requested_market_keys` y solo llama a mercados necesarios:
  - `totals` para OU,
  - `h2h` para `MATCH_RESULT`,
  - `btts` para `BTTS`.
- `IngestService.refresh_odds_stake(...)` pasa esos mercados solicitados al provider, evitando llamadas innecesarias por evento/bookmaker.
- El límite de eventos por refresh deja de ser hardcode:
  - nuevo setting `ODDS_API_IO_MAX_EVENTS_PER_REFRESH` (default `15`),

## 2026-03-13 — Auth admin por email + rutas privadas + baseline de despliegue
- Objetivo de la sesion:
- Cerrar una base estable para acceso privado real en Ajustes/Winamax Manual y eliminar la dependencia de una admin key publica en frontend.
- Scope de trabajo:
- Backend auth/allowlist, proteccion de rutas admin/manual, sesion web con Auth.js, ajustes operativos de Docker/env, smoke tests y documentacion de despliegue.

- Fixes aplicados:
- Se sustituyo el flujo `NEXT_PUBLIC_ADMIN_API_KEY` por un flujo con `Auth.js` + codigo por email + token corto firmado para backend.
- Se protegieron `GET/POST /api/v1/manual-odds` y todos los endpoints `/api/v1/admin/*` con validacion real de admin.
- Se anadieron defaults mas seguros para operaciones automáticas (`AUTO_REFRESH_ON_START=false`, `SCHEDULER_ENABLED=false`).

- Que se ha anadido:
- Tablas `admin_allowlist` y `admin_login_codes` con migracion `0010_admin_auth`.
- Endpoints backend:
  - `POST /api/v1/auth/request-code`
  - `POST /api/v1/auth/verify-code`
  - `GET/POST /api/v1/admin/access-allowlist`
- Login web en `/acceso`, pagina admin `/ajustes`, `middleware` para rutas privadas y route handler `/api/auth/admin-token`.
- Variables nuevas para Auth.js, bootstrap admin y SMTP.
- Scripts `scripts/ops/smoke_public_routes.sh` y `scripts/ops/smoke_protected_routes.sh`.
- Guia `guides/DEPLOYMENT_VERCEL_RENDER_NEON.md`.
- Preparacion de staging con `render.yaml`, `apps/web/vercel.json`, `apps/web/.env.staging.example` y `apps/api/.env.staging.example`.
- `render.yaml` ajustado a `plan: free` para staging sin coste inicial.
- Normalizacion de `DATABASE_URL` para aceptar `postgres://` y `postgresql://` de Neon/Render usando `psycopg` sin requerir `psycopg2`.

- Que se ha quitado o reemplazado:
- Se elimino `NEXT_PUBLIC_ADMIN_API_KEY` de `.env.example`, `docker-compose.yml`, `apps/web/Dockerfile` y del flujo normal de `apiFetch`.
- El modelo de “admin abierto si no hay key” deja de ser el camino principal para rutas sensibles.

- Motivo de los cambios (por que):
- Evitar exponer secretos en frontend.
- Permitir acceso admin desde movil con experiencia simple.
- Dejar una base coherente para staging/prod con Vercel + Render + Neon.
- Separar MVP publico y superficie operativa privada sin romper el producto actual.

- Archivos tocados:
- `apps/api/app/core/settings.py`
- `apps/api/app/dependencies.py`
- `apps/api/app/models.py`
- `apps/api/app/routers/admin.py`
- `apps/api/app/routers/auth.py`
- `apps/api/app/routers/manual_odds.py`
- `apps/api/app/services/admin_auth_service.py`
- `apps/api/app/main.py`
- `apps/api/app/schemas.py`
- `apps/api/alembic/versions/0010_admin_auth.py`
- `apps/api/tests/test_admin_auth_service.py`
- `apps/api/requirements.txt`
- `apps/web/lib/auth.ts`
- `apps/web/lib/api.ts`
- `apps/web/lib/protected-routes.ts`
- `apps/web/middleware.ts`
- `apps/web/app/acceso/page.tsx`
- `apps/web/app/ajustes/page.tsx`
- `apps/web/app/api/auth/[...nextauth]/route.ts`
- `apps/web/app/api/auth/admin-token/route.ts`
- `apps/web/app/providers.tsx`
- `apps/web/components/AppShell.tsx`
- `apps/web/types/next-auth.d.ts`
- `packages/shared/types.ts`
- `.env.example`
- `docker-compose.yml`
- `apps/web/Dockerfile`
- `README.md`
- `guides/DEPLOYMENT_VERCEL_RENDER_NEON.md`
- `render.yaml`
- `apps/web/vercel.json`
- `apps/web/.env.staging.example`
- `apps/api/.env.staging.example`
- `scripts/ops/smoke_public_routes.sh`
- `scripts/ops/smoke_protected_routes.sh`
- `md/codex/HARDENING_CHANGELOG.md`
- `md/codex/PROJECT_STATE.md`

- Validacion ejecutada y resultado:
- `cd apps/api && ./venv/bin/pytest -q` -> OK (`197 passed`).
- `cd apps/web && npm run build` -> OK.
- `scripts/ops/smoke_public_routes.sh http://127.0.0.1:3005` -> OK.
- `scripts/ops/smoke_protected_routes.sh http://127.0.0.1:3005` -> OK (redirect a `/acceso` y `401` en `/api/auth/admin-token` sin sesion).

- Riesgos pendientes / siguientes pasos:
- Configurar SMTP real para no depender del log del backend en local.
- Ejecutar la migracion `0010_admin_auth` en la base real antes de usar login admin.
- Probar el flujo completo en staging con dominios reales y cookies/sesion.
  - warning explícito cuando se alcanza (`code=max_events_reached`) para visibilidad operativa.

- Documentación/estado actualizado:
- `.env.example` y `README.md` incluyen `ODDS_API_IO_MAX_EVENTS_PER_REFRESH`.
- `PROJECT_STATE.md` documenta optimización por mercado y limitación actual de proveedor único.

- Archivos clave modificados:
- `/Users/mzzo/git/apuesta/apps/api/app/providers/odds_api_io_provider.py`
- `/Users/mzzo/git/apuesta/apps/api/app/services/ingest_service.py`
- `/Users/mzzo/git/apuesta/apps/api/app/core/settings.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_provider_resilience.py`
- `/Users/mzzo/git/apuesta/.env.example`
- `/Users/mzzo/git/apuesta/README.md`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`

---

## 2026-03-11 — Semana 6 (auto-remediación controlada + guard cronable)

- Objetivo de la sesión:
- Reducir trabajo manual recurrente cuando el sistema entra en `WARN/FAIL`, manteniendo control de cuota (sin activar jobs automáticos por defecto).

- Cambios aplicados:
- Scripts ops nuevos:
  - `scripts/ops/auto_remediate_ops_gate.sh`:
    - consulta `admin/ops-gate`,
    - decide remediar según `--trigger-on` (`FAIL` o `WARN_OR_FAIL`),
    - dispara `POST /api/v1/admin/refresh-jobs` con payload configurable,
    - hace polling de job hasta terminal (`succeeded|partial|failed`) y revalida estado final.
  - `scripts/ops/install_ops_guard_cron.sh`:
    - instala/actualiza entrada cron idempotente `apuesta-ops-guard`.
    - deja logging en `backups/ops-guard.log`.
- Documentación:
  - `README.md` añade comandos de auto-remediación (dry-run y real) + instalación opcional de cron guard.
  - `guides/OPS_ODDS_RUNBOOK.md` incorpora flujo de auto-remediación manual.
  - `STABILIZATION_PLAN.md` abre Semana 6 y deja activación cron real como `PENDING` (opt-in).
  - `PROJECT_STATE.md` refleja capacidades de auto-remediación y estado opt-in.

- Archivos clave modificados:
- `/Users/mzzo/git/apuesta/scripts/ops/auto_remediate_ops_gate.sh`
- `/Users/mzzo/git/apuesta/scripts/ops/install_ops_guard_cron.sh`
- `/Users/mzzo/git/apuesta/README.md`
- `/Users/mzzo/git/apuesta/guides/OPS_ODDS_RUNBOOK.md`
- `/Users/mzzo/git/apuesta/md/codex/STABILIZATION_PLAN.md`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`

- Verificación ejecutada:
- `bash -n scripts/ops/auto_remediate_ops_gate.sh scripts/ops/install_ops_guard_cron.sh scripts/ops/check_ops_gate.sh` -> OK.
- `scripts/ops/auto_remediate_ops_gate.sh --help` -> OK.
- `scripts/ops/install_ops_guard_cron.sh --help` -> OK.
- `scripts/ops/auto_remediate_ops_gate.sh --base-url http://localhost:8000 --trigger-on FAIL --dry-run` -> flujo completo OK sin refresh real (exit `2` por estado inicial `FAIL`).

- Resultado de la sesión:
- Semana 6 implementada a nivel técnico y documental; queda pendiente solo la activación cron real del guard (decisión explícita para no consumir cuota automáticamente).

---

## 2026-03-11 — Semana 5 (ops-gate unificado + check operativo)

- Objetivo de la sesión:
- Abrir Semana 5 para reducir diagnóstico manual: consolidar en una sola señal operativa el estado de pipeline/datos/drift y exponerla en API, UI y script host.

- Cambios aplicados:
- Backend:
  - nuevo helper `_compute_ops_gate_status(...)` en `admin.py` para consolidar severidad global y recomendaciones.
  - nuevo endpoint `GET /api/v1/admin/ops-gate` con respuesta tipada (`overall_status`, `checks`, `reasons`, `recommendations`).
  - nuevos schemas `AdminOpsGateCheck` y `AdminOpsGateResponse`.
- Frontend:
  - nueva query API `fetchAdminOpsGate(...)`.
  - `/ingest-observability` incorpora tarjeta `Ops Gate (live)` con estado global + checks por bloque (`pipeline`, `data_health`, `drift`).
- Ops scripts:
  - nuevo `scripts/ops/check_ops_gate.sh` para host (exit code `0 PASS`, `1 WARN`, `2 FAIL`), útil para cron/alerta simple.
  - fix de parseo JSON en script para manejar correctamente payload de endpoint.
- Documentación/estado:
  - `README.md` y `guides/OPS_ODDS_RUNBOOK.md` actualizados con comando de verificación global.
  - `STABILIZATION_PLAN.md` extiende Semana 5 y la marca `DONE`.
  - `PROJECT_STATE.md` refleja endpoint/UI/script de gate operacional.

- Archivos clave modificados:
- `/Users/mzzo/git/apuesta/apps/api/app/routers/admin.py`
- `/Users/mzzo/git/apuesta/apps/api/app/schemas.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_admin_router.py`
- `/Users/mzzo/git/apuesta/packages/shared/types.ts`
- `/Users/mzzo/git/apuesta/apps/web/lib/api.ts`
- `/Users/mzzo/git/apuesta/apps/web/app/ingest-observability/page.tsx`
- `/Users/mzzo/git/apuesta/scripts/ops/check_ops_gate.sh`
- `/Users/mzzo/git/apuesta/README.md`
- `/Users/mzzo/git/apuesta/guides/OPS_ODDS_RUNBOOK.md`
- `/Users/mzzo/git/apuesta/md/codex/STABILIZATION_PLAN.md`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`

- Verificación ejecutada:
- `bash -n scripts/ops/check_ops_gate.sh` -> OK.
- `apps/api/venv/bin/pytest -q apps/api/tests/test_admin_router.py` -> `22 passed`.
- `apps/api/venv/bin/pytest -q apps/api/tests` -> `167 passed`.
- `npm --prefix apps/web run build` -> OK.
- `docker compose up -d --build api` -> API reconstruida con endpoint nuevo.
- `curl -sS http://localhost:8000/api/v1/admin/ops-gate` -> JSON válido con `overall_status`.
- `scripts/ops/check_ops_gate.sh --base-url http://localhost:8000` -> salida operativa correcta (exit `2` por estado `FAIL` actual de datos).

- Resultado de la sesión:
- Semana 5 cerrada con gate operacional único y accionable; ya no hace falta revisar 3 endpoints para saber si el sistema está operable.

---

## 2026-03-11 — Semana 4 cierre (offsite cron activo + verificación real)

- Objetivo de la sesión:
- Cerrar el último pendiente de resiliencia: activar backup offsite cifrado en host de forma reproducible y verificable.

- Cambios aplicados:
- Automatización offsite:
  - nuevo `scripts/ops/run_offsite_backup.sh` (carga `.env`, valida entorno y ejecuta push cifrado).
  - nuevo `scripts/ops/install_offsite_cron.sh` (instalador idempotente de entrada `apuesta-backup-offsite`).
- Activación host:
  - `.env` actualizado con `BACKUP_OFFSITE_DIR` y `BACKUP_ENCRYPTION_PASSPHRASE` para ejecución no interactiva.
  - cron offsite instalado: `30 */6 * * * ... run_offsite_backup.sh ... # apuesta-backup-offsite`.
- Documentación operativa:
  - `README.md`, `guides/DB_BACKUP_RESTORE.md` y `guides/OPS_ODDS_RUNBOOK.md` actualizados con flujo recomendado (`run_offsite_backup` + `install_offsite_cron`).

- Archivos clave modificados:
- `/Users/mzzo/git/apuesta/scripts/ops/run_offsite_backup.sh`
- `/Users/mzzo/git/apuesta/scripts/ops/install_offsite_cron.sh`
- `/Users/mzzo/git/apuesta/.env`
- `/Users/mzzo/git/apuesta/README.md`
- `/Users/mzzo/git/apuesta/guides/DB_BACKUP_RESTORE.md`
- `/Users/mzzo/git/apuesta/guides/OPS_ODDS_RUNBOOK.md`
- `/Users/mzzo/git/apuesta/md/codex/STABILIZATION_PLAN.md`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`

- Verificación ejecutada:
- `bash -n scripts/ops/run_offsite_backup.sh scripts/ops/install_offsite_cron.sh scripts/ops/offsite_push_encrypted.sh scripts/ops/backup_postgres.sh scripts/ops/backup_postgres_rotate.sh scripts/ops/restore_postgres.sh` -> OK.
- `scripts/ops/run_offsite_backup.sh --source-dir /Users/mzzo/git/apuesta/backups --keep 60` -> push cifrado OK.
- `crontab -l` -> entradas `apuesta-backup-rotate` y `apuesta-backup-offsite` presentes.
- `ls -lah backups/offsite` -> dump `.enc` creado.
- `openssl ... | gzip -t` sobre dump cifrado -> integridad OK.

- Resultado de la sesión:
- Semana 4 queda cerrada: persistencia local cubierta con backup periódico + contingencia offsite cifrada y operativa.

---

## 2026-03-11 — Semana 4 avance (cron activo + offsite cifrado definido)

- Objetivo de la sesión:
- Activar backup periódico real en host y dejar definido el flujo de contingencia offsite cifrado.

- Cambios aplicados:
- Activación cron real:
  - nuevo `scripts/ops/install_backup_cron.sh` (instalador idempotente de entrada `apuesta-backup-rotate`).
  - crontab instalado en host: `0 */6 * * * ... backup_postgres_rotate.sh --keep 28`.
  - ejecución manual verificada de `backup_postgres_rotate.sh` tras instalación.
- Offsite cifrado definido:
  - nuevo `scripts/ops/offsite_push_encrypted.sh`.
  - encripta dumps con `openssl aes-256-cbc + pbkdf2` y rota históricos cifrados.
  - soporta `BACKUP_OFFSITE_DIR` + `BACKUP_ENCRYPTION_PASSPHRASE`.
- Documentación/ops:
  - `guides/DB_BACKUP_RESTORE.md` incluye cron local + push offsite cifrado.
  - `README.md` y `guides/OPS_ODDS_RUNBOOK.md` actualizados con comandos operativos.
  - `.env.example` añade variables de backup offsite.

- Archivos clave modificados:
- `/Users/mzzo/git/apuesta/scripts/ops/install_backup_cron.sh`
- `/Users/mzzo/git/apuesta/scripts/ops/offsite_push_encrypted.sh`
- `/Users/mzzo/git/apuesta/guides/DB_BACKUP_RESTORE.md`
- `/Users/mzzo/git/apuesta/README.md`
- `/Users/mzzo/git/apuesta/guides/OPS_ODDS_RUNBOOK.md`
- `/Users/mzzo/git/apuesta/.env.example`
- `/Users/mzzo/git/apuesta/md/codex/STABILIZATION_PLAN.md`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`

- Verificación ejecutada:
- `crontab -l` -> entrada `apuesta-backup-rotate` presente.
- `scripts/ops/backup_postgres_rotate.sh --dir /Users/mzzo/git/apuesta/backups --keep 28 --service postgres` -> backup OK.
- `bash -n scripts/ops/backup_postgres.sh scripts/ops/backup_postgres_rotate.sh scripts/ops/restore_postgres.sh scripts/ops/install_backup_cron.sh scripts/ops/offsite_push_encrypted.sh` -> OK.
- `apps/api/venv/bin/pytest -q apps/api/tests` -> `164 passed`.
- `npm --prefix apps/web run build` -> OK.

- Resultado de la sesión:
- El backup local ya corre por cron y existe ruta técnica definida para contingencia offsite cifrada; solo queda activarla con destino/credenciales reales.

---

## 2026-03-11 — Semana 4 inicio (backup/restore local Postgres + hardening docs)

- Objetivo de la sesión:
- Continuar estabilización operativa eliminando riesgo de pérdida total de historial local por resets de Docker.

- Cambios aplicados:
- Backup/restore automatizado por scripts:
  - nuevo `scripts/ops/backup_postgres.sh` (genera dump `sql.gz` desde contenedor `postgres`).
  - nuevo `scripts/ops/backup_postgres_rotate.sh` (backup + retención de N ficheros más recientes).
  - nuevo `scripts/ops/restore_postgres.sh` (restore destructivo con `--force`, limpia schema `public` y repuebla desde dump).
- Higiene de repo:
  - `.gitignore` ahora excluye `backups/` y `*.sql.gz`.
- Documentación operativa:
  - nueva guía `guides/DB_BACKUP_RESTORE.md`.
  - `README.md` añade comandos directos de backup/restore.
  - guía de backup añade plantilla cron para ejecución periódica local.
  - `guides/OPS_ODDS_RUNBOOK.md` incorpora backup previo obligatorio en acciones destructivas.

- Archivos clave modificados:
- `/Users/mzzo/git/apuesta/scripts/ops/backup_postgres.sh`
- `/Users/mzzo/git/apuesta/scripts/ops/backup_postgres_rotate.sh`
- `/Users/mzzo/git/apuesta/scripts/ops/restore_postgres.sh`
- `/Users/mzzo/git/apuesta/.gitignore`
- `/Users/mzzo/git/apuesta/guides/DB_BACKUP_RESTORE.md`
- `/Users/mzzo/git/apuesta/README.md`
- `/Users/mzzo/git/apuesta/guides/OPS_ODDS_RUNBOOK.md`
- `/Users/mzzo/git/apuesta/md/codex/STABILIZATION_PLAN.md`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`

- Verificación ejecutada:
- `bash -n scripts/ops/backup_postgres.sh scripts/ops/backup_postgres_rotate.sh scripts/ops/restore_postgres.sh` -> OK.
- `apps/api/venv/bin/pytest -q apps/api/tests` -> `164 passed`.
- `npm --prefix apps/web run build` -> OK.

- Resultado de la sesión:
- Riesgo operativo de “perdí todo con `down -v` y no tengo vuelta atrás” queda mitigado con procedimiento reproducible de backup/restore local.

---

## 2026-03-11 — Semana 1 cierre total (persistencia local + e2e bookmaker isolation)

- Objetivo de la sesión:
- Cerrar los dos pendientes restantes de Semana 1 para evitar pérdidas de datos locales no intencionadas y blindar regresiones de mezcla de cuotas por casa.

- Cambios aplicados:
- Hardening de persistencia local (documental/operativo):
  - `README.md` ahora separa explícitamente reinicio seguro (`down` + `up -d`) de reset destructivo (`down -v`).
  - `guides/OPS_ODDS_RUNBOOK.md` añade bloque de reinicio sin pérdida y warning de acción destructiva.
- Test e2e mínimo de aislamiento por bookmaker:
  - nuevo test `test_match_analysis_bookmaker_isolation_e2e.py`.
  - simula odds `stake` + `winamax_es` para el mismo partido y valida que `bookmaker=stake` no mezcla fuentes (sin manual books ni `best_bookmaker` externo).

- Archivos clave modificados:
- `/Users/mzzo/git/apuesta/apps/api/tests/test_match_analysis_bookmaker_isolation_e2e.py`
- `/Users/mzzo/git/apuesta/README.md`
- `/Users/mzzo/git/apuesta/guides/OPS_ODDS_RUNBOOK.md`
- `/Users/mzzo/git/apuesta/md/codex/STABILIZATION_PLAN.md`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`

- Verificación ejecutada:
- `apps/api/venv/bin/pytest -q apps/api/tests/test_match_analysis_bookmaker_isolation_e2e.py apps/api/tests/test_match_analysis_v2_router.py` -> `3 passed`.
- `apps/api/venv/bin/pytest -q apps/api/tests` -> `164 passed`.
- `npm --prefix apps/web run build` -> OK.

- Resultado de la sesión:
- Semana 1 queda cerrada: refresh asíncrono estable, recuperación de huérfanos, visibilidad de fases y guardrails de aislamiento de bookmaker con test e2e.

---

## 2026-03-11 — Semana 1 cierre parcial (orphan recovery + fases pipeline en observabilidad)

- Objetivo de la sesión:
- Cerrar dos pendientes operativos de Semana 1 para reducir bloqueos recurrentes tras reinicios y acelerar diagnóstico visual de fallos por fase.

- Cambios aplicados:
- Recuperación de jobs huérfanos:
  - `RefreshJobRunner` añade `recover_orphaned_jobs()` en startup.
  - jobs con estado `queued/running` heredados de proceso anterior pasan a `failed` con causa explícita (`recovered_orphaned_refresh_job ...`).
  - evita que quede el lock lógico bloqueado tras reinicio de contenedor/proceso.
- Indicador de fases en UI operativa:
  - `/ingest-observability` añade tarjeta `Pipeline Phases (live)` consumiendo `admin/pipeline-verification`.
  - muestra estado global + detalle de fases `config/storage/matches/odds/xg/latest_ingest` en la misma vista de operación.
- Calidad:
  - nuevos tests unitarios para recuperación de huérfanos en `test_refresh_job_service.py`.

- Archivos clave modificados:
- `/Users/mzzo/git/apuesta/apps/api/app/services/refresh_job_service.py`
- `/Users/mzzo/git/apuesta/apps/api/app/main.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_refresh_job_service.py`
- `/Users/mzzo/git/apuesta/apps/web/app/ingest-observability/page.tsx`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/STABILIZATION_PLAN.md`

- Verificación ejecutada:
- `apps/api/venv/bin/pytest -q apps/api/tests/test_refresh_job_service.py apps/api/tests/test_admin_router.py` -> `22 passed`.
- `apps/api/venv/bin/pytest -q apps/api/tests` -> `163 passed`.
- `npm --prefix apps/web run build` -> OK.

- Resultado de la sesión:
- Se reduce una causa real de “refresh bloqueado tras reinicio” y la observabilidad por fase queda disponible dentro del flujo operativo principal.

---

## 2026-03-11 — Semana 3 hardening (drift guardrails + tests)

- Objetivo de la sesión:
- Endurecer el monitor de drift para evitar regresiones en la clasificación `PASS/WARN/FAIL`.

- Cambios aplicados:
- Refactor en router admin:
  - nueva función pura `_compute_drift_status(...)` en `apps/api/app/routers/admin.py`.
  - centraliza thresholds de cobertura, caída de `matches_with_odds` y ratios de refresh (`partial`/`failed`).
  - `GET /api/v1/admin/drift-monitor` mantiene contrato, pero consume la función centralizada.
- Cobertura de tests:
  - nuevos tests en `apps/api/tests/test_admin_router.py` para escenarios `PASS`, `WARN`, `FAIL` y ventana sin partidos.

- Verificación ejecutada:
- `apps/api/venv/bin/pytest -q apps/api/tests/test_admin_router.py` -> `19 passed`.
- `apps/api/venv/bin/pytest -q apps/api/tests` -> `160 passed`.
- `npm --prefix apps/web run build` -> OK.

- Resultado de la sesión:
- Semana 3 queda reforzada con reglas de drift testeadas de forma explícita y estable.

---

## 2026-03-11 — Semana 3 (drift monitor + runbook + backtest reproducible)

- Objetivo de la sesión:
- Cerrar semana 3 con monitorización operativa de deriva, guía de respuesta a incidencias y repetibilidad de backtests persistidos.

- Cambios aplicados:
- Drift monitor backend:
  - nuevo endpoint `GET /api/v1/admin/drift-monitor`.
  - calcula por competición: `matches_with_odds` (ventana actual vs previa), delta, cobertura por bookmaker y status `PASS/WARN/FAIL`.
  - añade resumen de `refresh_jobs` (total, `partial_ratio`, `failed_ratio`) en ventana configurable.
- UI observabilidad:
  - `/ingest-observability` añade tarjeta de drift (tabla por competición + razones).
- Backtest reproducible:
  - `report_structure_penalty_eval` añade `--reuse-existing-report`.
  - requiere `--save-db` + `--from` + `--to` para firma determinista y reutiliza snapshot persistido si coincide configuración.
  - nuevo helper `find_report_snapshot_by_signature(...)` en `evaluation_service`.
- Runbook operativo:
  - nuevo documento `guides/OPS_ODDS_RUNBOOK.md` con flujo de triage, acciones ante `429`, uso de `drift-monitor` y comandos de backfill/refresh.

- Archivos clave modificados:
- `/Users/mzzo/git/apuesta/apps/api/app/routers/admin.py`
- `/Users/mzzo/git/apuesta/apps/api/app/schemas.py`
- `/Users/mzzo/git/apuesta/apps/api/app/services/evaluation_service.py`
- `/Users/mzzo/git/apuesta/apps/api/scripts/report_structure_penalty_eval.py`
- `/Users/mzzo/git/apuesta/apps/web/app/ingest-observability/page.tsx`
- `/Users/mzzo/git/apuesta/apps/web/lib/api.ts`
- `/Users/mzzo/git/apuesta/packages/shared/types.ts`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_evaluation_service.py`
- `/Users/mzzo/git/apuesta/guides/OPS_ODDS_RUNBOOK.md`
- `/Users/mzzo/git/apuesta/README.md`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/STABILIZATION_PLAN.md`

- Verificación ejecutada:
- `apps/api/venv/bin/pytest -q apps/api/tests` -> `156 passed`.
- `npm --prefix apps/web run build` -> OK.

- Resultado de la sesión:
- Semana 3 cerrada con observabilidad de deriva accionable, runbook operativo y backtest persistido reutilizable por firma de corrida.

---

## 2026-03-11 — Semana 2 (Sportmonks incremental + data health + staging ampliado)

- Objetivo de la sesión:
- Avanzar la semana 2 del plan: aumentar cobertura de datos históricos sin romper flujo actual y exponer señal objetiva de salud por competición/mercado.

- Cambios aplicados:
- Sportmonks incremental:
  - `SportmonksProvider.fetch_match_xg(...)` ahora acepta `date_from/date_to`.
  - `IngestService._refresh_sportmonks_xg(...)` calcula ventana incremental por `(competition, season)` usando staging previo + `lookback_days`.
  - Nuevo setting `SPORTMONKS_INCREMENTAL_LOOKBACK_DAYS` (default `21`).
- Backfill histórico dedicado:
  - nuevo método `IngestService.backfill_sportmonks_xg(...)`.
  - nuevo endpoint admin `POST /api/v1/admin/sportmonks-backfill` con rango de temporadas e incremental/full.
- Staging ampliado para expansión de mercados:
  - provider extrae métricas numéricas adicionales desde `statistics/scores/stats`.
  - normalización a `metric_key` estable (snake_case) y persistencia en `sportmonks_metric_snapshots`.
  - el staging ya no depende de que exista match interno `FINISHED` para persistir raw/metrics.
- Health score operativo:
  - nuevo endpoint `GET /api/v1/admin/data-health`.
  - expone cobertura xG, cobertura odds upcoming, cobertura por mercado, frescura de sync y `health_score` + `PASS/WARN/FAIL`.
- Frontend observabilidad:
  - `/ingest-observability` añade:
    - tabla de `data-health` por competición + matriz de cobertura por mercado.
    - panel de ejecución de `sportmonks-backfill` (rango temporadas + incremental).
- Contratos/tipos:
  - nuevos schemas backend para `sportmonks-backfill` y `data-health`.
  - tipos compartidos + API client actualizados.

- Archivos clave modificados:
- `/Users/mzzo/git/apuesta/apps/api/app/providers/sportmonks_provider.py`
- `/Users/mzzo/git/apuesta/apps/api/app/services/ingest_service.py`
- `/Users/mzzo/git/apuesta/apps/api/app/routers/admin.py`
- `/Users/mzzo/git/apuesta/apps/api/app/schemas.py`
- `/Users/mzzo/git/apuesta/apps/api/app/core/settings.py`
- `/Users/mzzo/git/apuesta/apps/web/app/ingest-observability/page.tsx`
- `/Users/mzzo/git/apuesta/apps/web/lib/api.ts`
- `/Users/mzzo/git/apuesta/packages/shared/types.ts`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_provider_resilience.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_ingest_service_diagnostics.py`
- `/Users/mzzo/git/apuesta/.env.example`
- `/Users/mzzo/git/apuesta/README.md`
- `/Users/mzzo/git/apuesta/guides/SPORTMONKS_XG_INTEGRATION.md`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/STABILIZATION_PLAN.md`

- Verificación ejecutada:
- `apps/api/venv/bin/pytest -q apps/api/tests/test_provider_resilience.py apps/api/tests/test_ingest_service_diagnostics.py apps/api/tests/test_admin_router.py` -> `42 passed`.
- `apps/api/venv/bin/pytest -q apps/api/tests` -> `154 passed`.
- `npm --prefix apps/web run build` -> OK (Next build + typecheck).

- Resultado de la sesión:
- Semana 2 ejecutada en backend+frontend con cobertura de datos Sportmonks más eficiente y observabilidad de salud accionable para priorizar correcciones de pipeline.

---

## 2026-03-11 — Refresh asíncrono con jobs persistidos (Fase 0 + Semana 1)

- Objetivo de la sesión:
- Eliminar `socket hang up` y bloqueos por refresh largo en proxy web (`localhost:3000`) sin romper el endpoint existente.

- Cambios aplicados:
- Refactor de lógica de refresh admin a servicio reutilizable:
  - nuevo `apps/api/app/services/admin_refresh_service.py` con `run_admin_refresh(...)`.
- Nuevo runner asíncrono con lock global:
  - nuevo `apps/api/app/services/refresh_job_service.py`.
  - encola jobs en DB, ejecuta en thread background y evita concurrencia simultánea.
- Persistencia de jobs:
  - nuevo modelo `RefreshJob` en `apps/api/app/models.py`.
  - migración Alembic `apps/api/alembic/versions/0006_refresh_jobs.py`.
- Nuevos contratos API:
  - `RefreshJobStatus`, `RefreshJobCreateResponse`, `RefreshJobResponse` en `apps/api/app/schemas.py`.
- Nuevos endpoints admin:
  - `POST /api/v1/admin/refresh-jobs` (crea job, `202`).
  - `GET /api/v1/admin/refresh-jobs/{job_id}` (estado/resultado/error).
  - `POST /api/v1/admin/refresh` se mantiene (sync) delegando a `run_admin_refresh(...)`.
- Integración lifecycle:
  - `RefreshJobRunner` inicializado en `apps/api/app/main.py` (`app.state.refresh_job_runner`).
- Frontend migrado a polling asíncrono:
  - `apps/web/lib/api.ts`: `createRefreshJob`, `fetchRefreshJob`, `runRefreshJob`.
  - `apps/web/components/AppShell.tsx` y `apps/web/app/ingest-observability/page.tsx` usan `runRefreshJob`.
- Tipos compartidos actualizados:
  - `packages/shared/types.ts`.

- Comportamiento operativo:
- Si existe job activo (`queued`/`running`), un nuevo `POST /refresh-jobs` devuelve `409` con `active_job_id` y `active_status`.
- Estados de job: `queued`, `running`, `succeeded`, `partial`, `failed`.
- `partial` se usa cuando finaliza con warnings (ej. rate limit externo), pero con datos parciales insertados.

- Verificación ejecutada:
- Backend tests: `apps/api/venv/bin/pytest -q apps/api/tests` -> `151 passed`.
- Frontend build: `npm --prefix apps/web run build` -> OK.
- Runtime Docker:
  - upgrade aplicado `0005_user_bets -> 0006_refresh_jobs`.
  - `POST /refresh-jobs` -> `202`.
  - segundo `POST` concurrente -> `409`.
  - polling `GET /refresh-jobs/{id}` hasta estado terminal -> OK (`partial` en prueba real con warnings).

- Resultado de la sesión:
- Queda resuelta la causa estructural de timeout de refresh en UI (ahora la web solo hace requests cortas de polling).

---

## 2026-03-10 — Fix refresh UI (socket hang up) + refresh_xg

- Problema:
- El botón global de `Refresh` devolvía `500` en web con `socket hang up` porque el proxy de Next cortaba refrescos largos (especialmente cuando `refresh_matches` disparaba backfill xG).

- Cambios aplicados:
- Nuevo flag backend `refresh_xg` en `RefreshRequest` (default `true`) para permitir refresh rápido sin backfill xG.
- `admin_refresh` pasa `refresh_xg` a `IngestService.refresh_matches`.
- `IngestService.refresh_matches` ahora permite omitir Understat/Sportmonks cuando `refresh_xg=false`.
- UI (`AppShell`) ajustada a refresh rápido y estable:
  - scope por defecto `PD`,
  - `refresh_xg=false`,
  - mensaje de error más explícito en toast.

- Verificación:
- `pytest /app/tests -q` → `148 passed`.
- Test real por proxy web (`localhost:3000/api/v1/admin/refresh`) con payload de UI:
  - `status=200`,
  - `matches_upserted=380`,
  - `odds_snapshots_inserted=14`.

---

## 2026-03-10 — Hardening de team-mapping (fix crítico DB/Odds)

- Objetivo de la sesión:
- Evitar contaminación de `team_map` y cruce de equipos incorrectos en ingesta de odds/xG por matching fuzzy demasiado permisivo.

- Problema detectado:
- El fallback por substring aceptaba aliases cortos (ej. `ATA`) como match válido para nombres largos (`Atalanta BC`), provocando mapeos incorrectos y partidos mal enlazados.
- La inferencia de competición en odds era demasiado laxa (`championship` podía caer como `CL`, `primera` como `PD`), metiendo ruido de ligas fuera de scope y consumiendo cuota sin insertar odds útiles.

- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/api/app/services/mapping_service.py`
- `/Users/mzzo/git/apuesta/apps/api/app/services/ingest_service.py`
- `/Users/mzzo/git/apuesta/apps/api/app/routers/admin.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_ingest_service_diagnostics.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_admin_router.py`

- Resumen de cambios:
- Nuevo helper `canonical_fuzzy_match()` con reglas de seguridad:
  - mantiene igualdad exacta canónica,
  - permite substring solo si el tramo corto tiene longitud significativa (>=5),
  - exige límites de palabra (evita matches parciales tipo `ATA` dentro de `Atalanta`).
- `resolve_team()` ahora usa `canonical_fuzzy_match()` en vez de substring bruto.
- `_resolve_canonical_team_ids()` (Understat/Sportmonks) ahora usa la misma regla segura.
- Clasificación de estado de mapeo en odds (`_mapping_status_from_candidates` y admin debug) alineada al nuevo criterio.
- Scoring de candidatos en `admin/odds-mapping-debug` evita recomendar falsos positivos por aliases cortos.
- Inferencia de competición endurecida en ingesta/debug:
  - `champions league` solo UEFA (sin falsos positivos por `championship`),
  - `PD` solo por señales explícitas (`LaLiga`/`Spain + Primera`),
  - eventos sin competición inferida o fuera de scope se descartan antes del matching.

- Tests o validaciones ejecutadas:
- `docker compose exec -T api pytest /app/tests/test_ingest_service_diagnostics.py /app/tests/test_admin_router.py -q` → `31 passed`.
- `docker compose exec -T api pytest /app/tests -q` → `148 passed`.
- Verificación runtime de odds tras rebuild:
  - `admin/odds-mapping-debug`: `events_in_scope=4`, `events_mapping_failed=0`.
  - `admin/refresh` (PD, odds only): `odds_snapshots_inserted=14`, `warnings=[]`.

- Resultado de la sesión:
- Completada. Se bloquea la causa principal del cruce erróneo de equipos y se unifica la lógica de matching en toda la cadena de ingesta/diagnóstico.

---

## 2026-03-09 — Rediseño UI Total + Bet Slip System

- Objetivo de la sesión:
- Rediseño completo de la interfaz de Apuesta Pro para cumplir estándares de usabilidad de industria. Incluye design system, responsive mobile, bet slip con confirmación de apuestas, y documentación de cambios.

- Archivos creados (16):
- `apps/web/components/ui/Button.tsx` — Componente botón (4 variantes, 3 tamaños, loading)
- `apps/web/components/ui/Badge.tsx` — Badge de status (5 variantes, dot opcional)
- `apps/web/components/ui/Card.tsx` — Card wrapper con variantes y hover
- `apps/web/components/ui/Skeleton.tsx` — Skeleton loaders (Card, Table, Calendar)
- `apps/web/components/ui/Toast.tsx` — Toast provider con auto-dismiss
- `apps/web/components/ui/Input.tsx` — Input estilizado con label y error
- `apps/web/components/ui/Select.tsx` — Select con custom chevron
- `apps/web/components/ui/Modal.tsx` — Modal lightweight con backdrop
- `apps/web/components/ui/EmptyState.tsx` — Empty state con icono y CTA
- `apps/web/components/icons.tsx` — 21 SVG icon components
- `apps/web/lib/bet-slip-store.tsx` — Bet Slip context + localStorage
- `apps/web/components/BetSlip.tsx` — Panel slide-in bet slip
- `apps/web/app/bet-slip/page.tsx` — Página completa bet slip
- `md/codex/UI_REDESIGN_CHANGELOG.md` — Changelog detallado del rediseño

- Archivos modificados (14):
- `apps/web/tailwind.config.ts` — Paleta ampliada, shadows, animations, keyframes
- `apps/web/app/globals.css` — CSS variables, focus ring, scrollbar, table utilities
- `apps/web/app/providers.tsx` — ToastProvider + BetSlipProvider
- `apps/web/components/AppShell.tsx` — Reescritura: iconos, grupos nav, mobile, breadcrumbs
- `apps/web/components/ErrorBoundary.tsx` — Diseño mejorado con animación
- `apps/web/app/calendar/page.tsx` — Pills, skeleton, empty state
- `apps/web/app/match-analysis/page.tsx` — Badge, skeleton, botón "Añadir al Slip"
- `apps/web/app/odds-manual/page.tsx` — Toast, inputs mejorados
- `apps/web/app/pipeline-verification/page.tsx` — Card, Badge, skeleton
- `apps/web/app/odds-mapping-debug/page.tsx` — Card, skeleton, empty state
- `apps/web/app/ingest-observability/page.tsx` — Card, Button, Badge, skeleton
- `apps/web/app/evaluation-reports/page.tsx` — Card, Select, Input, skeleton
- `.claude/launch.json` — autoPort: true

- Resumen: Ver `md/codex/UI_REDESIGN_CHANGELOG.md` para auditoría de 18 problemas resueltos y detalle completo.

---

## 2026-03-09 — Winamax multi-mercado + UX formulario + fix bookmaker en match-analysis

- Objetivo de la sesion:
- Rehabilitar carga manual de Winamax para todos los mercados productivos, corregir UX de guardado en formulario manual y arreglar mezcla de bookmakers en `match-analysis`.

- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/api/app/schemas.py`
- `/Users/mzzo/git/apuesta/apps/api/app/routers/manual_odds.py`
- `/Users/mzzo/git/apuesta/apps/api/app/routers/match_analysis_v2.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_manual_odds_schema.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_match_analysis_v2_router.py`
- `/Users/mzzo/git/apuesta/apps/web/app/odds-manual/page.tsx`
- `/Users/mzzo/git/apuesta/apps/web/lib/constants.ts`
- `/Users/mzzo/git/apuesta/apps/web/components/AppShell.tsx`
- `/Users/mzzo/git/apuesta/packages/shared/types.ts`
- `/Users/mzzo/git/apuesta/.env`
- `/Users/mzzo/git/apuesta/README.md`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`

- Resumen de cambios:
- `manual-odds` backend pasa de payload OU fijo (`odd_over/odd_under`) a payload multi-mercado con `entries[]` por seleccion.
- Validacion por mercado en schema:
  - `OU_1_5/OU_2_5/OU_3_5` exige `OVER/UNDER` y linea exacta.
  - `MATCH_RESULT` exige `HOME/DRAW/AWAY`.
  - `BTTS` exige `YES/NO`.
- Compatibilidad hacia atras mantenida para el formato OU legacy (`odd_over`/`odd_under`).
- UI `odds-manual` actualizada:
  - selector de mercado,
  - inputs dinamicos por mercado,
  - limpieza de casillas al cambiar mercado/competicion,
  - limpieza de fila al guardar correctamente.
- UX fix de formulario manual:
  - validacion visible en pantalla cuando faltan cuotas o son invalidas (ya no falla en silencio),
  - soporte de decimales con coma o punto.
- `match-analysis` fix critico:
  - antes ignoraba `bookmaker` y mezclaba cuotas de otras casas (ej. `winamax_es` al pedir `stake`),
  - ahora filtra odds por bookmaker solicitado antes del pricing.
- Navegacion/labels actualizados para reflejar Winamax manual activo.

- Tests o validaciones ejecutadas:
- `npx tsc --noEmit` en `apps/web` (ok).
- `docker compose exec -T api pytest /app/tests/test_manual_odds_schema.py -q` → `6 passed`.
- `docker compose exec -T api pytest /app/tests/test_match_analysis_v2_router.py -q` → `2 passed`.
- `docker compose exec -T api pytest /app/tests -q` → `140 passed`.
- Verificacion runtime:
  - `admin/status` con `football_data_last_sync` activo en `PD/CL` tras refresh.
  - `match-analysis?competition=CL&bookmaker=stake` devuelve `best_bookmaker` solo `stake`.

- Resultado de la sesion:
- Completada con fix funcional en backend+frontend y documentacion sincronizada.

- Bloqueos o riesgos detectados:
- `odds-api.io` mantiene rate limits (`429`) que pueden dejar el analisis sin oportunidades si no hay snapshots recientes para el bookmaker seleccionado.
- `EL` puede quedar sin sync en algunos refresh por `football-data` (`403`) segun plan/token.

- Siguiente paso recomendado:
- Anadir en UI de `match-analysis` una nota explicita cuando no hay odds para el bookmaker seleccionado, para diferenciar claramente "sin valor" de "sin cobertura de cuotas".

## 2026-03-08 — Fix pipeline de datos (xG + Odds) y mejoras de ingesta

- Problema:
- La DB tenía 556 partidos pero 0 valores xG y 0 snapshots de odds. El modelo Poisson calculaba lambdas sin datos reales. El endpoint match-analysis no mostraba ningún partido porque filtraba los que no tenían odds.

- Causa raíz:
  1. Understat xG: el matching canónico en `_refresh_understat_xg()` usaba igualdad EXACTA del nombre canónico, diferente (y más restrictivo) que `resolve_team()` que usa substring matching. Solo "Celta Vigo" fallaba (1/20 equipos), pero sin diagnósticos era imposible ver si el pipeline funcionaba.
  2. Odds-API: `ODDS_API_IO_KEY` no configurada (default=None → RuntimeError). Además sin TeamMap entries para 'odds-api', la resolución fuzzy de equipos fallaba silenciosamente.
  3. Endpoint match-analysis: `if not match_book_odds: continue` saltaba TODOS los partidos sin odds, mostrando "no hay oportunidades de valor".

- Cambios realizados:

  **ingest_service.py — xG matching mejorado + diagnósticos:**
  - Nuevo método `_resolve_canonical_team_ids()` con fallback a substring matching (como `resolve_team()`). Resuelve "Celta Vigo" ("celta vigo" ⊂ "rc celta vigo").
  - 7 nuevas métricas diagnósticas: `team_match_exact`, `team_match_fuzzy`, `team_not_found`, `team_ambiguous`, `match_not_found`, `rows_skipped_no_change`, `finished_matches_in_db`.
  - Warnings con nombres de equipos no encontrados/ambiguos.
  - Catálogo de diagnósticos actualizado.

  **ingest_service.py — odds-api diagnósticos mejorados:**
  - Tracking de nombres de equipos no mapeados (unmapped_team_names).
  - Warning de mapping_miss ahora incluye los nombres de equipos que fallaron.

  **match_analysis_v2.py — mostrar TODOS los partidos:**
  - Partidos sin datos de modelo: se incluyen con basis="insufficient_data", lambdas=0.
  - Partidos sin odds: se incluyen con modelo pero opportunities=[].
  - Ya NO se saltan silenciosamente.

  **match-analysis/page.tsx — frontend actualizado:**
  - 3 estados visuales: con value bets (borde verde, expandido), sin odds (badge "Sin odds" amarillo), sin datos (badge "Sin datos" gris).
  - Partidos sin oportunidades se muestran colapsados con opacidad reducida.
  - Mensaje vacío cambiado de "no hay oportunidades de valor" a "no hay partidos programados".

  **settings.py — limpieza:**
  - Eliminados 6 settings legacy del endpoint consolidado: `VALUE_BETS_QUALITY_SPLIT_SCORE`, `VALUE_BETS_MIN_EDGE_HIGH_QUALITY`, `VALUE_BETS_MIN_EDGE_LOW_QUALITY`, `VALUE_BETS_MIN_MAPPING_CONFIDENCE`, `VALUE_BETS_MIN_SOURCE_COMPLETENESS`, `MATCH_ANALYSIS_MIN_EDGE`.

- Verificación: 128 tests pasan, frontend compila sin errores.

## 2026-03-08 — Consolidación de endpoints: 3 → 1

- Objetivo de la sesion:
- Eliminar endpoints redundantes (`/api/v1/value-bets` y `/api/v1/match-analysis` v1) y unificar en un solo endpoint (`/api/v1/match-analysis`) basado en la implementación v2 (la más completa).

- Motivación:
- `value-bets` solo cubría mercados OU con scoring simple y 1 bookmaker.
- `match-analysis` v1 cubría todos los mercados pero sin consenso, sin data quality, sin risk management.
- `match-analysis-v2` ya hacía todo lo anterior pero mejor: consenso multi-bookmaker, blended probabilities, composite scoring, risk-adjusted staking, skip reasons.
- Mantener los 3 era deuda técnica innecesaria (~900 líneas de código muerto).

- Archivos eliminados:
  - `apps/api/app/routers/value_bets.py` (318 líneas)
  - `apps/api/app/routers/match_analysis.py` (166 líneas)
  - `apps/api/app/services/valuebet_service.py` (389 líneas)
  - `apps/api/tests/test_value_bets_router.py` (51 líneas)
  - `apps/web/app/value-bets/page.tsx` (112 líneas)
  - `apps/web/components/BetCard.tsx` (componente solo usado por value-bets)

- Archivos modificados:

### Backend
  - `apps/api/app/services/common.py` — Añadida función `confidence_label()` (movida desde `valuebet_service.py`, renombrada sin underscore).
  - `apps/api/app/routers/match_analysis_v2.py` — Ruta cambiada de `/match-analysis-v2` a `/match-analysis`. Tag actualizado. Import de `confidence_label` apunta a `common.py`.
  - `apps/api/app/main.py` — Eliminados imports y registros de routers `value_bets` y `match_analysis` v1.
  - `apps/api/app/schemas.py` — Eliminados: `ValueBetItem`, `ValueBetsResponse`, `MarketOpportunityItem`, `MatchAnalysisItem`, `MatchAnalysisResponse`. Mantenidos: `MatchModelInfo`, todos los `Enhanced*`, `PricingInfo`, `RiskInfo`.
  - `apps/api/tests/test_valuebet_service.py` — Eliminados 19 tests de funciones borradas. Mantenidos tests de `common.py` (no_vig, ev, kelly, choose_side, confidence_label, poisson). Imports actualizados a `common.py`.
  - `apps/api/tests/test_risk_service.py` — Import de `fractional_kelly` cambiado de `valuebet_service` a `common`.
  - `apps/api/scripts/report_structure_penalty_eval.py` — Import de `confidence_label` cambiado a `common`.

### Frontend
  - `apps/web/app/match-analysis/page.tsx` — Eliminado toggle v1/v2, componentes `OpportunityRow` y `MatchCard` de v1. Ahora siempre usa la vista enhanced.
  - `apps/web/lib/api.ts` — Eliminadas `fetchValueBets` y `fetchMatchAnalysis` (v1). `fetchMatchAnalysisV2` renombrada a `fetchMatchAnalysis` con URL `/api/v1/match-analysis`.
  - `apps/web/components/AppShell.tsx` — Eliminado link "Value Bets" del sidebar.
  - `apps/web/lib/constants.ts` — Eliminada constante `VALUE_BET_MARKETS`.
  - `packages/shared/types.ts` — Eliminadas interfaces: `ValueBetItem`, `ValueBetsResponse`, `MarketOpportunityItem`, `MatchAnalysisItem`, `MatchAnalysisResponse`.

- Tests o validaciones ejecutadas:
  - `pytest tests/ -x -q` → `128 passed in 0.43s`
  - `npm run build` → compilación + typecheck OK
  - Rutas generadas: `/match-analysis` presente, `/value-bets` ausente

- Resultado de la sesion:
  - Completada. 6 archivos eliminados, 13 modificados. ~900 líneas eliminadas. Endpoint unificado funcional.

- Siguiente paso recomendado:
  - Hacer refresh de datos y verificar el endpoint unificado end-to-end con datos reales.

## 2026-03-08 — Auditoría post-Fase 5 + fixes

- Objetivo de la sesion:
- Ejecutar auditoría técnica profunda post-Fase 5 basada en `AUDIT_POST_FASE5.md`, generar versión extendida v2 y aplicar fixes de código priorizados por severidad.

- Archivos modificados:

### 1. `.env.example` — Secretos expuestos (CRÍTICO)
- **Problema**: Tokens reales de `FOOTBALL_DATA_TOKEN` y `ODDS_API_IO_KEY` estaban commiteados en el repo.
- **Fix**: Reemplazados por placeholders (`your-football-data-token-here`, `your-odds-api-key-here`).

### 2. `apps/api/app/dependencies.py` — verify_admin open access
- **Problema original**: Sin `ADMIN_API_KEY` configurada, cualquier request pasaba como admin.
- **Fix inicial**: Bloquear todos los endpoints admin cuando `ADMIN_API_KEY` está vacía (403).
- **Revertido**: El bloqueo total impedía hacer refresh en desarrollo local. Comportamiento final: sin key = acceso abierto (local/dev); con key = requiere header `X-Admin-Key`.

### 3. `apps/api/app/main.py` — Startup warning ADMIN_API_KEY
- **Fix inicial**: Añadido `logger.warning` en lifespan cuando `ADMIN_API_KEY` no está configurada.
- **Revertido**: Eliminado junto con la reversión de verify_admin. Warning innecesario para dev local.

### 4. `apps/api/app/routers/health.py` — Health check con verificación de DB
- **Problema**: El health check devolvía `{"status": "ok"}` siempre, sin verificar la base de datos.
- **Fix**: Reescrito para ejecutar `SELECT 1` contra la DB. Devuelve 503 con `{"status": "degraded", "database": "unreachable"}` si la DB no responde.

### 5. `apps/api/app/schemas.py` — Campo database en HealthResponse
- **Fix**: Añadido campo `database: str = 'ok'` a `HealthResponse` para soportar el nuevo health check.

### 6. `apps/api/app/providers/odds_api_io_provider.py` — Rate limit + jitter
- **Problema 1**: Flag `rate_limited` era permanente — una vez activado por 429, el provider quedaba muerto hasta reinicio.
- **Fix**: Auto-reset tras 5 minutos de cooldown usando `time.monotonic()` y `_rate_limited_at` timestamp.
- **Problema 2**: Backoff exponencial sin jitter causa thundering herd.
- **Fix**: Jitter aleatorio en `_sleep_backoff`: `base * (0.5 + random() * 0.5)`.

### 7. `apps/api/app/providers/football_data_provider.py` — Jitter en backoff
- **Problema**: Mismo thundering herd que odds_api.
- **Fix**: Añadido `import random` y jitter en `_sleep_backoff` con misma fórmula.

### 8. `apps/api/app/providers/understat_provider.py` — Timeout + jitter
- **Problema 1**: Requests de scraping podían colgar indefinidamente (sin timeout).
- **Fix**: Timeout configurable via `SIGALRM` (30s por defecto). Función `_fetch_with_timeout` con cleanup de signal handler en `finally`.
- **Problema 2**: Backoff sin jitter.
- **Fix**: Jitter con misma fórmula que los otros providers.

### 9. `docker-compose.yml` — Restart policies
- **Problema**: Los servicios no tenían política de reinicio.
- **Fix**: Añadido `restart: unless-stopped` a los 3 servicios (postgres, api, web).
- **Bug introducido y corregido**: El `restart:` del servicio `web` se insertó en posición incorrecta (entre `dockerfile:` y `args:` dentro de `build:`), rompiendo el YAML. Corregido moviendo `restart:` después del bloque `build:` completo.

### 10. `apps/api/app/services/modeling_service.py` — Shrinkage + import math
- **Bug pre-existente**: Faltaba `import math` — causaba `NameError` en `test_poisson_formula`.
- **Fix**: Añadido `import math`.
- **Mejora**: Nueva función `get_league_avg_xg_split()` que calcula promedios de xG ofensivo y defensivo por separado (en vez de usar `league_avg_xg / 2` para ambos).
- **Mejora**: `_apply_shrinkage` acepta priors separados `league_avg_xgf` y `league_avg_xga` para shrinkage más preciso.

### 11. `md/codex/AUDIT_POST_FASE5_v2.md` — Documento de auditoría extendida
- **Creado**: Auditoría profunda cubriendo 6 áreas nuevas no cubiertas en v1:
  - §9 Seguridad/secretos
  - §10 Resiliencia de providers
  - §11 Gaps de test coverage
  - §12 Deployment/ops
  - §13 Frontend
  - §14 Soundness matemática
  - §15 Resumen de severidad
  - §16 Propuesta Fase 6 actualizada

### 12. `.claude/launch.json` — Config de dev servers
- **Creado**: Configuración de servidores de desarrollo para preview (API uvicorn + web npm).

- Tests o validaciones ejecutadas:
- `pytest -x -q tests/` → `147 passed in 0.38s` (después de todos los fixes).
- Verificación manual de endpoints: `/health` → ok, `/api/v1/value-bets` y `/api/v1/calendar` → responden (DB vacía por falta de refresh).

- Hallazgos adicionales:
- `value_bets` y `match_analysis` v1 son redundantes teniendo `match_analysis_v2`. v2 cubre todos los mercados con consenso multi-bookmaker, Kelly avanzado y composite scoring.

- Bloqueos detectados durante la sesión:
- PostgreSQL no estaba corriendo → resuelto con `docker compose up postgres -d`.
- Puerto 8000 ocupado por conflicto entre uvicorn local y container Docker `apuesta-api`.
- YAML roto en docker-compose.yml → corregido.

- Resultado de la sesion:
- Auditoría v2 completada. 10 fixes aplicados, 2 revertidos parcialmente (verify_admin + startup warning). 147/147 tests en verde.

- Siguiente paso recomendado:
- Hacer refresh de datos (`POST /admin/refresh`) y verificar pipeline completo end-to-end.
- Evaluar eliminación de endpoints redundantes (`value_bets`, `match_analysis` v1).

## 2026-03-07 15:11:06 CET
- Objetivo de la sesion:
- Revalidar coherencia real tras cierre formal de Fase 5 (sin abrir trabajo nuevo) y dejar trazabilidad final de cierre.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- reejecucion de checks tecnicos de coherencia del cierre de Fase 5.
- actualizacion menor de `PROJECT_STATE.md` (timestamp + nota de revalidacion repetida en checklist final).
- registro de esta sesion de cierre en `WORKLOG.md`.
- Tests o validaciones ejecutadas:
- `rg -n "_market_readiness_evidence_from_db|configured_enabled|configured_activation_reason|readiness_blocked::" /Users/mzzo/git/apuesta/apps/api /Users/mzzo/git/apuesta/apps/web /Users/mzzo/git/apuesta/packages/shared`
- Resultado: referencias coherentes en backend/shared/tests.
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests`
- Resultado: `147 passed in 0.47s`.
- `npm run build` (workdir `/Users/mzzo/git/apuesta/apps/web`)
- Resultado: build/typecheck OK.
- Resultado de la sesion:
- Completada. Cierre formal de Fase 5 revalidado en verde.
- Bloqueos o riesgos detectados:
- El readiness/activacion experimental depende de evidencia persistida; sin snapshots/reportes frecuentes puede infraestimar readiness.
- Siguiente paso recomendado:
- decidir explicitamente entre abrir fase experimental real (pipeline completo) o mantener modo observabilidad para corners/cards.

## 2026-03-07 15:08:40 CET
- Objetivo de la sesion:
- Ejecutar cierre formal de Fase 5 sin abrir trabajo nuevo: validar coherencia real, dejar checklist final y actualizar estado/riesgos.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- validacion de coherencia real completada sobre el estado final de subfases 5.1-5.9.
- `PROJECT_STATE.md` actualizado para marcar Fase 5 como cerrada formalmente.
- añadido checklist final de cierre de fase (contrato, politica, pruebas y build).
- deuda/riesgos afinados con hallazgos de coherencia:
- `RefreshRequest.markets` aun limitado a mercados productivos.
- UI de observabilidad aun no separa visualmente estado configurado vs estado efectivo.
- Tests o validaciones ejecutadas:
- `rg -n "_market_readiness_evidence_from_db|configured_enabled|configured_activation_reason|readiness_blocked::" /Users/mzzo/git/apuesta/apps/api /Users/mzzo/git/apuesta/apps/web /Users/mzzo/git/apuesta/packages/shared`
- Resultado: referencias coherentes (sin uso de helper legacy en codigo activo).
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests`
- Resultado: `147 passed in 0.53s`.
- `npm run build` (workdir `/Users/mzzo/git/apuesta/apps/web`)
- Resultado: build/typecheck OK.
- Resultado de la sesion:
- Completada. Cierre formal de Fase 5 ejecutado con validacion tecnica en verde.
- Bloqueos o riesgos detectados:
- El readiness/activacion experimental depende de evidencia persistida; sin persistencia frecuente puede infraestimar readiness.
- Siguiente paso recomendado:
- Decidir de forma explicita si abrir fase experimental real (pipeline completo) o mantener modo observabilidad controlada.

## 2026-03-07 03:29:36 CET
- Objetivo de la sesion:
- Ejecutar subfase 5.9: conectar readiness con politica de activacion gradual y auditable para mercados experimentales.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/api/app/services/market_catalog_service.py`
- `/Users/mzzo/git/apuesta/apps/api/app/routers/admin.py`
- `/Users/mzzo/git/apuesta/apps/api/app/services/ingest_service.py`
- `/Users/mzzo/git/apuesta/apps/api/app/services/pricing_service.py`
- `/Users/mzzo/git/apuesta/apps/api/app/schemas.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_market_catalog_service.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_admin_router.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_ingest_service_diagnostics.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_pricing_service.py`
- `/Users/mzzo/git/apuesta/packages/shared/types.ts`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- `market_catalog_service` ahora publica estado de activacion configurado vs efectivo:
- `configured_enabled` / `configured_activation_reason`,
- `enabled` / `activation_reason` (politica efectiva por readiness).
- para mercados experimentales se aplica gate gradual: si hay config pero no readiness completo, el mercado queda deshabilitado efectivamente con motivo auditable `readiness_blocked::<reason>`.
- agregador de evidencia historica movido a `collect_market_readiness_evidence(...)` en `market_catalog_service` y reutilizado por router admin e ingesta.
- `resolve_requested_market_keys(...)` y `classify_pricing_input_markets(...)` admiten `readiness_evidence` y aplican la misma politica.
- tests de catalogo/admin/ingesta/pricing actualizados para cubrir la nueva politica.
- Tests o validaciones ejecutadas:
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_market_catalog_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_admin_router.py /Users/mzzo/git/apuesta/apps/api/tests/test_ingest_service_diagnostics.py /Users/mzzo/git/apuesta/apps/api/tests/test_pricing_service.py`
- Resultado: `43 passed in 0.50s`.
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests`
- Resultado: `147 passed in 0.41s`.
- `npm run build` (workdir `/Users/mzzo/git/apuesta/apps/web`)
- Resultado: build/typecheck OK.
- Resultado de la sesion:
- Completada. Subfase 5.9 cerrada con checkpoint estable.
- Bloqueos o riesgos detectados:
- La activacion efectiva experimental sigue dependiendo de evidencia historica disponible; sin persistencia frecuente de diagnosticos/reportes se puede bloquear por falta de evidencia.
- Siguiente paso recomendado:
- Cerrar Fase 5 con checklist operativo/documental y decidir si abrir una fase de pipeline experimental real o mantener corners/cards en modo observabilidad.

## 2026-03-07 03:00:38 CET
- Objetivo de la sesion:
- Ejecutar y cerrar subfase 5.8: derivar readiness experimental desde evidencia operativa persistida y dejar contrato estable en API/tests.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/api/app/services/market_catalog_service.py`
- `/Users/mzzo/git/apuesta/apps/api/app/routers/admin.py`
- `/Users/mzzo/git/apuesta/apps/api/app/schemas.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_market_catalog_service.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_admin_router.py`
- `/Users/mzzo/git/apuesta/packages/shared/types.ts`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- `market_catalog_service` ahora calcula gates de readiness experimental con evidencia (`ingestion/pricing/settlement`) en lugar de razones estaticas.
- se añadió bloque tipado `readiness.evidence` al contrato admin para trazabilidad por mercado.
- `admin_market_catalog` agrega evidencia desde DB (`ingest_diagnostics_runs` y `evaluation_reports`) mediante helper `_market_readiness_evidence_from_db(...)`.
- tests de mercado/admin actualizados para el nuevo contrato y para validar agregacion real de evidencia por mercado.
- Tests o validaciones ejecutadas:
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_market_catalog_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_admin_router.py`
- Resultado: `15 passed in 0.34s`.
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests`
- Resultado: `145 passed in 0.41s`.
- `npm run build` (workdir `/Users/mzzo/git/apuesta/apps/web`)
- Resultado: build/typecheck OK.
- Resultado de la sesion:
- Completada. Subfase 5.8 cerrada con checkpoint estable.
- Bloqueos o riesgos detectados:
- La evidencia usa ventanas recientes (ultimas corridas/reportes) y depende de persistencia; si hay baja frecuencia de snapshots/reportes, puede infraestimar readiness.
- Siguiente paso recomendado:
- Iniciar subfase 5.9 para usar el readiness evidenciado como gate operativo de activacion gradual (politica auditable).

## 2026-03-07 02:51:04 CET
- Objetivo de la sesion:
- Ejecutar subfase 5.7: exponer semaforo de readiness por mercado en UI admin usando el contrato de `admin/market-catalog`.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/web/lib/api.ts`
- `/Users/mzzo/git/apuesta/apps/web/app/ingest-observability/page.tsx`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- cliente web API: nuevo `fetchAdminMarketCatalog(...)` en `lib/api.ts`.
- UI admin `/ingest-observability` ahora consulta catálogo de mercados y muestra tabla semáforo por mercado con:
- estado de activación (`enabled` + `activation_reason`),
- gates de readiness (`ingestion`, `pricing`, `settlement`),
- estado agregado (`ready_for_activation`),
- `blockers` de troubleshooting.
- se reutiliza el contrato readiness definido en subfase 5.6; no se alteró backend.
- Tests o validaciones ejecutadas:
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests`
- Resultado: `143 passed in 0.52s`.
- `npm run build` (workdir `/Users/mzzo/git/apuesta/apps/web`)
- Resultado: build/typecheck OK.
- Resultado de la sesion:
- Completada. Subfase 5.7 cerrada con checkpoint estable.
- Bloqueos o riesgos detectados:
- El readiness experimental sigue siendo estático (reglas declarativas), no calculado desde evidencia operativa histórica por mercado.
- Siguiente paso recomendado:
- Iniciar subfase 5.8 para derivar readiness experimental desde datos operativos (`diagnostics`/runs) en lugar de reglas fijas.

## 2026-03-07 02:46:00 CET
- Objetivo de la sesion:
- Ejecutar subfase 5.6: definir contrato de readiness por mercado experimental (ingesta + pricing + settlement) para habilitacion gradual con gates explicitos.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/api/app/services/market_catalog_service.py`
- `/Users/mzzo/git/apuesta/apps/api/app/schemas.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_market_catalog_service.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_admin_router.py`
- `/Users/mzzo/git/apuesta/packages/shared/types.ts`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- `market_catalog_service` ahora agrega bloque `readiness` por mercado con gates explicitos:
- `ingestion`, `pricing`, `settlement` (`ready` + `reason`),
- `all_gates_ready`,
- `ready_for_activation`,
- `blockers`.
- mercados productivos quedan en readiness completo (`ready_for_activation=true`).
- mercados experimentales mantienen readiness bloqueado con razones tecnicas explicitas y blockers normalizados; si el mercado no esta habilitado, se anade blocker de activacion.
- schemas API y tipos compartidos (`packages/shared`) ampliados para contrato estable de readiness en `AdminMarketCatalogItem`.
- tests de servicio/router actualizados para validar el nuevo contrato y su comportamiento en mercados productivos/experimentales.
- Tests o validaciones ejecutadas:
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_market_catalog_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_admin_router.py`
- Resultado: `13 passed in 0.41s`.
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests`
- Resultado: `143 passed in 0.47s`.
- `npm run build` (workdir `/Users/mzzo/git/apuesta/apps/web`)
- Resultado: build/typecheck OK.
- Resultado de la sesion:
- Completada. Subfase 5.6 cerrada con checkpoint estable.
- Bloqueos o riesgos detectados:
- El readiness experimental se basa en reglas declarativas estaticas; aun no se calcula desde evidencia operativa historica por mercado.
- Siguiente paso recomendado:
- Iniciar subfase 5.7 para exponer semaforo de readiness por mercado en UI admin usando el contrato de `admin/market-catalog`.

## 2026-03-07 02:40:27 CET
- Objetivo de la sesion:
- Ejecutar subfase 5.5: añadir dry-run controlado de seleccion experimental sin stake/pick para validar contrato end-to-end en modo no productivo.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/api/app/services/evaluation_service.py`
- `/Users/mzzo/git/apuesta/apps/api/scripts/report_structure_penalty_eval.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_evaluation_service.py`
- `/Users/mzzo/git/apuesta/apps/web/app/evaluation-reports/page.tsx`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- `evaluation_service` incorpora `run_experimental_settlement_dry_run(...)` para simular settlement de mercados experimentales reutilizando `settle_selection_decision` y acumulando `skip_reasons`.
- `report_structure_penalty_eval` agrega flag CLI `--experimental-dry-run` (opt-in) y bloque nuevo `experimental_dry_run` en payload/markdown:
- `configured_markets`, `matches_with_candidates`, `candidates`, `settled`, `skip_reasons`.
- el dry-run no altera picks/ROI/stake: solo trazabilidad operativa.
- UI `/evaluation-reports` agrega bloque `Experimental dry run (sin picks)` para visualizar ese nuevo payload sin depender del JSON raw.
- tests unitarios ampliados para cubrir:
- dry-run con mercados experimentales (skip esperado),
- dry-run con mercado desconocido (reason `unsupported_market_for_settlement`).
- Tests o validaciones ejecutadas:
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_evaluation_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_admin_router.py`
- Resultado: `26 passed in 0.40s`.
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/python -m scripts.report_structure_penalty_eval --help`
- Resultado: CLI operativa; incluye flag `--experimental-dry-run`.
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests`
- Resultado: `143 passed in 0.40s`.
- `npm run build` (workdir `/Users/mzzo/git/apuesta/apps/web`)
- Resultado: build/typecheck OK.
- Resultado de la sesion:
- Completada. Subfase 5.5 cerrada con checkpoint estable.
- Bloqueos o riesgos detectados:
- El dry-run valida contrato de settlement, pero no existe aun pipeline productivo de pricing/modelado/riesgo para mercados experimentales.
- Siguiente paso recomendado:
- Iniciar subfase 5.6 para definir contrato de readiness por mercado experimental y gates de habilitacion gradual.

## 2026-03-07 02:33:53 CET
- Objetivo de la sesion:
- Ejecutar subfase 5.4: exponer `settlement_skip_reasons` de forma tipada en API admin y visible en UI de historico de evaluacion.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/api/app/schemas.py`
- `/Users/mzzo/git/apuesta/apps/api/app/routers/admin.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_admin_router.py`
- `/Users/mzzo/git/apuesta/packages/shared/types.ts`
- `/Users/mzzo/git/apuesta/apps/web/app/evaluation-reports/page.tsx`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- `AdminEvaluationReportDetailResponse` ahora incluye `settlement_skip_reasons` tipado (`dict/Record<string, number>`).
- `admin_evaluation_report_detail` extrae y sanea `settlement_skip_reasons` desde `report_payload` con helper dedicado (`_extract_settlement_skip_reasons`), manteniendo `report` raw para backward compatibility.
- tests admin ampliados para validar parseo, filtrado de valores invalidos y ordenado de motivos de skip.
- UI `/evaluation-reports` ahora muestra tabla dedicada `Settlement no liquidable (reasons)` con:
- reason key tecnica,
- etiqueta legible,
- conteo por motivo.
- parseo UI compatible con payload legacy (fallback a `report.settlement_skip_reasons`).
- Tests o validaciones ejecutadas:
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_admin_router.py /Users/mzzo/git/apuesta/apps/api/tests/test_evaluation_service.py`
- Resultado: `24 passed in 0.46s`.
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests`
- Resultado: `141 passed in 0.51s`.
- `npm run build` (workdir `/Users/mzzo/git/apuesta/apps/web`)
- Resultado: build/typecheck OK.
- Resultado de la sesion:
- Completada. Subfase 5.4 cerrada con checkpoint estable.
- Bloqueos o riesgos detectados:
- Sigue sin existir pipeline productivo para picks experimentales (modelado/pricing/riesgo); la subfase solo mejora contrato y observabilidad.
- Siguiente paso recomendado:
- Iniciar subfase 5.5 con dry-run controlado de seleccion experimental sin stake para validar readiness end-to-end.

## 2026-03-07 02:29:11 CET
- Objetivo de la sesion:
- Ejecutar subfase 5.3: definir contrato minimo de evaluacion/settlement para mercados experimentales con `skip_reason` explicito, sin habilitar picks productivos.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/api/app/services/evaluation_service.py`
- `/Users/mzzo/git/apuesta/apps/api/scripts/report_structure_penalty_eval.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_evaluation_service.py`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- `evaluation_service` incorpora `settle_selection_decision(...)` con contrato explicito de settlement (`settled`, `won`, `skip_reason`) y mantiene compatibilidad backward via `settle_selection(...)`.
- los mercados experimentales del catalogo (`CORNERS_OU_9_5`, `CARDS_OU_4_5`) pasan a fallback controlado de settlement con motivo `experimental_market_settlement_not_implemented`.
- el reporte historico `report_structure_penalty_eval` usa el nuevo contrato y añade `settlement_skip_reasons` al payload final para trazabilidad de descartes no liquidables.
- tests de evaluacion ampliados para cubrir:
- settlement normal en mercados soportados,
- stub de mercado experimental,
- razones de descarte en mercado/seleccion no soportados.
- Tests o validaciones ejecutadas:
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_evaluation_service.py`
- Resultado: `14 passed in 0.18s`.
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/python -m scripts.report_structure_penalty_eval --help`
- Resultado: CLI operativa.
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests`
- Resultado: `139 passed in 0.38s`.
- `npm run build` (workdir `/Users/mzzo/git/apuesta/apps/web`)
- Resultado: build/typecheck OK.
- Resultado de la sesion:
- Completada. Subfase 5.3 cerrada con checkpoint estable.
- Bloqueos o riesgos detectados:
- El contrato de settlement experimental ya existe, pero no hay aun pipeline de modelado/pricing/riesgo para generar selecciones experimentales reales.
- `settlement_skip_reasons` se persiste en payload de reporte, pero la UI todavia no lo muestra de forma dedicada.
- Siguiente paso recomendado:
- Iniciar subfase 5.4 para exponer `settlement_skip_reasons` en API/UI admin con etiquetado operativo.

## 2026-03-07 02:24:43 CET
- Objetivo de la sesion:
- Ejecutar y cerrar subfase 5.2: añadir hooks de gating diagnostico para mercados experimentales en ingesta/pricing sin romper flujos productivos.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/api/app/services/ingest_service.py`
- `/Users/mzzo/git/apuesta/apps/api/app/services/pricing_service.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_ingest_service_diagnostics.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_pricing_service.py`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- `ingest_service` clasifica mercados solicitados en `active`/`disabled`/`unknown` con `market_catalog_service` y feature flags (`resolve_requested_market_keys`).
- se agregan contadores estables en `diagnostics_summary`:
- `odds_markets_requested_active`, `odds_markets_requested_disabled`, `odds_markets_requested_unknown`.
- se amplian patrones de diagnostico raw con `discard_market_disabled__{market}` y se mantienen descartes explicitos para `unknown`.
- `pricing_service` agrega `classify_pricing_input_markets` para detectar mercados `disabled`/`unknown` presentes en snapshots de entrada y dejar traza operativa en logs.
- tests ampliados en ingesta/pricing para validar clasificacion y trazabilidad de mercados experimentales deshabilitados o desconocidos.
- Tests o validaciones ejecutadas:
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_ingest_service_diagnostics.py /Users/mzzo/git/apuesta/apps/api/tests/test_pricing_service.py`
- Resultado: `26 passed in 0.31s`.
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests`
- Resultado: `137 passed in 0.47s`.
- `npm run build` (workdir `/Users/mzzo/git/apuesta/apps/web`)
- Resultado: build/typecheck OK.
- Resultado de la sesion:
- Completada. Subfase 5.2 cerrada con checkpoint estable.
- Bloqueos o riesgos detectados:
- No existe aun pipeline funcional de picks para corners/cards (modelado/evaluacion/riesgo/settlement); 5.2 solo cubre discovery/gating/trazabilidad.
- Siguiente paso recomendado:
- Iniciar subfase 5.3 para definir contrato minimo de evaluacion/settlement experimental con `skip_reason` explicito y sin habilitar picks productivos.

## 2026-03-06 23:35:12 CET
- Objetivo de la sesion:
- Ejecutar subfase 5.1: crear puntos de extension de mercados experimentales (corners/cards) con feature flag y contrato discoverable, sin tocar flujos productivos actuales.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/api/app/core/settings.py`
- `/Users/mzzo/git/apuesta/apps/api/app/services/market_catalog_service.py`
- `/Users/mzzo/git/apuesta/apps/api/app/schemas.py`
- `/Users/mzzo/git/apuesta/apps/api/app/routers/admin.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_market_catalog_service.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_admin_router.py`
- `/Users/mzzo/git/apuesta/packages/shared/types.ts`
- `/Users/mzzo/git/apuesta/.env.example`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- nuevo servicio `market_catalog_service` con catalogo central de mercados:
- productivos: `OU_1_5`, `OU_2_5`, `OU_3_5`, `MATCH_RESULT`, `BTTS`,
- experimentales: `CORNERS_OU_9_5`, `CARDS_OU_4_5`.
- cada item expone metadatos de contrato (`group`, `selections`, `requires_line`, `default_line`, `support_level`, `enabled`, `activation_reason`).
- nuevos settings:
- `EXPERIMENTAL_MARKETS_ENABLED` (gate global),
- `EXPERIMENTAL_MARKETS` (lista csv de claves experimentales activas).
- endpoint admin nuevo:
- `GET /api/v1/admin/market-catalog` (query `include_experimental=true/false`), protegido por `verify_admin` como el resto de `/api/v1/admin/*`.
- esquemas API y tipos compartidos ampliados con `AdminMarketCatalogResponse`.
- tests nuevos/actualizados para servicio y router.
- Tests o validaciones ejecutadas:
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_market_catalog_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_admin_router.py`
- Resultado: `11 passed in 0.53s`.
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests`
- Resultado: `133 passed in 0.59s`.
- `npm run build` (workdir `/Users/mzzo/git/apuesta/apps/web`)
- Resultado: build/typecheck OK.
- Resultado de la sesion:
- Completada. Subfase 5.1 cerrada con checkpoint estable.
- Bloqueos o riesgos detectados:
- El catalogo experimental no implica soporte funcional: no hay aun ingesta/modelado/pricing/risk para corners/cards.
- Siguiente paso recomendado:
- Iniciar subfase 5.2 para introducir hooks de ingestion/pricing con descarte diagnostico explicito cuando mercados experimentales no esten activos.

## 2026-03-06 23:29:50 CET
- Objetivo de la sesion:
- Ejecutar subfase 4.10: cerrar decision sobre riesgo pendiente de scoring manteniendo pesos fijos con guardrails de test.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/api/app/services/valuebet_service.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_valuebet_service.py`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- `valuebet_service` declara politica fija de scoring en constantes:
- `AGREEMENT_GAP_FULL_PENALTY=0.20`
- `VALUE_QUALITY_WEIGHTS` (data_quality/freshness/agreement/mapping/source_completeness/odds_source).
- `compute_agreement_score` y `compute_value_quality_score` pasan a usar esas constantes sin cambiar contrato ni semantica funcional.
- Tests ampliados en `test_valuebet_service.py`:
- saturacion de `compute_agreement_score` en gap maximo,
- guardrail de suma de pesos (=1.0) y claves esperadas,
- guardrail de formula (`api_all_ones=0.98`, `manual_all_ones=1.0`),
- validacion de fallback cuando `mapping_confidence` y `source_completeness` no se informan.
- Tests o validaciones ejecutadas:
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_valuebet_service.py`
- Resultado: `32 passed in 0.24s`.
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests`
- Resultado: `128 passed in 0.56s`.
- Resultado de la sesion:
- Completada. Subfase 4.10 cerrada; Fase 4 queda cerrada.
- Bloqueos o riesgos detectados:
- Al mantener pesos fijos no existe tuning por entorno; cualquier ajuste futuro requiere cambio de codigo y recalibracion historica.
- Siguiente paso recomendado:
- Iniciar Fase 5 (subfase 5.1) definiendo puntos de extension/feature-flag para mercados experimentales corners/cards.

## 2026-03-06 23:23:09 CET
- Objetivo de la sesion:
- Ejecutar subfase 4.9: mostrar en UI comparativa por bin de calibracion filtered vs all para diagnostico fino.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/web/app/evaluation-reports/page.tsx`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- `evaluation-reports` incorpora tabla nueva `Bins calibración filtered vs all` sincronizada con selector de signal (`blended_prob` / `model_prob`).
- Se parsean y cruzan bins de:
- `report.calibration[signal].by_bin` (filtered),
- `report.calibration_all_selections[signal].by_bin` (all).
- La tabla muestra por bin: `count`, `avg_predicted_prob`, `empirical_hit_rate`, `abs_gap` y `coverage`.
- Sin cambios en backend/API/persistencia; solo consumo de payload existente.
- Tests o validaciones ejecutadas:
- `npm run build` (workdir `/Users/mzzo/git/apuesta/apps/web`)
- Resultado: build/typecheck OK; ruta `/evaluation-reports` compilada correctamente.
- Resultado de la sesion:
- Completada. Subfase 4.9 cerrada con checkpoint estable.
- Bloqueos o riesgos detectados:
- La comparativa por bin se muestra a nivel global por signal; no hay aun bins segmentados por confianza/goal feature quality.
- Siguiente paso recomendado:
- Evaluar subfase 4.10: decision de parametrizacion de pesos internos de quality scoring (`compute_value_quality_score` / `compute_agreement_score`).

## 2026-03-06 23:19:27 CET
- Objetivo de la sesion:
- Ejecutar subfase 4.8: exponer `selection_bias` y `selection_bias_by_*` en `/evaluation-reports` para cerrar la comparativa filtered-vs-all en UI.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/web/app/evaluation-reports/page.tsx`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- `evaluation-reports` ahora muestra bloque de sesgo de seleccion:
- tabla global `selection_bias` por signal (`blended_prob`, `model_prob`) con `filtered/all samples`, `coverage`, `ΔBrier`, `ΔECE`, `ΔMax gap`.
- tablas segmentadas:
- `selection_bias_by_confidence`
- `selection_bias_by_goal_feature_quality`
- ambas usan el selector de signal segmentado ya introducido en 4.7.
- Refactor de helpers de parsing en la pagina para soportar filas de sesgo global/segmentado.
- Sin cambios de API/backend: consumo de payload existente desde subfase 4.5.
- Tests o validaciones ejecutadas:
- `npm run build` (workdir `/Users/mzzo/git/apuesta/apps/web`)
- Resultado: build/typecheck OK; ruta `/evaluation-reports` compilada correctamente.
- Resultado de la sesion:
- Completada. Subfase 4.8 cerrada con checkpoint estable.
- Bloqueos o riesgos detectados:
- La UI de sesgo muestra gaps agregados; aun no hay comparativa visual de bins filtered vs all.
- Siguiente paso recomendado:
- Evaluar subfase 4.9: vista de calibracion por bin filtered-vs-all para diagnostico fino.

## 2026-03-06 23:16:41 CET
- Objetivo de la sesion:
- Ejecutar subfase 4.7: habilitar en UI alternancia de calibracion segmentada entre `blended_prob` y `model_prob`.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/web/app/evaluation-reports/page.tsx`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- `evaluation-reports` ahora incluye selector de signal segmentado (`blended_prob` / `model_prob`) dentro de `Snapshot calibracion`.
- Refactor de helpers en la pagina:
- tipo compartido `CalibrationSignal`,
- `buildSegmentCalibrationRows(...)` ahora recibe signal dinamico en vez de quedar fijo en `blended_prob`.
- El selector afecta a las dos tablas segmentadas:
- `Por confianza (...)`
- `Por goal feature quality (...)`
- Se mantiene compatibilidad con el payload ya persistido; no se tocaron contratos API ni backend.
- Tests o validaciones ejecutadas:
- `npm run build` (workdir `/Users/mzzo/git/apuesta/apps/web`)
- Resultado: build/typecheck OK; ruta `/evaluation-reports` compilada correctamente.
- Resultado de la sesion:
- Completada. Subfase 4.7 cerrada con checkpoint estable.
- Bloqueos o riesgos detectados:
- El bloque de sesgo `selection_bias*` existe en payload desde 4.5 pero aun no tiene visual dedicada en UI.
- Siguiente paso recomendado:
- Evaluar subfase 4.8: exponer `selection_bias` y `selection_bias_by_*` en `/evaluation-reports`.

## 2026-03-06 23:09:18 CET
- Objetivo de la sesion:
- Ejecutar subfase 4.6: limpiar hardcodes legacy de filtros y moverlos a configuracion sin romper contratos.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/api/app/core/settings.py`
- `/Users/mzzo/git/apuesta/apps/api/app/services/valuebet_service.py`
- `/Users/mzzo/git/apuesta/apps/api/app/routers/value_bets.py`
- `/Users/mzzo/git/apuesta/apps/api/app/routers/match_analysis.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_value_bets_router.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_valuebet_service.py`
- `/Users/mzzo/git/apuesta/.env.example`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- Nuevos settings para thresholds legacy:
- `VALUE_BETS_QUALITY_SPLIT_SCORE`
- `VALUE_BETS_MIN_EDGE_HIGH_QUALITY`
- `VALUE_BETS_MIN_EDGE_LOW_QUALITY`
- `VALUE_BETS_MIN_MAPPING_CONFIDENCE`
- `VALUE_BETS_MIN_SOURCE_COMPLETENESS`
- `MATCH_ANALYSIS_MIN_EDGE`
- `valuebet_service`:
- `choose_side(...)` y `evaluate_market(...)` ahora aceptan `min_edge` configurable (default backward-compatible `0.03`).
- `value_bets`:
- nuevo helper `_edge_threshold_from_quality(...)`.
- reemplazo de hardcodes `0.03/0.05/0.5/0.3` por settings.
- `evaluate_market` se ejecuta con `min_edge` base derivado de los thresholds configurados.
- `match_analysis` ahora pasa `settings.MATCH_ANALYSIS_MIN_EDGE` a `evaluate_all_markets(...)`.
- `.env.example` actualizado con las nuevas variables.
- Tests o validaciones ejecutadas:
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_value_bets_router.py /Users/mzzo/git/apuesta/apps/api/tests/test_valuebet_service.py`
- Resultado: `33 passed in 0.31s`.
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/python -m scripts.report_structure_penalty_eval --help`
- Resultado: CLI operativa.
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests`
- Resultado: `124 passed in 0.38s`.
- Resultado de la sesion:
- Completada. Subfase 4.6 cerrada con checkpoint estable.
- Bloqueos o riesgos detectados:
- Siguen embebidos algunos factores/ponderaciones internas en `compute_value_quality_score` y `compute_agreement_score` (no parametrizados en esta subfase).
- Siguiente paso recomendado:
- Iniciar subfase 4.7 para exponer en UI alternancia de calibracion segmentada `blended_prob` vs `model_prob`.

## 2026-03-06 23:04:20 CET
- Objetivo de la sesion:
- Ejecutar subfase 4.5: comparar calibracion de picks filtrados frente al universo completo de selecciones liquidadas para medir sesgo de seleccion.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/api/app/services/evaluation_service.py`
- `/Users/mzzo/git/apuesta/apps/api/scripts/report_structure_penalty_eval.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_evaluation_service.py`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- Nuevos helpers en `evaluation_service`:
- `compare_calibration_summaries(...)`
- `compare_grouped_calibration_summaries(...)`
- `report_structure_penalty_eval` ahora calcula calibracion en paralelo para:
- picks filtrados (`calibration`, `calibration_by_*`),
- todas las selecciones liquidadas con cuota valida (`calibration_all_selections`, `calibration_by_*_all_selections`).
- Nuevo bloque de comparativa de sesgo:
- `selection_bias` (global),
- `selection_bias_by_confidence`,
- `selection_bias_by_goal_feature_quality`.
- El markdown del reporte incorpora secciones de calibracion `all settled selections` y tabla `Selection Bias (Filtered vs All)`.
- El resumen CLI ahora imprime tambien `all_samples` y `coverage` de `blended_prob`.
- Tests o validaciones ejecutadas:
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_evaluation_service.py`
- Resultado: `12 passed in 0.16s`.
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/python -m scripts.report_structure_penalty_eval --help`
- Resultado: CLI operativa.
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests`
- Resultado: `120 passed in 0.44s`.
- Resultado de la sesion:
- Completada. Subfase 4.5 cerrada con checkpoint estable.
- Bloqueos o riesgos detectados:
- La comparativa de sesgo ya esta en payload/markdown/CLI, pero la pagina web `/evaluation-reports` aun no muestra estos nuevos bloques de forma dedicada.
- Siguiente paso recomendado:
- Iniciar subfase 4.6: revisar hardcodes residuales de filtros legacy y decidir cuales parametrizar.

## 2026-03-06 22:56:44 CET
- Objetivo de la sesion:
- Ejecutar subfase 4.4: exponer resumen de calibracion segmentada en la vista `/evaluation-reports` con visual compacta y sin cambiar contratos API.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/web/app/evaluation-reports/page.tsx`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- La pagina `/evaluation-reports` ahora renderiza un bloque `Snapshot calibracion` sobre el payload de detalle:
- tabla global por signal (`blended_prob`, `model_prob`) con `samples`, `brier`, `ece`, `max_abs_gap`.
- tablas segmentadas por confianza y por `goal_feature_quality`, cruzando rendimiento (`by_*`) con calibracion (`calibration_by_*`) de `blended_prob`.
- visualizacion de thresholds usados en corrida (`report.thresholds`) para contexto operativo.
- Se mantiene el panel JSON completo; no hubo cambios de API/backend ni migraciones.
- Tests o validaciones ejecutadas:
- `npm run build` (workdir `/Users/mzzo/git/apuesta/apps/web`)
- Resultado: build/typecheck OK; ruta `/evaluation-reports` compilada correctamente.
- Resultado de la sesion:
- Completada. Subfase 4.4 cerrada con checkpoint estable.
- Bloqueos o riesgos detectados:
- La UI segmentada muestra ECE de `blended_prob`; `model_prob` segmentado sigue consultable en JSON payload.
- No hay comparativa directa en UI entre calibracion sobre picks filtrados y universo completo.
- Siguiente paso recomendado:
- Iniciar subfase 4.5: comparar calibracion filtered vs all-selections para cuantificar sesgo de seleccion.

## 2026-03-06 22:47:41 CET
- Objetivo de la sesion:
- Ejecutar subfase 4.3: limpieza de hardcodes en umbrales y mover thresholds clave a configuracion para evaluacion/backtesting y confidence labeling.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/api/app/core/settings.py`
- `/Users/mzzo/git/apuesta/.env.example`
- `/Users/mzzo/git/apuesta/apps/api/app/services/valuebet_service.py`
- `/Users/mzzo/git/apuesta/apps/api/app/routers/value_bets.py`
- `/Users/mzzo/git/apuesta/apps/api/app/routers/match_analysis_v2.py`
- `/Users/mzzo/git/apuesta/apps/api/app/routers/match_analysis.py`
- `/Users/mzzo/git/apuesta/apps/api/app/services/evaluation_service.py`
- `/Users/mzzo/git/apuesta/apps/api/scripts/report_structure_penalty_eval.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_valuebet_service.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_evaluation_service.py`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- Nuevos settings para confidence tiers:
- `CONFIDENCE_HIGH_EDGE`, `CONFIDENCE_HIGH_PROB`, `CONFIDENCE_MEDIUM_EDGE`, `CONFIDENCE_MEDIUM_PROB`.
- Nuevos settings para tiers de penalizacion en evaluacion:
- `EVAL_PENALTY_TIER_LOW_MAX`, `EVAL_PENALTY_TIER_MEDIUM_MAX`.
- `_confidence_label(...)` ahora acepta thresholds configurables (con defaults backward-compatible).
- Routers y pipeline actualizados para usar settings en confidence labeling:
- `value-bets`, `match-analysis-v2`, `match-analysis` (via `evaluate_all_markets`).
- `penalty_tier(...)` en evaluacion ahora configurable; `report_structure_penalty_eval` usa settings y añade `thresholds` al payload de salida para trazabilidad.
- `.env.example` actualizado con las nuevas variables.
- Tests nuevos para validar:
- `_confidence_label` con defaults y thresholds custom.
- `penalty_tier` con thresholds custom.
- Tests o validaciones ejecutadas:
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_valuebet_service.py`
- Resultado inicial: `2 failed, 24 passed` (ajuste de normalizacion en `_confidence_label` corregido en la misma sesion).
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_evaluation_service.py`
- Resultado: `10 passed in 0.16s`.
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_valuebet_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_evaluation_service.py`
- Resultado final focalizado: `36 passed in 0.19s`.
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/python -m scripts.report_structure_penalty_eval --help`
- Resultado: CLI operativa.
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests`
- Resultado: `118 passed in 0.43s`.
- Resultado de la sesion:
- Completada. Subfase 4.3 cerrada con checkpoint estable.
- Bloqueos o riesgos detectados:
- Persisten hardcodes legacy en algun filtrado de `value-bets` (ej. `min_edge_required` por calidad) que no forman parte del bloque principal de evaluacion/reporting.
- Los thresholds son configurables por entorno, pero no hay UI/admin para editarlos en runtime.
- Siguiente paso recomendado:
- Iniciar subfase 4.4: exponer resumen de calibracion segmentada en `/evaluation-reports` con visual compacta.

## 2026-03-06 22:42:27 CET
- Objetivo de la sesion:
- Ejecutar subfase 4.2: extender el reporte historico con segmentacion de rendimiento/calibracion por `goal_feature_quality` y tiers de confianza.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/api/app/services/evaluation_service.py`
- `/Users/mzzo/git/apuesta/apps/api/scripts/report_structure_penalty_eval.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_evaluation_service.py`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- `EvaluationPick` ampliado con `goal_feature_quality` y `confidence_tier`.
- Nuevo helper `summarize_grouped_calibration(...)` para calcular calibracion por segmentos reutilizando `summarize_calibration`.
- `report_structure_penalty_eval` ahora:
- asigna `confidence_tier` por pick con `_confidence_label` (misma logica que `match-analysis-v2`),
- agrega bloques de rendimiento: `by_confidence_tier`, `by_goal_feature_quality`, `by_goal_feature_quality_confidence`,
- agrega bloques de calibracion segmentada: `calibration_by_confidence` y `calibration_by_goal_feature_quality`,
- mantiene compatibilidad del payload existente y enriquece el markdown con tablas por confianza/feature quality.
- Tests ampliados en `test_evaluation_service.py` para validar calibracion agrupada por segmento.
- Tests o validaciones ejecutadas:
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_evaluation_service.py`
- Resultado: `9 passed in 0.17s`.
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/python -m scripts.report_structure_penalty_eval --help`
- Resultado: CLI operativa.
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests`
- Resultado: `115 passed in 0.43s`.
- Resultado de la sesion:
- Completada. Subfase 4.2 cerrada con checkpoint estable.
- Bloqueos o riesgos detectados:
- La calibracion sigue calculandose sobre picks filtrados (no universo completo), con posible sesgo de seleccion.
- `confidence_tier` sigue basado en heuristica fija (`_confidence_label`) y no en umbrales configurables aun.
- Siguiente paso recomendado:
- Iniciar subfase 4.3: externalizar/parametrizar thresholds de evaluacion y backtesting para reducir hardcodes.

## 2026-03-06 22:38:35 CET
- Objetivo de la sesion:
- Ejecutar subfase 4.1: anadir calibracion por bins de probabilidad al reporte historico existente (`report_structure_penalty_eval`) sin romper el contrato actual.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/api/app/services/evaluation_service.py`
- `/Users/mzzo/git/apuesta/apps/api/scripts/report_structure_penalty_eval.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_evaluation_service.py`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- `EvaluationPick` ahora soporta `model_prob` y `blended_prob` para evaluacion probabilistica.
- Nuevo helper `summarize_calibration(...)` en `evaluation_service`:
- bins configurables (clamp 2..50),
- metricas `brier_score`, `ece`, `max_abs_gap`,
- detalle por bin `by_bin` con `avg_predicted_prob`, `empirical_hit_rate` y `abs_gap`.
- `report_structure_penalty_eval` actualizado:
- nuevo flag `--calibration-bins`,
- el payload JSON ahora incluye `calibration_bins` y bloque `calibration` para `blended_prob` y `model_prob`,
- el markdown agrega resumen de calibracion y tabla de bins (blended),
- resumen CLI incorpora `calibration_ece`.
- Tests ampliados en `test_evaluation_service.py` para validar bins, metricas y clamping de probabilidades.
- Tests o validaciones ejecutadas:
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_evaluation_service.py`
- Resultado: `8 passed in 0.15s`.
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/python -m scripts.report_structure_penalty_eval --help`
- Resultado: CLI operativo; flag `--calibration-bins` visible.
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests`
- Resultado: `114 passed in 0.44s`.
- Resultado de la sesion:
- Completada. Subfase 4.1 cerrada con checkpoint estable.
- Bloqueos o riesgos detectados:
- La calibracion se calcula sobre picks filtrados (no universo completo), con posible sesgo de seleccion.
- Aun no hay segmentacion por `goal_feature_quality`/confianza en el bloque de calibracion.
- Siguiente paso recomendado:
- Iniciar subfase 4.2: segmentar calibracion y rendimiento por `goal_feature_quality` y tiers de confianza.

## 2026-03-06 22:02:21 CET
- Objetivo de la sesion:
- Ejecutar subfase 3.9: cerrar gap de feature-quality en mercados de goles con marcadores explicitos de fallback/calidad en contratos API.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/api/app/services/models/base.py`
- `/Users/mzzo/git/apuesta/apps/api/app/services/modeling_service.py`
- `/Users/mzzo/git/apuesta/apps/api/app/services/pricing_service.py`
- `/Users/mzzo/git/apuesta/apps/api/app/schemas.py`
- `/Users/mzzo/git/apuesta/apps/api/app/routers/value_bets.py`
- `/Users/mzzo/git/apuesta/apps/api/app/routers/match_analysis_v2.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_data_quality.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_pricing_service.py`
- `/Users/mzzo/git/apuesta/packages/shared/types.ts`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- `DataQualityInfo` amplificado con campos operativos:
- `sample_min`, `xg_fallback_applied`, `goal_feature_quality`.
- Nuevo helper `goal_feature_quality_marker(...)` para clasificar calidad de features de goles:
- `FULL_XG`, `PARTIAL_XG`, `SHRUNK`, `SHRUNK_LOW_SAMPLE`, `LEAGUE_FALLBACK`, `LOW_SAMPLE`.
- `modeling_service` ahora calcula y propaga estos markers al construir `DataQualityInfo`.
- `pricing_service` incorpora los nuevos campos en `PricingResult` y en `rationale`.
- API responses actualizadas:
- `ValueBetItem` incluye markers de calidad/fallback de goles.
- `PricingInfo` en `match-analysis-v2` incluye los mismos markers para trazabilidad por seleccion.
- Tipos shared TS sincronizados con los nuevos campos.
- Tests o validaciones ejecutadas:
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_data_quality.py /Users/mzzo/git/apuesta/apps/api/tests/test_pricing_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_admin_router.py /Users/mzzo/git/apuesta/apps/api/tests/test_ingest_observability_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_ingest_service_diagnostics.py /Users/mzzo/git/apuesta/apps/api/tests/test_provider_resilience.py /Users/mzzo/git/apuesta/apps/api/tests/test_evaluation_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_value_bets_router.py /Users/mzzo/git/apuesta/apps/api/tests/test_valuebet_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_filter_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_risk_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_dixon_coles.py`
- Resultado: `112 passed in 0.53s`.
- `npm run build` (workdir `/Users/mzzo/git/apuesta/apps/web`)
- Resultado: build/typecheck OK.
- Resultado de la sesion:
- Completada. Subfase 3.9 cerrada con checkpoint estable.
- Bloqueos o riesgos detectados:
- Los nuevos markers ya estan en API, pero no tienen visualizacion dedicada en UI.
- Siguiente paso recomendado:
- Cerrar Fase 3 e iniciar Fase 4 con calibracion/probability bins sobre reportes historicos.

## 2026-03-06 21:57:23 CET
- Objetivo de la sesion:
- Ejecutar subfase 3.8: definir politica de retencion/purga para `ingest_diagnostics_runs` y baseline operativo de ejecucion periodica.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/api/app/core/settings.py`
- `/Users/mzzo/git/apuesta/apps/api/app/services/ingest_observability_service.py`
- `/Users/mzzo/git/apuesta/apps/api/app/routers/admin.py`
- `/Users/mzzo/git/apuesta/apps/api/app/schemas.py`
- `/Users/mzzo/git/apuesta/apps/api/scripts/purge_ingest_diagnostics_runs.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_admin_router.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_ingest_observability_service.py`
- `/Users/mzzo/git/apuesta/packages/shared/types.ts`
- `/Users/mzzo/git/apuesta/apps/web/lib/api.ts`
- `/Users/mzzo/git/apuesta/guides/INGEST_DIAGNOSTICS_V1.md`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- Nuevo setting operativo:
- `INGEST_DIAGNOSTICS_RETENTION_DAYS=30` (default).
- `ingest_observability_service` incorpora `purge_ingest_diagnostics_runs(...)` con:
- ventana por `retention_days`,
- filtro opcional por `diagnostics_version`,
- modo `dry_run`,
- respuesta estructurada (`matched_rows`, `deleted_rows`, `cutoff_utc`).
- Nuevo endpoint admin:
- `POST /api/v1/admin/ingest-diagnostics-runs/purge`
- params: `retention_days`, `diagnostics_version`, `dry_run` (default `true`).
- Nuevo script operativo para cron/job:
- `python -m scripts.purge_ingest_diagnostics_runs`
- Tipos/schemas backend y shared TS actualizados para respuesta de purge.
- Guida `INGEST_DIAGNOSTICS_V1.md` actualizada con contrato de purge y ejemplo cron.
- Tests o validaciones ejecutadas:
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_admin_router.py /Users/mzzo/git/apuesta/apps/api/tests/test_ingest_observability_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_ingest_service_diagnostics.py /Users/mzzo/git/apuesta/apps/api/tests/test_provider_resilience.py /Users/mzzo/git/apuesta/apps/api/tests/test_evaluation_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_data_quality.py /Users/mzzo/git/apuesta/apps/api/tests/test_value_bets_router.py /Users/mzzo/git/apuesta/apps/api/tests/test_valuebet_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_pricing_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_filter_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_risk_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_dixon_coles.py`
- Resultado: `109 passed in 0.57s`.
- `npm run build` (workdir `/Users/mzzo/git/apuesta/apps/web`)
- Resultado: build/typecheck OK.
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/python -m scripts.purge_ingest_diagnostics_runs --help`
- Resultado: CLI operativo con flags esperadas.
- Resultado de la sesion:
- Completada. Subfase 3.8 cerrada con checkpoint estable.
- Bloqueos o riesgos detectados:
- No hay scheduler interno; la ejecucion periodica depende de cron/job externo.
- Purga por dias no contempla politicas avanzadas por volumen o archivado.
- Siguiente paso recomendado:
- Subfase 3.9: revisar y cerrar gaps restantes de feature-quality de Fase 3; si no hay bloqueos, pasar a Fase 4.

## 2026-03-06 21:50:00 CET
- Objetivo de la sesion:
- Ejecutar subfase 3.7: exponer metadata versionada del catalogo de diagnosticos por API y conectar su consumo en la vista de observabilidad.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/api/app/services/ingest_service.py`
- `/Users/mzzo/git/apuesta/apps/api/app/schemas.py`
- `/Users/mzzo/git/apuesta/apps/api/app/routers/admin.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_admin_router.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_ingest_service_diagnostics.py`
- `/Users/mzzo/git/apuesta/packages/shared/types.ts`
- `/Users/mzzo/git/apuesta/apps/web/lib/api.ts`
- `/Users/mzzo/git/apuesta/apps/web/app/ingest-observability/page.tsx`
- `/Users/mzzo/git/apuesta/guides/INGEST_DIAGNOSTICS_V1.md`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- `ingest_service` incorpora catalogo metadata `v1`:
- `DIAGNOSTICS_SUMMARY_CATALOG_V1` (key + label + description)
- `DIAGNOSTICS_RAW_DYNAMIC_KEY_PATTERNS_V1`
- `build_diagnostics_catalog(version)`
- Nuevo endpoint admin:
- `GET /api/v1/admin/ingest-diagnostics-catalog` con soporte de query `diagnostics_version` y validacion de version.
- Nuevos schemas para el contrato del catalogo:
- `IngestDiagnosticsCatalogKey`
- `IngestDiagnosticsCatalogResponse`
- Tipos compartidos/frontend actualizados para consumo tipado del nuevo endpoint.
- UI `/ingest-observability` ahora consume el catalogo API para labels de summary (fallback local si la query falla).
- Guide `INGEST_DIAGNOSTICS_V1.md` actualizado con endpoint de catalogo metadata.
- Tests o validaciones ejecutadas:
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_admin_router.py /Users/mzzo/git/apuesta/apps/api/tests/test_ingest_service_diagnostics.py /Users/mzzo/git/apuesta/apps/api/tests/test_ingest_observability_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_provider_resilience.py /Users/mzzo/git/apuesta/apps/api/tests/test_evaluation_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_data_quality.py /Users/mzzo/git/apuesta/apps/api/tests/test_value_bets_router.py /Users/mzzo/git/apuesta/apps/api/tests/test_valuebet_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_pricing_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_filter_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_risk_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_dixon_coles.py`
- Resultado: `104 passed in 0.40s`.
- `npm run build` (workdir `/Users/mzzo/git/apuesta/apps/web`)
- Resultado: build/typecheck OK; `/ingest-observability` compilada correctamente.
- Resultado de la sesion:
- Completada. Subfase 3.7 cerrada con checkpoint estable.
- Bloqueos o riesgos detectados:
- El endpoint de catalogo esta bajo router admin (requiere auth admin cuando `ADMIN_API_KEY` esta activo).
- No existe aun endpoint publico/no-auth para exponer este metadata a terceros sin credenciales admin.
- Siguiente paso recomendado:
- Subfase 3.8: retencion/purga para `ingest_diagnostics_runs` + baseline operativo (job/automatizacion minima).

## 2026-03-06 21:40:50 CET
- Objetivo de la sesion:
- Ejecutar subfase 3.6: persistencia opcional de diagnosticos por corrida y consulta de historico de observabilidad de ingesta.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/api/app/models.py`
- `/Users/mzzo/git/apuesta/apps/api/alembic/versions/0003_ingest_diagnostics_runs.py`
- `/Users/mzzo/git/apuesta/apps/api/app/services/ingest_observability_service.py`
- `/Users/mzzo/git/apuesta/apps/api/app/routers/admin.py`
- `/Users/mzzo/git/apuesta/apps/api/app/schemas.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_admin_router.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_ingest_observability_service.py`
- `/Users/mzzo/git/apuesta/packages/shared/types.ts`
- `/Users/mzzo/git/apuesta/apps/web/lib/api.ts`
- `/Users/mzzo/git/apuesta/apps/web/app/ingest-observability/page.tsx`
- `/Users/mzzo/git/apuesta/guides/INGEST_DIAGNOSTICS_V1.md`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- Nuevo modelo/tabla `ingest_diagnostics_runs` para guardar corridas de refresh (`warnings`, `diagnostics_summary`, `diagnostics` raw y contexto season/competitions/markets).
- Migracion Alembic `0003_ingest_diagnostics_runs` agregada.
- Nuevo servicio `ingest_observability_service` para normalizar/persistir snapshots de diagnostico.
- `POST /api/v1/admin/refresh` ahora soporta `persist_diagnostics` (default `false`) y retorna `diagnostics_run_id` cuando se guarda corrida.
- Nuevos endpoints admin:
- `GET /api/v1/admin/ingest-diagnostics-runs`
- `GET /api/v1/admin/ingest-diagnostics-runs/{run_id}`
- Tipos/schemas backend y shared TS actualizados para el nuevo contrato.
- UI `/ingest-observability` ahora permite persistir corrida, listar historico y ver detalle persistido.
- Tests o validaciones ejecutadas:
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_ingest_observability_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_admin_router.py /Users/mzzo/git/apuesta/apps/api/tests/test_ingest_service_diagnostics.py /Users/mzzo/git/apuesta/apps/api/tests/test_provider_resilience.py /Users/mzzo/git/apuesta/apps/api/tests/test_evaluation_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_data_quality.py /Users/mzzo/git/apuesta/apps/api/tests/test_value_bets_router.py /Users/mzzo/git/apuesta/apps/api/tests/test_valuebet_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_pricing_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_filter_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_risk_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_dixon_coles.py`
- Resultado: `100 passed in 0.48s`.
- `npm run build` (workdir `/Users/mzzo/git/apuesta/apps/web`)
- Resultado: build/typecheck OK; ruta `/ingest-observability` generada correctamente.
- Resultado de la sesion:
- Completada. Subfase 3.6 cerrada con checkpoint estable.
- Bloqueos o riesgos detectados:
- Requiere aplicar migracion `0003_ingest_diagnostics_runs` antes de usar persistencia historica.
- Persistencia sigue siendo opt-in por request (`persist_diagnostics=true`).
- No existe aun politica de retencion/purga del historico.
- Siguiente paso recomendado:
- Subfase 3.7: exponer metadata versionada del catalogo de diagnosticos por API (claves estables + descripcion) para clientes externos.

## 2026-03-06 21:33:31 CET
- Objetivo de la sesion:
- Ejecutar subfase 3.5: documentar catalogo v1 de diagnosticos y exponer vista dedicada de observabilidad de ingesta en web.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/web/components/AppShell.tsx`
- `/Users/mzzo/git/apuesta/apps/web/app/ingest-observability/page.tsx`
- `/Users/mzzo/git/apuesta/guides/INGEST_DIAGNOSTICS_V1.md`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- Navegacion lateral actualizada con acceso `Observabilidad Ingesta`.
- Nueva pagina `/ingest-observability`:
- ejecuta refresh admin.
- muestra `diagnostics_version`, `diagnostics_summary` y `diagnostics` raw por fuente.
- muestra warnings y estados de error de refresh.
- Documentacion formal agregada en `guides/INGEST_DIAGNOSTICS_V1.md` para contrato estable `diagnostics_summary` bajo `diagnostics_version=v1`.
- Tests o validaciones ejecutadas:
- `npm run build` (workdir `/Users/mzzo/git/apuesta/apps/web`)
- Resultado: build/typecheck OK; ruta `/ingest-observability` generada.
- Resultado de la sesion:
- Completada. Subfase 3.5 cerrada con checkpoint estable.
- Bloqueos o riesgos detectados:
- Los diagnosticos seguian siendo solo por corrida en respuesta (sin historico DB) al cierre de esta subfase.
- Siguiente paso recomendado:
- Subfase 3.6: persistencia opcional por corrida para observabilidad de ingesta + consulta historica admin.

## 2026-03-06 21:30:25 CET
- Objetivo de la sesion:
- Ejecutar subfase 3.4: estabilizar catalogo/versionado de metricas de diagnostico y mostrar resumen legible en UI admin.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/api/app/services/ingest_service.py`
- `/Users/mzzo/git/apuesta/apps/api/app/routers/admin.py`
- `/Users/mzzo/git/apuesta/apps/api/app/schemas.py`
- `/Users/mzzo/git/apuesta/packages/shared/types.ts`
- `/Users/mzzo/git/apuesta/apps/web/components/AppShell.tsx`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_ingest_service_diagnostics.py`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- `ingest_service` incorpora:
- constante `DIAGNOSTICS_VERSION = v1`.
- helper `build_diagnostics_summary(diagnostics)` con claves estables (resumen agregado independiente de claves dinamicas).
- `admin_refresh` ahora devuelve en `RefreshResponse`:
- `diagnostics_version`
- `diagnostics_summary`
- `schemas.py` y tipos compartidos TS (`RefreshResponse`) actualizados con los nuevos campos.
- UI admin (`AppShell`) muestra resumen compacto post-refresh:
- matches upserted
- snapshots insertados
- eventos matcheados/in-scope
- descartes totales
- tests ampliados para validar resumen estable (`build_diagnostics_summary`).
- Tests o validaciones ejecutadas:
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_ingest_service_diagnostics.py /Users/mzzo/git/apuesta/apps/api/tests/test_provider_resilience.py /Users/mzzo/git/apuesta/apps/api/tests/test_admin_router.py /Users/mzzo/git/apuesta/apps/api/tests/test_pricing_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_filter_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_risk_service.py`
- Resultado: `49 passed in 0.45s`.
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_ingest_service_diagnostics.py /Users/mzzo/git/apuesta/apps/api/tests/test_provider_resilience.py /Users/mzzo/git/apuesta/apps/api/tests/test_admin_router.py /Users/mzzo/git/apuesta/apps/api/tests/test_evaluation_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_data_quality.py /Users/mzzo/git/apuesta/apps/api/tests/test_value_bets_router.py /Users/mzzo/git/apuesta/apps/api/tests/test_valuebet_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_pricing_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_filter_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_risk_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_dixon_coles.py`
- Resultado: `97 passed in 0.47s`.
- `npm run build` (workdir `/Users/mzzo/git/apuesta/apps/web`)
- Resultado: build/typecheck OK.
- Resultado de la sesion:
- Completada. Subfase 3.4 cerrada con checkpoint estable.
- Bloqueos o riesgos detectados:
- `diagnostics_summary` estabiliza KPIs base, pero las claves dinamicas completas de `diagnostics` aun no tienen documentacion externa formal.
- El resumen UI actual es banner post-refresh en shell; aun no hay pagina dedicada de observabilidad de ingesta.
- Siguiente paso recomendado:
- Subfase 3.5: documentar catalogo `v1` y mover/duplicar resumen a vista admin dedicada de observabilidad.

## 2026-03-06 21:26:24 CET
- Objetivo de la sesion:
- Ejecutar subfase 3.3: anadir trazas semanticas de cobertura y causas de descarte por fase en la ingesta de odds.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/api/app/services/ingest_service.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_ingest_service_diagnostics.py`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- `ingest_service.refresh_odds_stake` ahora agrega metricas semanticas en `diagnostics`:
- cobertura de payload por mercado/bookmaker (`events_with_market__*`, `events_with_bookmaker__*`).
- cobertura efectiva de insercion (`events_inserted_market__*`, `events_inserted_bookmaker__*`, `odds_snapshots_inserted_market__*`, `odds_snapshots_inserted_bookmaker__*`).
- causas de descarte por fase:
- `discard_competition_out_of_scope`
- `discard_mapping_failure`
- `discard_match_link_missing`
- `discard_no_odds_payload`
- `discard_no_requested_market_lines`
- `discard_rate_limited`
- `discard_max_events_reached`
- trazas de hint de competicion (`events_competition_hint__*`, `events_without_competition_hint`).
- helper `_diag_segment` para normalizar segmentos dinamicos de metricas.
- tests ampliados con validacion de normalizacion de claves de diagnostico.
- Tests o validaciones ejecutadas:
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_ingest_service_diagnostics.py /Users/mzzo/git/apuesta/apps/api/tests/test_provider_resilience.py /Users/mzzo/git/apuesta/apps/api/tests/test_admin_router.py /Users/mzzo/git/apuesta/apps/api/tests/test_pricing_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_filter_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_risk_service.py`
- Resultado: `48 passed in 0.44s`.
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_ingest_service_diagnostics.py /Users/mzzo/git/apuesta/apps/api/tests/test_provider_resilience.py /Users/mzzo/git/apuesta/apps/api/tests/test_admin_router.py /Users/mzzo/git/apuesta/apps/api/tests/test_evaluation_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_data_quality.py /Users/mzzo/git/apuesta/apps/api/tests/test_value_bets_router.py /Users/mzzo/git/apuesta/apps/api/tests/test_valuebet_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_pricing_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_filter_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_risk_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_dixon_coles.py`
- Resultado: `96 passed in 0.46s`.
- Resultado de la sesion:
- Completada. Subfase 3.3 cerrada con checkpoint estable.
- Bloqueos o riesgos detectados:
- Las nuevas metricas siguen siendo dinamicas en clave (`__{segment}`), aun sin catalogo formal versionado.
- `diagnostics` sigue siendo por corrida (no historico persistente en DB).
- Siguiente paso recomendado:
- Subfase 3.4: definir catalogo estable de metricas y presentar resumen legible en UI admin.

## 2026-03-06 21:20:43 CET
- Objetivo de la sesion:
- Ejecutar subfase 3.2: enriquecer diagnosticos de mapeo/provenance por fuente en ingesta y exponerlos de forma estructurada en `admin refresh`.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/api/app/services/ingest_service.py`
- `/Users/mzzo/git/apuesta/apps/api/app/routers/admin.py`
- `/Users/mzzo/git/apuesta/apps/api/app/schemas.py`
- `/Users/mzzo/git/apuesta/packages/shared/types.ts`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_ingest_service_diagnostics.py`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- `IngestService` ahora mantiene y expone `runtime_diagnostics` estructurado (`consume_diagnostics`) ademas de warnings.
- `refresh_matches`/`refresh_odds_stake` ahora acumulan contadores por fuente:
- `football-data.org`: competiciones solicitadas, partidos recibidos/upserted, faltantes de nombre.
- `odds-api.io`: flujo de eventos, estado de mapeo (`resolved/not_found/ambiguous`), eventos sin match/sin odds, snapshots insertados, rate-limit.
- `understat`: filas recibidas y aplicadas de xG.
- Se anadio clasificacion explicita de fallo de mapeo en odds-api (`ambiguous` vs `not_found`) para reducir ambiguedad operacional.
- `admin_refresh` limpia diagnosticos stale al inicio y devuelve `diagnostics` en `RefreshResponse`.
- `schemas.py` y tipos compartidos (`RefreshResponse`) actualizados con campo `diagnostics`.
- Tests nuevos en `test_ingest_service_diagnostics.py` para la clasificacion de mapeo auxiliar.
- Tests o validaciones ejecutadas:
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_ingest_service_diagnostics.py /Users/mzzo/git/apuesta/apps/api/tests/test_provider_resilience.py /Users/mzzo/git/apuesta/apps/api/tests/test_admin_router.py /Users/mzzo/git/apuesta/apps/api/tests/test_pricing_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_filter_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_risk_service.py`
- Resultado: `47 passed in 0.45s`.
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_ingest_service_diagnostics.py /Users/mzzo/git/apuesta/apps/api/tests/test_provider_resilience.py /Users/mzzo/git/apuesta/apps/api/tests/test_admin_router.py /Users/mzzo/git/apuesta/apps/api/tests/test_evaluation_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_data_quality.py /Users/mzzo/git/apuesta/apps/api/tests/test_value_bets_router.py /Users/mzzo/git/apuesta/apps/api/tests/test_valuebet_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_pricing_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_filter_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_risk_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_dixon_coles.py`
- Resultado: `95 passed in 0.44s`.
- `npm run build` (workdir `/Users/mzzo/git/apuesta/apps/web`)
- Resultado: build/typecheck OK en web tras actualizar tipos compartidos.
- Resultado de la sesion:
- Completada. Subfase 3.2 cerrada con checkpoint estable.
- Bloqueos o riesgos detectados:
- `diagnostics` es per-refresh (en memoria/respuesta), aun sin persistencia historica en DB.
- Los warnings siguen siendo texto estructurado `key=value`; no hay modelo tipado persistido para observabilidad.
- Siguiente paso recomendado:
- Subfase 3.3: ampliar provenance/calidad operativa por fase (cobertura por mercado/bookmaker y causas de descarte semanticas).

## 2026-03-06 21:15:10 CET
- Objetivo de la sesion:
- Iniciar Fase 3 con subfase 3.1: hardening de providers/scraper path con retries/backoff y warnings estructurados en ingesta/admin.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/api/app/core/settings.py`
- `/Users/mzzo/git/apuesta/apps/api/app/providers/football_data_provider.py`
- `/Users/mzzo/git/apuesta/apps/api/app/providers/odds_api_io_provider.py`
- `/Users/mzzo/git/apuesta/apps/api/app/providers/understat_provider.py`
- `/Users/mzzo/git/apuesta/apps/api/app/dependencies.py`
- `/Users/mzzo/git/apuesta/apps/api/app/services/ingest_service.py`
- `/Users/mzzo/git/apuesta/apps/api/app/routers/admin.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_provider_resilience.py`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- Config nueva de resiliencia en providers:
- `PROVIDER_HTTP_MAX_RETRIES`
- `PROVIDER_HTTP_RETRY_BACKOFF_SECONDS`
- `football_data_provider` ahora implementa request con retries/backoff, captura warnings estructurados y `consume_warnings()`.
- `odds_api_io_provider` ahora centraliza llamadas HTTP con retries/backoff para `events`/`odds`, marca 429 como `rate_limited` y registra warnings estructurados.
- `understat_provider` ahora incorpora retries/backoff y warnings estructurados para el fetch de xG.
- `IngestService` incorpora buffer de warnings runtime (`consume_warnings`) y agrega diagnosticos operativos:
- `team_mapping_miss`
- `match_link_miss`
- `odds_missing`
- `admin_refresh` limpia warnings antiguos al inicio y agrega warnings runtime al payload final (deduplicados).
- Se mantuvo degradacion graceful: errores transitorios no abortan toda la corrida de ingesta.
- Tests o validaciones ejecutadas:
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_provider_resilience.py /Users/mzzo/git/apuesta/apps/api/tests/test_evaluation_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_pricing_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_filter_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_risk_service.py`
- Resultado: `49 passed in 0.31s`.
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_provider_resilience.py /Users/mzzo/git/apuesta/apps/api/tests/test_admin_router.py /Users/mzzo/git/apuesta/apps/api/tests/test_evaluation_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_data_quality.py /Users/mzzo/git/apuesta/apps/api/tests/test_value_bets_router.py /Users/mzzo/git/apuesta/apps/api/tests/test_valuebet_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_pricing_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_filter_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_risk_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_dixon_coles.py`
- Resultado: `92 passed in 0.50s`.
- Resultado de la sesion:
- Completada. Subfase 3.1 cerrada con checkpoint estable.
- Bloqueos o riesgos detectados:
- Los warnings de ingesta son texto estructurado (key=value), aun sin persistencia dedicada en DB.
- Con `ADMIN_API_KEY` activo, el consumo de warnings sigue atado al flujo autenticado de `/api/v1/admin/refresh`.
- Siguiente paso recomendado:
- Subfase 3.2: ampliar diagnosticos de mapeo/provenance por fuente para reducir ambiguedad operacional en refresh.

## 2026-03-06 21:07:53 CET
- Objetivo de la sesion:
- Ejecutar subfase 2.13: anadir vista web admin minima para historico de evaluacion persistida y cerrar Fase 2.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/web/components/AppShell.tsx`
- `/Users/mzzo/git/apuesta/apps/web/app/evaluation-reports/page.tsx`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- Navegacion lateral (`AppShell`) incorpora acceso directo `Historico Eval`.
- Nueva pagina `/evaluation-reports`:
- consulta `GET /api/v1/admin/evaluation-reports` con filtros de `report_type` y `limit`.
- seleccion de corrida y carga de detalle via `GET /api/v1/admin/evaluation-reports/{report_id}`.
- muestra metricas operativas resumidas (picks/hit/ROI/CLV/ventana/competencias) y payload JSON para auditoria rapida.
- Sin cambios de backend en esta subfase; reutiliza endpoints y tipos ya introducidos en 2.12.
- Tests o validaciones ejecutadas:
- `npm run build` (workdir `/Users/mzzo/git/apuesta/apps/web`)
- Resultado: build correcto, typecheck correcto, nueva ruta `/evaluation-reports` generada en salida de Next.
- Resultado de la sesion:
- Completada. Subfase 2.13 cerrada con checkpoint estable.
- Bloqueos o riesgos detectados:
- Si `ADMIN_API_KEY` esta configurada en backend y frontend no envia header, la vista devolvera 401 (comportamiento esperado).
- El payload JSON completo puede crecer en tamano para corridas largas; la UI actual lo muestra en bloque scrollable simple.
- Siguiente paso recomendado:
- Comenzar Fase 3 con hardening de proveedores/scrapers (retries, timeout/backoff, warnings estructurados y fallback operacional).

## 2026-03-06 21:01:25 CET
- Objetivo de la sesion:
- Ejecutar subfase 2.12: persistir reportes historicos en BD y exponer historico admin ligero por API.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/api/app/models.py`
- `/Users/mzzo/git/apuesta/apps/api/alembic/versions/0002_evaluation_reports.py`
- `/Users/mzzo/git/apuesta/apps/api/app/services/evaluation_service.py`
- `/Users/mzzo/git/apuesta/apps/api/app/routers/admin.py`
- `/Users/mzzo/git/apuesta/apps/api/app/schemas.py`
- `/Users/mzzo/git/apuesta/apps/api/scripts/report_structure_penalty_eval.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_evaluation_service.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_admin_router.py`
- `/Users/mzzo/git/apuesta/packages/shared/types.ts`
- `/Users/mzzo/git/apuesta/apps/web/lib/api.ts`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- Nuevo modelo `EvaluationReport` y migracion `0002_evaluation_reports` para persistir snapshots de evaluacion (payload JSON + metricas resumen e indices de consulta).
- `evaluation_service` incorpora:
- `EvaluationReportSnapshot`
- `build_report_snapshot(...)`
- `save_report_snapshot(...)`
- `report_structure_penalty_eval` incorpora:
- `--save-db` para guardar el reporte en `evaluation_reports`.
- `--report-type` para etiquetar corridas.
- salida de resumen enriquecida con ventana y tipo de reporte.
- `admin.py` expone endpoints nuevos:
- `GET /api/v1/admin/evaluation-reports` (listado historico por `report_type` y `limit`).
- `GET /api/v1/admin/evaluation-reports/{report_id}` (detalle con payload completo).
- `schemas.py` y tipos compartidos/frontend (`packages/shared/types.ts`, `apps/web/lib/api.ts`) actualizados para soportar el nuevo historico admin.
- Tests o validaciones ejecutadas:
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_evaluation_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_admin_router.py /Users/mzzo/git/apuesta/apps/api/tests/test_pricing_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_filter_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_risk_service.py`
- Resultado: `47 passed in 0.53s`.
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_admin_router.py /Users/mzzo/git/apuesta/apps/api/tests/test_evaluation_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_data_quality.py /Users/mzzo/git/apuesta/apps/api/tests/test_value_bets_router.py /Users/mzzo/git/apuesta/apps/api/tests/test_valuebet_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_pricing_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_filter_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_risk_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_dixon_coles.py`
- Resultado: `89 passed in 0.38s`.
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/python -m scripts.report_structure_penalty_eval --help`
- Resultado: CLI operativo con flags nuevas `--save-db` y `--report-type`.
- Resultado de la sesion:
- Completada. Subfase 2.12 cerrada con checkpoint estable.
- Bloqueos o riesgos detectados:
- Requiere aplicar migracion Alembic `0002_evaluation_reports` antes de usar `--save-db` o endpoints de historico.
- El historico admin actual es API-only; aun no hay pagina web admin dedicada.
- Siguiente paso recomendado:
- Subfase 2.13: anadir vista web admin minima para consultar/comparar reportes persistidos desde `/api/v1/admin/evaluation-reports`.

## 2026-03-06 20:52:47 CET
- Objetivo de la sesion:
- Ejecutar subfase 2.11: extender el reporte historico con proxy CLV y salida ligera Markdown para visualizacion/persistencia local.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/api/app/services/pricing_service.py`
- `/Users/mzzo/git/apuesta/apps/api/app/services/evaluation_service.py`
- `/Users/mzzo/git/apuesta/apps/api/scripts/report_structure_penalty_eval.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_evaluation_service.py`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- `evaluation_service`:
- `EvaluationPick` incorpora `clv_proxy_pct`.
- nuevo helper `clv_proxy_pct(entry_odds, closing_odds)`.
- agregados ahora incluyen `clv_samples` y `avg_clv_proxy_pct`.
- `report_structure_penalty_eval`:
- nuevo parametro `--entry-hours-before-kickoff` (default `6.0`) para congelar odds de entrada.
- mantiene odds de cierre pre-kickoff y calcula CLV proxy por pick (`entry` vs `close`).
- nuevo parametro `--output-md` para generar resumen Markdown con tablas (overall, by penalty tier, by market).
- `pricing_service.get_all_bookmaker_odds_for_matches` ya soporta cutoff por match y se reutiliza para entry/close snapshots.
- Tests `test_evaluation_service.py` ampliados para CLV proxy y agregacion con muestras CLV.
- Tests o validaciones ejecutadas:
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_evaluation_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_pricing_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_filter_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_risk_service.py`
- Resultado: `44 passed in 0.47s`.
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_evaluation_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_data_quality.py /Users/mzzo/git/apuesta/apps/api/tests/test_value_bets_router.py /Users/mzzo/git/apuesta/apps/api/tests/test_valuebet_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_pricing_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_filter_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_risk_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_dixon_coles.py`
- Resultado: `86 passed in 0.56s`.
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/python -m scripts.report_structure_penalty_eval --help`
- Resultado: CLI operativo con nuevas opciones visibles.
- Resultado de la sesion:
- Completada. Subfase 2.11 cerrada con checkpoint estable.
- Bloqueos o riesgos detectados:
- CLV implementado es proxy pre-kickoff; no representa CLV de mercado de cierre externo consolidado.
- Persistencia de reportes aun no esta en DB (solo salida JSON/Markdown).
- Siguiente paso recomendado:
- Subfase 2.12: persistir resultados de reporte/backtest y exponer vista admin ligera para historico comparativo.

## 2026-03-06 20:48:48 CET
- Objetivo de la sesion:
- Ejecutar subfase 2.10: crear bloque base de evaluacion historica (script/reporte) con segmentacion por mercado y por tier de `market_structure_penalty`.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/api/app/services/pricing_service.py`
- `/Users/mzzo/git/apuesta/apps/api/app/services/evaluation_service.py`
- `/Users/mzzo/git/apuesta/apps/api/scripts/report_structure_penalty_eval.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_evaluation_service.py`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- `pricing_service.get_all_bookmaker_odds_for_matches` acepta `cutoff_by_match` para construir vista de odds historica pre-kickoff.
- Nuevo modulo `evaluation_service` con helpers puros:
- `penalty_tier`
- settlement de seleccion por mercado (`OU`, `1X2`, `BTTS`)
- agregacion de metricas globales y agrupadas.
- Nuevo script CLI `python -m scripts.report_structure_penalty_eval`:
- toma partidos `FINISHED` en ventana temporal.
- recalcula pipeline real (`modeling` + `pricing` + `filter` + `risk`) usando odds pre-kickoff.
- genera reporte JSON con:
- `overall`
- `by_market`
- `by_penalty_tier`
- `by_market_penalty_tier`
- Tests nuevos en `test_evaluation_service.py` para tiering, settlement y agregacion.
- Tests o validaciones ejecutadas:
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_evaluation_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_pricing_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_filter_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_risk_service.py`
- Resultado: `43 passed in 0.48s`.
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_evaluation_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_data_quality.py /Users/mzzo/git/apuesta/apps/api/tests/test_value_bets_router.py /Users/mzzo/git/apuesta/apps/api/tests/test_valuebet_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_pricing_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_filter_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_risk_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_dixon_coles.py`
- Resultado: `85 passed in 0.48s`.
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/python -m scripts.report_structure_penalty_eval --help`
- Resultado: comando operativo y ayuda CLI mostrada correctamente.
- Resultado de la sesion:
- Completada. Subfase 2.10 cerrada con checkpoint estable.
- Bloqueos o riesgos detectados:
- El reporte actual no persiste resultados en DB ni incluye proxy CLV; entrega JSON/stdout.
- Cobertura manual sigue limitada a OU 2.5.
- Siguiente paso recomendado:
- Subfase 2.11: anadir proxy CLV basico al reporte y preparar persistencia/visualizacion ligera de resultados.

## 2026-03-06 20:39:25 CET
- Objetivo de la sesion:
- Ejecutar subfase 2.9: exponer en UI/API una senal compacta y explicita del ajuste de stake por estructura de mercado (`1X2` fallback).
- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/api/app/services/risk_service.py`
- `/Users/mzzo/git/apuesta/apps/api/app/schemas.py`
- `/Users/mzzo/git/apuesta/apps/api/app/routers/match_analysis_v2.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_risk_service.py`
- `/Users/mzzo/git/apuesta/packages/shared/types.ts`
- `/Users/mzzo/git/apuesta/apps/web/app/match-analysis/page.tsx`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- `RiskResult` ahora expone `market_structure_penalty` (0-1) como campo dedicado.
- `RiskInfo` (schema API), router v2 y tipos TS se actualizaron para propagar ese campo al frontend.
- UI Enhanced:
- columna `Stake` muestra etiqueta compacta `-X%` cuando hay penalizacion estructural.
- panel detalle muestra linea dedicada de penalizacion en bloque Kelly.
- Se mantiene `cap_reasons` para trazabilidad textual, pero ya no es necesario parsearlo para esta senal.
- Tests ampliados en `test_risk_service.py` para validar:
- valor por defecto `0.0` cuando no hay penalizacion.
- persistencia de `market_structure_penalty` cuando se aplica.
- Tests o validaciones ejecutadas:
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_risk_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_filter_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_pricing_service.py`
- Resultado: `40 passed in 0.23s`.
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_data_quality.py /Users/mzzo/git/apuesta/apps/api/tests/test_value_bets_router.py /Users/mzzo/git/apuesta/apps/api/tests/test_valuebet_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_pricing_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_filter_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_risk_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_dixon_coles.py`
- Resultado: `82 passed in 0.34s`.
- Resultado de la sesion:
- Completada. Subfase 2.9 cerrada con checkpoint estable.
- Bloqueos o riesgos detectados:
- Aun no hay evaluacion historica (backtest/CLV) segmentada por penalizacion estructural.
- Cobertura manual sigue limitada a OU 2.5.
- Siguiente paso recomendado:
- Subfase 2.10: preparar bloque de evaluacion (script/reporte) con metricas por mercado y por tier de `market_structure_penalty`.

## 2026-03-06 20:36:27 CET
- Objetivo de la sesion:
- Ejecutar subfase 2.8: extender la penalizacion estructural de `1X2` al staking (`risk_service`) para alinear filtro y tamano de stake.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/api/app/services/filter_service.py`
- `/Users/mzzo/git/apuesta/apps/api/app/services/risk_service.py`
- `/Users/mzzo/git/apuesta/apps/api/app/routers/match_analysis_v2.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_filter_service.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_risk_service.py`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- `FilterResult` ahora expone `structure_penalty` numerico para reutilizar la evaluacion de estructura de mercado en la capa de riesgo.
- `evaluate_filter` propaga `structure_penalty` tanto en `passes=True` como en `passes=False`.
- `compute_risk_adjusted_stake` incorpora parametro `market_structure_penalty` y reduce `kelly_adjusted` por factor `(1 - penalty)`.
- La penalizacion aplicada se anade a `cap_reasons` para trazabilidad operativa.
- Router `match-analysis-v2` pasa `filter_result.structure_penalty` al calculo de stake.
- Tests ampliados:
- `test_filter_service`: valida que la penalizacion estructural queda expuesta en `structure_penalty`.
- `test_risk_service`: valida reduccion real de stake y presencia de razon de penalizacion estructural.
- Tests o validaciones ejecutadas:
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_filter_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_risk_service.py`
- Resultado: `26 passed in 0.16s`.
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_data_quality.py /Users/mzzo/git/apuesta/apps/api/tests/test_value_bets_router.py /Users/mzzo/git/apuesta/apps/api/tests/test_valuebet_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_pricing_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_filter_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_risk_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_dixon_coles.py`
- Resultado: `82 passed in 0.35s`.
- Resultado de la sesion:
- Completada. Subfase 2.8 cerrada con checkpoint estable.
- Bloqueos o riesgos detectados:
- La penalizacion de stake queda en `cap_reasons`, pero aun no se visualiza de forma dedicada en UI.
- Cobertura manual permanece limitada a OU 2.5.
- Siguiente paso recomendado:
- Subfase 2.9: hacer visible en UI v2 una senal compacta del ajuste de stake por estructura (`1X2` fallback) y preparar enganche con evaluacion CLV/backtest.

## 2026-03-06 20:32:55 CET
- Objetivo de la sesion:
- Ejecutar subfase 2.7: integrar penalizacion explicita en filtro para `1X2` cuando el consenso/referencia usan fallback o el mercado llega incompleto por bookmaker.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/api/app/services/filter_service.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_filter_service.py`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- `evaluate_filter` ahora aplica evaluacion estructural especifica para `MATCH_RESULT`:
- penaliza `composite_score` si `consensus_method` o `market_reference_method` usan fallback.
- penaliza por `incomplete_market_bookmakers`.
- rechaza oportunidades `1X2` con cobertura debil cuando el edge es marginal.
- Se anadieron `risk_flags` explicitos para explicar la penalizacion estructural aplicada.
- Tests ampliados en `test_filter_service.py` para validar:
- reduccion de score en `1X2` degradado frente a `three_way_no_vig` limpio.
- rechazo de edge marginal con fallback severo + mercado incompleto.
- Tests o validaciones ejecutadas:
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_filter_service.py`
- Resultado: `14 passed in 0.16s`.
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_data_quality.py /Users/mzzo/git/apuesta/apps/api/tests/test_value_bets_router.py /Users/mzzo/git/apuesta/apps/api/tests/test_valuebet_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_pricing_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_filter_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_risk_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_dixon_coles.py`
- Resultado: `80 passed in 0.36s`.
- Revalidacion final tras limpieza menor en imports:
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_filter_service.py`
- Resultado: `14 passed in 0.14s`.
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_data_quality.py /Users/mzzo/git/apuesta/apps/api/tests/test_value_bets_router.py /Users/mzzo/git/apuesta/apps/api/tests/test_valuebet_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_pricing_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_filter_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_risk_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_dixon_coles.py`
- Resultado: `80 passed in 0.29s`.
- Resultado de la sesion:
- Completada. Subfase 2.7 cerrada con checkpoint estable.
- Bloqueos o riesgos detectados:
- La penalizacion se aplica en filtro/score, pero no ajusta aun el staking (`risk_service`) de forma directa.
- Cobertura manual sigue centrada en OU 2.5.
- Siguiente paso recomendado:
- Subfase 2.8: extender el ajuste al staking (incorporar penalizacion por fallback 1X2 en riesgo/kelly ajustado).

## 2026-03-06 20:29:05 CET
- Objetivo de la sesion:
- Ejecutar subfase 2.6: anadir trazabilidad operativa por fuente/proveedor y diagnosticos de degradacion de pricing en `match-analysis-v2`.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/api/app/services/pricing_service.py`
- `/Users/mzzo/git/apuesta/apps/api/app/schemas.py`
- `/Users/mzzo/git/apuesta/apps/api/app/routers/match_analysis_v2.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_pricing_service.py`
- `/Users/mzzo/git/apuesta/packages/shared/types.ts`
- `/Users/mzzo/git/apuesta/apps/web/app/match-analysis/page.tsx`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- `pricing_service` ahora calcula y expone diagnosticos por seleccion:
- mezcla de fuentes (`odds_source_mix`) y conteos (`manual_bookmakers`, `api_bookmakers`).
- metodo de repricing usado (`market_reference_method`, `consensus_method`).
- numero de books incompletos en `1X2` (`incomplete_market_bookmakers`).
- En `1X2`, referencia/consenso reportan explicitamente si usan `three_way_no_vig` o fallback `implied`.
- `PricingInfo` (schema API), router v2 y tipos compartidos TS actualizados para propagar los nuevos campos.
- UI Enhanced (`match-analysis/page.tsx`) muestra en el panel de detalle las nuevas senales de fuente/metodo/fallback.
- Tests ampliados en `test_pricing_service.py` para validar:
- diagnosticos de mezcla manual+api en mercados 2-way.
- diagnosticos `three_way_no_vig` vs `implied` + fallback mixto en `1X2`.
- Tests o validaciones ejecutadas:
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_pricing_service.py`
- Resultado: `14 passed in 0.22s`.
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_data_quality.py /Users/mzzo/git/apuesta/apps/api/tests/test_value_bets_router.py /Users/mzzo/git/apuesta/apps/api/tests/test_valuebet_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_pricing_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_filter_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_risk_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_dixon_coles.py`
- Resultado: `78 passed in 0.33s`.
- Resultado de la sesion:
- Completada. Subfase 2.6 cerrada con checkpoint estable y diagnosticos visibles en API/UI.
- Bloqueos o riesgos detectados:
- Los nuevos diagnosticos son observabilidad; aun no se penalizan directamente en el filtro compuesto.
- Persisten limitaciones de cobertura manual fuera de OU 2.5.
- Siguiente paso recomendado:
- Subfase 2.7: integrar penalizacion explicita en filtro/risk para `1X2` cuando `consensus_method` use fallback o haya `incomplete_market_bookmakers` altos.

## 2026-03-06 20:23:41 CET
- Objetivo de la sesion:
- Ejecutar subfase 2.5: corregir repricing `1X2` a no-vig multi-way real en `match-analysis-v2` con fallback seguro cuando falten patas del mercado.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/api/app/services/pricing_service.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_pricing_service.py`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- `pricing_service` incorpora calculo no-vig multi-way para `MATCH_RESULT` (`HOME/DRAW/AWAY`) en:
- `market_prob_no_vig` del bookmaker de referencia.
- `consensus_prob` entre bookmakers, priorizando no-vig 3-way y degradando a implied por seleccion si falta alguna pata.
- `compute_all_pricing_for_match` pasa contexto de mercado completo para `1X2` y mantiene la logica 2-way en OU/BTTS.
- Se anadieron tests para validar:
- repricing 3-way correcto en `1X2` con books completos.
- fallback a implied cuando el mejor book de la seleccion no tiene mercado 1X2 completo.
- Tests o validaciones ejecutadas:
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_pricing_service.py`
- Resultado: `14 passed in 0.23s`.
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_data_quality.py /Users/mzzo/git/apuesta/apps/api/tests/test_value_bets_router.py /Users/mzzo/git/apuesta/apps/api/tests/test_valuebet_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_pricing_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_filter_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_risk_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_dixon_coles.py`
- Resultado: `78 passed in 0.36s`.
- Resultado de la sesion:
- Completada. Subfase 2.5 cerrada con checkpoint estable y cobertura de tests.
- Bloqueos o riesgos detectados:
- El consenso `1X2` sigue dependiendo de fallback implied cuando faltan patas por bookmaker (precision menor que libro completo).
- No hay ingesta manual para `1X2/BTTS`; manual sigue centrado en OU 2.5.
- Siguiente paso recomendado:
- Iniciar subfase 2.6 enfocada en trazabilidad de calidad por proveedor/fuente y diagnosticos operativos de degradacion.

## 2026-03-06 20:18:23 CET
- Objetivo de la sesion:
- Ejecutar subfase 2.4: incorporar `mapping_confidence` y `source_completeness` al scoring de calidad y aplicarlo en `value-bets` + `match-analysis-v2`.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/api/app/services/models/base.py`
- `/Users/mzzo/git/apuesta/apps/api/app/services/modeling_service.py`
- `/Users/mzzo/git/apuesta/apps/api/app/services/pricing_service.py`
- `/Users/mzzo/git/apuesta/apps/api/app/services/filter_service.py`
- `/Users/mzzo/git/apuesta/apps/api/app/services/valuebet_service.py`
- `/Users/mzzo/git/apuesta/apps/api/app/routers/value_bets.py`
- `/Users/mzzo/git/apuesta/apps/api/app/routers/match_analysis_v2.py`
- `/Users/mzzo/git/apuesta/apps/api/app/schemas.py`
- `/Users/mzzo/git/apuesta/packages/shared/types.ts`
- `/Users/mzzo/git/apuesta/apps/web/app/match-analysis/page.tsx`
- `/Users/mzzo/git/apuesta/apps/web/components/BetCard.tsx`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_data_quality.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_pricing_service.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_filter_service.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_valuebet_service.py`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- `DataQualityInfo` ampliado con `mapping_confidence` y `source_completeness`.
- `modeling_service` calcula ambos indicadores (cache de cobertura `team_map` para `football-data`/`odds-api` + completitud de fuentes desde xG/sample) y los incorpora a `quality_score`.
- `pricing_service` propaga ambos campos en `PricingResult` y los expone en rationale cuando son bajos.
- `filter_service` ahora usa gates y scoring para mapping/source completeness, integrando estas senales en `match-analysis-v2`.
- `value-bets` integra ambos campos en `quality_score` compuesto y en su filtro, y los expone en respuesta.
- Schemas/tipos/UI actualizados para visualizar `mapping_confidence` y `source_completeness`.
- Tests o validaciones ejecutadas:
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_data_quality.py /Users/mzzo/git/apuesta/apps/api/tests/test_value_bets_router.py /Users/mzzo/git/apuesta/apps/api/tests/test_valuebet_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_pricing_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_filter_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_risk_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_dixon_coles.py`
- Resultado: `76 passed in 0.44s`.
- Resultado de la sesion:
- Completada. Subfase 2.4 implementada con checkpoint estable y campos de calidad trazables en API/UI.
- Bloqueos o riesgos detectados:
- Los nuevos indicadores de calidad son heuristicas; todavia no existe auditoria detallada por proveedor en runtime.
- Repricing 1X2 sigue simplificado.
- Siguiente paso recomendado:
- Continuar con subfase 2.5 (repricing 1X2 multi-way) y luego reforzar trazabilidad de calidad por proveedor.

## 2026-03-06 20:08:14 CET
- Objetivo de la sesion:
- Cerrar la decision sobre `value-bets` no-OU: limitar explicitamente a OU y guiar 1X2/BTTS hacia `match-analysis-v2`.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/api/app/routers/value_bets.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_value_bets_router.py`
- `/Users/mzzo/git/apuesta/apps/web/lib/constants.ts`
- `/Users/mzzo/git/apuesta/apps/web/app/value-bets/page.tsx`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- Backend: `value-bets` ahora valida mercado OU y rechaza `MATCH_RESULT/BTTS` con `422` y mensaje de usar `/api/v1/match-analysis-v2`.
- Tests: nuevo `test_value_bets_router.py` para validar `market_line` y rechazo de mercados no-OU.
- Frontend: selector de `value-bets` limitado a OU (`VALUE_BET_MARKETS`) y nota visible para usar Analisis Multi-Mercado (Enhanced) en 1X2/BTTS.
- Tests o validaciones ejecutadas:
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_value_bets_router.py /Users/mzzo/git/apuesta/apps/api/tests/test_valuebet_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_pricing_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_filter_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_risk_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_dixon_coles.py`
- Resultado: `70 passed in 0.41s`.
- Resultado de la sesion:
- Completada. Decision de producto/tecnica aplicada y consistente entre API y UI.
- Bloqueos o riesgos detectados:
- Soporte manual sigue limitado a OU 2.5.
- Repricing de 1X2 sigue simplificado en v2.
- Siguiente paso recomendado:
- Continuar Fase 2 con mejora de quality signals (mapping confidence/source completeness) y repricing mas robusto para 1X2.

## 2026-03-06 20:02:33 CET
- Objetivo de la sesion:
- Ejecutar el siguiente bloque cerrado de Fase 2: aplicar prioridad manual > API en `match-analysis-v2` (pricing layer) y validarlo con tests.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/api/app/services/pricing_service.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_pricing_service.py`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- `pricing_service.get_all_bookmaker_odds_for_matches` ahora fusiona `odds_manual` con `odds_snapshots` y conserva la ultima cuota manual por (match, market, selection, bookmaker).
- `BookmakerOddsInfo` incorpora `source` (`manual`/`api`).
- `compute_pricing_for_selection` ahora prioriza cuota manual cuando existe, en lugar de elegir siempre la cuota maxima global.
- Se anade rationale explicito cuando se aplica prioridad manual.
- Test nuevo en `test_pricing_service.py` verifica que manual gana prioridad aunque API tenga cuota mas alta.
- Tests o validaciones ejecutadas:
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_pricing_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_filter_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_risk_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_dixon_coles.py /Users/mzzo/git/apuesta/apps/api/tests/test_valuebet_service.py`
- Resultado: `67 passed in 0.24s`.
- Resultado de la sesion:
- Completada. Prioridad manual > API ya aplicada en `value-bets` y tambien en `match-analysis-v2` pricing.
- Bloqueos o riesgos detectados:
- `value-bets` sigue orientado a OVER/UNDER aunque acepte `MarketKey` general.
- No hay soporte manual para mercados distintos de OU 2.5.
- Siguiente paso recomendado:
- Cerrar decision de producto/tecnica para `value-bets` no-OU (limitar o evolucionar a multi-way) y continuar refinando quality signals de Fase 2.

## 2026-03-06 19:56:15 CET
- Objetivo de la sesion:
- Ejecutar un bloque cerrado de Fase 2 sobre `value-bets`: fair-odds/mispricing, quality-aware filtering, contexto de line movement y correccion de linea OU por mercado.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/api/app/services/valuebet_service.py`
- `/Users/mzzo/git/apuesta/apps/api/app/routers/value_bets.py`
- `/Users/mzzo/git/apuesta/apps/api/app/schemas.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_valuebet_service.py`
- `/Users/mzzo/git/apuesta/packages/shared/types.ts`
- `/Users/mzzo/git/apuesta/apps/web/components/BetCard.tsx`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- `value-bets` ahora usa modelado enhanced para OU y corrige la linea dinamica (`1.5/2.5/3.5`) en vez de `2.5` fijo.
- Se anadieron campos Phase 2 en respuesta `ValueBetItem` sin eliminar los legacy:
- `raw_model_probability`, `market_implied_probability`, `no_vig_probability`, `fair_odds_model`, `fair_odds_market_reference`, `mispricing_pct`.
- Tambien se anadieron senales de calidad/frescura/acuerdo y contexto de mercado:
- `data_quality_score`, `odds_age_hours`, `freshness_score`, `agreement_score`, `quality_score`, `line_movement_pct`, `clv_proxy_pct`, `confidence`.
- Se endurecio el filtrado de oportunidades de `value-bets` con umbral adaptativo de edge por calidad y descarte de odds API demasiado stale.
- UI de `BetCard` actualizada de forma minima para mostrar fair odds, mispricing y quality cuando existan.
- Tipos compartidos TS actualizados para los nuevos campos opcionales.
- Tests unitarios ampliados para helpers de fair-odds/quality en `test_valuebet_service.py`.
- Tests o validaciones ejecutadas:
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_valuebet_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_pricing_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_filter_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_risk_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_dixon_coles.py`
- Resultado: `66 passed in 0.26s`.
- Resultado de la sesion:
- Completada con checkpoint estable de Fase 2 en flujo `value-bets` (OU).
- Bloqueos o riesgos detectados:
- `value-bets` mantiene forma de respuesta orientada a OVER/UNDER; mercados no OU siguen sin un flujo multi-way real.
- `match-analysis-v2` todavia no incorpora prioridad manual > API de forma explicita en la capa de consenso.
- Siguiente paso recomendado:
- Aplicar prioridad manual > API en `match-analysis-v2` y decidir si `value-bets` debe limitarse explicitamente a OU o evolucionar a estructura multi-way.

## 2026-03-06 19:14:51 CET
- Objetivo de la sesion:
- Establecer `/md/codex` como punto de entrada de contexto y dejar documentacion persistente inicial alineada con el estado real del repo para continuar Fase 2.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- Leidos en orden los archivos de contexto en `/md/codex`:
- `AGENTS.md`
- `codex_prompt_apuesta_pro.txt`
- Auditados modulos relevantes de fase actual (providers/services/routers/tests/UI/tipos compartidos).
- Detectada diferencia entre expectativas y codigo real: parte importante de fair-odds/mispricing/confidence ya existe en `match-analysis-v2`; `value-bets` sigue legacy.
- Creado `PROJECT_STATE.md` con snapshot factual de arquitectura, proveedores, mercados, fase, reglas, deuda y siguientes pasos.
- Tests o validaciones ejecutadas:
- Intento inicial: `pytest` (fallo por comando no disponible en PATH).
- Ejecutado: `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_pricing_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_filter_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_risk_service.py /Users/mzzo/git/apuesta/apps/api/tests/test_dixon_coles.py /Users/mzzo/git/apuesta/apps/api/tests/test_valuebet_service.py`
- Resultado: `60 passed in 0.22s`.
- Resultado de la sesion:
- Completada. Contexto base y documentacion persistente ya creados para acelerar siguientes tareas.
- Bloqueos o riesgos detectados:
- La ruta solicitada como `/codex` no existe; en este workspace la ruta real es `/Users/mzzo/git/apuesta/md/codex`.
- `pytest` no esta disponible globalmente; para validaciones hay que usar el ejecutable del `venv` de API.
- Riesgo funcional detectado: `value-bets` mantiene `line=2.5` fijo aunque acepte otros mercados OU.
- Siguiente paso recomendado:
- Empezar la siguiente tarea de Fase 2 consolidando la logica enhanced (pricing/filter/risk) en el flujo de `value-bets`, corrigiendo primero la inconsistencia de lineas OU.

## 2026-03-10 14:15:00 CET
- Objetivo de la sesion:
- Diagnosticar por que el boton `Refresh` parecia no actualizar tras `docker compose down -v` + `up --build -d` y dejar feedback claro en UI.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/web/components/AppShell.tsx`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- Diagnostico runtime confirmado:
- `api` y `web` estaban sanos; `admin/status` y `calendar` devolvian datos actualizados (PD/CL con sync reciente).
- El path de proxy web (`localhost:3000 -> api`) corta refresh largos alrededor de 30s (`500 Internal Server Error`), por eso refrescos amplios pueden parecer "rotos".
- Con planes free, `odds-api.io` devuelve `429` de forma frecuente; el refresh completa pero con `odds_snapshots_inserted=0`.
- UX/operativa:
- `summarizeRefresh` ahora usa totales reales de `items` (matches/odds) en vez de depender solo de `diagnostics_summary`.
- tras refresh exitoso se fuerza `invalidateQueries` + `refetchQueries({ type: "active" })` para actualizar vistas activas de forma inmediata.
- si backend devuelve `warnings`, se muestra toast `warning` con mensaje compacto.
- en errores `500` del refresh se muestra hint explicito de posible timeout del proxy (>30s).
- Tests o validaciones ejecutadas:
- `npm --prefix apps/web run build`
- `docker compose up -d --build web`
- Verificacion proxy y datos:
- `admin/status` via `web` = `200` con `PD/CL football_data_last_sync` no null.
- `calendar PD` via `web` = `200` con items presentes.
- Resultado de la sesion:
- Completada. El sistema refresca, y ahora la UI deja claro cuando hay rate-limit/timeouts para evitar falsa percepcion de no-actualizacion.
- Bloqueos o riesgos detectados:
- Refresh largo via proxy web sigue limitado por timeout; para cargas grandes conviene quick refresh o ejecucion directa contra `api`.
- En periodos de rate-limit de odds provider, el refresh puede actualizar partidos pero no cuotas.

## 2026-03-10 22:40:00 CET
- Objetivo de la sesion:
- Corregir colision de mapeo de equipos `RCD Espanyol de Barcelona` -> `FC Barcelona` que generaba partidos contaminados.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/api/app/services/mapping_service.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_ingest_service_diagnostics.py`
- `/Users/mzzo/git/apuesta/md/codex/PROJECT_STATE.md`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- Se endurecio `canonical_fuzzy_match` para evitar falsos positivos de token unico en nombres largos (caso `barcelona` dentro de `espanyol barcelona`).
- Se mantuvo compatibilidad para casos razonables de descriptor (`betis` vs `real betis`) con whitelist de contexto.
- Tests ampliados para cubrir:
- bloqueo de colision `Espanyol/Barcelona`,
- mantenimiento del caso valido `Betis/Real Betis`.
- Saneo de datos runtime aplicado en DB:
- creada/separada entidad `RCD Espanyol de Barcelona`,
- corregido `team_map` de football-data para `RCD Espanyol de Barcelona`,
- limpiados aliases contaminados en `FC Barcelona`,
- re-sync de PD ejecutado para rehidratar partidos con mapeo correcto.
- Verificaciones finales:
- `SELF_MATCHES` = `0`.
- Derbis detectados correctamente:
- `FC Barcelona vs RCD Espanyol de Barcelona` (match 698),
- `RCD Espanyol de Barcelona vs FC Barcelona` (match 573).
- Tests o validaciones ejecutadas:
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_ingest_service_diagnostics.py /Users/mzzo/git/apuesta/apps/api/tests/test_admin_router.py`
- Resultado: `34 passed`.
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests`
- Resultado: `151 passed`.
- Resultado de la sesion:
- Completada. Contaminacion Barcelona/Espanyol corregida en codigo + datos activos.

## Sesion: Plan de Hardening Integral (2026-03-11)

- Objetivo: Cerrar todos los puntos sueltos de integridad de datos, tipos frontend-backend, auth y error handling identificados en auditoria.
- 7 fases ejecutadas secuencialmente. Changelog detallado en `md/codex/HARDENING_CHANGELOG.md`.
- Fase 1 (BD constraints): Migracion `0007` con UniqueConstraint en UserBet y OddsManual, CHECK constraints en RefreshJob.status/UserBet.market/selection, partial unique indexes en SportmonksFixtureRaw, singleton en Bankroll.
- Fase 2 (ORM): Back-references bidireccionales en Match, OddsSnapshot, OddsManual, UserBet, SportmonksFixtureRaw. Unificado enum Selection (eliminado `selectionmanualtype`). Migracion `0008`.
- Fase 3 (Tipos): Alineados MarketKey y Selection entre Pydantic y TypeScript. Eliminados valores fantasma. ProviderStatus movido a shared. Instalado `openapi-typescript`.
- Fase 4 (Auth): Frontend inyecta `X-Admin-Key` en rutas admin. Env vars en `.env.example` y `docker-compose.yml`.
- Fase 5 (Errors): Clase `ApiError` estructurada, timeout con AbortController, retry en React Query, componente `QueryError` reutilizable.
- Fase 6 (Cleanup): Corregido doble `/admin` en scheduler routes. Validacion kickoff_utc en UserBet.create. CHECK JSONB en Team.aliases. Seed completo. Config endpoint + toggle manual odds en frontend. Migracion `0009`.
- Fase 7 (Docs): HARDENING_CHANGELOG.md, WORKLOG.md, PROJECT_STATE.md, STABILIZATION_PLAN.md actualizados.
- Decisiones de producto documentadas: Sportmonks temporal (solo fix unique), odds manuales con toggle, APIs gratuitas, P&L sin cambios.
- Verificacion: Todos los archivos modificados pasan linting sin errores.

## 2026-03-13 19:12:00 CET
- Objetivo de la sesion:
- Desbloquear el login admin en staging sobre `Vercel + Render Free + Neon` y corregir el enrutado de auth entre web y API.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/api/app/services/admin_auth_service.py`
- `/Users/mzzo/git/apuesta/apps/api/tests/test_admin_auth_service.py`
- `/Users/mzzo/git/apuesta/apps/web/next.config.js`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- Se añadió fallback seguro en `_deliver_login_code` para que timeouts o errores SMTP no rompan `POST /api/v1/auth/request-code`; si el envío falla, el código se deja en logs del backend para staging.
- Se estrechó la rewrite de Next.js desde `/api/:path*` a `/api/v1/:path*`, evitando que rutas locales de Vercel como `/api/auth/session` y `/api/auth/admin-token` terminen proxyadas al backend FastAPI.
- Se añadió test backend que cubre el caso de timeout SMTP y verifica que la solicitud de código no falla.
- Que se añadió:
- Tolerancia explícita a fallos de correo en staging free.
- Cobertura de test para fallback SMTP.
- Que se eliminó o reemplazó:
- Se reemplazó la rewrite catch-all de `/api/*` por una rewrite solo para endpoints versionados del backend (`/api/v1/*`).
- Se reemplazó el fallo duro de login por un modo degradado basado en logs cuando SMTP no es alcanzable desde Render Free.
- Por que se hizo cada cambio:
- Render Free estaba devolviendo `TimeoutError` al conectar a `smtp.resend.com:587`, lo que impedía iniciar sesión aunque el email estuviera en allowlist.
- Los logs mostraban además peticiones `/api/auth/*` llegando a Render con `404`, señal de que la rewrite web estaba capturando rutas que debían resolverse dentro de NextAuth en Vercel.
- Tests o validaciones ejecutadas:
- `/Users/mzzo/git/apuesta/apps/api/venv/bin/pytest -q /Users/mzzo/git/apuesta/apps/api/tests/test_admin_auth_service.py`
- Resultado: `9 passed`.
- `/Users/mzzo/git/apuesta/apps/web/node_modules/.bin/next build`
- Resultado: build OK con rutas app y middleware generados correctamente.
- Resultado de la sesion:
- Completada. El flujo de solicitud de código ya no se cae por SMTP en staging y el enrutado de auth queda aislado correctamente en la capa web.
- Bloqueos o riesgos detectados:
- En Render Free el correo seguirá sin salir por SMTP; para producción conviene migrar a Resend HTTP API o a un hosting con salida SMTP permitida.
- Para aprovechar el fix de rewrites en Vercel hay que redeployar la app web con estos cambios.

## 2026-03-13 19:35:00 CET
- Objetivo de la sesion:
- Atender la advertencia de seguridad/deprecacion de `next@14.2.32` sin introducir un salto de major innecesario durante el cierre de staging.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/web/package.json`
- `/Users/mzzo/git/apuesta/apps/web/package-lock.json`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- Se actualizo `next` desde `14.2.32` a `14.2.35`, que es el parche minimo dentro de la rama `14.x`.
- Se regenero el lockfile de `apps/web` para reflejar la version parcheada.
- Que se añadió:
- Ninguna funcionalidad nueva; solo parche de dependencia.
- Que se eliminó o reemplazó:
- Se reemplazo la version vulnerable/deprecada `14.2.32` por `14.2.35`.
- Por que se hizo cada cambio:
- npm advirtio que `14.2.32` tenia una vulnerabilidad conocida y la rama `14.x` disponia de parche oficial para ese aviso concreto.
- Se eligio un salto minimo para no meter incertidumbre extra en medio del cierre de infraestructura y auth de staging.
- Tests o validaciones ejecutadas:
- `/Users/mzzo/git/apuesta/apps/web/node_modules/.bin/next build`
- Resultado: build OK en `14.2.35`.
- `/usr/bin/npm audit --omit=dev` dentro de `apps/web`
- Resultado: sigue apareciendo 1 vulnerabilidad `high` asociada a `next`; senal de que, aunque el parche de `14.x` esta aplicado, sigue siendo recomendable planificar salto a una rama soportada mas nueva.
- Resultado de la sesion:
- Completada. La advertencia puntual de `14.2.32` queda corregida en codigo y el frontend sigue compilando.
- Bloqueos o riesgos detectados:
- A fecha actual, `14.x` ya no es la rama ideal a largo plazo; conviene planificar una actualizacion posterior a `15.x` o `16.x` una vez staging/auth queden estabilizados.

## 2026-03-13 19:50:00 CET
- Objetivo de la sesion:
- Corregir quirk visual de iPhone/Safari en staging sin redisenar el shell movil.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/apps/web/app/globals.css`
- `/Users/mzzo/git/apuesta/apps/web/components/AppShell.tsx`
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- Se sustituyeron varios `min-h-screen` por una utilidad `min-h-app` con fallback `100vh -> 100svh -> 100dvh` para que Safari movil mida mejor la altura visible.
- Se añadió `html { height: 100%; -webkit-text-size-adjust: 100%; }`.
- Se desactivo `background-attachment: fixed` en dispositivos tactiles/coarse pointer para evitar glitches y scroll raro en iPhone/Safari.
- Que se añadió:
- Utilidad CSS `min-h-app` para viewport dinamico.
- Ajuste especifico de Safari movil para fondos.
- Que se eliminó o reemplazó:
- Se reemplazo el uso directo de `min-h-screen` en el shell principal por la nueva utilidad compatible con viewport dinamico.
- Por que se hizo cada cambio:
- Safari en iPhone suele renderizar peor layouts basados en `100vh` y fondos fixed cuando cambia la UI del navegador (barra inferior/superior), generando alturas extrañas o “saltos” visuales.
- Tests o validaciones ejecutadas:
- `/Users/mzzo/git/apuesta/apps/web/node_modules/.bin/next build`
- Resultado: build OK.
- Resultado de la sesion:
- Completada. El shell movil queda mas robusto para Safari/iPhone sin tocar la arquitectura del layout.
- Bloqueos o riesgos detectados:
- No se ha activado `NEXT_PUBLIC_MOBILE_NAVBAR_V2`; si mas adelante quieres una experiencia movil mas pulida, ese toggle sigue siendo una via separada.

## 2026-03-13 20:05:00 CET
- Objetivo de la sesion:
- Aclarar los requisitos exactos para levantar el proyecto en un PC local y dejar constancia operativa sin cambiar codigo.
- Archivos modificados:
- `/Users/mzzo/git/apuesta/md/codex/WORKLOG.md`
- Resumen de cambios:
- No se aplicaron cambios de codigo. Se revisaron `README.md`, `docker-compose.yml` y `.env.example` para responder con los requisitos reales del repo.
- Que se añadió:
- Solo documentacion de analisis en `WORKLOG`.
- Que se eliminó o reemplazó:
- Nada.
- Por que se hizo cada cambio:
- El usuario necesitaba saber que debe tener exactamente un PC local para correr el stack actual, y la forma mas fiable era responder desde la configuracion real del proyecto.
- Tests o validaciones ejecutadas:
- No aplica; no hubo cambios funcionales ni necesidad de build/test.
- Resultado de la sesion:
- Completada. Queda identificado que el camino recomendado local es Docker Compose con acceso a internet y variables de entorno/API keys minimas.
- Bloqueos o riesgos detectados:
- Sin `FOOTBALL_DATA_TOKEN` y `ODDS_API_IO_KEY` la app puede arrancar, pero no poblara datos utiles.
- Sin SMTP la autenticacion admin en local funciona en modo degradado via logs del backend.

## 2026-03-16 — Runtime distribuido de refresh + handoff final documentado
- Objetivo de la sesion:
- Cerrar la refactorizacion critica de refresh/jobs/deploy y dejar documentacion suficiente para que una nueva cuenta de Codex o un nuevo mantenedor entienda el estado real del proyecto sin contexto previo.
- Scope de trabajo:
- Runtime distribuido de jobs, worker dedicado, SSE, endurecimiento de pooling, modularizacion real de `models/schemas`, despliegue en produccion y documentacion de traspaso.

- Fixes aplicados:
- La ejecucion de refresh dejo de vivir en el proceso API y se paso a un worker dedicado (`refresh-worker`).
- La coordinacion efimera de jobs se movio a Redis/Valkey para locks, heartbeat, cola y eventos.
- El frontend dejo el polling agresivo como camino principal y paso a SSE autenticado para seguir jobs.
- El endpoint sync `/api/v1/admin/refresh` quedo deprecado y controlado por flag.
- El runtime de DB se preparo para distinguir `DATABASE_URL_POOLED` y `DATABASE_URL_DIRECT`.
- `app/models.py` y `app/schemas.py` se trocearon en paquetes reales; `legacy.py` queda solo como shim de compatibilidad.

- Que se ha anadido:
- Nuevo servicio `refresh-worker` en Docker Compose.
- Nuevo endpoint SSE `GET /api/v1/admin/refresh-jobs/{job_id}/events`.
- Nuevo documento de handoff `md/codex/CURRENT_HANDOFF.md`.
- Actualizacion de `PROJECT_STATE`, `STABILIZATION_PLAN`, `README` y guia de hosting con el estado real post-refactor.

- Que se ha quitado o reemplazado:
- Se reemplazo la coordinacion en memoria del proceso API por runtime distribuido con Redis.
- Se reemplazo el seguimiento principal por polling en frontend por SSE.
- Se reemplazo el uso de archivos monoliticos `models.py` / `schemas.py` por paquetes `app/models/` y `app/schemas/`.

- Motivo de los cambios (por que):
- El estado/locks en memoria efimera de FastAPI no sobrevivian reinicios ni replicas.
- El polling continuo del frontend generaba carga innecesaria sobre el backend.
- El endpoint sync heredado era una fuente probable de timeouts bajo proxy.
- El pool de SQLAlchemy necesitaba endurecerse para no castigar limites de Neon.
- La cuenta actual podia dejar de usarse y hacia falta un traspaso documental claro y operativo.

- Archivos tocados:
- `apps/api/alembic/versions/0013_refresh_job_worker_runtime.py`
- `apps/api/app/worker.py`
- `apps/api/app/services/refresh_job_service.py`
- `apps/api/app/services/admin_runtime_service.py`
- `apps/api/app/routers/admin.py`
- `apps/api/app/database.py`
- `apps/api/app/core/settings.py`
- `apps/api/app/models/*`
- `apps/api/app/schemas/*`
- `apps/web/lib/api.ts`
- `md/codex/CURRENT_HANDOFF.md`
- `md/codex/PROJECT_STATE.md`
- `md/codex/STABILIZATION_PLAN.md`
- `README.md`
- `guides/HOSTING_THINKPAD_PUBLICO.md`

- Validacion ejecutada y resultado:
- `python3 -m compileall apps/api/app`: OK.
- Suite backend focalizada: `57 passed`.
- Suite frontend focalizada: `18 passed`.
- Despliegue validado en host real:
- `api` healthy.
- `web` healthy.
- `refresh-worker` up.
- `postgres` y `valkey` healthy.
- Migracion `0013_refresh_job_worker_runtime` aplicada correctamente.

- Riesgos pendientes / siguientes pasos:
- `models/legacy.py` y `schemas/legacy.py` siguen como shim temporal.
- Falta dejar un smoke test funcional periodico para login admin + refresh async + SSE.
- Conviene documentar o automatizar rollback/redeploy corto.
- CI minima para tests focalizados sigue pendiente.

## 2026-03-16 — Incidencia real de Alembic en produccion
- Objetivo de la sesion:
- Resolver el bloqueo de despliegue en produccion durante la aplicacion de migraciones.
- Scope de trabajo:
- Diagnostico de cadena de revisiones Alembic y ajuste documental/operativo del orden de despliegue.

- Fixes aplicados:
- Se corrigio `0013_refresh_job_worker_runtime.py` para que revise `0012_admin_obs_indexes`.

- Que se ha anadido:
- Documentacion explicita del gotcha de rebuild previo a Alembic cuando el codigo va dentro de imagen Docker.

- Que se ha quitado o reemplazado:
- Se reemplazo la referencia incorrecta `0012_postgres_admin_observability_indexes` por el `revision id` real `0012_admin_obs_indexes`.

- Motivo de los cambios (por que):
- Alembic fallaba con `KeyError` porque `0013` apuntaba al nombre de archivo de `0012`, no a su `revision id` interno.
- Ademas, correr Alembic con imagen antigua seguia reproduciendo el error aunque el repo ya estuviera corregido.

- Archivos tocados:
- `apps/api/alembic/versions/0013_refresh_job_worker_runtime.py`
- `guides/HOSTING_THINKPAD_PUBLICO.md`
- `md/codex/CURRENT_HANDOFF.md`

- Validacion ejecutada y resultado:
- `git pull` en servidor: OK.
- `docker compose build refresh-worker api`: OK.
- `docker compose run --rm refresh-worker sh -lc 'alembic upgrade head'`: OK tras rebuild.
- `docker compose up -d --build api refresh-worker web`: OK.

- Riesgos pendientes / siguientes pasos:
- Mantener la regla operativa: rebuild antes de migrar cuando hay cambios en `apps/api`.

## 2026-03-17 — Estabilizacion conservadora de refresh y triage operativo
- Objetivo de la sesion:
- Reducir falsos `partial`, separar degradacion externa de cobertura real y dejar la operacion de refresh mas observable desde la UI admin.
- Scope de trabajo:
- Clasificacion de `RefreshResponse`, reasons de `drift-monitor`, aliases de mapping de alto impacto, mejoras de UI admin y runbook corto de smoke test/triage.

- Fixes aplicados:
- `RefreshResponse` ahora expone `refresh_health` con señales de criticidad real.
- El estado final de los jobs ya no se decide por `warnings.length > 0`; `partial` solo se usa cuando la corrida pierde utilidad operativa real.
- `drift-monitor` ahora distingue:
- `competition_payload_degraded`
- `mapping_coverage_low`
- `provider_rate_limited`
- `matches_present_but_no_odds`
- Se añadieron alias conservadores para nombres repetidos de equipos (`Bodoe/Glimt`, `Galatasaray Istanbul`, `Bayern Munich`, `Bayer Leverkusen`).
- La UI admin en `/ingest-observability` y el `AppShell` muestran mejor el resultado real del refresh y el triage corto.

- Que se ha anadido:
- Nuevo schema `RefreshHealthSummary`.
- Nueva bateria de tests backend para clasificacion de refresh.
- Nuevos tests frontend para observabilidad y feedback del refresh rapido.
- Runbook corto de smoke test y triage en la guia de hosting.

- Que se ha quitado o reemplazado:
- Se reemplazo la regla simplista "warnings => partial" por una evaluacion explicita de criticidad basada en `diagnostics_summary`.
- Se reemplazo parte del lenguaje ambiguo de drift por causas mas utiles para diagnostico operativo.

- Motivo de los cambios (por que):
- El sistema ya estaba estable a nivel de runtime, pero seguia castigando corridas utiles como `partial`.
- `drift-monitor` mezclaba degradacion del provider, problemas de mapping y cobertura real en una sola señal pobre.
- Hacia falta que la UI admin permitiera decidir si relanzar, esperar o corregir mapping sin ir a logs.

- Archivos tocados:
- `apps/api/app/services/admin_refresh_service.py`
- `apps/api/app/services/refresh_job_service.py`
- `apps/api/app/services/ingest_observability_service.py`
- `apps/api/app/services/mapping_service.py`
- `apps/api/app/routers/admin.py`
- `apps/api/app/schemas/jobs.py`
- `apps/api/app/schemas/admin.py`
- `packages/shared/types.ts`
- `apps/web/app/ingest-observability/page.tsx`
- `apps/web/components/AppShell.tsx`
- `guides/HOSTING_THINKPAD_PUBLICO.md`

- Validacion ejecutada y resultado:
- `python3 -m compileall apps/api/app packages/shared`: OK.
- Backend focalizado: `63 passed`.
- Frontend focalizado:
- `components/AppShell.test.tsx`
- `lib/api.test.ts`
- `app/ingest-observability/page.test.tsx`
- Resultado: `12 passed`.

- Riesgos pendientes / siguientes pasos:
- La atribucion por competicion de `mapping_coverage_low` y `provider_rate_limited` se hace por runs recientes; mejora mucho el triage pero no es una atribucion per-evento perfecta.
- El siguiente paso natural es corregir `team_mapping_miss` con datos reales de produccion antes de relajar fuzzy matching.
