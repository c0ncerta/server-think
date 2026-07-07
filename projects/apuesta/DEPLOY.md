# Deploy

Rutina corta para desplegar en el servidor `thinkserver`.

## Script Único

Desde el servidor:

```bash
cd ~/git/apuesta
scripts/ops/deploy_server_stack.sh
```

Si quieres desplegar solo Apuesta:

```bash
cd ~/git/apuesta
DEPLOY_PANEL=0 scripts/ops/deploy_server_stack.sh
```

## Apuesta

```bash
ssh -p 2222 myzzw@myzzwserver.duckdns.org
cd ~/git/apuesta
git fetch origin
git checkout main
git pull --ff-only origin main
docker compose build
docker compose run --rm refresh-worker sh -lc 'alembic upgrade head'
docker compose up -d
docker compose ps
```

## Verificación

```bash
curl -I https://mizzo.lol
curl -I https://www.mizzo.lol
cd ~/git/apuesta
docker compose logs --tail=100 cloudflared
docker compose logs --tail=100 caddy
```

## Traffic Panel

```bash
ssh -p 2222 myzzw@myzzwserver.duckdns.org
cd ~/git/traffic-panel
git fetch origin
git checkout main
git pull --ff-only origin main
docker compose build
docker compose up -d
docker compose ps
```

## Acceso Al Panel

Desde el portatil:

```bash
ssh -p 2222 -L 3100:127.0.0.1:3100 myzzw@myzzwserver.duckdns.org
```

Luego abre:

```text
http://127.0.0.1:3100
```

## Gotchas

- Espera siempre a que vuelva el prompt antes de pegar el siguiente comando.
- Si `git pull` falla en Apuesta por `0015_security_events.py`, primero haz:

```bash
git restore apps/api/alembic/versions/0015_security_events.py
```

- Si el panel da `500`, revisa que `INTERNAL_SERVICE_TOKEN` coincida en ambos proyectos.
- La web publica entra por Cloudflare Tunnel; `80/443` del host deben seguir cerrados.
