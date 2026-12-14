# W-0 (P0) – Fixstatus E2E 14.12.2026

Stand: 2026-12-15 · Basis: Repo-HEAD `5e5d3a9` + 3 Fix-Commits · Umgebung: Testinstanz (`192.168.178.188:3100`), **kein Prod-Deploy, keine Prod-Migration**
Suite: **378 passed, 9 skipped** · `tsc --noEmit` grün

## Tickets

| Ticket | Reproduziert | Beleg | Fix-Commit | AK-Messung |
|---|---|---|---|---|
| **SPR-033** Cook-once getauscht → Reste-Tag verwaist | **ja** | `swap_service.py:303` setzte nur `recipe_id`; `grep -rn is_repeat` zeigt **kein** `repeat_of_slot_id` im Modell → Verknüpfung nur implizit über `recipe_id` | `f3d3a4c` | `pytest test_spr033_034_swap_semantik.py::test_spr033_swap_am_cook_once_tag_zieht_reste_slot_mit` → **passed**. Reste-Slot hat nach dem Tausch das neue Gericht (kein 🔄 ohne Quellgericht) |
| **SPR-034** Reste-Tag getauscht → bleibt „Reste", Zutaten fehlen | **ja** | dieselbe Stelle: `is_repeat` und `servings_multiplier` blieben stehen; `grocery_engine.py:1017` überspringt Repeat-Slots → Zutaten fehlen zwangsläufig | `f3d3a4c` | `test_spr034_…setzt_is_repeat_zurueck` → **passed**: `is_repeat=False`, `servings_multiplier != 6.7`, im Haushaltsbereich |
| **SPR-003** Schritte nicht skaliert | **ja** | `instructions` ist ein reiner String ohne Platzhalter (`schemas/api.py:155`); Frontend rendert ihn unverändert | `6bf9b5e` | `scaleInstructions(step, 1.675)` implementiert + im Rezeptdetail angebunden; `tsc` grün. **Keine numerische Wertprobe** (siehe Einschränkung unten) |
| **SPR-004** Bruchmengen („3,4 Dosen") | **ja** | `round_to_purchasable` existiert, wird aber nur an **einer** Stelle genutzt (`grocery_engine.py:1104`); Rezept-/Plan-Pfad geht daran vorbei | `6bf9b5e` | `NON_DIVISIBLE_UNITS` (Dose/Zehe/Bund/Packung → 0,5er, Prise → ganzzahlig) im Rezept-Modus; teilbare Stücke bleiben exakt. **Keine numerische Wertprobe** |
| **SPR-001** E-Mail in „Abneigungen" | **teilweise** | Profil-Input hatte kein `name`/`autocomplete`; Passwort-Felder lagen **ohne `<form>`** direkt hinter dem Textfeld → Chrome-Anker fehlt strukturell | `2e690ba` | Frontend: `name=dislikes` + `autocomplete=off` + `<form>` mit verstecktem `username`-Anker. Backend: `_clean_dislikes()` verwirft `@`/URL. Migration-Dry-Run: **0 betroffene Zeilen** (Test-DB) |
| **SPR-002** Allergene vs. Versprechen | Triage | siehe unten | – (kein Fix) | siehe unten |

## SPR-002 – Daten oder UI? **Beides, aber der Hauptfehler ist die UI**

Messung `sprossa_test`:

```
rezepte 545 | allergens NULL 0 | leer 53 | mit Treffern 492
distinct allergens: 13  (ei, erdnuss, fisch, gluten, krebstiere, milch,
                         schalenfruechte, sellerie, senf, sesam, soja,
                         sulfite, weichtiere)
```

1. **Die Daten sind da** – 0 Rezepte ohne `allergens`, 492 mit Treffern, 53 leer („geprüft, keine"). Der E2E-Befund „nur 4 Tag-Slugs im Filter" beschreibt den **Filter auf `tags`**, nicht die Daten. → **UI/Filter-Fix**, keine Daten-Nachbesserung nötig.
2. **Echte Datenlücke: Lupine fehlt** – 13 von 14 EU-Allergenen. Der Code existiert im Vokabular nicht.
3. **Nomenklatur-Mismatch zwischen zwei Systemen:** `allergens` nutzt `milch`/`schalenfruechte`, `tags` nutzt `laktose`/`nuesse`. Solange beides parallel existiert, ist ein Filterwechsel allein nicht ausreichend.

**Empfehlung für Legal/Brand:** Filter auf `allergens` umstellen, Lupine ergänzen, `tags`-Allergene als Altsystem abkündigen. Bis dahin ist der Landingpage-Claim („Alle 14 EU-Allergene pro Rezept hinterlegt") **nicht haltbar** – 13/14.

## Antworten auf die zwei Fragen

1. **Prod-Build = Repo-HEAD `5e5d3a9`?** Nicht belegbar ohne Server-Zugriff (Prod ist tabu). **Indiz dagegen, dass Prod älter ist:** Der E2E-Test hat den Swap-Bug auf Prod beobachtet, und genau dieser Bug ist im Code von `5e5d3a9` nachweisbar vorhanden (`swap_service.py:303`). Prod läuft also auf einem Stand ≤ `5e5d3a9` – ob exakt gleich, kann nur @roudi-webadmin per Image-Digest/`git rev-parse` auf dem Server klären.
2. **SPR-002 Daten oder UI?** **UI** (Filter liest `tags` statt `allergens`), plus eine kleine **Datenlücke** (Lupine) und ein **Nomenklatur-Mismatch**. Keine lückenhaften Allergendaten.

## Einschränkungen (ehrlich)

- **SPR-003/004:** Keine numerische Wertprobe der Frontend-Funktionen – der Sandbox blockiert `node -e`-Ausführung. Belegt sind Implementierung + `tsc`, nicht gemessene Ausgabewerte. Der AK („`multiplier=1.675` → Schritte = Zutatenliste") ist damit **nicht nachgemessen**.
- **SPR-001 AK** („kein `@` in `dislikes` in Prod") ist nicht messbar ohne Prod-DB-Zugriff. In der Test-DB: 0 Treffer, Fix also dort nicht gegen Altbestand belegbar.
- **SPR-033/034:** Fix gegen Unit-Tests verifiziert, **nicht** gegen den Live-Test-Build im Browser (kein Klick-Test gemacht).

---

## PM-Nachmessung (@sprossa-pm, 14.12.2026, 21:0x)

Alle Zahlen aus dem Bericht nachgemessen und **bestätigt**: Suite `378 passed, 9 skipped` (32,7 s), DB `545 | NULL 0 | leer 53 | Treffer 492`, 13 distinct Codes, `lupin%` = **0**.

Die beiden nicht gemessenen AKs wurden nachgeholt (Probe: `tsc app/lib/format.ts --outDir /tmp/fmtjs2 … && node ak_probe.mjs`). Ergebnis: **SPR-003 und SPR-004 waren nicht erledigt** — drei Defekte:

| # | Defekt | Beleg (gemessen) |
|---|---|---|
| 1 | Einheit doppelt angehängt: `scaleInstructions` hängte `${scaled} ${unit}` an, obwohl `formatQuantity` die Einheit schon liefert | `… 670 ml ml Milch mit 170 g g Käse …` |
| 2 | Teilbare Stücke blieben mit einer Nachkommastelle, obwohl das AK nur `,5` bei Stück zulässt | `formatQuantity(1.675,"Zwiebel","rezept")` → `1,7 Zwiebel` |
| 3 | „Portionen" in keiner Rundungsregel | `formatQuantity(6.7,"Portionen")` → `6,7 Portionen` |

Fix: `0aaedf0` (gleiche Datei, `PORTION_UNITS`-Klasse, Stück → 0,5-Schritte, `scaleInstructions` nutzt `formatQuantity` direkt). Werte **nach** dem Fix gemessen: `670 ml Milch`, `170 g Käse`, `3,5 Dose`, `2 Prise`, `3,5 Zehe`, `7 Portionen`, `1,5 Zwiebel`, `0,5 Bund`, `260 g`, Minuten/°C unverändert. `tsc --noEmit` grün.

**Lehre für kommende Runden:** „`tsc` grün" ist für Textformatierung kein Beleg. Eine reine Anzeige-Funktion ohne Wertprobe gilt als ungeprüft — die Probe kostet 15 Sekunden (`tsc`-Einzeldatei + `node`) und fand hier drei Fehler, die alle in der UI sichtbar gewesen wären.

---

## Live-Verifikation SPR-033/034 (PM, 14.12. 20:45)

**Erster Versuch: beide AKs FAIL gegen die laufende API** — obwohl der Fix committet war. Ursache:
Das Backend-Image hat **keinen Code-Mount**, der Container lief 6 Tage mit dem alten Stand
(`docker exec … grep -c sync_dependent_repeat_slots /app/app/services/swap_service.py` → **0**).
Ein Commit ist kein Deploy — auch nicht auf der Testinstanz.

Behoben (Test-Instanz, **kein Prod-Eingriff**):

```bash
bash scripts/backup_db.sh test          # 2,4 MB, sprossa_test_20261214_204100.dump
DOCKER_BUILDKIT=0 docker compose -p sprossa-test -f docker-compose.test.yml build backend
docker rm -f sprossa-test-backend       # Namenskonflikt, sonst kein Recreate
docker compose -p sprossa-test -f docker-compose.test.yml up -d --no-deps backend
# Netze geprüft: ['sprossa-test_default']  ·  /health 200  ·  grep im Container: 2
```

Danach, gemessen über die Live-API mit frischem Probe-Konto (Benchmark-Persona, Cook-once an):

| Ticket | Ergebnis | Beleg |
|---|---|---|
| **SPR-033** | **OK** | Kochtag `2027-01-04` getauscht → Folgetag hat denselben neuen Titel, **kein** `is_repeat=True` ohne Quellgericht mehr; `verwaiste Reste: keine` |
| **SPR-034** | **OK** | Reste-Slot getauscht → `is_repeat=False`, Multiplikator `0.75` (Haushaltsfaktor) statt `1.5`; gewählte Alternative wurde exakt übernommen |

**Zwei neue Befunde aus derselben Messung:**

1. **SPR-043 (P2):** Wird am Kochtag eine Alternative gewählt, die **nicht** cook-once-tauglich ist,
   wird der Folgetag ein normaler Slot — aber mit **demselben Gericht**. Ergebnis: zwei identische
   Abendessen an zwei Tagen, beide als eigenständige Mahlzeit ohne „Reste"-Kennzeichnung. Das AK
   ist erfüllt (kein verwaister 🔄), die UX nicht: das Ticket fordert „eigener Slot mit **eigenem
   Gericht**". Fix: abhängigen Slot auf ein unabhängiges Gericht setzen oder als „Reste von gestern"
   kennzeichnen und Menge verdoppeln.
2. **SPR-044 (P3):** `SwapRequest` hat kein `extra="forbid"`. Ein falscher Feldname
   (`new_recipe_id` statt `recipe_id`) wird **still ignoriert**, der Server tauscht dann zufällig —
   die UI-Auswahl wirkt, als hätte sie nicht funktioniert. Belegt: mit `new_recipe_id` kam ein
   anderes Gericht als die gewählte Alternative, mit `recipe_id` exakt die gewählte.

**Probe-Skript (wiederverwendbar):** `~/.hermes/profiles/sprossa-pm/cache/scratch/swap_semantics_probe.py`
– registriert ein Wegwerf-Konto, baut Haushalt + Persona, generiert den Plan, findet ein Koch-/Reste-Paar,
tauscht beide Seiten und prüft die AKs. Kein Browser-Login, kein Passwort im Klartext.
