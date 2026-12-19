#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
# SPROSSA B1 – Produktions-Deploy (ENTWURF – NICHT AUSFÜHREN OHNE GO)
# ─────────────────────────────────────────────────────────────────────────────
# Ablauf nach B1-Ablaufplan §6 (Phasen 2, 4, 5):
#   0) Preflight (SSH, Ziel, Freigabe-Guard)
#   1) Sicherungen: Caddyfile, landing, .env, Image-Tags :pre-b1
#   2) Code-Transfer per rsync (ohne .git/venv/node_modules/tmp/.next)
#   3) Port-Fix prüfen (frontend muss 127.0.0.1:3000 binden)
#   4) Container bauen/neu starten (backend + frontend)
#   5) Landing deployen (scripts/deploy_landing.sh)
#   6) Caddyfile validieren + Caddy reload
#   7) Rauchtest (scripts/verify_b1.sh)
#
# NICHT enthalten (bewusst, separat & mit eigenem GO):
#   Phase 3 – Datenbank-Migration (DROP/CREATE + pg_restore). Siehe B1-Plan §6
#   Phase 3. Das ist der riskanteste Schritt und wird NIE automatisch mit dem
#   Code-Deploy verkoppelt.
#
# Aufruf (erst NACH expliziter Freigabe von Sebastian):
#   B1_GO=1 ./scripts/deploy_b1.sh
# Ohne B1_GO bricht das Skript sofort ab.
# ─────────────────────────────────────────────────────────────────────────────
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HOST="${SPROSSA_PROD_HOST:-root@2.31.17.36}"
DEST="/opt/sprossa"
TS="$(date +%Y%m%d_%H%M%S)"
SSH="ssh -o BatchMode=yes"

# ── 0) Freigabe-Guard ───────────────────────────────────────────────────────
if [ "${B1_GO:-0}" != "1" ]; then
  cat >&2 <<'EOF'
ABBRUCH: B1_GO ist nicht gesetzt.
Dieses Skript verändert PRODUKTION. Es darf nur nach expliziter Freigabe
von Sebastian laufen (Deploy-Gate). Aufruf: B1_GO=1 ./scripts/deploy_b1.sh
EOF
  exit 1
fi

echo "=============================================================="
echo " B1 PRODUKTIONS-DEPLOY  –  $TS"
echo " Host: $HOST   Ziel: $DEST"
echo "=============================================================="

# ── 0a) Preflight ───────────────────────────────────────────────────────────
echo "[0/7] Preflight"
$SSH "$HOST" "true" || { echo "FEHLER: SSH zu $HOST fehlgeschlagen" >&2; exit 1; }
[ -d "$REPO/dist/landing" ] && [ -f "$REPO/dist/landing/index.html" ] \
  || { echo "FEHLER: dist/landing/index.html fehlt – erst scripts/build_landing.sh (aus beta-1!)" >&2; exit 1; }
echo "  ✓ SSH ok, Landing-Build vorhanden ($(stat -c %s "$REPO/dist/landing/index.html") B index.html)"
echo "  ! Hinweis: Voraussetzung ist ein grüner pytest-Lauf und ein Tag beta-1."

# ── 0b) Phase-3-Guard: DB-Schema MUSS auf dem neuen Stand sein ──────────────
# Ohne diesen Check baut der Deploy die neue App gegen das alte Prod-Schema
# (kein recipes.recipe_role, kein users.reset_token) -> Laufzeit-Crash, der
# erst im Rauchtest nach dem Caddy-Reload auffiele.
echo "  → Phase-3-Guard (DB-Schema)"
HAVE_ROLE=$($SSH "$HOST" "docker exec sprossa-db-1 psql -U sprossa -d sprossa -tAc \"select 1 from information_schema.columns where table_name='recipes' and column_name='recipe_role'\"" 2>/dev/null | tr -d '[:space:]')
if [ "$HAVE_ROLE" != "1" ]; then
  cat >&2 <<'EOF'
ABBRUCH: Phase 3 (DB-Migration) ist NICHT gelaufen.
  recipes.recipe_role fehlt im Prod-Schema.
  Die neue App würde gegen das alte Schema laufen und zur Laufzeit crashen.
  Erst B1-Plan §6 Phase 3 (Weg A) + `alembic stamp head` ausführen, dann erneut.
