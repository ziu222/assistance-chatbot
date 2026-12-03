# syntax=docker/dockerfile:1.7

# Stage 1: Build React/TypeScript admin SPA with Vite
FROM node:22-slim AS builder
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY index.html tsconfig.json vite.config.ts ./
COPY src ./src
RUN npm run build

# Stage 2: Serve static SPA with minimal unprivileged Nginx (port 8080)
FROM nginxinc/nginx-unprivileged:alpine-slim AS runtime
LABEL org.opencontainers.image.source="https://github.com/ziu222/assistance-chatbot" \
      org.opencontainers.image.description="Atlas admin inbox React SPA served via unprivileged Nginx" \
      org.opencontainers.image.licenses="MIT"

USER 0
RUN apk upgrade --no-cache

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=builder /app/dist /usr/share/nginx/html

USER 101
EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD ["wget", "-q", "-O", "/dev/null", "http://127.0.0.1:8080/"]
