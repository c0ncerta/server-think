# Cloudflare Tunnel + Traffic Panel Privado

Objetivo:
- publicar `mizzo.lol` sin exponer `80/443` del host doméstico
- mantener `caddy` como origen interno
- dejar el panel privado accesible solo en `127.0.0.1:3100`

## Variables

En `.env`:

```bash
INTERNAL_SERVICE_TOKEN=<token-largo-aleatorio>
CLOUDFLARE_TUNNEL_TOKEN=<token-del-tunnel>
```

## Flujo recomendado

1. Mueve el DNS del dominio a Cloudflare.
2. Crea un Named Tunnel en Cloudflare Zero Trust.
3. Configura el hostname público de `mizzo.lol` para que apunte al servicio `http://caddy:80`.
4. En el servidor, despliega Apuesta:

```bash
git pull --ff-only origin main
docker compose build api refresh-worker web
docker compose run --rm refresh-worker sh -lc 'alembic upgrade head'
docker compose up -d api refresh-worker web caddy cloudflared
```

5. Despliega el panel externo desde `/Users/mzzo/git/traffic-panel`:

```bash
cd /Users/mzzo/git/traffic-panel
cp .env.example .env
docker compose build
docker compose up -d
```

6. Verifica:

```bash
cd /Users/mzzo/git/apuesta
docker compose ps
docker compose exec -T caddy caddy validate --config /etc/caddy/Caddyfile
curl -I https://mizzo.lol

cd /Users/mzzo/git/traffic-panel
curl -I http://127.0.0.1:3100
```

7. Cuando el sitio ya entre por Cloudflare Tunnel, cierra `80/443` en el host/router.

## Panel de tráfico

- proyecto: `/Users/mzzo/git/traffic-panel`
- URL local: `http://127.0.0.1:3100`
- protección: `Basic Auth`
- fuente de datos: endpoints internos del API protegidos por `INTERNAL_SERVICE_TOKEN`
- el panel no depende del login de Apuesta

## Rollback rápido

Si Tunnel falla:

1. para `cloudflared`
2. vuelve a publicar `80/443` en `docker-compose.yml`
3. restaura la exposición en router/UFW

No uses `docker compose down -v`; no hace falta para rollback.
