# Hosting publico en un ThinkPad Debian

Objetivo: publicar la app usando tu portatil como servidor, con Docker y HTTPS, sin exponer PostgreSQL ni la API directamente a Internet.

## 1. Requisitos fuera del proyecto

- Debian ya instalado y acceso por `ssh`
- IP local fija o reserva DHCP en tu router para el portatil
- Redirecciones en el router:
  - `80 -> IP_DEL_THINKPAD:80`
  - `443 -> IP_DEL_THINKPAD:443`
- Un dominio o subdominio apuntando a tu IP publica
- Que tu ISP no te tenga detras de CG-NAT

Si no tienes dominio, puedes probar con la IP publica, pero HTTPS automatico con Let's Encrypt necesita dominio.

## 2. Instalar Docker en Debian

Instalacion oficial para Debian:

```bash
sudo apt-get update
sudo apt-get install -y ca-certificates curl
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/debian/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
echo \
  "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/debian \
  $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | \
  sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo usermod -aG docker $USER
```

Luego sal de la sesion y vuelve a entrar para que aplique el grupo `docker`.

Comprobacion:

```bash
docker --version
docker compose version
docker run hello-world
```

## 3. Preparar el proyecto en el ThinkPad

En el portatil:

```bash
git clone <tu-repo> apuesta
cd apuesta
cp .env.example .env
```

Rellena al menos estas variables en `.env`:

- `FOOTBALL_DATA_TOKEN`
- `ODDS_API_IO_KEY`
- `NEXTAUTH_SECRET`
- `NEXTAUTH_URL=https://tu-dominio.com`
- `ADMIN_AUTH_TOKEN_SECRET`
- `ADMIN_BOOTSTRAP_EMAILS=tu-email@dominio.com`
- `ADMIN_LOGIN_CODE_MAX_VERIFY_ATTEMPTS=5`
- `REDIS_URL=redis://valkey:6379/0`
- `REFRESH_JOB_BACKEND=redis`
- `DATABASE_URL_POOLED=<url pooled de Neon o tu runtime principal>`
- `DATABASE_URL_DIRECT=<url directa para Alembic>`
- `DEFAULT_COMPETITIONS=PD,CL,EPL`
- `SCHEDULER_DEFAULT_COMPETITIONS=PD,EPL`
- `SCHEDULER_DEFAULT_MARKETS=<opcional; si se deja vacio usa DEFAULT_MARKETS>`
- `AUTH_REQUEST_CODE_RATE_LIMIT_WINDOW_SECONDS=300`
- `AUTH_REQUEST_CODE_RATE_LIMIT_MAX_ATTEMPTS=5`
- `AUTH_REQUEST_CODE_LOCKOUT_SECONDS=600`
- `AUTH_VERIFY_CODE_RATE_LIMIT_WINDOW_SECONDS=300`
- `AUTH_VERIFY_CODE_RATE_LIMIT_MAX_ATTEMPTS=10`
- `AUTH_VERIFY_CODE_LOCKOUT_SECONDS=900`
- `AUTH_EMAIL_FROM`
- `AUTH_SMTP_HOST`
- `AUTH_SMTP_PORT`
- `AUTH_SMTP_USERNAME`
- `AUTH_SMTP_PASSWORD`
- `API_DOCS_ENABLED=false`
- `CORS_ORIGINS=["https://tu-dominio.com"]`
- `ALLOWED_HOSTS=["tu-dominio.com","localhost","127.0.0.1","api"]`
- `NEXT_PUBLIC_API_BASE_URL=`
- `API_INTERNAL_BASE_URL=http://api:8000`
- `ADMIN_WEB_SESSION_MAX_AGE_SECONDS=28800`
- `ADMIN_WEB_SESSION_UPDATE_AGE_SECONDS=3600`
- `ADMIN_GATE_USERNAME=admin-gate`
- `ADMIN_GATE_BCRYPT_HASH=<hash bcrypt generado con caddy hash-password>`

## 4. Ajustar el dominio del proxy

Edita `infra/caddy/Caddyfile` y cambia `tu-dominio.com` por tu dominio real.

Para generar `ADMIN_GATE_BCRYPT_HASH`:

```bash
docker run --rm caddy:2 caddy hash-password --plaintext 'cambia-esta-password'
```

