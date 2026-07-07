# DB Backup/Restore (Local Docker)

Last updated: 2026-03-11

## Scope

Procedimiento operativo para proteger y restaurar la base local de Postgres (`pgdata`) en entorno Docker.

## Scripts disponibles

- `scripts/ops/backup_postgres.sh`
- `scripts/ops/backup_postgres_rotate.sh`
- `scripts/ops/restore_postgres.sh`
- `scripts/ops/offsite_push_encrypted.sh`
- `scripts/ops/run_offsite_backup.sh`
- `scripts/ops/install_backup_cron.sh`
- `scripts/ops/install_offsite_cron.sh`
- `scripts/ops/check_backup_posture.sh`

## Backup rápido

```bash
scripts/ops/backup_postgres.sh
```

Salida por defecto:
- `./backups/apuesta_YYYYmmdd_HHMMSS.sql.gz`

Opciones:

```bash
scripts/ops/backup_postgres.sh --output ./backups/pre_reset.sql.gz
scripts/ops/backup_postgres.sh --service postgres
```

## Backup con retención (rotación)

```bash
scripts/ops/backup_postgres_rotate.sh --dir ./backups --keep 14
```

Esto crea backup nuevo y elimina los más antiguos, conservando los `N` más recientes.

## Programación periódica (cron)

Backup local cada 6 horas, guardando 28 dumps:

```bash
scripts/ops/install_backup_cron.sh --schedule "0 */6 * * *" --keep 28
```

## Push offsite cifrado

Requiere en `.env`:
- `BACKUP_ENCRYPTION_PASSPHRASE` (no vacía)
- `BACKUP_OFFSITE_DIR` (ruta absoluta recomendada)

Ejecución manual recomendada (usa `.env` automáticamente):

```bash
scripts/ops/run_offsite_backup.sh --source-dir ./backups --keep 60
```

Instalar cron offsite (30 minutos después del backup local):

```bash
scripts/ops/install_offsite_cron.sh --schedule "30 */6 * * *" --keep 60 --source-dir /Users/mzzo/git/apuesta/backups --env-file /Users/mzzo/git/apuesta/.env
```

Comprobación rápida de postura:

```bash
scripts/ops/check_backup_posture.sh --env-file /Users/mzzo/git/apuesta/.env
```

## Restore (destructivo)

`restore` limpia el esquema `public` y luego carga el dump.
Siempre requiere `--force`.

```bash
scripts/ops/restore_postgres.sh --file ./backups/pre_reset.sql.gz --force
```

Si no pasas `--file`, intenta usar el último dump en `./backups`.

## Flujo recomendado antes de acciones de riesgo

1. Crear backup.
2. Verificar que existe el archivo en `./backups`.
3. Solo entonces ejecutar acciones destructivas (`docker compose down -v`, resets manuales, etc.).

## Notas

- Estos scripts están pensados para entorno local Docker Compose.
- No sustituyen una política de backups remotos/offsite cifrados.
