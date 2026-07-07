# STABILIZATION_PLAN

Last updated: 2026-03-17 19:40 CET

## Objetivo
- Pasar de "arreglos reactivos" a operación estable y repetible.
- Reducir incidencias de refresh/odds/UI a un flujo observable por fases.

## Estado actual
- `Fase 0` completada:
- refresh asíncrono con jobs persistidos (`/api/v1/admin/refresh-jobs`).
- bloqueo de concurrencia (1 job activo).
- seguimiento principal por SSE autenticado en lugar de polling agresivo.
- worker dedicado `refresh-worker` para ejecucion y scheduler.
- coordinacion distribuida con Redis/Valkey en staging/prod.
- endurecimiento de pooling para Neon (`DATABASE_URL_POOLED` / `DATABASE_URL_DIRECT`).
- `models` y `schemas` ya modularizados en paquetes reales.

## Plan por semanas

## Semana 1 (Root Causes Operativos)
- [DONE] Sustituir refresh web bloqueante por jobs asíncronos.
- [DONE] Recuperación de jobs huérfanos tras reinicio de contenedor.
- [DONE] Indicador de fase por pipeline (config -> storage -> matches -> odds -> xG -> última ingesta) visible en UI.
- [DONE] Hardening de persistencia local:
- documentación explícita de qué se pierde con `docker compose down -v`.
- comando operativo recomendado para reinicio sin borrar DB.
- [DONE] Test e2e mínimo de "bookmaker isolation" para evitar mezcla de cuotas entre casas.

## Semana 2 (Cobertura de Datos y Fiabilidad de Providers)
- [DONE] Integración Sportmonks en modo backfill incremental (sin romper flujo actual).
- [DONE] Expandir staging local para histórico utilizable en múltiples mercados:
- fixture raw,
- métricas por periodo/equipo/jugador,
- snapshot temporal para re-cálculo offline.
- [DONE] Política de ingest robusta por provider:
- retry/backoff,
- circuit-breaker básico por rate-limit,
- warnings estructurados por fase.
- [DONE] Score de salud por competición/mercado (porcentaje cobertura odds + frescura + mapping).

## Semana 3 (Calidad de Modelo y Operación)
- [DONE] Backtest reproducible con ventana fija y reporte persistido.
- [DONE] Monitoreo de drift:
- cobertura de odds por bookmaker,
- caída de `matches_with_odds`,
- ratio de `partial` en refresh-jobs.
- [DONE] Guardrails de drift:
- lógica de severidad centralizada en función pura,
- tests explícitos para thresholds `PASS/WARN/FAIL`.
- [DONE] Runbook operativo:
- "qué revisar primero" cuando no hay odds,
- "qué hacer" ante `429` o falta de datos.

## Semana 4 (Resiliencia de Persistencia Local)
- [DONE] Backup/restore local de Postgres automatizado por scripts:
- `scripts/ops/backup_postgres.sh`,
- `scripts/ops/restore_postgres.sh --force`.
- [DONE] Script de backup periódico local con retención:
- `scripts/ops/backup_postgres_rotate.sh --keep N` + plantilla de cron en guía.
- [DONE] Activar cron/job real en host y verificar instalación + ejecución manual.
- [DONE] Definir backup offsite cifrado para contingencia de host:
- `scripts/ops/offsite_push_encrypted.sh` + guía con variables/env y ejemplo cron.
- [DONE] Activar offsite real en host con credenciales/ruta y verificar ejecuciones.

## Semana 5 (Operabilidad Continua)
- [DONE] Endpoint agregado de gate operacional:
- `GET /api/v1/admin/ops-gate` fusiona `pipeline-verification` + `data-health` + `drift-monitor` en un estado global `PASS/WARN/FAIL`.
- [DONE] Semáforo global en frontend de observabilidad:
- `/ingest-observability` muestra tarjeta `Ops Gate (live)` con checks, razones y recomendaciones.
- [DONE] Script host de verificación rápida:
- `scripts/ops/check_ops_gate.sh` con exit code operativo (`0 PASS`, `1 WARN`, `2 FAIL`).
- [DONE] Runbook/README actualizados con comando único de triage y endpoint agregado.