En `.env`, si lo cargas con Docker Compose, escapa cada `$` del hash como `$$`.

La barrera perimetral de Caddy protege:
- `/admin-gate`
- `/acceso`
- las páginas admin privadas (`/ajustes`, `/evaluation-reports`, `/ingest-observability`, `/odds-manual`, `/odds-mapping-debug`, `/pipeline-verification`)
- `/api/auth/admin-token`
- `/api/v1/auth/*`
- `/api/v1/admin/*`
- `/api/v1/manual-odds*`
- `/api/v1/team-map*`

El login admin real tiene dos pasos:
- gate perimetral de Caddy con `ADMIN_GATE_USERNAME` y `ADMIN_GATE_BCRYPT_HASH`
- login web por email allowlisted + codigo en `/acceso` tras entrar por `/admin-gate`

## 5. Arrancar o redeplegar en modo publico

Primera puesta en marcha:

```bash
docker compose up -d --build
```

Redeploy recomendado cuando has hecho `git pull` y hay cambios en `apps/api`:

```bash
git pull origin main
docker compose build refresh-worker api
docker compose run --rm refresh-worker sh -lc 'alembic upgrade head'
docker compose up -d --build api refresh-worker web
```

Gotcha real de produccion:
- si el codigo vive dentro de la imagen Docker, no sirve correr Alembic antes del rebuild
- primero reconstruye `refresh-worker` y `api`, luego corre la migracion
- este punto fue clave en el rollout de `0013_refresh_job_worker_runtime`

Esto deja expuesto solo:

- `80` y `443` en `caddy`

Y deja internos dentro de Docker:

- PostgreSQL
- API FastAPI
- Web Next.js
- Valkey
- El acceso admin solo funciona con doble capa: gate perimetral en Caddy + sesión web + código por email; ya no existe bypass por `ADMIN_API_KEY`.

## 6. Comprobar que esta vivo

```bash
docker compose ps
docker compose logs --tail=200 caddy
docker compose logs --tail=200 web
docker compose logs --tail=200 api
docker compose logs --tail=200 refresh-worker
```

Pruebas:

- `https://tu-dominio.com`
- `https://tu-dominio.com/dashboard`
- `https://tu-dominio.com/admin-gate`

La primera vez que entres en `/admin-gate`, Caddy debe pedir la credencial perimetral antes de mostrar el login por email. Si entras directo a `/acceso` o golpeas `/api/v1/auth/*`, la misma barrera debe seguir aplicando.

Verificacion recomendada tras deploy:
- `api` debe quedar `healthy`
- `web` debe quedar `healthy`
- `refresh-worker` debe quedar `Up`
- `postgres` y `valkey` deben quedar `healthy`

Baseline de seguridad recomendado justo despues del deploy:

```bash
scripts/ops/check_security_baseline.sh --public-base-url https://tu-dominio.com --api-base-url http://localhost:8000 --require-private-ssh yes
```

Comprobacion importante del `Caddyfile` activo:

```bash
docker compose exec caddy grep -n "admin_perimeter\\|X-Admin-Gate" /etc/caddy/Caddyfile
```

Si has cambiado `infra/caddy/Caddyfile` y el contenedor sigue viendo una version vieja:

```bash
docker compose rm -sf caddy
docker compose up -d caddy
```

Smoke test recomendado tras deploy:

```bash
docker compose logs -f refresh-worker
```

Luego, desde la UI admin:
- entrar por `/admin-gate`
- pedir código y entrar en `/acceso`
- lanzar un refresh manual
- confirmar transición `queued -> running -> succeeded|partial`

Qué mirar en la UI después del refresh:
- `refresh_health.critical_reasons`
- `degraded_competitions`
- `Drift Monitor (7d)` y sus `signals`

Triage corto:
- `mapping_coverage_low`: corrige alias o `TeamMap` concretos; no abras fuzzy matching global sin evidencia.
- `competition_payload_degraded`: problema externo del provider o payload muy incompleto; no hagas retries en bucle.
- `provider_rate_limited`: espera ventana o reduce presión sobre el provider.
- `matches_present_but_no_odds`: hay partidos útiles pero la cobertura de odds sigue insuficiente; revisa mapping, scope y providers.