EOF
  exit 1
fi
HAVE_RESET=$($SSH "$HOST" "docker exec sprossa-db-1 psql -U sprossa -d sprossa -tAc \"select 1 from information_schema.columns where table_name='users' and column_name='reset_token'\"" 2>/dev/null | tr -d '[:space:]')
if [ "$HAVE_RESET" != "1" ]; then
  echo "ABBRUCH: users.reset_token fehlt – Phase 3 (Weg A) nicht abgeschlossen." >&2
  exit 1
fi
ALEMBIC_REV=$($SSH "$HOST" "docker exec sprossa-db-1 psql -U sprossa -d sprossa -tAc \"select version_num from alembic_version\"" 2>/dev/null | tr -d '[:space:]')
if [ -z "$ALEMBIC_REV" ]; then
  cat >&2 <<'EOF'
ABBRUCH: alembic_version ist leer oder die Tabelle fehlt.
  Phase 3 (Weg A) ist noch nicht abgeschlossen bzw. `alembic stamp head`
  wurde nicht ausgeführt. Sonst ist die DB für künftige Migrationen blind.
EOF
  exit 1
fi
echo "  ✓ DB-Schema aktuell (recipe_role ✓, reset_token ✓, alembic_version=$ALEMBIC_REV)"

# ── 1) Sicherungen ──────────────────────────────────────────────────────────
echo "[1/7] Sicherungen auf $HOST"
$SSH "$HOST" "set -e
  cp /etc/caddy/Caddyfile /etc/caddy/Caddyfile.bak_$TS
  tar czf /root/landing_backup_$TS.tgz -C $DEST landing
  cp $DEST/.env $DEST/.env.bak_$TS
  docker tag \$(docker inspect -f '{{.Image}}' sprossa-backend-1)  sprossa-backend:pre-b1  2>/dev/null || true
  docker tag \$(docker inspect -f '{{.Image}}' sprossa-frontend-1) sprossa-frontend:pre-b1 2>/dev/null || true
  ls -lh /etc/caddy/Caddyfile.bak_$TS /root/landing_backup_$TS.tgz $DEST/.env.bak_$TS
  docker image ls --format '{{.Repository}}:{{.Tag}}' | grep pre-b1 || true
"
echo "  ✓ Rollback-Artefakte: Caddyfile.bak_$TS, landing_backup_$TS.tgz, .env.bak_$TS, Images :pre-b1"

# ── 2) Code-Transfer ────────────────────────────────────────────────────────
# Kein git auf dem Server -> rsync. Ausschlüsse laut B1-Plan §8.2.
# SICHERHEIT: --delete wird NUR pro Code-Verzeichnis angewandt (backend/,
# frontend/), NIEMALS auf $DEST als Ganzes – sonst würden landing/ und .env
# gelöscht. docker-compose.yml wird einzeln kopiert (kein --delete nötig).
echo "[2/7] rsync Code -> $HOST:$DEST"
RSYNC_EXCLUDES=(
  --exclude '.git'
  --exclude 'venv' --exclude '.venv'
  --exclude 'node_modules'
  --exclude '__pycache__'
  --exclude '*.pyc'
  --exclude 'tmp'
  --exclude '.next' --exclude '.next-build'
  --exclude '.env'
)
# Verzeichnisse einzeln, damit --delete nur innerhalb des jeweiligen Baums wirkt
rsync -az --delete "${RSYNC_EXCLUDES[@]}" -e "$SSH" \
  "$REPO/backend"/ "$HOST:$DEST/backend"/
rsync -az --delete "${RSYNC_EXCLUDES[@]}" -e "$SSH" \
  "$REPO/frontend"/ "$HOST:$DEST/frontend"/
# Einzeldateien / Doku ohne --delete
rsync -az -e "$SSH" "$REPO/docker-compose.yml" "$HOST:$DEST/docker-compose.yml"
rsync -az "${RSYNC_EXCLUDES[@]}" -e "$SSH" "$REPO/docs"/ "$HOST:$DEST/docs"/
# Sanity-Check: landing + .env müssen unangetastet existieren
$SSH "$HOST" "test -f $DEST/landing/index.html && test -f $DEST/.env" \
  || { echo "FEHLER: landing/ oder .env nach rsync nicht vorhanden!" >&2; exit 1; }
