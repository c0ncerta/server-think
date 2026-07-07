# Bot de Discord para Streaming de IPTV

Bot de Discord orientado a emitir canales IPTV desde **Xtream API** en canales de voz de Discord. La versión actual usa **slash commands** registrados en un único servidor, con **restricción por rol** y **autocomplete** para seleccionar canales Xtream al escribir `/stream` o `/streammatch`.

## Arquitectura

- `index.js`: arranque centralizado.
- `src/config/index.js`: carga y validación de configuración.
- `src/bot/bot.js`: bot oficial, slash commands, permisos, notificaciones y gestión del canal temporal.
- `src/bot/slash-commands.js`: definición de comandos, chequeo de rol y autocomplete.
- `src/bot/voice-channel-manager.js`: clonado y borrado de canales temporales.
- `src/streamer/streamer.js`: self-bot, conexión de voz y control de FFmpeg.
- `src/utils/scheduler.js`: obtención de partidos y planificación sin duplicados.
- `src/utils/match-provider.js`: ejecución del proveedor externo de partidos por broadcaster.
- `src/utils/broadcaster-map.js`: resolución `broadcaster -> streams[]` con prioridad y backups para el automático.
- `src/utils/category-menu-config.js`: categorías curadas para acceso rápido en Discord.
- `config/fixed-schedules.json`: programación semanal fija para eventos recurrentes que no dependen de SofaScore.
- `src/utils/team-emojis.js`: mapeo opcional `equipo -> emoji personalizado` para embeds con escudos inline.
- `src/utils/team-logos.js`: resolución local de escudos de equipos para avisos y resumen diario.
- `src/utils/iptv.js`: integración Xtream live y resolución robusta de canales.
- `src/utils/runtime-state.js`: persistencia del estado operativo y mensajes gestionados.
- `src/utils/health.js`: snapshot de salud para Docker.

## Requisitos

- Node.js 22 LTS.
- FFmpeg instalado y accesible por `PATH`, o configurado con `FFMPEG_PATH`.
- Un bot de Discord para control.
- Una cuenta separada para el self-bot si decides seguir usando esta arquitectura.
- Acceso Xtream con `base URL`, usuario y contraseña.

## Estado del Spike

- El proyecto funciona en el estado actual usando `@dank074/discord-video-stream`.
- La instalación aplica un `postinstall` que parchea la dependencia para desactivar `azmq`.
- Ese parche es una compatibilidad explícita del proyecto, no un paso manual oculto.
- Una fase futura podrá intentar eliminar esa dependencia del parche, pero no forma parte de esta estabilización.
- La automatización de partidos usa un proveedor Python aislado para obtener broadcaster real por partido.

## Configuración

1. Instala dependencias:

```bash
npm install
```

Durante `npm install`, el proyecto ejecuta `scripts/patch-discord-video-stream.sh` para aplicar la compatibilidad sobre `@dank074/discord-video-stream`.

2. Crea `.env` a partir de `.env.example`.

3. Variables principales:

```env
DISCORD_BOT_TOKEN=...
DISCORD_APPLICATION_ID=...
DISCORD_USER_TOKEN=...
XTREAM_BASE_URL=...
XTREAM_USERNAME=...
XTREAM_PASSWORD=...
GUILD_ID=...
AUTHORIZED_ROLE_ID=1490437031807942767
VOICE_TEMPLATE_CHANNEL_ID=...
NOTIFY_CHANNEL_ID=...
MATCH_PROVIDER_PYTHON=python3
MATCH_PROVIDER_SCRIPT=./scripts/fetch_sofascore_matches.py
BROADCASTER_STREAM_MAP_PATH=./config/broadcaster-stream-map.json
CATEGORY_MENU_CONFIG_PATH=./config/category-menu.json
TEAM_EMOJI_MAP_PATH=./config/team-emojis.json
FIXED_SCHEDULES_PATH=./config/fixed-schedules.json
BOT_TIMEZONE=Europe/Madrid
FFMPEG_PATH=ffmpeg
STREAM_WIDTH=1920
STREAM_HEIGHT=1080
STREAM_FPS=50
STREAM_FALLBACK_FPS=30
STREAM_BITRATE_KBPS=6000
STREAM_MAX_BITRATE_KBPS=9000
STREAM_READRATE_INITIAL_BURST=3
DATA_DIR=./data
RUNTIME_STATE_PATH=./data/runtime-state.json
MATCHES_CACHE_PATH=./data/matches-cache.json
HEALTH_PATH=./data/health.json
HEALTH_STALE_THRESHOLD_SECONDS=120
```

## Ejecución

```bash
npm start
```

Al arrancar, el bot registra slash commands **solo en el servidor `GUILD_ID`** para que aparezcan rápido al escribir `/`.

Se recomienda usar exactamente **Node 22 LTS** en este spike para alinearse con `@dank074/discord-video-stream`.
Si quieres fijar un binario concreto de FFmpeg, apunta `FFMPEG_PATH` a su ruta absoluta.