## Semana 6 (Auto-Remediación Controlada)
- [DONE] Script de guard auto-remediante:
- `scripts/ops/auto_remediate_ops_gate.sh` evalúa `ops-gate`, decide acción por severidad y opcionalmente dispara `refresh-jobs` con polling.
- [DONE] Instalador de cron para guard:
- `scripts/ops/install_ops_guard_cron.sh` (entrada idempotente `apuesta-ops-guard`).
- [DONE] Validación segura del flujo:
- prueba en `--dry-run` ejecutada contra API local, sin disparar refresh real.
- [PENDING] Activar cron guard real en host:
- decisión opt-in para no consumir cuota de providers sin confirmación explícita.

## Fase 7 (Runtime Distribuido y Modularizacion)
- [DONE] Sacar la ejecucion de refresh del proceso API.
- [DONE] Introducir `refresh-worker` como servicio separado.
- [DONE] Mover lock, heartbeat, cola y eventos efimeros a Redis/Valkey.
- [DONE] Añadir SSE `refresh-jobs/{job_id}/events` y eliminar polling como camino principal.
- [DONE] Marcar `/api/v1/admin/refresh` como legacy deprecado con flag.
- [DONE] Preparar runtime DB para `DATABASE_URL_POOLED` y `DATABASE_URL_DIRECT`.
- [DONE] Trocear `app/models.py` y `app/schemas.py` en paquetes reales.
- [DONE] Desplegar en produccion con migracion `0013_refresh_job_worker_runtime`.

## Pendiente razonable
- [PENDING] Retirar `models/legacy.py` y `schemas/legacy.py` cuando ya no queden dependencias externas.
- [DONE] Dejar smoke test funcional documentado de produccion para login admin + refresh async + SSE.
- [DONE] Refinar la clasificacion de refresh para distinguir warnings tolerables de degradacion real mediante `refresh_health`.
- [DONE] Refinar `drift-monitor` para distinguir degradacion de provider, mapping bajo y ausencia real de odds.
- [PENDING] Documentar rollback/redeploy corto e idempotente.
- [PENDING] Añadir CI minima con tests focalizados backend/frontend.

## Criterios de salida (mínimo)
- 1. Refresh desde UI sin timeout en corridas largas (`refresh-jobs`).
- 2. No mezclar cuotas entre bookmakers en `match-analysis`.
- 3. Pipeline observabilidad muestra claramente en qué fase falla.
- 4. Reinicio normal (`down` sin `-v`) conserva datos y estado útil.
- 5. Backfill histórico base disponible para alimentar mercados actuales y próximos.

## Hardening Integral (continuacion natural)
- [DONE] Plan de 7 fases para cerrar deuda tecnica de integridad de datos, tipos y operabilidad.
- Detalle completo: `md/codex/HARDENING_CHANGELOG.md`.
- Fases: BD constraints -> ORM relations -> tipo sync -> auth admin -> error handling -> cleanup/bugs -> documentacion.
- Migraciones: `0007_integrity_constraints`, `0008_unify_selection_enum`, `0009_cleanup_constraints`.
- Decisiones de producto: Sportmonks temporal (solo fix unique), odds manuales con toggle completo, APIs gratuitas, P&L sin cambios.

## Política de documentación
- Cada cambio funcional debe actualizar en el mismo commit:
- `md/codex/WORKLOG.md` (qué se hizo y verificación),
- `md/codex/PROJECT_STATE.md` (estado operativo real),
- este plan (estado `DONE/PENDING` por semana).
- Punto de entrada recomendado para nueva cuenta/Codex:
- `md/codex/CURRENT_HANDOFF.md`
