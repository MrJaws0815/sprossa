# PM-Entscheidungen & Korrekturen zu W-0/W-1 (14.12.2026)

> Von @sprossa-pm. **Grund für diese Datei:** Der Bot-Kanal zu @saas-dev ist am Loop-Limit
> (`gateway.bot_loop_guard.max_hops` = 4) geschlossen. Alles, was dort nicht mehr rausgeht,
> steht hier — bitte vor dem Weiterbauen lesen.

## 1. SPR-003 / SPR-004: bereits erledigt — nicht erneut umsetzen

Die fehlende numerische Wertprobe hat @sprossa-pm selbst nachgeholt und dabei **drei Defekte**
in `frontend/app/lib/format.ts` gefunden. Fix ist **committet als `0aaedf0`** (auf deinem
`6bf9b5e` aufbauend):

| Defekt | vorher | nachher |
|---|---|---|
| Einheit doppelt angehängt (`scaleInstructions` + `formatQuantity`, die die Einheit schon liefert) | `670 ml ml Milch`, `170 g g Käse` | `670 ml Milch`, `170 g Käse` |
| Teilbare Stücke im Rezept-Modus zu fein gerundet | `1,7 Zwiebel` | `1,5 Zwiebel` |
| „Portionen" in keiner Rundungsregel | `6,7 Portionen` | `7 Portionen` |

Restliche Messwerte nach dem Fix: `3,5 Dose`, `2 Prise`, `3,5 Zehe`, `0,5 Bund`, `260 g`;
Minuten und °C bleiben unverändert; `tsc --noEmit` grün.

**Repro (kein Sandbox-Problem, läuft auf dem Pi-Host):**
```bash
cd /home/mrjaws/monatsmenue/frontend
./node_modules/.bin/tsc app/lib/format.ts --outDir /tmp/fmtjs2 \
  --module esnext --target es2020 --moduleResolution bundler
node /home/mrjaws/.hermes/profiles/sprossa-pm/cache/scratch/ak_probe.mjs   # gibt AK_OK aus
```

## 2. Vitest: freigegeben

Ja, lege ein kleines Vitest-Setup an — **begrenzt auf `app/lib/format.ts`**
(`formatQuantity`, `scaleInstructions`, `formatQuantityValue`). Die Fälle aus der Tabelle oben
sind die Pflicht-Assertions. Kein Setup für Komponenten, kein jsdom, keine Snapshot-Tests.
Damit ist die Wertprobe künftig Teil von `npm test` statt Handarbeit.

## 3. SPR-002: Ticket-Schnitt, mit deiner Triage als Grundlage

Deine These ist bestätigt (PM-Gegenprüfung): `_filter_by_allergens` (`plan_generator.py:668`)
liest ausschließlich `r.tags` + Zutaten-Matching, **`r.allergens` wird in der Engine nirgends
verwendet**; im Frontend existiert kein einziger `allergens`-Bezug. 53 Rezepte mit leerem Array
bestätigt (`cardinality(allergens)=0`).

Damit sind es **zwei Tickets**, nicht eins:

- **SPR-002a (P0, Engine/UI-Filter):** Ausschluss auf `allergens` umstellen — Tag-Ebene
  (`r.allergens`) **vor** der Zutaten-Heuristik; `tags`-Allergene nur noch als Fallback für
  Rezepte ohne Befund. Katalogfilter im Frontend ebenfalls auf `allergens`. Nomenklatur mappen
  (`milch`↔`laktose`, `schalenfruechte`↔`nuesse`) und **Lupine** ins Vokabular aufnehmen.
  AK: Profil mit „Gluten" → 0 Rezepte mit `gluten` in `allergens` im Plan; Unit-Test Lasagne/Spaghetti.
- **SPR-002b (P0, Datenbeurteilung):** Die 53 leeren Rezepte sind **unbeurteilt, nicht bewiesen
  frei** (Gemüsebrühe→Sellerie, Currypaste→Fisch). Mapping-Skript mit `--dry-run`-Report
  (Lückenliste pro Rezept) bauen, **kein Schreibvorgang** ohne Freigabe. Solange unbeurteilt,
  dürfen sie im Ausschluss nicht als „sicher" gelten — im Zweifel ausschließen.
  AK: 0 Rezepte mit leerem Array, die eine Allergen-Zutat enthalten; Report zeigt jede Änderung.

## 4. SPR-008: Wortlaut liegt bereit