Scope automatico recomendado:
- deja `DEFAULT_COMPETITIONS=PD,CL,EPL` para el refresh manual y herramientas admin.
- usa `SCHEDULER_DEFAULT_COMPETITIONS=PD,EPL` para el scheduler y `AUTO_REFRESH_ON_START`.
- vuelve a meter `CL` en el scope automatico solo cuando su payload este estable en tu ventana real.

## 7. Consejos importantes

- No abras `5432`, `8000` ni `3000` en el router.
- No uses `docker-compose.yml` solo para Internet, porque publica `5432`, `8000` y `3000`.
- No reutilices la misma contraseña para SMTP, sesión admin y gate perimetral.
- Si reinicias el portatil, puedes levantar todo otra vez con el mismo comando `docker compose ... up -d`.
- Si quieres autoarranque al boot, lo siguiente suele ser crear un servicio `systemd` que ejecute ese `docker compose up -d`.
- Instala una revision recurrente del baseline con:

```bash
scripts/ops/install_security_review_cron.sh --schedule "0 9 1 * *" --public-base-url https://tu-dominio.com --require-private-ssh yes
```

## 8. Seguridad real vs seguridad percibida

Si tu dominio apunta con un registro `A` directamente a la IP publica de tu casa, tu IP sigue siendo descubrible.
HTTPS, UFW y Caddy endurecen el servicio, pero no ocultan el origen.

Si tu prioridad es esconder la IP domestica, el modo realmente blindado es:

1. Poner un proxy/tunel delante del servidor
2. Quitar los `port forward` publicos del router
3. Dejar el ThinkPad solo con trafico saliente hacia ese tunel
4. Mover el acceso administrativo a una red privada tipo VPN/malla

Opciones tipicas:

- `Cloudflare Tunnel` para publicar la web sin IP publica ni puertos entrantes
- `Tailscale` para administrar el ThinkPad sin exponer `22/tcp` en Internet

Con ese modelo, la web publica no entra directo a tu casa y SSH tampoco queda abierto a toda Internet.

## 9. Problemas tipicos

### No carga desde fuera de casa

- El router no tiene el port forwarding bien hecho
- El ThinkPad ha cambiado de IP local
- Tu ISP usa CG-NAT

### No sale HTTPS

- El dominio no apunta a tu IP publica
- Los puertos `80` y `443` no llegan al portatil
- `infra/caddy/Caddyfile` sigue con el placeholder

### Docker no puede descargar imagenes de Docker Hub / Cloudflare R2

Si el host llega a Internet normal pero Docker falla con timeout contra
`docker-images-prod....r2.cloudflarestorage.com`, puedes usar WARP como
workaround de salida:

```bash
scripts/ops/install_warp_debian.sh
scripts/ops/deploy_public_with_warp.sh
```

Esto:

- instala `cloudflare-warp`
- conecta el host en modo `warp+doh`
- valida acceso al host de blobs
- abre `80/443` en UFW
- relanza el despliegue publico

Importante:
- si con WARP activo la web deja de ser accesible desde fuera, desconectalo:

```bash
warp-cli disconnect
sudo systemctl restart docker
sudo docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d
```

### La web abre pero falla login/admin

- `NEXTAUTH_URL` no coincide con tu dominio publico
- `CORS_ORIGINS` no incluye tu dominio
- `ALLOWED_HOSTS` no incluye tu dominio publico
- `ADMIN_AUTH_TOKEN_SECRET` o `NEXTAUTH_SECRET` faltan
- SMTP no esta configurado
- `ADMIN_GATE_USERNAME` / `ADMIN_GATE_BCRYPT_HASH` no están bien cargados en Caddy
- el hash bcrypt del gate en `.env` no tiene los `$` escapados como `$$`
- intentaste correr Alembic con una imagen vieja antes de reconstruir `api`/`refresh-worker`

## 10. Siguiente mejora recomendada

Cuando esto funcione, lo siguiente sensato es:

1. Crear un servicio `systemd` para autoarranque
2. Montar backups del volumen de PostgreSQL
3. Quitar `22/tcp` de Internet y mover SSH a Tailscale
4. Vigilar temperatura/consumo del portatil si va a estar 24/7

## Referencias oficiales

- Docker Engine en Debian: https://docs.docker.com/engine/install/debian/
- Paquetes Docker en Debian: https://docs.docker.com/engine/install/debian/#install-using-the-apt-repository
