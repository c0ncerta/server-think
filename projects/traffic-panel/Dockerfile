FROM node:20-alpine AS deps

ENV NEXT_TELEMETRY_DISABLED=1

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci

FROM node:20-alpine AS builder

ENV NEXT_TELEMETRY_DISABLED=1

WORKDIR /app

COPY --from=deps /app/node_modules /app/node_modules
COPY . /app

ARG APUESTA_API_INTERNAL_BASE_URL=http://apuesta-api:8000
ARG INTERNAL_SERVICE_TOKEN=
ARG TRAFFIC_PANEL_SITES=apuesta:Apuesta
ARG TRAFFIC_PANEL_BASIC_AUTH_USERNAME=
ARG TRAFFIC_PANEL_BASIC_AUTH_PASSWORD=
ENV API_INTERNAL_BASE_URL=$APUESTA_API_INTERNAL_BASE_URL
ENV INTERNAL_SERVICE_TOKEN=$INTERNAL_SERVICE_TOKEN
ENV TRAFFIC_PANEL_SITES=$TRAFFIC_PANEL_SITES
ENV TRAFFIC_PANEL_BASIC_AUTH_USERNAME=$TRAFFIC_PANEL_BASIC_AUTH_USERNAME
ENV TRAFFIC_PANEL_BASIC_AUTH_PASSWORD=$TRAFFIC_PANEL_BASIC_AUTH_PASSWORD

RUN npm run build

FROM node:20-alpine AS runner

ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    HOSTNAME=0.0.0.0 \
    PORT=3000

WORKDIR /app

RUN addgroup -S appgroup \
    && adduser -S appuser -G appgroup

COPY --from=builder --chown=appuser:appgroup /app/.next/standalone /app/
COPY --from=builder --chown=appuser:appgroup /app/.next/static /app/.next/static

USER appuser

EXPOSE 3000

CMD ["node", "server.js"]
