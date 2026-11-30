FROM node:22-alpine AS builder

WORKDIR /app

# S-09: CSP-Modus steuert next.config.ts (headers werden zur Build-Zeit
# erzeugt) - Report-Only (Default) oder erzwingend (CSP_ENFORCE=1).
ARG CSP_ENFORCE=0
ENV CSP_ENFORCE=${CSP_ENFORCE}

# Abhängigkeiten installieren (eigener Layer für Caching)
COPY package.json .
RUN npm install

# Quellen kopieren und bauen
COPY . .
RUN npm run build

# ─── Produktions-Serve (Next.js Standalone) ─────────────────────────
FROM node:22-alpine AS runner
WORKDIR /app

ENV NODE_ENV=production

# Standalone-Build kopieren
COPY --from=builder /app/.next/standalone ./
COPY --from=builder /app/.next/static ./.next/static
COPY --from=builder /app/public ./public

EXPOSE 3000

CMD ["node", "server.js"]