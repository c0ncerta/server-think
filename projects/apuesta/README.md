# Apuesta Pro - Value Betting (Real Data MVP)

Monorepo:
- `apps/api`: FastAPI + SQLAlchemy 2 + Alembic + PostgreSQL
- `apps/web`: Next.js App Router + TypeScript + Tailwind + React Query
- `packages/shared`: tipos TS compartidos

## Baseline de ingeniería

Comandos canónicos para validar cambios:

```bash
make check-repo-hygiene
make test-api
make test-web
make build-web
make verify
make security-baseline
make security-host
make security-backup
```

Los tres comandos `security-*` están pensados para validar postura de despliegue/producción, no como baseline obligatorio de desarrollo local.

Referencia rápida del baseline: `guides/ENGINEERING_BASELINE.md`.
Checklist de contribución: `guides/CONTRIBUTION_CHECKLIST.md`.
Perfil de despliegue para máquina modesta: `guides/SMALL_SERVER_DEPLOYMENT.md`.
Handoff técnico actual: `md/codex/CURRENT_HANDOFF.md`.
Guía del nuevo perímetro privado: `guides/CLOUDFLARE_TUNNEL_TRAFFIC_PANEL.md`.
Runbook de seguridad 99%: `guides/SECURITY_99_RUNBOOK.md`.

## Fuentes reales
- Partidos/calendario/resultados: `football-data.org` (API v4)
- Odds Stake + Betfair: `odds-api.io`
- Fallback opcional de odds por evento/mercado: `the-odds-api.com` (si está habilitado)
- xG histórico para modelado (LaLiga): `understat.com` (sin API key)
- xG histórico opcional multi-competición: `Sportmonks` (API token)
- Odds manual Winamax (multi-mercado): `POST /api/v1/manual-odds` con `MANUAL_ODDS_ENABLED=true`

No se hace scraping en backend en este paso.

## Competiciones MVP
- `PD` LaLiga
- `CL` UEFA Champions League

## Variables de entorno
1. Copia:
```bash
cp .env.example .env
```
2. Rellena en `.env`:
- `FOOTBALL_DATA_TOKEN`
- `ODDS_API_IO_KEY`
- `SPORTMONKS_API_TOKEN` (opcional, si activas integración Sportmonks)
- `NEXTAUTH_SECRET` (sesión web/Auth.js)
- `NEXTAUTH_URL` (ej. `http://localhost:3000` en local)
- `ADMIN_AUTH_TOKEN_SECRET` (firma el token corto que usa Next para autorizar llamadas admin al backend)
- `ADMIN_WEB_SESSION_MAX_AGE_SECONDS=28800` y `ADMIN_WEB_SESSION_UPDATE_AGE_SECONDS=3600` para que la sesión admin no dure días
- `ADMIN_SESSION_COOKIE_DOMAIN` solo si necesitas fijar explícitamente el dominio de la cookie admin en producción
- `ADMIN_BOOTSTRAP_EMAILS=tu-email@dominio.com` (primer admin allowlisted para pedir código)
- `ADMIN_GATE_USERNAME` y `ADMIN_GATE_BCRYPT_HASH` para la segunda barrera de Caddy delante del admin público
- `API_DOCS_ENABLED=true` solo en local/desarrollo; `false` en despliegues públicos
- `AUTH_EMAIL_FROM` / `AUTH_SMTP_HOST` / `AUTH_SMTP_PORT` / `AUTH_SMTP_USERNAME` / `AUTH_SMTP_PASSWORD`
  Usa un remitente verificado con formato `Apuesta Pro <login@tu-dominio.com>` para que el correo llegue con un nombre limpio y consistente.
