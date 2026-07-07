# MoneyPrinter SaaS Wrapper

Backend SaaS multi-tenant sobre MoneyPrinter usando FastAPI, SQLite y Redis/RQ.
Incluye aislamiento por job, logs persistidos, webhook terminal, reintento por duración mínima, TTS opcional con ElevenLabs y modo avanzado de subtítulos.

## Estructura

```text
repo/
├── requirements.txt
├── .env.example
├── README_SAAS.md
├── app/
├── scripts/
├── data/
└── Backend/
```

## Requisitos

- Python 3.11+
- Redis
- El código upstream de MoneyPrinter en `./Backend` o en la ruta configurada con `UPSTREAM_BACKEND_PATH`
- Variables de entorno requeridas por MoneyPrinter (`PEXELS_API_KEY`, `TIKTOK_SESSION_ID`, etc.)

## Instalación

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python scripts/init_db.py
python scripts/create_api_key.py "Mi Tenant" --description "n8n production"
```

## Ejecución

API:

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8080
```

Worker:

```bash
python -m app.worker
```

Cleanup worker:

```bash
python -m app.cleanup_worker
```

## Docker Compose + Cloudflare Tunnel

Estructura recomendada en tu servidor:

```text
/opt/moneyprinter/
├── docker-compose.yml
├── Dockerfile
├── .dockerignore
├── .env
├── .env.example
├── requirements.txt
├── app/
├── scripts/
├── Backend/
├── data/
└── Songs/
```

Pasos:

```bash
sudo mkdir -p /opt/moneyprinter
cd /opt/moneyprinter
cp .env.example .env
docker compose build
docker compose up -d
docker compose run --rm moneyprinter-api python scripts/init_db.py
docker compose run --rm moneyprinter-api python scripts/create_api_key.py "n8n-cloud" --description "n8n Cloud production"
```

Cloudflare Tunnel:

1. En Cloudflare Zero Trust, crea un tunnel `Cloudflared`.
2. Elige el método Docker y copia el token.
3. Pon ese token en `CLOUDFLARE_TUNNEL_TOKEN` dentro de `.env`.
4. En el tunnel, crea un `Public Hostname`:
   - Hostname: `mp.midominio.com`
   - Service: `http://moneyprinter-api:8080`
5. Aplica los cambios y espera a que `cloudflared` conecte.

Verificación:

```bash
curl http://localhost:8080/health
curl https://mp.midominio.com/health
docker compose ps
docker compose logs -f moneyprinter-api
docker compose logs -f moneyprinter-worker
docker compose logs -f cloudflared
```

Integración con n8n Cloud:

- `moneyprinter_base_url = https://mp.midominio.com`
- `X-API-Key = <api_key_generada>`
- `webhook_url = <webhook público de tu workflow completion>`

Notas de despliegue:

- `redis` no publica puertos; queda accesible solo dentro de la red Docker.
- La API queda publicada al host solo en `127.0.0.1:8080`, suficiente para pruebas locales sin exponerla fuera.
- `PUBLIC_BASE_URL` debe ser el dominio público final para que `download_url` y callbacks salgan correctos.
- `cloudflared` va en contenedor por simplicidad operativa y porque encaja bien con este stack de 4 servicios.

## Endpoints

- `POST /api/v1/jobs`
- `GET /api/v1/status/{job_id}`
- `GET /api/v1/jobs/{job_id}/logs`
- `GET /api/v1/download/{job_id}`
- `GET /health`

Aliases de compatibilidad:

- `POST /api/generate`
- `GET /api/jobs/{job_id}`
- `GET /status/{job_id}`
- `GET /download/{job_id}`

## Ejemplo de submit

```bash
curl -X POST http://localhost:8080/api/v1/jobs \
  -H 'Content-Type: application/json' \
  -H 'X-API-Key: mpk_...' \
  -d '{
    "videoSubject": "Funny smoker life",
    "customPrompt": "Make it meme-worthy",
    "best_title": "POV: your lighter disappears again",
    "title_variants": ["POV: your lighter disappears again", "Every smoker knows this pain", "The lighter theft saga"],
    "description": "Short intro for YouTube",
    "cta": "Subscribe for more smoker humor",
    "hashtags": ["#shorts", "#smokerhumor", "#funny"],
    "tags_csv": "smoker humor, smoker memes, funny shorts",
    "content_hash": "optional-precomputed-hash",
    "channel": "smoker-shorts",
    "voice": "Male 3",
    "threads": 2,
    "paragraphNumber": 1,
    "useMusic": false,
    "webhook_url": "https://n8n.example/webhook/job-finished",
    "min_duration_seconds": 15,
    "subtitle_style": "hormozi",
    "stock_provider": "pexels"
  }'
```

## Notas operativas

- El servidor ignora `outputDir` del cliente y fuerza un workspace aislado por tenant y job.
- Para no saturar la CPU, usa un solo proceso worker por servidor.
- Si `./Backend` no existe, la API puede arrancar, pero los jobs fallarán en el worker con un error claro.
- `POST /api/v1/jobs` acepta compatibilidad con payloads tipo n8n y normaliza campos como `ollamaModel`, `subtitleColor`, `uploadToYouTube` y `Center · Top`.
- Si mandas `elevenlabs_api_key` y `voice_id`, el runner usará ElevenLabs; si no, cae al TTS upstream.
- El webhook solo se envía en estados terminales (`completed`, `failed`) y su resultado queda guardado en los logs del job.
- El webhook terminal reenvía metadata SEO persistida en el submit (`title`, `best_title`, `title_variants`, `description`, `cta`, `hashtags`, `tags_csv`, `content_hash`, `channel`, etc.) junto con métricas de render como `video_duration_seconds`, `audio_duration_seconds` y `file_size_bytes`.
- Si configuras `OUTBOUND_WEBHOOK_SECRET`, el backend enviará `X-MoneyPrinter-Webhook-Secret` para que n8n valide la autenticidad del callback.
- El cleanup worker borra jobs terminales y carpetas con más de `JOB_RETENTION_HOURS`.
