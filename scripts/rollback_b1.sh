#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
# SPROSSA B1 – Rollback (ENTWURF – nur mit GO ausführen)
# ─────────────────────────────────────────────────────────────────────────────
# Stellt den Zustand VOR dem B1-Deploy wieder her, soweit vorhanden:
#   1) Caddyfile aus /etc/caddy/Caddyfile.bak_<TS>
#   2) Landing aus /root/landing_backup_<TS>.tgz
#   3) Container aus Images :pre-b1
#   4) (manuell) DB aus Phase-2-Dump – NICHT automatisiert, weil DROP DATABASE
#
# Nutzung: B1_GO=1 ./scripts/rollback_b1.sh <TS>
#   <TS> ist der Zeitstempel aus dem Deploy-Log (z. B. 20261115_143000).
# ─────────────────────────────────────────────────────────────────────────────
set -euo pipefail

HOST="${SPROSSA_PROD_HOST:-root@2.31.17.36}"
DEST="/opt/sprossa"
TS="${1:-}"
SSH="ssh -o BatchMode=yes"

if [ "${B1_GO:-0}" != "1" ]; then
  echo "ABBRUCH: B1_GO nicht gesetzt. Rollback nur nach Freigabe." >&2
  exit 1
fi
if [ -z "$TS" ]; then
  echo "FEHLER: Zeitstempel fehlt. Aufruf: B1_GO=1 ./scripts/rollback_b1.sh <TS>" >&2
  exit 1
fi

echo "Rollback B1, Zeitstempel $TS"

echo "[1/3] Caddyfile zurück"
$SSH "$HOST" "test -f /etc/caddy/Caddyfile.bak_$TS && install -m 0644 /etc/caddy/Caddyfile.bak_$TS /etc/caddy/Caddyfile && caddy validate --config /etc/caddy/Caddyfile && systemctl reload caddy"

echo "[2/3] Landing zurück"
$SSH "$HOST" "test -f /root/landing_backup_$TS.tgz && cd $DEST && rm -rf landing && tar xzf /root/landing_backup_$TS.tgz"

echo "[3/3] Container aus :pre-b1 (falls vorhanden)"
$SSH "$HOST" "set -e
  cd $DEST
  if docker image inspect sprossa-backend:pre-b1 >/dev/null 2>&1 && docker image inspect sprossa-frontend:pre-b1 >/dev/null 2>&1; then
    sed -i 's#build:#image: sprossa-backend:pre-b1  # build:#' docker-compose.yml 2>/dev/null || true
    echo '  ! docker-compose.yml bitte manuell auf :pre-b1 prüfen (siehe B1-Plan §7)'
    docker compose up -d backend frontend
  else
    echo '  ! keine :pre-b1 Images gefunden – Container-Rollback manuell'
  fi
"

echo "Fertig. DB-Rollback (falls nötig) manuell nach B1-Plan §6 Phase 3 / §7."
