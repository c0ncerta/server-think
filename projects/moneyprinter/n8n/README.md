# n8n Workflows: YouTube Shorts Automático

Sistema de automatización completa para generar y publicar YouTube Shorts usando n8n + MoneyPrinter SaaS.

## Arquitectura

```
┌─────────────────────────────────────────────────────────────┐
│                         n8n                                  │
│                                                              │
│  ┌──────────────────────┐    ┌───────────────────────────┐  │
│  │ Submit Scheduler      │    │ Completion Webhook         │  │
│  │                       │    │                            │  │
│  │ Cron 10:00/15:00/20:00│    │ POST /moneyprinter-short-  │  │
│  │ → GPT-4o genera 3     │    │      finish                │  │
│  │   ideas SEO            │    │                            │  │
│  │ → Anti-duplicados      │    │ ← Webhook del backend      │  │
│  │   (Google Sheets)      │    │ → Valida secreto           │  │
│  │ → Submit al backend    │    │ → Descarga vídeo           │  │
│  │ → Registra en Sheets   │    │ → Valida duración/tamaño   │  │
│  │ → Alerta Discord       │    │ → Upload a YouTube         │  │
│  └───────┬───────────────┘    │ → Registra en Sheets       │  │
│          │ POST /api/v1/jobs  │ → Alerta Discord            │  │
│          │ + webhook_url      └───────────────▲─────────────┘  │
│          │                                    │                │
│  ┌───────┴────────────────────────────────────┴─────────────┐ │
│  │                Global Error Handler                       │ │
│  │              (Discord embed en errores no manejados)      │ │
│  └──────────────────────────────────────────────────────────┘ │
└──────────┬────────────────────────────────────────────────────┘
           │
           ▼
┌──────────────────────────────────────────────────────────────┐
│                  MoneyPrinter SaaS Backend                    │
│                                                               │
│  FastAPI + Redis/RQ + SQLite                                  │
│  • POST /api/v1/jobs      → encola job de render              │
│  • GET  /api/v1/status/X  → estado del job                    │
│  • GET  /api/v1/download/X → descarga vídeo completado        │
│  • Worker RQ genera el vídeo con MoneyPrinter upstream         │
│  • Al terminar, envía webhook a n8n con metadata + download_url│
│                                                               │
│  Dependencias: Pexels API, TikTok TTS, FFmpeg, ImageMagick    │
└──────────────────────────────────────────────────────────────┘
```

## Archivos

| Archivo | Función |
|---------|---------|
| `workflows/youtube-shorts-submit-scheduler.json` | **WF1**: Cron → GPT-4o batch de 3 ideas → anti-duplicados → submit al backend |
| `workflows/youtube-shorts-completion-webhook.json` | **WF2**: Webhook del backend → descarga → valida → YouTube upload |
| `workflows/youtube-shorts-global-error.json` | **WF3**: Error handler global → alerta Discord |

## Notificaciones Discord

Las notificaciones usan la **Discord Bot API** con embeds ricos y colores por tipo de evento:

| Color | Evento |
|-------|--------|
| 🟢 Verde (`5763719`) | Job enviado con éxito / Short publicado |
| 🔴 Rojo (`15548997`) | Render falló / Upload falló / Error crítico |
| 🟡 Amarillo (`16776960`) | Duplicado bloqueado |
| 🟠 Naranja (`16744256`) | Validación de vídeo fallida |
| 🟣 Gris (`10038562`) | Webhook inválido recibido |

Los embeds incluyen: título del Short, Job ID, links clickables a YouTube, y timestamps.

---

## Guía de Conexión: MoneyPrinter ↔ n8n

### Requisitos previos

1. **MoneyPrinter SaaS backend** corriendo (ver `README_SAAS.md`)
2. **n8n** instalado y accesible (local o en servidor)
3. **Redis** corriendo (necesario para la cola de jobs)
4. **Cuentas/APIs**:
   - OpenAI API key (con acceso a GPT-4o)
   - Google Cloud Project con YouTube Data API v3 + Google Sheets API habilitadas
   - Bot de Discord (crear en discord.com/developers)
   - Pexels API key (gratis en pexels.com)