- `INTERNAL_SERVICE_TOKEN` para ingestión interna de eventos y lectura del panel privado
- `SECURITY_EVENT_RETENTION_DAYS=14` y `SECURITY_EVENT_SITE_KEY=apuesta`
- `CLOUDFLARE_TUNNEL_TOKEN` para publicar la web vía Cloudflare Tunnel
- `REDIS_URL=redis://valkey:6379/0` para rate limit persistente en Docker
- `REFRESH_JOB_BACKEND=redis` en staging/prod para runtime distribuido de jobs
- `DATABASE_URL_POOLED` para runtime de API/worker si usas Neon pooling
- `DATABASE_URL_DIRECT` para Alembic/migraciones si usas Neon
- `AUTH_REQUEST_CODE_RATE_LIMIT_*`, `AUTH_VERIFY_CODE_RATE_LIMIT_*` y `*_LOCKOUT_SECONDS` para limitar abuso del login admin
- `ADMIN_LOGIN_CODE_MAX_VERIFY_ATTEMPTS` para invalidar el código tras varios fallos
- `ODDS_API_IO_BOOKMAKERS=stake,betfair`
- `ODDS_API_IO_MAX_EVENTS_PER_REFRESH=50` (cap de eventos odds por refresh para controlar cuota)
- `THE_ODDS_API_ENABLED=true` (habilita fallback secundario)
- `THE_ODDS_API_KEY` (token de the-odds-api)
- `THE_ODDS_API_REGIONS=eu` (región usada por fallback)
- `FILTER_MIN_MAPPING_CONFIDENCE=0.10` (gate mínimo de mapping)
- `FILTER_MIN_SOURCE_COMPLETENESS=0.15` (gate mínimo de completitud de fuentes)
- `FILTER_REJECT_STALE_SINGLE_BOOK=false` (si `true`, stale+1 book se rechaza)
- `NEXT_PUBLIC_API_BASE_URL=` (vacío recomendado en Docker; usa proxy interno de Next)
- `NEXT_PUBLIC_MOBILE_NAVBAR_V2=true` (navbar móvil moderna; ponlo en `false` solo si necesitas volver al layout anterior)
- `API_INTERNAL_BASE_URL=http://api:8000` (URL interna del API para el proxy de Next y la ingestión de eventos en Docker)
- `AUTO_REFRESH_ON_START=false` (recomendado; evita refresh implícito al arrancar)
- `SCHEDULER_ENABLED=false` (actívalo explícitamente solo donde toque)
- `MANUAL_ODDS_ENABLED=true` para activar carga manual de Winamax.

Flags para integración Sportmonks (todas opcionales, por defecto desactivada):
- `SPORTMONKS_ENABLED=true`
- `SPORTMONKS_XG_ENABLED=true`
- `SPORTMONKS_XG_OVERWRITE=false` (si `true`, puede sobrescribir xG existente)
- `SPORTMONKS_XG_COMPETITIONS=PD,CL`
- `SPORTMONKS_INCREMENTAL_LOOKBACK_DAYS=21` (modo incremental: reconsulta solo una ventana hacia atrás)
- `SPORTMONKS_LEAGUE_FILTER_KEY=fixtureLeagues`
- `SPORTMONKS_LEAGUE_ID_PD=564` / `SPORTMONKS_LEAGUE_ID_CL=2`
- `MANUAL_ODDS_ENABLED=false` para desactivar carga manual Winamax.

Nunca expongas esas keys en frontend.

## Acceso privado admin
- Las rutas públicas estables son: `/dashboard`, `/calendar`, `/match-analysis`, `/bet-slip`.
- Las rutas privadas son: `/ajustes`, `/odds-manual`, `/pipeline-verification`, `/odds-mapping-debug`, `/ingest-observability`, `/evaluation-reports`.
- El login usa `Auth.js` con código por email.
- En despliegue público, la entrada recomendada es `/admin-gate`; Caddy aplica la barrera perimetral y reescribe a `/acceso`.
- El gate perimetral usa `ADMIN_GATE_USERNAME` + `ADMIN_GATE_BCRYPT_HASH`.
- Si `ADMIN_GATE_BCRYPT_HASH` se guarda en `.env` de Docker Compose, hay que escapar cada `$` como `$$`.
- Solo los correos en allowlist pueden recibir código y entrar.
- El backend ya no acepta `ADMIN_API_KEY`; el acceso admin va siempre por sesión web + token corto firmado.
- Bootstrap inicial:
  - añade tu correo en `ADMIN_BOOTSTRAP_EMAILS`
  - entra por `/admin-gate`
  - desde `/ajustes` puedes añadir otros admins a la allowlist persistida en PostgreSQL
