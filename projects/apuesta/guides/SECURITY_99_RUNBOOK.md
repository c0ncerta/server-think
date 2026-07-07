# Security 99% Runbook

Last updated: 2026-03-20

## Objetivo

Este runbook convierte el roadmap de seguridad en controles operativos repetibles
para el despliegue actual de `Apuesta` en ThinkPad Debian + Docker +
Cloudflare Tunnel.

Meta práctica:
- cerrar vectores baratos y medianos
- reducir mucho el riesgo en admin y origen
- detectar desviaciones rápido
- poder recuperar el sistema sin improvisar

No promete seguridad absoluta. Sí deja un baseline razonable y verificable para
decir que el trabajo serio está hecho.

## Fase 0. Baseline Operativo

Checklist mínima después de cada deploy importante:

```bash
make security-baseline
scripts/ops/check_security_baseline.sh --public-base-url https://tu-dominio.com --api-base-url http://localhost:8000 --require-private-ssh yes
```

Este baseline comprueba:
- sincronía entre `docker-compose.yml`, `.env.example` y `settings.py`
- secretos críticos configurados
- servicios Docker esperados levantados
- `Caddyfile` activo dentro del contenedor con `@admin_perimeter`
- smokes de rutas públicas y rutas protegidas
- docs del API no expuestas
- postura de backups
- postura de hardening del host
- cron jobs clave instalados

Inventario que debe quedar documentado:
- secretos críticos
- admins activos y bootstrap admins
- servicios expuestos
- crons de backup y ops
- procedimiento post-deploy

## Fase 1. Perímetro Y Origen

Controles:
- publicar la app por Cloudflare Tunnel
- no exponer `3000`, `8000` ni `5432` en el host
- mantener el admin detrás de Caddy con `basic_auth`
- mover SSH a red privada si es posible

Comandos:

```bash
scripts/ops/lock_origin_ports.sh
scripts/ops/check_host_hardening.sh --require-private-ssh yes
scripts/ops/smoke_protected_routes.sh https://tu-dominio.com
```

Verificaciones manuales fuera del repo:
- Cloudflare SSL/TLS en modo estricto
- WAF gestionado activo
- bot protection/rate limits activados para rutas públicas sensibles
- el túnel apunta a `caddy`, no a `web`

Gotcha de producción:
- tras tocar `infra/caddy/Caddyfile`, valida el archivo activo dentro del
  contenedor:

```bash
docker compose exec caddy grep -n "admin_perimeter\\|X-Admin-Gate" /etc/caddy/Caddyfile
```

Si el contenedor sigue viendo un fichero viejo:

```bash
docker compose rm -sf caddy
docker compose up -d caddy
```

## Fase 2. Portal Admin Y Auth

Modelo mínimo exigido:
- `basic_auth` perimetral en Caddy
- correo allowlisted
- código temporal
- sesión web admin
- token corto backend

Controles operativos:
- revisar `ADMIN_BOOTSTRAP_EMAILS`
- revisar allowlist desde `/ajustes`
- confirmar SMTP real y no placeholder
- rotar secretos si cambian admins o sospecha de exposición

Comandos útiles:

```bash
scripts/ops/smoke_protected_routes.sh https://tu-dominio.com
scripts/ops/check_security_baseline.sh --public-base-url https://tu-dominio.com
```

## Fase 3. App Pública Y Rutas Costosas

Qué hacer:
- clasificar rutas públicas en baratas y caras
- limitar las rutas caras por IP
- revisar timeouts/concurrencia
- confirmar que no quedan docs, debug ni endpoints legacy abiertos

Qué verifica hoy el repo:
- smokes de rutas públicas
- docs del API cerradas
- perímetro admin real

Trabajo manual pendiente si queréis ir más lejos:
- añadir rate limits específicos para endpoints públicos caros
- añadir CSP estricta si aún no está definida al nivel deseado
- revisar periódicamente rutas nuevas antes de publicarlas

## Fase 4. Host Debian Y Docker

Controles objetivo:
- `unattended-upgrades`
- `ufw` activo
- `fail2ban`
- SSH con clave y sin root/password auth
- sin puertos internos publicados
- restart policies y healthchecks correctos

Comandos:

```bash
scripts/ops/install_fail2ban_debian.sh
scripts/ops/check_host_hardening.sh --require-private-ssh yes
```

Prueba requerida:
- reiniciar el host y verificar que vuelven `cloudflared`, `caddy`, `web`,
  `api`, `refresh-worker`, `postgres` y `valkey`

## Fase 5. Secretos, Cuentas Y Riesgo Humano

Secretos a rotar de forma controlada:
- `NEXTAUTH_SECRET`
- `ADMIN_AUTH_TOKEN_SECRET`
- `INTERNAL_SERVICE_TOKEN`
- SMTP
- credenciales del gate perimetral
- claves de proveedores

Higiene humana mínima:
- MFA obligatoria en correo, GitHub y Cloudflare
- gestor de contraseñas
- sin compartir credenciales
- revisar el correo que recibe los códigos admin

Qué hace el repo aquí:
- el baseline avisa si faltan secretos críticos
- el runbook deja qué rotar y dónde mirar

## Fase 6. Detección Y Alertas

Logs mínimos que deberíais retener:
- Caddy
- cloudflared
- web
- api
- refresh-worker
- eventos de seguridad

Alertas pequeñas pero útiles:
- picos raros de `401`
- picos de `request-code`
- muchos fallos de código sobre un mismo admin
- caída del túnel
- restart loops
- backup fallido

Automatización recomendada:

```bash
scripts/ops/install_ops_guard_cron.sh
scripts/ops/install_security_review_cron.sh --public-base-url https://tu-dominio.com --require-private-ssh yes
```

## Fase 7. Backup, Restore Y Continuidad

Objetivo:
- backup local + offsite cifrado
- restore probado de verdad

Comandos:

```bash
scripts/ops/install_backup_cron.sh --schedule "0 */6 * * *" --keep 28
scripts/ops/install_offsite_cron.sh --schedule "30 */6 * * *" --keep 60 --source-dir /ruta/al/repo/backups --env-file /ruta/al/repo/.env
scripts/ops/check_backup_posture.sh --env-file /ruta/al/repo/.env
scripts/ops/restore_postgres.sh --file ./backups/<dump>.sql.gz --force
```

Regla operativa:
- backup sin restore probado no cuenta como control cerrado

## Fase 8. Revisión Recurrente

Rutina mensual corta:

```bash
make security-baseline
scripts/ops/check_security_baseline.sh --public-base-url https://tu-dominio.com --require-private-ssh yes
```

Rutina trimestral:
- rotación/revisión de secretos
- restore test real
- revisión de admins activos
- revisión de puertos y túnel
- revisión de dependencias/imágenes Docker

Instalación recomendada del baseline mensual:

```bash
scripts/ops/install_security_review_cron.sh --schedule "0 9 1 * *" --public-base-url https://tu-dominio.com --require-private-ssh yes
```

## Criterio Real De “99%”

Podéis decir que estáis “en 99% práctico” cuando se cumplen estas condiciones:
- el origen no está expuesto por IP/puertos internos
- el admin devuelve `401` sin barrera perimetral
- para entrar al admin hacen falta varias barreras independientes
- los secretos críticos no están en placeholder
- el host está endurecido
- backups y offsite existen y no están caducados
- restore se ha probado
- tenéis logs y un baseline que se corre de forma recurrente

Quedará riesgo residual, sobre todo en:
- cuentas humanas comprometidas
- correo comprometido
- proveedor externo comprometido
- vulnerabilidades nuevas del stack

Eso ya no se elimina al 100%. Se gestiona.