### Paso 1: Preparar el Backend MoneyPrinter

```bash
# Desde la raíz del proyecto printer/
cd /ruta/a/printer

# Crear entorno virtual
python -m venv .venv
source .venv/bin/activate

# Instalar dependencias
pip install -r requirements.txt

# Copiar y configurar .env
cp .env.example .env
# Edita .env con tus API keys (PEXELS_API_KEY, TIKTOK_SESSION_ID, etc.)

# Inicializar base de datos
python scripts/init_db.py

# Crear API key para n8n
python scripts/create_api_key.py "n8n Production" --description "key for n8n workflows"
# ↑ Guarda la key que devuelve (formato: mpk_...)
```

### Paso 2: Arrancar el Backend

Necesitas **3 procesos** corriendo:

```bash
# Terminal 1: Redis
redis-server

# Terminal 2: API
uvicorn app.main:app --host 0.0.0.0 --port 8080

# Terminal 3: Worker
python -m app.worker
```

Verifica que funciona:
```bash
curl http://localhost:8080/health
# → {"status":"ok","sqlite":"ok","redis":"ok",...}
```

### Paso 3: Crear Bot de Discord

1. Ve a https://discord.com/developers/applications
2. Click "New Application" → ponle nombre (ej: "MoneyPrinter Bot")
3. Ve a la pestaña **Bot** → click "Reset Token" → **copia el token** (esto es `DISCORD_BOT_TOKEN`)
4. En la sección "Privileged Gateway Intents": activa **Message Content Intent**
5. Ve a **OAuth2 → URL Generator**:
   - Scopes: `bot`
   - Bot Permissions: `Send Messages`, `Embed Links`
6. Copia la URL generada y ábrela en el navegador → selecciona tu servidor → autoriza
7. En Discord, ve al canal donde quieres las notificaciones → click derecho → "Copiar ID de canal" (necesitas modo desarrollador activado en Discord: Settings → Advanced → Developer Mode)
   - Ese ID es tu `DISCORD_CHANNEL_ID`

### Paso 4: Configurar Variables de Entorno en n8n

En n8n, ve a **Settings → Variables** y crea:

| Variable | Valor | Ejemplo |
|----------|-------|---------|
| `N8N_MONEYPRINTER_BASE_URL` | URL donde corre el backend | `http://localhost:8080` o `https://mp.tudominio.com` |
| `N8N_MONEYPRINTER_API_KEY` | La key `mpk_...` del paso 1 | `mpk_abc123...` |
| `N8N_COMPLETION_WEBHOOK_URL` | URL pública del webhook de n8n (WF2) | `https://n8n.tudominio.com/webhook/moneyprinter-short-finish` |
| `N8N_MONEYPRINTER_WEBHOOK_SECRET` | Secreto compartido (ponlo en .env del backend como `OUTBOUND_WEBHOOK_SECRET`) | `mi-secreto-seguro-123` |
| `GOOGLE_SHEETS_DOCUMENT_ID` | ID del doc Google Sheets | `1abc...xyz` |
| `DEFAULT_CHANNEL` | Nombre interno del canal | `smoker-shorts` |
| `DISCORD_BOT_TOKEN` | Token del bot de Discord (paso 3) | `MTIz...abc` |
| `DISCORD_CHANNEL_ID` | ID del canal de Discord | `1234567890123456789` |

### Paso 5: Preparar Google Sheets

1. Crea un Google Sheets nuevo
2. Renombra la primera hoja a **`History`**
3. En la fila 1, pon estas cabeceras exactas:

```
created_at | job_id | content_hash | videoSubject | best_title | channel | status | youtube_video_id | error_reason
```

4. Copia el ID del documento (la parte de la URL entre `/d/` y `/edit`)

### Paso 6: Importar los Workflows en n8n