- Si SMTP no está configurado o falla, el backend no emite ningún código válido.
- Backend y web emiten eventos JSON para OTP, `429`, denegaciones admin y emisión del token corto, sin registrar OTPs, bearer tokens ni credenciales perimetrales.

## Levantar con Docker

Desarrollo local con puertos publicados:
```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build
```

- API: `http://localhost:8000`
- Web: `http://localhost:3000`
- Postgres: `localhost:${POSTGRES_PORT:-5432}`
- Valkey: interno en Docker, sin puerto publicado por defecto

Despliegue privado recomendado con Cloudflare Tunnel:
```bash
scripts/ops/deploy_with_cloudflare_tunnel.sh
```

Antes de desplegar público, genera el hash bcrypt del gate perimetral:
```bash
docker run --rm caddy:2 caddy hash-password --plaintext 'cambia-esta-password'
```
Y copia el resultado en `ADMIN_GATE_BCRYPT_HASH` dentro de tu `.env`.
Importante: escapa los símbolos `$` como `$$` para que Docker Compose no intente expandir variables dentro del hash.

Hardening del host Debian:
```bash
scripts/ops/install_fail2ban_debian.sh
scripts/ops/lock_origin_ports.sh
scripts/ops/check_host_hardening.sh --require-private-ssh yes
scripts/ops/check_backup_posture.sh --env-file ./.env
scripts/ops/check_security_baseline.sh --public-base-url https://tu-dominio.com --api-base-url http://localhost:8000 --require-private-ssh yes
scripts/ops/install_security_review_cron.sh --schedule "0 9 1 * *" --public-base-url https://tu-dominio.com --require-private-ssh yes
```

Si haces deploy en un host donde el codigo va dentro de la imagen Docker:
```bash
git pull origin main
docker compose build refresh-worker api web
docker compose run --rm refresh-worker sh -lc 'alembic upgrade head'
docker compose up -d api refresh-worker web caddy cloudflared
```

Importante: no corras Alembic con una imagen vieja si acabas de cambiar codigo de `apps/api`.

El panel privado de tráfico vive ahora fuera de este repo, como proyecto hermano en `/Users/mzzo/git/traffic-panel`.

Verificación rápida de variables dentro de Docker:
```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml exec -T api env | rg "FILTER_MIN_MAPPING_CONFIDENCE|FILTER_MIN_SOURCE_COMPLETENESS|FILTER_REJECT_STALE_SINGLE_BOOK|THE_ODDS_API_ENABLED|ADMIN_BOOTSTRAP_EMAILS|ADMIN_AUTH_TOKEN_SECRET"
```

Smoke básico de rutas:
```bash
scripts/ops/smoke_public_routes.sh http://localhost:3000
scripts/ops/smoke_protected_routes.sh http://localhost:3000
```

## Rollout Mobile Navbar V2

Feature flag frontend:
- `NEXT_PUBLIC_MOBILE_NAVBAR_V2`

Default recomendado actual:
- `dev`: `true`
- `staging`: `true`
- `prod`: `true`

Para evitar divergencias entre build y runtime en Docker:
- definir el mismo valor en `.env`
- levantar/rebuild con `docker compose up --build` cuando cambie el flag

## Persistencia local (Postgres)

La base local vive en el volumen Docker `pgdata`.  
Si borras volúmenes, borras historial de partidos/odds/manual odds/reportes.

Reinicio normal (conserva datos):
```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml down
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d
```

Rebuild de imágenes sin perder DB:
```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --build
```

Reset total (destructivo, borra DB local):
```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml down -v
```

Antes de usar `down -v`, asume que perderás toda la persistencia local de Postgres.

Backup/restore local automatizado:

