# Traffic Panel

Panel privado de tráfico y seguridad para Apuesta y futuros sitios.

## Objetivo

- proyecto separado de Apuesta
- despliegue separado
- acceso privado por `127.0.0.1`
- Basic Auth propia
- lectura por API interna, no acceso directo a Postgres

## Variables

```bash
cp .env.example .env
```

Rellena:

- `APUESTA_API_INTERNAL_BASE_URL`
- `INTERNAL_SERVICE_TOKEN`
- `TRAFFIC_PANEL_BASIC_AUTH_USERNAME`
- `TRAFFIC_PANEL_BASIC_AUTH_PASSWORD`

## Desarrollo

```bash
npm install
npm test
npm run build
```

## Docker

Requiere que el proyecto Apuesta ya haya creado la red Docker `apuesta-internal`.

```bash
docker compose build
docker compose up -d
```

URL local:

```text
http://127.0.0.1:3100
```

## Integración

El panel consume:

- `GET /api/v1/internal/traffic/summary`
- `GET /api/v1/internal/traffic/events`

con el header:

```text
X-Internal-Service-Token: <token>
```
