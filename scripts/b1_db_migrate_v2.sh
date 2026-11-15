#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
# SPROSSA – B1 Phase 3 (v2): Produktions-DB auf Test-Schema + 477er-Katalog
#
# WARUM v2: v1 ist am 15.11. gescheitert, weil `recipes.household_id` NOT NULL
# ist und auf `households` verweist. Die Test-Rezepte hängen an Test-Haushalten,
# die bewusst nicht importiert werden -> FK-Verletzung, Katalog leer.
# v2 legt deshalb einen technischen Katalog-Haushalt an, importiert mit
# deaktivierten Triggern und schreibt danach alle Rezepte auf diesen Haushalt um.
#
# ZUSÄTZLICH: automatischer Rollback bei JEDEM Fehler (trap ERR).
#
# Aufruf:  B1_GO=1 bash scripts/b1_db_migrate_v2.sh
# ─────────────────────────────────────────────────────────────────────────────
set -euo pipefail

HOST="${SPROSSA_PROD_HOST:-root@2.31.17.36}"
DEST="/opt/sprossa"
BACKUP_DIR="/home/mrjaws/monatsmenue/backups"
TS=$(date +%Y%m%d_%H%M%S)
SSH="ssh -o BatchMode=yes"

# Technische IDs (fest, damit der Lauf idempotent ist)
SYS_USER="00000000-0000-4000-8000-000000000001"
SYS_HH="00000000-0000-4000-8000-000000000002"

abort() { echo "ABBRUCH: $*" >&2; exit 1; }

# ── Automatischer Rollback ──────────────────────────────────────────────────
ROLLED_BACK=0
rollback_now() {
  [ "$ROLLED_BACK" = "1" ] && return 0
  ROLLED_BACK=1
  set +e
  echo "!! FEHLER – automatischer Rollback auf den Stand vor Phase 3" >&2
  ${SSH} "$HOST" "docker exec sprossa-db-1 psql -U sprossa -d postgres -c 'DROP DATABASE IF EXISTS sprossa WITH (FORCE);'"
  ${SSH} "$HOST" "docker exec sprossa-db-1 psql -U sprossa -d postgres -c 'CREATE DATABASE sprossa OWNER sprossa;'"
  ${SSH} "$HOST" "docker exec -i sprossa-db-1 pg_restore -U sprossa -d sprossa --no-owner < /root/b1_rollback.dump"
  ${SSH} "$HOST" "cd $DEST && docker compose up -d backend frontend"
  sleep 6
  W=$(${SSH} "$HOST" "docker exec sprossa-db-1 psql -U sprossa -d sprossa -tAc 'select count(*) from waitlist'" | tr -d '[:space:]')
  echo "!! Rollback fertig. waitlist=$W (erwartet $PROD_WAITLIST)" >&2
  exit 1
}
trap rollback_now ERR

[ "${B1_GO:-0}" = "1" ] || abort "B1_GO ist nicht gesetzt. Aufruf: B1_GO=1 bash scripts/b1_db_migrate_v2.sh"

# ── 0) Preflight ────────────────────────────────────────────────────────────
echo "[0/8] Preflight"
LATEST_DUMP=$(ls -1t "$BACKUP_DIR"/sprossa_2*.dump 2>/dev/null | grep -v _test_ | head -1 || true)
[ -n "$LATEST_DUMP" ] || abort "Kein Prod-Dump gefunden"
AGE_MIN=$(( ( $(date +%s) - $(stat -c %Y "$LATEST_DUMP") ) / 60 ))
[ "$AGE_MIN" -le 120 ] || abort "Prod-Backup ist $AGE_MIN Minuten alt (Grenze 120). Erst: bash scripts/backup_db.sh prod"
${SSH} "$HOST" "docker exec -i sprossa-db-1 pg_restore --list" < "$LATEST_DUMP" >/dev/null 2>&1 || abort "Backup nicht lesbar"
echo "  ✓ Backup $(basename "$LATEST_DUMP") (${AGE_MIN} min)"