## Docker

El proyecto ya queda listo para desplegarlo en un servidor Linux con Docker, incluyendo:

- Node 22
- FFmpeg
- proveedor Python aislado
- Chromium para `sofascore-wrapper`

Archivos incluidos:

- `Dockerfile`
- `docker-compose.yml`
- `.dockerignore`

Primer arranque:

```bash
docker compose build
docker compose up -d
docker compose logs -f
```

Detalles importantes del contenedor:

- usa `FFMPEG_PATH=/usr/bin/ffmpeg`
- crea un entorno Python interno en `/opt/match-provider-venv`
- ejecuta el proveedor con `MATCH_PROVIDER_PYTHON=/opt/match-provider-venv/bin/python`
- monta `config/broadcaster-stream-map.json`, `config/category-menu.json` y `config/team-emojis.json` como volúmenes de solo lectura
- monta `./data:/app/data` para conservar estado, caché y healthcheck entre reinicios
- expone un `HEALTHCHECK` real basado en `data/health.json`

Si cambias el mapeo de broadcasters o el código del bot:

```bash
docker compose up -d --build
```

## Proveedor de Partidos

La automatización ya no usa `football-data.org` para decidir el canal automático. Ahora invoca un proveedor Python aislado que devuelve JSON con:

- partido
- hora UTC
- competición
- broadcasters detectados en España

El refresco automático corre al arrancar, a las `00:05` y a las `11:00` en `BOT_TIMEZONE`. Si el proveedor falla, el bot intenta reutilizar `matches-cache.json` del mismo día antes de dejar la agenda vacía.

Instalación del proveedor:

```bash
bash scripts/setup-match-provider.sh
```

Archivos relevantes:

- `scripts/fetch_sofascore_matches.py`
- `scripts/setup-match-provider.sh`
- `config/broadcaster-stream-map.json`
- `config/broadcaster-stream-map.example.json`
- `config/category-menu.json`
- `config/category-menu.example.json`
- `config/team-emojis.json`
- `config/team-emojis.example.json`

El bot usa el broadcaster detectado para resolver una lista priorizada de `streamIds` Xtream desde `config/broadcaster-stream-map.json`.
Si el principal falla, el automático prueba el siguiente backup.
Si un backup falla, el bot lo mete en blacklist temporal durante 15 minutos para no reprobarlo continuamente.
Si no hay broadcaster o no existe mapeo, el automático no emite y envía aviso.
Cuando el partido sí resuelve correctamente, el automático envía un aviso previo con `@everyone` 5 minutos antes y usa logos locales de La Liga si están disponibles en `assets/logos/laliga/`.
Además, el automático hace un preflight 7 minutos antes del partido para detectar caídas tempranas del canal principal.
Si quieres un estilo tipo “embed generator” con escudos inline junto al nombre de los equipos, configura `config/team-emojis.json` con emojis personalizados del servidor.
Ese fichero ya puede dejarse sembrado con placeholders tipo `REEMPLAZAR_BARCELONA`: el bot los ignora hasta que pongas el emoji real en formato `<:nombre:id>`.

Recomendación práctica:

- crea el `venv` local con `bash scripts/setup-match-provider.sh`
- apunta `MATCH_PROVIDER_PYTHON=.venv-match-provider/bin/python`
- ajusta `config/broadcaster-stream-map.json` con tus `streamIds` reales y backups
- rellena `config/category-menu.json` con grupos, subcategorías y las categorías IPTV que quieras exponer

El acceso rápido IPTV funciona en tres niveles:

- botones superiores para grupos grandes;
- selector de subcategoría dentro del grupo activo;
- selector de canales de esa subcategoría.

Dentro de Docker no necesitas crear ese `venv` a mano: la imagen ya lo construye durante el `build`.

## Persistencia y datos runtime

El bot guarda estos ficheros en `DATA_DIR`:

- `runtime-state.json`: IDs de mensajes gestionados, contexto del stream automático, blacklist temporal y antidupe de avisos.
- `matches-cache.json`: caché diaria del proveedor de partidos.
- `health.json`: snapshot de salud consumido por Docker.

Esto permite que, tras un reinicio:

- el embed diario siga editándose en el mismo mensaje;
- el menú rápido reutilice su mensaje fijo;
- el bot conserve blacklist temporal y contexto de notificaciones;
- Docker pueda decidir si el contenedor está realmente sano.

## Comandos Slash

- `/status`: muestra estado, partido activo, broadcaster resuelto, calidad, próximos refrescos y último error.
- `/backups [broadcaster]`: inspecciona los backups configurados y si sus canales existen en la playlist actual.
- `/channels [pagina]`: lista canales Xtream con `streamId`.
- `/stream canal`: emite en el canal de voz donde estás metido.
- `/streammatch canal`: crea un canal temporal y emite ahí.
- `/streamid stream_id`: emite por `streamId` en tu canal de voz actual.
- `/streammatchid stream_id`: crea un canal temporal y emite por `streamId`.
- `/stop`: detiene el stream y limpia el canal temporal.