```bash
scripts/ops/backup_postgres.sh
scripts/ops/backup_postgres_rotate.sh --dir ./backups --keep 14
scripts/ops/install_backup_cron.sh --schedule "0 */6 * * *" --keep 28
scripts/ops/run_offsite_backup.sh --source-dir ./backups --keep 60
scripts/ops/install_offsite_cron.sh --schedule "30 */6 * * *" --keep 60
scripts/ops/restore_postgres.sh --file ./backups/<dump>.sql.gz --force
```

Guía completa: `guides/DB_BACKUP_RESTORE.md`.
Runbook de seguridad completo: `guides/SECURITY_99_RUNBOOK.md`.

Offsite cifrado (requiere variables en `.env`):

```bash
BACKUP_OFFSITE_DIR=/Users/mzzo/git/apuesta/backups/offsite
BACKUP_ENCRYPTION_PASSPHRASE=<cambiar-por-valor-seguro>
```

Luego ejecuta:

```bash
scripts/ops/run_offsite_backup.sh --source-dir ./backups --keep 60
```

## Migraciones
La API ejecuta `alembic upgrade head` al arrancar.
Si quieres correr manualmente:
```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml run --rm api alembic upgrade head
```
Si vienes del esquema demo anterior, resetea volumen antes:
```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml down -v
```

## Ingesta de datos reales
No hay auto-refresh al abrir la web.
Refresco manual:
- Botón **Refresh Data** en el header
- o flujo asincrono moderno recomendado con `refresh-jobs`
- el worker dedicado es `refresh-worker`

Nota: las rutas `/api/v1/admin/*` requieren `Authorization: Bearer <token>` con un token admin corto emitido por la web autenticada.
```bash
curl -X POST http://localhost:8000/api/v1/admin/refresh \
  -H 'Authorization: Bearer <admin-token>' \
  -H 'Content-Type: application/json' \
  -d '{
    "competitions": ["PD","CL"],
    "season": 2025,
    "markets": ["OU_0_5","OU_1_5","OU_2_5","OU_3_5","OU_4_5","MATCH_RESULT","BTTS"],
    "refresh_matches": true,
    "refresh_xg": false,
    "refresh_odds": true
  }'
```

`refresh_xg` es opcional (`true` por defecto). Úsalo en `false` para refresh rápido de partidos+odds sin backfill xG.

Refresco recomendado (asíncrono, evita timeouts en proxy web):
```bash
curl -X POST http://localhost:8000/api/v1/admin/refresh-jobs \
  -H 'Authorization: Bearer <admin-token>' \
  -H 'Content-Type: application/json' \
  -d '{
    "competitions": ["PD","CL"],
    "season": 2025,
    "markets": ["OU_0_5","OU_1_5","OU_2_5","OU_3_5","OU_4_5","MATCH_RESULT","BTTS"],
    "refresh_matches": true,
    "refresh_xg": false,
    "refresh_odds": true
  }'
```

Respuesta esperada:
```json
{"job_id": 123, "status": "queued", "created_at": "2026-03-11T10:00:00Z"}
```

Consulta puntual del job:
```bash
curl http://localhost:8000/api/v1/admin/refresh-jobs/123
```

Seguimiento principal desde frontend:
- la UI ya no usa polling como mecanismo principal
- usa SSE autenticado contra `GET /api/v1/admin/refresh-jobs/{job_id}/events`

Guía operativa de despliegue público:
- `guides/HOSTING_THINKPAD_PUBLICO.md`

Stream SSE del job:
```bash
curl -N http://localhost:8000/api/v1/admin/refresh-jobs/123/events
```

Estados posibles de job:
- `queued`
- `running`
- `succeeded`
- `partial` (terminó con warnings)
- `failed`

Concurrencia:
- Solo se permite 1 refresh activo a la vez.
- Si ya hay uno en curso, `POST /admin/refresh-jobs` devuelve `409` con `active_job_id` y `active_status`.
- En `REFRESH_JOB_BACKEND=redis`, el worker dedicado es quien ejecuta el refresh y publica eventos SSE.
- Al arrancar el worker, los jobs heredados en `queued/running` y ya stale se recuperan como `failed`
  para evitar bloqueos tras reinicio o pérdida de lease.