echo "  ✓ Code übertragen (landing/ + .env unangetastet)"

# ── 3) Port-Fix prüfen ──────────────────────────────────────────────────────
# frontend muss 127.0.0.1:3000 binden (B1-Plan: 0.0.0.0 -> 127.0.0.1).
echo "[3/7] Port-Bindung prüfen"
if grep -q '"0.0.0.0:3000:3000"' "$REPO/docker-compose.yml" 2>/dev/null \
   || grep -q '"3000:3000"' "$REPO/docker-compose.yml" 2>/dev/null; then
  echo "  ! WARNUNG: frontend bindet noch öffentlich. Bitte in docker-compose.yml auf" >&2
  echo "    \"127.0.0.1:3000:3000\" ändern (Commit vor dem Deploy). Fahre NICHT fort." >&2
  exit 1
fi
echo "  ✓ frontend-Bindung ok"

# ── 3b) DB-Migration (nur mit B1_MIGRATE=1) ────────────────────────────────
# Seit dem Fix-Stand 14.12. liegen zwei additive Migrationen zwischen Prod
# (c3d4e5f6a7b8) und Code-Head (f3a4b5c6d7e8): plan_snapshots +
# meal_slots.manually_swapped_at, users.role. Neuer Code liest diese Felder.
# Trockenlauf gegen Wegwerf-DB mit Prod-Dump ist Pflicht (AP-01, 18.12. ok).
if [ "${B1_MIGRATE:-0}" = "1" ]; then
  echo "[3b/7] DB-Migration auf $HOST: alembic upgrade head"
  $SSH "$HOST" "cd $DEST && docker compose build backend && docker compose run --rm --no-deps backend alembic upgrade head"
  # Erwartung dynamisch aus dem Image ableiten (nicht hart kodiert) – sonst
  # bricht jeder Deploy mit neuer Migration ab.
  MIG_HEAD=$($SSH "$HOST" "cd $DEST && docker compose run --rm --no-deps backend alembic heads 2>/dev/null | head -1 | awk '{print \$1}'" | tr -d '[:space:]')
  MIG_REV=$($SSH "$HOST" "docker exec sprossa-db-1 psql -U sprossa -d sprossa -tAc 'select version_num from alembic_version'" | tr -d '[:space:]')
  if [ -z "$MIG_REV" ] || { [ -n "$MIG_HEAD" ] && [ "$MIG_REV" != "$MIG_HEAD" ]; }; then
    echo "ABBRUCH: alembic_version=$MIG_REV, erwartet head=$MIG_HEAD" >&2
    exit 1
  fi
  echo "  ✓ DB auf $MIG_REV (head)"
fi

# ── 4) Container ────────────────────────────────────────────────────────────
echo "[4/7] Container bauen + neu starten (backend, frontend)"
$SSH "$HOST" "cd $DEST && docker compose up -d --build backend frontend && docker compose ps"
echo "  ✓ Container neu gebaut"

# ── 5) Landing ──────────────────────────────────────────────────────────────
echo "[5/7] Landing deployen"
"$REPO/scripts/deploy_landing.sh"

# ── 6) Caddy ────────────────────────────────────────────────────────────────
echo "[6/7] Caddyfile einspielen + validieren + reload"
# Caddyfile erst per scp hochladen, dann validieren und erst bei Erfolg einsetzen.
scp -o BatchMode=yes "$REPO/deploy/Caddyfile.b1" "$HOST:/root/Caddyfile.b1_$TS"
$SSH "$HOST" "set -e
  caddy validate --config /root/Caddyfile.b1_$TS
  install -m 0644 /root/Caddyfile.b1_$TS /etc/caddy/Caddyfile
  systemctl reload caddy
  systemctl is-active caddy
"
echo "  ✓ Caddy aktiv mit B1-Caddyfile"

# ── 7) Rauchtest ────────────────────────────────────────────────────────────
echo "[7/7] Rauchtest"
"$REPO/scripts/verify_b1.sh"

echo "=============================================================="
echo " B1 DEPLOY ABGESCHLOSSEN  –  $TS"
echo " Rollback: siehe B1-Plan §7 (Caddyfile.bak_$TS / landing_backup_$TS.tgz"
echo "           / Images :pre-b1 / DB-Dump aus Phase 2)"
echo "=============================================================="
