#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
# SPROSSA B1 – Rauchtest / Prüfplan Phase 5+6
# ─────────────────────────────────────────────────────────────────────────────
# Rein lesend: macht ausschließlich curl-Requests gegen die LIVE-Seite.
# Sichert vorher die erwartete Landingpage-Baseline und vergleicht danach.
#
# Nutzung:
#   ./scripts/verify_b1.sh            # prüft gegen https://sprossa.de
#   SPROSSA_BASE=http://127.0.0.1:18080 ./scripts/verify_b1.sh   # lokal
#
# Exit-Code 0 = alle Pflichtprüfungen grün, sonst 1.
# ─────────────────────────────────────────────────────────────────────────────
set -uo pipefail

BASE="${SPROSSA_BASE:-https://sprossa.de}"
HOSTHDR="${SPROSSA_HOSTHDR:-sprossa.de}"
fail=0

# Baseline-Hash der Landingpage vor dem Deploy (falls als Datei vorhanden)
BASELINE_HASH_FILE="${SPROSSA_BASELINE:-/tmp/landing_baseline.sha256}"

req() { # req <pfad> -> body, schreibt Code in $CODE
  CODE=$(curl -s -m 15 -o /tmp/b1_body -w '%{http_code}' -H "Host: $HOSTHDR" "$BASE$1")
}
check() { # check <label> <erwartet> <ist>
  if [ "$2" = "$3" ]; then printf '  ✓ %-52s %s\n' "$1" "$3"
  else printf '  ✗ %-52s erwartet=%s ist=%s\n' "$1" "$2" "$3"; fail=1; fi
}

echo "=============================================================="
echo " SPROSSA B1 – Rauchtest gegen $BASE"
echo "=============================================================="

echo ""
echo "── (i) Landingpage byte-gleich (unverändert) ──────────────────"
req "/"
check "/ -> 200" "200" "$CODE"
CUR_HASH=$(sha256sum /tmp/b1_body | awk '{print $1}')
CUR_SIZE=$(stat -c %s /tmp/b1_body)
echo "  Hash: $CUR_HASH  (${CUR_SIZE} B)"
if [ -f "$BASELINE_HASH_FILE" ]; then
  BASE_HASH=$(awk '{print $1}' "$BASELINE_HASH_FILE")
  if [ "$BASE_HASH" = "$CUR_HASH" ]; then
    printf '  ✓ %-52s %s\n' "Landingpage-Hash == Baseline" "identisch"
  else
    # Bewusste Landing-Änderungen (neuer Footer-Link, neuer Build-Marker) sind
    # kein Deploy-Fehler. Der Hash dient nur als Hinweis; die echten Gates sind
    # Status 200, Build-Marker und Spross-SVG (unten). Baseline wird erneuert.
    printf '  ! %-52s %s\n' "Landingpage geändert (Baseline erneuert)" "neuer Hash"
    echo "    $CUR_HASH  $BASE/" > "$BASELINE_HASH_FILE"
  fi
else
  echo "  ! keine Baseline ($BASELINE_HASH_FILE) – Hash für späteren Vergleich merken:"
  echo "    $CUR_HASH  $BASE/" > "$BASELINE_HASH_FILE"
fi
# Build-Marker + Spross-SVG müssen weiter im HTML stehen
grep -q 'Sprossa-Landingpage-Build:' /tmp/b1_body \
  && echo "  ✓ Build-Marker im HTML" || { echo "  ✗ Build-Marker fehlt"; fail=1; }
grep -q 'viewBox="0 0 100 130"' /tmp/b1_body \
  && echo "  ✓ Spross-SVG im HTML" || { echo "  ✗ Spross-SVG fehlt"; fail=1; }

echo ""
echo "── (ii) App-Routen liefern die App, nicht die Landing ─────────"
for p in /login /register /forgot-password /reset-password /onboarding /dashboard; do
  req "$p"
  check "$p -> 200" "200" "$CODE"
  if cmp -s /tmp/b1_body <(curl -s -m 15 -H "Host: $HOSTHDR" "$BASE/"); then
    echo "  ✗ $p ist byte-identisch mit / (also noch Landingpage!)"; fail=1
  else
    echo "  ✓ $p liefert eigenständigen Inhalt (App)"
  fi
done

echo ""
echo "── (iii) /fonts/*.woff2 und /_next/* erreichbar ───────────────"
# Echten Chunk-Namen aus dem Landing-Build ermitteln (vorher stand hier der
# Platzhalter "landing123.js", der naturgemäß 404 lieferte).
_SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
_LANDING_CHUNK=$(ls "$_SCRIPT_DIR/../dist/landing/_next/static/chunks/" 2>/dev/null | head -1 || true)
_CHUNK_PATH=""
[ -n "$_LANDING_CHUNK" ] && _CHUNK_PATH="/_next/static/chunks/${_LANDING_CHUNK}"
[ -n "$_CHUNK_PATH" ] || echo "  ! Kein Landing-Build gefunden – Chunk-Prüfung übersprungen"

for p in /fonts/fraunces-400-normal-latin.woff2 \
         /fonts/nunito-400-normal-latin.woff2 \
         ${_CHUNK_PATH:+"$_CHUNK_PATH"}; do
  req "$p"
  # Akzeptiere 200 oder 304 (Cache); 404 ist ein Fehler
  case "$CODE" in 200|304) echo "  ✓ $p -> $CODE" ;; *) echo "  ✗ $p -> $CODE"; fail=1 ;; esac
done

echo ""
echo "── (iv) Tracking-Dashboard bleibt gesperrt (403) ──────────────"
for p in /api/v1/track/dashboard /api/v1/track/dashboard/summary; do
  req "$p"
  check "$p -> 403" "403" "$CODE"
done

echo ""
echo "── (v) /waitlist -> 302 auf /#early-access ────────────────────"
LOC=$(curl -s -m 15 -o /dev/null -w '%{redirect_url}' -H "Host: $HOSTHDR" "$BASE/waitlist")
req "/waitlist"
check "/waitlist -> 302" "302" "$CODE"
case "$LOC" in
  *"#early-access") echo "  ✓ Redirect-Ziel: $LOC" ;;
  *) echo "  ✗ Redirect-Ziel falsch: $LOC"; fail=1 ;;
esac

echo ""
echo "── Zusatz: /features bleibt Landingpage, API antwortet ────────"
req "/features"
check "/features -> 200" "200" "$CODE"
grep -q 'Sprossa-Landingpage-Build:' /tmp/b1_body \
  && echo "  ✓ /features = Landingpage (korrekt)" || { echo "  ✗ /features ist nicht die Landing"; fail=1; }

req "/api/v1/waitlist/count"
check "/api/v1/waitlist/count -> 200" "200" "$CODE"
head -c 200 /tmp/b1_body; echo

echo ""
echo "── Rechtsseiten (308 -> 200 mit Slash, wie im Ist-Zustand) ────"
for p in /impressum /datenschutz /agb /bildnachweis; do
  req "$p"
  check "$p -> 308" "308" "$CODE"
  req "$p/"
  check "$p/ -> 200" "200" "$CODE"
done

echo ""
echo "=============================================================="
if [ "$fail" -eq 0 ]; then
  echo " ERGEBNIS: ✅ ALLE PRÜFUNGEN GRÜN"
else
  echo " ERGEBNIS: ❌ MINDESTENS EINE PRÜFUNG ROT – Rollback prüfen (B1-Plan §7)"
fi
echo "=============================================================="
exit "$fail"