Backfill histórico de Sportmonks (staging + aplicación xG):
```bash
curl -X POST http://localhost:8000/api/v1/admin/sportmonks-backfill \
  -H 'Authorization: Bearer <admin-token>' \
  -H 'Content-Type: application/json' \
  -d '{
    "competitions": ["PD","CL"],
    "season_from": 2023,
    "season_to": 2025,
    "incremental": true,
    "lookback_days": 21,
    "overwrite_existing": false
  }'
```

Estado de ingesta:
```bash
curl -H 'Authorization: Bearer <admin-token>' http://localhost:8000/api/v1/admin/status
```

Verificación operativa global (usa pipeline + health + drift):
```bash
scripts/ops/check_ops_gate.sh --base-url http://localhost:8000
```
Exit codes:
- `0` => `PASS`
- `1` => `WARN`
- `2` => `FAIL`

Chequeo de sincronía Docker/configuración (compose + `.env` + `.env.example` + settings):
```bash
scripts/ops/check_docker_env_sync.sh
```
Si falla, corrige en conjunto `docker-compose.yml`, `.env`/`.env.example` y `apps/api/app/core/settings.py`.

Auto-remediación operativa (lanza refresh asíncrono cuando corresponde):
```bash
# Validación segura (no ejecuta refresh):
scripts/ops/auto_remediate_ops_gate.sh --base-url http://localhost:8000 --trigger-on FAIL --dry-run

# Ejecución real (si está degradado):
scripts/ops/auto_remediate_ops_gate.sh --base-url http://localhost:8000 --trigger-on FAIL
```

Instalación opcional en cron (guard cada 2h):
```bash
scripts/ops/install_ops_guard_cron.sh --schedule "15 */2 * * *" --trigger-on FAIL
```

Enriquecimiento xG en refresh de partidos:
- Understat sigue funcionando para `PD` cuando `UNDERSTAT_ENABLED=true`.
- Sportmonks se ejecuta como capa adicional opcional (sin sustituir lo existente) cuando:
  - `SPORTMONKS_ENABLED=true`
  - `SPORTMONKS_XG_ENABLED=true`
  - la competición está incluida en `SPORTMONKS_XG_COMPETITIONS`.
- El refresh de Sportmonks también persiste staging para expansión de mercados:
  - `sportmonks_fixture_raw` (payload raw por fixture)
  - `sportmonks_metric_snapshots` (métricas normalizadas por fixture/periodo/lado)
- Guía detallada: `guides/SPORTMONKS_XG_INTEGRATION.md`.

## Endpoints principales
- `GET /api/v1/calendar?competition=PD&from=...&to=...`
- `GET /api/v1/match-analysis?competition=PD&bookmaker=stake&from=...&to=...`
- `POST /api/v1/manual-odds` (Winamax manual multi-mercado: OU 0.5/1.5/2.5/3.5/4.5, 1X2, BTTS)
- `POST /api/v1/admin/refresh-jobs` (refresh asíncrono recomendado)
- `GET /api/v1/admin/refresh-jobs/{job_id}` (estado de refresh asíncrono)
- `GET /api/v1/admin/refresh-jobs/{job_id}/events` (stream SSE recomendado para seguimiento live)
- `POST /api/v1/admin/sportmonks-backfill` (backfill histórico Sportmonks incremental/full)
- `GET /api/v1/admin/data-health?season=2025&competitions=PD&competitions=CL` (health score por competición + cobertura por mercado)
- `GET /api/v1/admin/drift-monitor?season=2025&window_hours=168&competitions=PD&competitions=CL` (drift de cobertura + ratio de refresh partial/failed)
- `GET /api/v1/admin/ops-gate?season=2025&competitions=PD&competitions=CL&odds_lookback_hours=48&upcoming_window_days=7&drift_window_hours=168` (gate operacional agregado PASS/WARN/FAIL)
- `POST /api/v1/team-map`
- `GET /api/v1/admin/pipeline-verification?season=2025&competitions=PD&competitions=CL&odds_lookback_hours=48`
  para ver estado por fases (`PASS/WARN/FAIL`) de configuración, storage, matches, odds, xG y última ingesta.
  La vista `/ingest-observability` incluye este estado por fases en una tarjeta live para diagnóstico rápido.
