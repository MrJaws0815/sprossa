#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
# SPROSSA – B1 Phase 3: Produktions-DB auf Test-Schema + 477-Rezepte-Katalog
#
# ENTWURF – NICHT AUSGEFÜHRT. Ausführung nur mit explizitem GO:
#     B1_GO=1 ./scripts/b1_db_migrate.sh
#
# Weg A (siehe Sprossa - B1 App-Deploy Produktion (Ablaufplan) §6):
#   Prod hat keine alembic_version-Tabelle, ein `alembic upgrade head` würde
#   fehlschlagen. Deshalb: Schema aus dem Testsystem einspielen, Rezeptkatalog
#   übernehmen, Waitlist + Pageviews der Produktion zurückspielen.
#
# WAS VERLOREN GEHT (so entschieden, D2):
#   - die 2 Prod-Testkonten (demo@sprossa.de, seb.westhoff@gmail.com)
#   - deren Haushalte/Mitglieder (2 Haushalte, 7 Mitglieder)
#   - 28 alte Rezepte + 110 alte Zutaten (werden durch 477/937 ersetzt)
#
# WAS ERHALTEN BLEIBT:
#   - waitlist (2 Einträge, 1 bestätigt)
#   - pageview (37 Zeilen)
#
# ROLLBACK: backups/sprossa_<TS>.dump (Phase 2) zurückspielen, siehe §7.
# ─────────────────────────────────────────────────────────────────────────────
set -euo pipefail

HOST="${SPROSSA_PROD_HOST:-root@2.31.17.36}"
DEST="/opt/sprossa"
BACKUP_DIR="/home/mrjaws/monatsmenue/backups"
TS=$(date +%Y%m%d_%H%M%S)
SSH="ssh -o BatchMode=yes"

abort() { echo "ABBRUCH: $*" >&2; exit 1; }

# ── Gate ────────────────────────────────────────────────────────────────────
if [ "${B1_GO:-0}" != "1" ]; then
  cat >&2 <<'EOF'
ABBRUCH: B1_GO ist nicht gesetzt.

Phase 3 löscht die Produktionsdatenbank und baut sie neu auf.
Ausführung nur nach ausdrücklicher Freigabe:

    B1_GO=1 ./scripts/b1_db_migrate.sh
EOF
  exit 1
fi

echo "[0/7] Preflight"

# 0a) Frisches Prod-Backup vorhanden und lesbar?
LATEST_DUMP=$(ls -1t "$BACKUP_DIR"/sprossa_*.dump 2>/dev/null | head -1 || true)
[ -n "$LATEST_DUMP" ] || abort "Kein Prod-Dump in $BACKUP_DIR – erst ./scripts/backup_db.sh prod"
AGE_MIN=$(( ( $(date +%s) - $(stat -c %Y "$LATEST_DUMP") ) / 60 ))
[ "$AGE_MIN" -le 120 ] || abort "Letztes Prod-Backup ist $AGE_MIN Minuten alt (Grenze 120). Erst neu ziehen."
${SSH} "$HOST" "docker exec -i sprossa-db-1 pg_restore --list" < "$LATEST_DUMP" >/dev/null 2>&1 \
  || abort "Prod-Backup $LATEST_DUMP ist nicht lesbar (pg_restore --list fehlgeschlagen)"
echo "  ✓ Backup: $(basename "$LATEST_DUMP") (${AGE_MIN} min alt, lesbar)"

# 0b) Testsystem muss den erwarteten Katalog haben
TEST_RECIPES=$(docker exec sprossa-test-db psql -U sprossa -d sprossa_test -tAc "select count(*) from recipes")
[ "$TEST_RECIPES" -ge 400 ] || abort "Testsystem hat nur $TEST_RECIPES Rezepte – falscher Stand?"
echo "  ✓ Testkatalog: $TEST_RECIPES Rezepte"

# 0c) Ausgangszahlen der Prod festhalten (für die Prüfung in [6/7])
PROD_WAITLIST=$(${SSH} "$HOST" "docker exec sprossa-db-1 psql -U sprossa -d sprossa -tAc 'select count(*) from waitlist'" | tr -d '[:space:]')
PROD_PAGEVIEW=$(${SSH} "$HOST" "docker exec sprossa-db-1 psql -U sprossa -d sprossa -tAc 'select count(*) from pageview'" | tr -d '[:space:]')
echo "  ✓ Prod-Ausgangslage: waitlist=$PROD_WAITLIST, pageview=$PROD_PAGEVIEW"

# ── 1) Exporte bauen ────────────────────────────────────────────────────────
echo "[1/7] Exporte vorbereiten"
docker exec sprossa-test-db pg_dump -U sprossa -d sprossa_test -Fc --schema-only \
  -T recipe_ingredients_backup_units -T recipes_instructions_backup > /tmp/b1_schema.dump