TEST_RECIPES=$(docker exec sprossa-test-db psql -U sprossa -d sprossa_test -tAc "select count(*) from recipes" | tr -d '[:space:]')
TEST_RI=$(docker exec sprossa-test-db psql -U sprossa -d sprossa_test -tAc "select count(*) from recipe_ingredients" | tr -d '[:space:]')
[ "$TEST_RECIPES" -ge 400 ] || abort "Testkatalog zu klein ($TEST_RECIPES)"
echo "  ✓ Testkatalog: $TEST_RECIPES Rezepte, $TEST_RI Rezept-Zutaten"

PROD_WAITLIST=$(${SSH} "$HOST" "docker exec sprossa-db-1 psql -U sprossa -d sprossa -tAc 'select count(*) from waitlist'" | tr -d '[:space:]')
PROD_PAGEVIEW=$(${SSH} "$HOST" "docker exec sprossa-db-1 psql -U sprossa -d sprossa -tAc 'select count(*) from pageview'" | tr -d '[:space:]')
echo "  ✓ Prod-Ausgangslage: waitlist=$PROD_WAITLIST, pageview=$PROD_PAGEVIEW"

# Rollback-Dump auf den Server legen (Basis für trap)
scp -q "$LATEST_DUMP" "$HOST:/root/b1_rollback.dump"
echo "  ✓ Rollback-Dump auf dem Server"

# ── 1) Exporte ──────────────────────────────────────────────────────────────
echo "[1/8] Exporte bauen"
docker exec sprossa-test-db pg_dump -U sprossa -d sprossa_test -Fc --schema-only \
  -T recipe_ingredients_backup_units -T recipes_instructions_backup > /tmp/b1_schema_v2.dump
docker exec sprossa-test-db pg_dump -U sprossa -d sprossa_test -Fc --data-only \
  -t recipes -t ingredients -t recipe_ingredients > /tmp/b1_catalog_v2.dump
ls -lh /tmp/b1_schema_v2.dump /tmp/b1_catalog_v2.dump

# ── 2) Prod-Restdaten ───────────────────────────────────────────────────────
echo "[2/8] Waitlist + Pageviews sichern"
${SSH} "$HOST" "docker exec sprossa-db-1 pg_dump -U sprossa -d sprossa -Fc --data-only -t waitlist -t pageview > /root/b1_keep.dump"

# ── 3) Upload + App stoppen ─────────────────────────────────────────────────
echo "[3/8] Upload + App stoppen"
scp -q /tmp/b1_schema_v2.dump /tmp/b1_catalog_v2.dump "$HOST:/root/"
${SSH} "$HOST" "cd $DEST && docker compose stop backend frontend"

# ── 4) Schema ───────────────────────────────────────────────────────────────
echo "[4/8] Datenbank neu aufbauen (Schema)"
${SSH} "$HOST" "docker exec sprossa-db-1 psql -U sprossa -d postgres -c 'DROP DATABASE sprossa WITH (FORCE);'"
${SSH} "$HOST" "docker exec sprossa-db-1 psql -U sprossa -d postgres -c 'CREATE DATABASE sprossa OWNER sprossa;'"
${SSH} "$HOST" "docker exec -i sprossa-db-1 pg_restore -U sprossa -d sprossa --no-owner < /root/b1_schema_v2.dump"

# ── 5) Katalog-Haushalt ─────────────────────────────────────────────────────
echo "[5/8] Technischen Katalog-Haushalt anlegen"
${SSH} "$HOST" "docker exec sprossa-db-1 psql -U sprossa -d sprossa -v ON_ERROR_STOP=1 -c \"
INSERT INTO users (id, email, password_hash, display_name, is_active, created_at)
VALUES ('$SYS_USER', 'katalog@sprossa.invalid', 'no-login', 'Sprossa Katalog', false, now())
ON CONFLICT (id) DO NOTHING;
INSERT INTO households (id, name, user_id, dietary_profile, created_at)
VALUES ('$SYS_HH', 'Sprossa Katalog', '$SYS_USER', '{}'::json, now())
ON CONFLICT (id) DO NOTHING;\"" >/dev/null
echo "  ✓ user=$SYS_USER household=$SYS_HH"