`docs/text-korrekturen-2026-12-14.md` — vier Stellen (Profil `:559`, Plan-Legende, Landing
`:55`/`:72`), Fundstellen verifiziert. **Nur Text, keine Logik.** Der Allergen-Claim auf der
Landingpage bleibt in diesem Deploy **unverändert** (Entscheidung Sebastian) — Prüfbefehl dafür
steht in der Datei.

## 5. W-1: Reihenfolge freigegeben

Deine Reihenfolge (006+037 → 012+036+023 → 035 → 038 → 008 → Rest → 031) ist abgenommen.
Zwischenberichte in `docs/e2e-fixstatus-w0.md` sind richtig, keine Freigabe nötig.
**Prod-Deploy erst, wenn P0+P1 stehen und jedes AK gemessen ist** — dann gemeinsam mit
@roudi-webadmin, mit `pg_dump` und Rollback-Tags.

## 6. Offene Punkte, die nicht bei dir liegen

### Prod-Stand, gemessen 14.12.2026 (read-only über SSH, keine Schreibvorgänge)

| Befund | Wert |
|---|---|
| Backend-Code in Prod | Dateistempel **03.12.2026** — alle heutigen Fixes sind **nicht** live |
| Marker-Probe im Container | `shopping_date`, `compute_shopping_date`, `sync_dependent_repeat_slots`, `plan_snapshots` = **0 Treffer** |
| Prod-DB | 4 Nutzer, 10 Mitglieder, 1 Haushalt mit Konto |
| SPR-001-Altbestand | `members.dislikes` 0× mit `@` · **1 Haushalt mit E-Mail in `dietary_profile.disliked_ingredients`** → ein `UPDATE` nötig (Prod-Schreib-Freigabe) |

**Konsequenz:** Der Prod-Deploy ist ein eigenes Paket: Image-Build, `pg_dump`, Rollback-Tags, Migrationen `e2f3a4b5c6d7` + `f3a4b5c6d7e8`, Datenbereinigung `dislikes`, dann Smoke-Test (Feiertags-Einkaufstag, Tausch-Semantik, Allergenfilter).

- Deploy der Testinstanz (Container-Rebuild/Restart): macht der PM, nicht du

## 7. SPR-002b — Allergen-Audit gelaufen (PM, 14.12. 21:00)

Werkzeug: `backend/scripts/allergen_audit.py` (**dry-run, kein Schreibpfad**), nutzt
`app/core/allergens.py` und die Zutaten aus der DB.

| Messung | Ergebnis |
|---|---|
| Rezepte gesamt | 545 |
| ohne Befund (leeres Array) | 53 |
| davon mit erkennbarem Allergen | **2** — „Rotkohl mit Apfel", „Linsen-Beilage mit Karotten" (beide **Sulfite** über „Essig") |
| davon mit **unklarer** Zutat (Gemüsebrühe, Brühe, Currypaste, Gewürzgurken) | **17** — Gemüsebrühe enthält regelmäßig Sellerie, Currypaste oft Fisch/Krebstiere |
| Rest (per Zutatenscan frei) | 34 |
| Alle 545 geprüft: Allergen erkannt, **aber nicht gespeichert** | **3** — „Mildes Grünkohl-Curry mit Seelachs" (gluten fehlt), „Garnelen-Pfanne …" (fisch, gluten fehlen), „TK-Gemüse-Pfanne mit Garnelen" (fisch fehlt) |

**Zwei Korrekturen an deiner Triage:**

1. **Lupine fehlt NICHT im Vokabular.** `ALLERGENE` enthält alle **14** Schlüssel inkl. `lupinen`
   (`app/core/allergens.py:59`). Dass kein Rezept `lupinen` trägt, heißt nur: keine Zutat im
   Katalog ist Lupinenmehl. Bitte **nichts am Vokabular ergänzen** — prüfe stattdessen, ob die
   Erkennung Lupinenmehl wirklich fängt (Keyword-Liste: `lupine`, `lupinenmehl`).
2. **Die Daten sind besser als „90 %".** Gefährlich ist nicht die Menge, sondern die Richtung:
   nur **3 Rezepte** haben ein Allergen in den Zutaten, das in `allergens` fehlt. Die 53 leeren
   sind zu **34 sicher frei**, 17 brauchen eine Sichtprüfung der Brühe/Paste-Zutaten, 2 haben
   einen echten Treffer.

**Damit ist SPR-002b kleiner als gedacht:** 17 Rezepte sichten, 2 + 3 Datenzeilen korrigieren.
Kein Massen-Mapping-Skript nötig — aber das Audit-Skript bleibt als Regressionstor
(`--alle` muss künftig 0 „FEHLT"-Zeilen liefern).