## Permisos y rol autorizado

Todos los comandos están restringidos al rol configurado en `AUTHORIZED_ROLE_ID`.

Si un usuario no tiene ese rol:

- el comando se deniega;
- la respuesta es efímera;
- el autocomplete no devuelve resultados.

## Autocomplete Xtream

- `/stream` y `/streammatch` sugieren canales Xtream mientras escribes.
- Las sugerencias incluyen `streamId`.
- Si el nombre elegido sigue siendo ambiguo, el bot te indicará usar `/streamid` o `/streammatchid`.

## Flujo de canales temporales

- El bot clona el canal definido en `VOICE_TEMPLATE_CHANNEL_ID`.
- Hereda permisos, categoría y ajustes del canal base.
- En automático lo renombra como `EquipoLocal vs EquipoVisitante`.
- Cinco minutos antes del inicio, el automático envía un aviso con `@everyone` al canal de notificaciones.
- Ese aviso se reutiliza como mensaje de estado del partido: previo, en directo y finalizado.
- En manual temporal usa el nombre del canal IPTV.
- Al terminar el stream o ejecutar `/stop`, el canal temporal se borra.

## Menú rápido IPTV

- El bot mantiene un segundo mensaje fijo para el menú rápido IPTV.
- Por defecto vive en el mismo canal del resumen diario, pero puedes separarlo con `QUICK_ACCESS_CHANNEL_ID`.
- Ese mensaje incluye tres niveles:
  - botones de grupo
  - select de subcategoría
  - select de canales de la subcategoría elegida
- Si una subcategoría tiene más de 25 canales, el bot pagina el selector.
- Al elegir un canal, el bot intenta arrancar el stream directamente en el canal de voz actual del usuario.
- Si el usuario no está en voz, responde con un error efímero.

## Windows Nativo

### Instalar FFmpeg

1. Descarga FFmpeg para Windows.
2. Añade la carpeta `bin` al `PATH`, o define `FFMPEG_PATH` con la ruta completa a `ffmpeg.exe`.

### Perfil de salida recomendado

- El bot intenta emitir primero en `1080p50 H.264`.
- Si Discord no estabiliza ese perfil, reintenta automáticamente en `1080p30 H.264`.
- Puedes ajustar resolución, fps y bitrate con `STREAM_*` si tu equipo o tu conexión lo necesitan.

### Arranque automático al iniciar sesión

Usa el script de PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\register-startup-task.ps1
```

Eso registra una tarea de Windows Task Scheduler para arrancar `node index.js` al iniciar sesión.

## Discord Developer Portal

El bot oficial necesita:

- scope `bot`
- scope `applications.commands`

Permisos recomendados:

- `View Channels`
- `Send Messages`
- `Read Message History`
- `Embed Links`
- `Attach Files`
- `Manage Channels`
- `Mention Everyone`

El bot oficial no necesita `Connect` ni `Speak`; el vídeo lo emite la cuenta separada del self-bot.

## Validaciones y pruebas

```bash
npm run check
npm test
```

## GitHub

En esta copia local no hay metadata de Git, así que desde aquí no puedo hacer el `push` real al repositorio. Pero el proyecto ya queda preparado para subirlo.

Pasos típicos en tu copia con `.git`:

```bash
git add .
git commit -m "Add broadcaster-based automation and Docker deployment"
git push origin <tu-rama>
```

También se incluye una CI básica en `.github/workflows/ci.yml` para ejecutar `npm ci`, `npm run check` y `npm test` en GitHub Actions con Node 22.

Las pruebas cubren:

- carga de configuración y defaults;
- consulta Xtream live y resolución por nombre/id;
- definición de slash commands;
- chequeo del rol autorizado;
- autocomplete de Xtream;
- ejecución y parseo del proveedor aislado;
- resolución broadcaster -> streamId;
- selección del canal de notificaciones;
- creación y borrado de canales temporales;
- planificación de partidos.

## Notas operativas

- `GUILD_ID` es obligatorio porque los slash commands se registran a nivel de servidor.
- `VOICE_TEMPLATE_CHANNEL_ID` es necesario para canales temporales y automatización.
- `STREAM_*` permite afinar el perfil de salida a Discord sin tocar código.
- La compatibilidad actual del spike depende del `postinstall` que desactiva `azmq` dentro de `@dank074/discord-video-stream`.
- Si en una fase futura se elimina ese parche, habrá que reevaluar los requisitos exactos del binario de FFmpeg.
- El automático depende de un proveedor gratis/no oficial aislado en Python; si falla, el bot principal sigue funcionando y los comandos manuales no cambian.
- El proyecto usa self-bot para vídeo, con el riesgo operativo asociado a los términos de Discord.