**Orden importantísimo** — importa en este orden:

1. **Primero**: `youtube-shorts-global-error.json`
   - Actívalo
   - Ve a Settings del workflow → Error Workflow → selecciónalo como error handler

2. **Segundo**: `youtube-shorts-completion-webhook.json`
   - **No lo actives aún**
   - Ve al nodo "Completion Webhook" y copia la URL del webhook (Production URL)
   - Esa URL es la que pondrás en `N8N_COMPLETION_WEBHOOK_URL`

3. **Tercero**: `youtube-shorts-submit-scheduler.json`

### Paso 7: Vincular Credenciales

En cada workflow, los nodos con `REPLACE_ME` necesitan credenciales reales:

| Tipo de credencial | Nodos que la usan | Cómo crearla en n8n |
|---|---|---|
| **OpenAI API** | "Generate SEO Content Batch" | Settings → Credentials → OpenAI → pegar API key |
| **Google Sheets OAuth2** | "Read History", "Record Pending", "Record Duplicate", etc. | Settings → Credentials → Google Sheets → OAuth2 (necesitas Google Cloud Project) |
| **YouTube OAuth2** | "Upload to YouTube" | Settings → Credentials → YouTube → OAuth2 (misma Google Cloud Project, habilita YouTube Data API v3) |

> **Nota**: Discord no requiere credenciales en n8n. El bot token se pasa como variable de entorno y se usa directamente en las HTTP Requests con `Authorization: Bot {token}`.

### Paso 8: Vincular Webhook del Backend al n8n

En el `.env` del backend MoneyPrinter, configura:

```ini
# .env del backend
OUTBOUND_WEBHOOK_SECRET=mi-secreto-seguro-123
```

El webhook ya se envía automáticamente cuando un job termina (`completed` o `failed`). No necesitas configurar nada más en el backend — el `webhook_url` se envía por n8n en cada submit.

### Paso 9: Test Manual

1. Activa ambos workflows (Submit Scheduler y Completion Webhook)
2. Ve al Submit Scheduler → click en "Execute Workflow"
3. Debería:
   - Generar 3 ideas con GPT-4o
   - Comprobar duplicados en Google Sheets
   - Enviar cada idea al backend
   - Registrar en Sheets como "pending"
   - Enviarte un embed a Discord por cada submit (verde = OK, rojo = error)
4. El backend procesa el vídeo (puede tardar 2-10 minutos)
5. Al terminar, el backend envía webhook a n8n
6. El Completion Webhook:
   - Descarga el vídeo
   - Lo valida
   - Lo sube a YouTube como **private**
   - Registra en Sheets como "published"
   - Te envía embed a Discord con link directo al Short

### Paso 10: Activar el Cron

Una vez verificado que funciona manualmente:
- El Cron está configurado para ejecutar a las **10:00, 15:00, 20:00**
- Eso genera hasta **9 Shorts/día** (3 por ejecución)
- Los vídeos se suben como `private` — revísalos y cámbialos a `public` cuando quieras

### Notas de Resolución de Problemas

| Problema | Solución |
|----------|----------|
| "Job not found" en webhook | El backend no encontró el job. Verifica que la API key es correcta y que Redis+Worker están corriendo |
| "Invalid webhook secret" | El secreto en n8n (`N8N_MONEYPRINTER_WEBHOOK_SECRET`) no coincide con `OUTBOUND_WEBHOOK_SECRET` del backend |
| Google Sheets error "permission denied" | Revisa que la cuenta OAuth2 tiene acceso al documento |
| YouTube quota exceeded | YouTube Data API tiene límite de 10,000 unidades/día. Subir un video gasta 1,600. Con 9 vídeos/día son 14,400 → rebasa. Baja a 6/día o pide aumento de cuota |
| Vídeo se sube pero no es Short | El vídeo debe ser vertical (9:16) y < 60 segundos. MoneyPrinter ya genera en formato Short |
| Discord 401 Unauthorized | Token del bot incorrecto o expirado. Regenera en Discord Developer Portal |
| Discord 403 Forbidden | El bot no tiene permisos en el canal. Verifica que lo invitaste al servidor y que tiene permiso de Send Messages + Embed Links |
| Discord 404 Unknown Channel | El `DISCORD_CHANNEL_ID` es incorrecto. Copia el ID correctamente (click derecho → Copy Channel ID) |

