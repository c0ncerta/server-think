# Deployment Vercel + Render + Neon

Arquitectura recomendada:
- `Vercel` para `apps/web`
- `Render` para `apps/api`
- `Render Worker` para `refresh-worker`
- `Neon` para PostgreSQL

## Staging
- Crear un proyecto web de staging en Vercel.
- Crear un servicio API de staging en Render.
  - El `render.yaml` del repo ya fija `plan: free` para empezar sin coste.
  - En Render Free el servicio se duerme tras un periodo de inactividad; sirve para validar staging, no para una operación estable.
- Crear un worker de staging en Render usando la misma imagen Docker del API pero arrancando `python -m app.worker`.
- Crear una base principal de staging en Neon.
- Configurar:
  - `NEXTAUTH_URL` con el dominio staging del frontend.
  - `NEXTAUTH_SECRET` solo en Vercel.
  - `ADMIN_AUTH_TOKEN_SECRET` igual en Vercel y Render.
  - `DATABASE_URL_POOLED` de Neon para runtime en API + worker.
  - `DATABASE_URL_DIRECT` de Neon para Alembic/migraciones.
  - `REFRESH_JOB_BACKEND=redis`.
  - `ADMIN_BOOTSTRAP_EMAILS` con los correos admin iniciales.
  - `CORS_ORIGINS` apuntando solo al dominio staging de Vercel.
  - `AUTO_REFRESH_ON_START=false`
  - `SCHEDULER_ENABLED=false` en el API.
  - `SCHEDULER_ENABLED=true` solo en el worker cuando staging ya esté validado.

## Producción
- Repetir el mismo esquema con proyectos separados.
- Mantener una base principal independiente en Neon.
- Activar scheduler solo en el worker de producción cuando la validación de staging esté cerrada.
- Mantener rotación de secretos entre entornos.

## Neon
- Usar una base principal por entorno.
- Usar el endpoint `pooler` para runtime (`DATABASE_URL_POOLED`) y el endpoint directo para migraciones (`DATABASE_URL_DIRECT`).
- Usar ramas de Neon para pruebas puntuales de migraciones o cambios de schema.
- No reutilizar ramas temporales como entorno principal.

## Verificaciones mínimas
- `next build`
- `./venv/bin/pytest -q`
- `scripts/ops/smoke_public_routes.sh <frontend-url>`
- `scripts/ops/smoke_protected_routes.sh <frontend-url>`
