FROM node:22-bookworm

ENV NODE_ENV=production \
    PYTHONUNBUFFERED=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright \
    MATCH_PROVIDER_VENV=/opt/match-provider-venv \
    MATCH_PROVIDER_SCRIPT=/app/scripts/fetch_sofascore_matches.py \
    BROADCASTER_STREAM_MAP_PATH=/app/config/broadcaster-stream-map.json \
    FFMPEG_PATH=/usr/bin/ffmpeg

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    python3 \
    python3-venv \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

RUN python3 -m venv "$MATCH_PROVIDER_VENV"

ENV PATH="${MATCH_PROVIDER_VENV}/bin:${PATH}" \
    MATCH_PROVIDER_PYTHON=${MATCH_PROVIDER_VENV}/bin/python

COPY package*.json ./
COPY scripts/patch-discord-video-stream.sh ./scripts/patch-discord-video-stream.sh

RUN npm ci --omit=dev

COPY scripts/requirements-match-provider.txt ./scripts/requirements-match-provider.txt

RUN "${MATCH_PROVIDER_VENV}/bin/pip" install --no-cache-dir -r ./scripts/requirements-match-provider.txt \
    && "${MATCH_PROVIDER_VENV}/bin/python" -m playwright install --with-deps chromium

COPY . .

HEALTHCHECK --interval=30s --timeout=10s --start-period=30s --retries=3 \
  CMD ["node", "scripts/healthcheck.js"]

CMD ["npm", "start"]