---

## Prompt para Setup con otra IA

Copia y pega este prompt completo en ChatGPT, Claude, o cualquier IA para que te guíe paso a paso:

---

````
Necesito ayuda para configurar un sistema automatizado de generación de YouTube Shorts. El sistema tiene dos partes: un backend Python (MoneyPrinter SaaS) y workflows de n8n. Las notificaciones van a Discord vía bot.

## Contexto del Proyecto

El backend es una API FastAPI que:
- Recibe jobs en POST /api/v1/jobs con autenticación por X-API-Key
- Usa Redis/RQ como cola de trabajos
- Renderiza vídeos usando MoneyPrinter (TikTok TTS + Pexels stock footage + FFmpeg)
- Cuando un job termina (completed/failed), envía un webhook POST con toda la metadata

Los workflows de n8n son 3:
1. "Submit Scheduler": Cron 3 veces al día → GPT-4o genera 3 ideas de Shorts → anti-duplicados via Google Sheets → POST cada idea al backend con webhook_url
2. "Completion Webhook": Recibe el POST del backend → descarga el vídeo → valida duración/tamaño → sube a YouTube → registra en Google Sheets → notifica por Discord (embed con link al Short)
3. "Global Error Handler": Captura errores no manejados → notifica por Discord con embed rojo

Las notificaciones a Discord usan HTTP Request nodes que hacen POST a https://discord.com/api/v10/channels/{channel_id}/messages con header Authorization: Bot {token}. No usan webhook URLs de canal, sino un bot real.

## Lo que necesito que me ayudes a hacer

Guíame paso a paso para poner todo en marcha. Estos son los componentes que necesito configurar:

### Backend (Python)
- Python 3.11+ con venv
- Redis server
- SQLite (se crea automáticamente)
- API keys: PEXELS_API_KEY, TIKTOK_SESSION_ID
- El código de MoneyPrinter upstream debe estar en ./Backend
- Comandos: uvicorn app.main:app, python -m app.worker, python scripts/create_api_key.py

### n8n
- Variables de entorno necesarias: N8N_MONEYPRINTER_BASE_URL, N8N_MONEYPRINTER_API_KEY, N8N_COMPLETION_WEBHOOK_URL, N8N_MONEYPRINTER_WEBHOOK_SECRET, GOOGLE_SHEETS_DOCUMENT_ID, DEFAULT_CHANNEL, DISCORD_BOT_TOKEN, DISCORD_CHANNEL_ID
- Credenciales OAuth2: OpenAI, Google Sheets, YouTube (Discord no necesita credencial en n8n, usa HTTP Requests directas)
- Google Sheets con hoja "History" y columnas: created_at, job_id, content_hash, videoSubject, best_title, channel, status, youtube_video_id, error_reason
- El webhook de n8n debe ser accesible públicamente para que el backend haga POST

### Cosas específicas que necesito saber:
1. Cómo configurar Google Cloud Project para YouTube Data API v3 + Google Sheets API + OAuth2
2. Cómo crear un bot de Discord en discord.com/developers, obtener el token, e invitarlo a mi servidor con permisos de Send Messages + Embed Links
3. Cómo obtener el Channel ID de Discord (necesito Developer Mode activado)
4. Cómo hacer que la URL del webhook de n8n sea pública (si n8n está en local, necesito algo como ngrok o Cloudflare Tunnel)
5. Cómo obtener el TIKTOK_SESSION_ID para el TTS
6. Cómo verificar que todo funciona con un test manual antes de activar el Cron

Pregúntame qué partes ya tengo configuradas y cuáles no, y luego guíame una por una.
````

---