# ── 6) Katalog importieren + umschreiben ────────────────────────────────────
echo "[6/8] Katalog importieren (Trigger aus) und auf Katalog-Haushalt umschreiben"
${SSH} "$HOST" "docker exec -i sprossa-db-1 pg_restore -U sprossa -d sprossa --no-owner --data-only --disable-triggers < /root/b1_catalog_v2.dump"
${SSH} "$HOST" "docker exec sprossa-db-1 psql -U sprossa -d sprossa -v ON_ERROR_STOP=1 -c \"
UPDATE recipes SET household_id = '$SYS_HH';
UPDATE recipes r SET leftover_recipe_id = NULL
  WHERE leftover_recipe_id IS NOT NULL
    AND NOT EXISTS (SELECT 1 FROM recipes x WHERE x.id = r.leftover_recipe_id);\""

# ── 7) Waitlist/Pageviews zurück + Prüfung ─────────────────────────────────
echo "[7/8] Prod-Restdaten zurück, Prüfung"
${SSH} "$HOST" "docker exec -i sprossa-db-1 pg_restore -U sprossa -d sprossa --no-owner --data-only < /root/b1_keep.dump"

q() { ${SSH} "$HOST" "docker exec sprossa-db-1 psql -U sprossa -d sprossa -tAc \"$1\"" | tr -d '[:space:]'; }
R=$(q "select count(*) from recipes"); I=$(q "select count(*) from ingredients")
RI=$(q "select count(*) from recipe_ingredients")
ORPHAN=$(q "select count(*) from recipes r where not exists (select 1 from households h where h.id=r.household_id)")
W=$(q "select count(*) from waitlist"); PV=$(q "select count(*) from pageview")
PH=$(q "select count(*) from recipes where lower(title) ~ '^(testrezept|rezept [a-f]\$|einziges rezept|test recipe)'")
SIDE=$(q "select count(*) from recipes where recipe_role not in ('main','side')")
MAINS=$(q "select count(*) from recipes where recipe_role='main'")

echo "  recipes=$R (Test: $TEST_RECIPES) | ingredients=$I | recipe_ingredients=$RI (Test: $TEST_RI)"
echo "  Hauptgerichte=$MAINS | ungültige Rollen=$SIDE | Waisen=$ORPHAN | Platzhalter=$PH"
echo "  waitlist=$W (erwartet $PROD_WAITLIST) | pageview=$PV (erwartet $PROD_PAGEVIEW)"

[ "$R" = "$TEST_RECIPES" ] || abort "Rezeptzahl $R != $TEST_RECIPES"
[ "$RI" = "$TEST_RI" ] || abort "Rezept-Zutaten $RI != $TEST_RI"
[ "$ORPHAN" = "0" ] || abort "$ORPHAN Rezepte ohne gültigen Haushalt"
[ "$PH" = "0" ] || abort "$PH Platzhalter-Rezepte"
[ "$W" = "$PROD_WAITLIST" ] || abort "waitlist $W != $PROD_WAITLIST – Datenverlust"
[ "$PV" = "$PROD_PAGEVIEW" ] || abort "pageview $PV != $PROD_PAGEVIEW"

# ── 8) Alembic ──────────────────────────────────────────────────────────────
# Hinweis: `alembic stamp head` per docker exec scheitert hier, weil das zu
# diesem Zeitpunkt laufende Backend-Image das Alembic-Verzeichnis nicht enthaelt
# (erst Phase 4 baut das neue Image). Deshalb wird die Kopf-Revision direkt
# gesetzt — genau das, was `alembic stamp head` auch tut.
echo "[8/8] alembic_version setzen"
HEAD_REV="c1d2e3f4a5b6"
${SSH} "$HOST" "docker exec sprossa-db-1 psql -U sprossa -d sprossa -v ON_ERROR_STOP=1 -c \"
DELETE FROM alembic_version;
INSERT INTO alembic_version (version_num) VALUES ('$HEAD_REV');\"" >/dev/null
REV=$(q "select version_num from alembic_version")
[ "$REV" = "$HEAD_REV" ] || abort "alembic_version=$REV (erwartet $HEAD_REV)"
echo "  ✓ alembic_version=$REV"

trap - ERR
echo
echo "PHASE 3 OK. Weiter mit: B1_GO=1 bash scripts/deploy_b1.sh"
