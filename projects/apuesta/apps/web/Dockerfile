FROM node:20-alpine AS deps

ENV NEXT_TELEMETRY_DISABLED=1

WORKDIR /app/apps/web

COPY apps/web/package.json apps/web/package-lock.json apps/web/.npmrc ./
RUN npm ci

FROM node:20-alpine AS builder

ENV NEXT_TELEMETRY_DISABLED=1

WORKDIR /app

COPY --from=deps /app/apps/web/node_modules /app/apps/web/node_modules
COPY apps/web /app/apps/web
COPY packages/shared /app/packages/shared

WORKDIR /app/apps/web

ARG NEXT_PUBLIC_API_BASE_URL=
ARG NEXT_PUBLIC_MOBILE_NAVBAR_V2=false
ARG API_INTERNAL_BASE_URL=http://api:8000
ARG INTERNAL_SERVICE_TOKEN=
ARG NEXTAUTH_SECRET=
ARG NEXTAUTH_URL=http://localhost:3000
ARG ADMIN_SESSION_COOKIE_DOMAIN=
ENV NEXT_PUBLIC_API_BASE_URL=$NEXT_PUBLIC_API_BASE_URL
ENV NEXT_PUBLIC_MOBILE_NAVBAR_V2=$NEXT_PUBLIC_MOBILE_NAVBAR_V2
ENV API_INTERNAL_BASE_URL=$API_INTERNAL_BASE_URL
ENV INTERNAL_SERVICE_TOKEN=$INTERNAL_SERVICE_TOKEN
ENV NEXTAUTH_SECRET=$NEXTAUTH_SECRET
ENV NEXTAUTH_URL=$NEXTAUTH_URL
ENV ADMIN_SESSION_COOKIE_DOMAIN=$ADMIN_SESSION_COOKIE_DOMAIN

RUN npm run build

FROM node:20-alpine AS runner

ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    HOSTNAME=0.0.0.0 \
    PORT=3000

WORKDIR /app

RUN addgroup -S appgroup \
    && adduser -S appuser -G appgroup

COPY --from=builder --chown=appuser:appgroup /app/apps/web/.next/standalone /app/
COPY --from=builder --chown=appuser:appgroup /app/apps/web/.next/static /app/.next/static
COPY --from=builder --chown=appuser:appgroup /app/apps/web/public /app/public

USER appuser

EXPOSE 3000

CMD ["node", "server.js"]