- `GET /api/v1/admin/odds-mapping-debug?season=2025&competitions=PD&competitions=CL&window_days=7`
  para diagnosticar por qué no entran odds (teams sin mapear, candidatos y fallos de link a partido interno).

Ejemplo `manual-odds` multi-mercado (`MATCH_RESULT`):
```bash
curl -X POST http://localhost:8000/api/v1/manual-odds \
  -H 'Content-Type: application/json' \
  -d '{
    "match_id": 123,
    "bookmaker": "winamax_es",
    "market_key": "MATCH_RESULT",
    "entries": [
      {"selection": "HOME", "odds_decimal": 2.15},
      {"selection": "DRAW", "odds_decimal": 3.25},
      {"selection": "AWAY", "odds_decimal": 3.60}
    ],
    "note": "manual load"
  }'
```

## Reglas de negocio implementadas
- OU 2.5 Poisson con lambda desde rolling xG (SMA/EMA).
- Si no hay xG:
  - `XG_FALLBACK_MODE=INSUFFICIENT` => no recomienda.
  - `XG_FALLBACK_MODE=LEAGUE_AVG` => fallback configurable.
- Prioridad de cuotas para EV/stake:
  1. `odds_manual` (winamax_es) si existe.
  2. Si no hay manual y `bookmaker=stake`, usa `odds_snapshots`.
  3. Sin cuotas -> no bet.
- En `GET /api/v1/match-analysis`, el parámetro `bookmaker` se respeta estrictamente:
  no mezcla cuotas de otras casas en esa respuesta.
- Solo devuelve value bets con `EV > 0` y `edge` mínimo configurable (`FILTER_MIN_BLENDED_EDGE`, default `2%`).
- Stake: Kelly fraccional 0.25 con cap 2% bankroll.
- Snapshots de odds se guardan para análisis CLV posterior.

## Seed (solo desarrollo local)
No es fuente principal de la app, solo para pruebas locales:
```bash
docker compose run --rm api python -m scripts.seed_demo
```

## Límites y notas operativas
- Los proveedores externos tienen rate limits y cobertura variable por mercado/partido.
- La ingesta de odds filtra por competiciones objetivo (PD/CL) y descarta eventos sin hint de competición reconocido para no gastar cuota en ligas fuera de scope.
- Para mejorar matching de equipos entre fuentes, usa `POST /api/v1/team-map`.
- El matching canónico tiene protección contra aliases cortos en substring (ej. `ATA` no debe mapear por error a `Atalanta`). Si hubo mapeos antiguos contaminados, conviene corregir `team_map` y aliases antes de refrescar odds.
- `AUTO_REFRESH_ON_START=false` y `SCHEDULER_ENABLED=false` son los defaults recomendados para no mezclar reinicios con operaciones automáticas.
- Runbook operativo de incidencias odds/rate-limit: `guides/OPS_ODDS_RUNBOOK.md`.

## Despliegue recomendado
- Web: `Vercel`
- API: `Render`
- DB: `Neon`

Archivos de apoyo incluidos en el repo:
- `apps/web/vercel.json`
- `render.yaml`
- `apps/web/.env.staging.example`
- `apps/api/.env.staging.example`
- `guides/DEPLOYMENT_VERCEL_RENDER_NEON.md`

Checklist mínimo:
- `staging` y `production` con bases separadas en Neon.
- `NEXTAUTH_URL` apuntando al dominio real del frontend.
- `CORS_ORIGINS` limitado a los dominios Vercel.
- `ADMIN_AUTH_TOKEN_SECRET` idéntico en web y API.
- `DATABASE_URL_POOLED` para runtime API/worker y `DATABASE_URL_DIRECT` para migraciones.
- `REFRESH_JOB_BACKEND=redis` en staging y producción.
- `AUTO_REFRESH_ON_START=false` en staging y producción salvo decisión explícita.
- Scheduler activo solo en el `refresh-worker`, no en las réplicas API.
