# Ops Runbook: No Odds / Rate Limit

Last updated: 2026-03-11

## Scope

Runbook operativo para incidencias de cobertura de cuotas y degradación de providers (`odds-api.io` / Sportmonks).

## Fast Triage (5 minutos)

0. Gate operacional agregado:

```bash
scripts/ops/check_ops_gate.sh --base-url http://localhost:8000
```

Interpretación rápida:
- `0` => `PASS`
- `1` => `WARN`
- `2` => `FAIL`

Auto-remediación manual (recomendada primero en `--dry-run`):

```bash
scripts/ops/auto_remediate_ops_gate.sh --base-url http://localhost:8000 --trigger-on FAIL --dry-run
scripts/ops/auto_remediate_ops_gate.sh --base-url http://localhost:8000 --trigger-on FAIL
```

1. Estado base:

```bash
curl -s http://localhost:8000/api/v1/admin/status
```

2. Salud por competición/mercado:

```bash
curl -s "http://localhost:8000/api/v1/admin/data-health?season=2025&competitions=PD&competitions=CL&competitions=EL"
```

3. Drift 7 días:

```bash
curl -s "http://localhost:8000/api/v1/admin/drift-monitor?season=2025&window_hours=168&competitions=PD&competitions=CL&competitions=EL"
```

4. Diagnóstico de mapeo odds:

```bash
curl -s "http://localhost:8000/api/v1/admin/odds-mapping-debug?season=2025&competitions=PD&competitions=CL&competitions=EL&window_days=7"
```

## Si no hay odds (matches_with_odds ~ 0)

1. Verifica `odds_coverage_pct` en `admin/data-health`.
2. Si `odds_coverage_pct < 0.20`, revisa en este orden:
- `admin/drift-monitor`: `reasons` (`low_odds_coverage`, `matches_with_odds_drop_*`).
- `admin/odds-mapping-debug`: fallos de mapping/link.
- Warnings del último refresh job (`/admin/refresh-jobs/{id}`).
3. Ejecuta refresh rápido para recuperar snapshots recientes:

```bash
curl -X POST http://localhost:8000/api/v1/admin/refresh-jobs \
  -H 'Content-Type: application/json' \
  -d '{
    "competitions":["PD","CL","EL"],
    "season":2025,
    "markets":["OU_1_5","OU_2_5","OU_3_5","MATCH_RESULT","BTTS"],
    "refresh_matches":true,
    "refresh_xg":false,
    "refresh_odds":true
  }'
```

## Si hay `429` (rate limit odds-api)

1. No relances bucles de refresh seguidos.
2. Espera ventana de enfriamiento del provider y reintenta.
3. Reduce presión:
- usa menos competiciones temporalmente (solo `PD`),
- evita backfills completos en hora pico,
- prioriza refresh incremental.
4. Si necesitas continuidad operativa inmediata:
- usa carga manual (`/api/v1/manual-odds`) para partidos críticos,
- deja trazabilidad en `note`.

## Sportmonks backfill histórico

Usar para poblar staging/xG sin bloquear flujo normal:

```bash
curl -X POST http://localhost:8000/api/v1/admin/sportmonks-backfill \
  -H 'Content-Type: application/json' \
  -d '{
    "competitions":["PD","CL","EL"],
    "season_from":2023,
    "season_to":2025,
    "incremental":true,
    "lookback_days":21,
    "overwrite_existing":false
  }'
```

## Backtest reproducible (persistido)

Para repetir exactamente una ventana y reutilizar snapshot existente:

```bash
python -m scripts.report_structure_penalty_eval \
  --competition PD \
  --from 2025-08-01T00:00:00+00:00 \
  --to 2026-03-01T00:00:00+00:00 \
  --entry-hours-before-kickoff 6 \
  --calibration-bins 12 \
  --save-db \
  --reuse-existing-report
```

## Señales de recuperación

- `admin/data-health`: `odds_coverage_pct` sube por encima de `0.45`.
- `admin/drift-monitor`: status pasa de `FAIL/WARN` a `PASS` o desaparecen razones críticas.
- `refresh-jobs`: ratio `partial` y `failed` baja en ventana 7d.

## Reinicio local sin perder datos

- Reinicio recomendado (mantiene Postgres local):

```bash
docker compose down
docker compose up -d
```

- Rebuild recomendado (mantiene Postgres local):

```bash
docker compose up -d --build
```

- Acción destructiva (borra DB local):

```bash
docker compose down -v
```

Usar `down -v` solo para reset deliberado del entorno.

Antes de cualquier acción destructiva, crear backup:

```bash
scripts/ops/backup_postgres.sh
# o con rotación:
scripts/ops/backup_postgres_rotate.sh --dir ./backups --keep 14
# instalar cron local:
scripts/ops/install_backup_cron.sh --schedule "0 */6 * * *" --keep 28
# push offsite cifrado manual:
scripts/ops/run_offsite_backup.sh --source-dir ./backups --keep 60
# instalar cron offsite:
scripts/ops/install_offsite_cron.sh --schedule "30 */6 * * *" --keep 60
```

Restore (si necesitas recuperar estado local):

```bash
scripts/ops/restore_postgres.sh --file ./backups/<dump>.sql.gz --force
```

Referencia extendida: `guides/DB_BACKUP_RESTORE.md`.

Configura antes en `.env`: `BACKUP_OFFSITE_DIR` y `BACKUP_ENCRYPTION_PASSPHRASE`.