docker exec sprossa-test-db pg_dump -U sprossa -d sprossa_test -Fc --data-only \
  -t recipes -t ingredients -t recipe_ingredients > /tmp/b1_catalog.dump
ls -lh /tmp/b1_schema.dump /tmp/b1_catalog.dump
echo "  ✓ Schema + Katalog exportiert"

# ── 2) Prod-Restdaten sichern ───────────────────────────────────────────────
echo "[2/7] Waitlist + Pageviews der Produktion sichern"
${SSH} "$HOST" "docker exec sprossa-db-1 pg_dump -U sprossa -d sprossa -Fc --data-only -t waitlist -t pageview > /root/b1_keep.dump && ls -lh /root/b1_keep.dump"

# ── 3) Upload ───────────────────────────────────────────────────────────────
echo "[3/7] Exporte auf den Server übertragen"
scp -q /tmp/b1_schema.dump /tmp/b1_catalog.dump "$HOST:/root/"
echo "  ✓ übertragen"

# ── 4) App stoppen (kein DB-Zugriff während des Umbaus) ─────────────────────
echo "[4/7] Backend + Frontend stoppen"
${SSH} "$HOST" "cd $DEST && docker compose stop backend frontend"

# ── 5) Datenbank neu aufbauen ───────────────────────────────────────────────
echo "[5/7] Datenbank neu aufbauen"
${SSH} "$HOST" "docker exec sprossa-db-1 psql -U sprossa -d postgres -c 'DROP DATABASE sprossa WITH (FORCE);'"
${SSH} "$HOST" "docker exec sprossa-db-1 psql -U sprossa -d postgres -c 'CREATE DATABASE sprossa OWNER sprossa;'"
${SSH} "$HOST" "docker exec -i sprossa-db-1 pg_restore -U sprossa -d sprossa --no-owner < /root/b1_schema.dump"
${SSH} "$HOST" "docker exec -i sprossa-db-1 pg_restore -U sprossa -d sprossa --no-owner --data-only < /root/b1_catalog.dump"
${SSH} "$HOST" "docker exec -i sprossa-db-1 pg_restore -U sprossa -d sprossa --no-owner --data-only < /root/b1_keep.dump"
echo "  ✓ wiederhergestellt"

# ── 6) Prüfung ──────────────────────────────────────────────────────────────
echo "[6/7] Prüfung"
q() { ${SSH} "$HOST" "docker exec sprossa-db-1 psql -U sprossa -d sprossa -tAc \"$1\"" | tr -d '[:space:]'; }

NEW_RECIPES=$(q "select count(*) from recipes")
NEW_INGR=$(q "select count(*) from ingredients")
NEW_USERS=$(q "select count(*) from users")
NEW_WAIT=$(q "select count(*) from waitlist")
NEW_PV=$(q "select count(*) from pageview")
PLACEHOLDER=$(q "select count(*) from recipes where lower(title) ~ '^(testrezept|rezept [a-f]\$|einziges rezept|test recipe)'")
HAS_ROLE=$(q "select count(*) from information_schema.columns where table_name='recipes' and column_name='recipe_role'")

echo "  recipes=$NEW_RECIPES (erwartet: Testwert)   ingredients=$NEW_INGR"
echo "  users=$NEW_USERS (erwartet 0)              placeholder=$PLACEHOLDER (erwartet 0)"
echo "  waitlist=$NEW_WAIT (erwartet $PROD_WAITLIST)  pageview=$NEW_PV (erwartet $PROD_PAGEVIEW)"
echo "  recipes.recipe_role vorhanden: $HAS_ROLE (erwartet 1)"

[ "$NEW_USERS" = "0" ] || abort "users ist nicht leer ($NEW_USERS) – es wurden Konten übernommen"
[ "$NEW_WAIT" = "$PROD_WAITLIST" ] || abort "waitlist $NEW_WAIT != $PROD_WAITLIST – Datenverlust!"
[ "$PLACEHOLDER" = "0" ] || abort "Platzhalter-Rezepte im Katalog ($PLACEHOLDER)"
[ "$HAS_ROLE" = "1" ] || abort "recipes.recipe_role fehlt – Schema-Import unvollständig"

# ── 7) Alembic-Historie setzen ──────────────────────────────────────────────
echo "[7/7] alembic_version auf head setzen (sonst ist die DB für Migrationen blind)"
${SSH} "$HOST" "cd $DEST && docker compose up -d backend >/dev/null && sleep 6 && docker exec \$(docker ps -qf name=backend) alembic stamp head"
STAMPED=$(q "select version_num from alembic_version")
[ -n "$STAMPED" ] || abort "alembic_version ist leer"
echo "  ✓ alembic_version=$STAMPED"

echo
echo "FERTIG. Nächster Schritt: deploy_b1.sh (B1_GO=1), dann verify_b1.sh."
echo "Rollback bei Problemen: $LATEST_DUMP zurückspielen (Ablaufplan §7)."
