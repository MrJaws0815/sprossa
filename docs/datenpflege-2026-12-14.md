# Datenpflege 14.12.2026 — was angewendet wurde und was nicht

Freigabe: Sebastian, 14.12.2026 („alle Freigaben erteilt"). Alle Änderungen auf der
**Testinstanz** (`sprossa_test`), Produktion unberührt.
Backups vor jeder Schreibaktion: `backups/sprossa_test_20261214_220940.dump` (vorher),
`sprossa_test_20261214_221037.dump` (vor dem Merge). Wiederherstellung:
`docker exec -i sprossa-test-db pg_restore -U sprossa -d sprossa_test --clean --if-exists < <dump>`.

## 1. Tag „schnell" nur noch ≤ 30 Min — ANGEWENDET

Regel aus dem E2E-Bericht (SPR-021): „schnell" verspricht höchstens 30 Minuten.
Ist-Zustand: 109 Rezepte mit dem Tag lagen darüber (bis 65 Min, Schnitt 30,4).

```sql
UPDATE recipes SET tags = array_remove(tags, 'schnell')
WHERE 'schnell' = ANY(tags)
  AND COALESCE(prep_time_minutes,0) + COALESCE(cook_time_minutes,0) > 30;
```

| | vorher | nachher |
|---|---|---|
| Rezepte mit „schnell" | 274 | **163** |
| davon > 30 Min (Verstöße) | 109 | **0** |

Zusätzlich in den **Seed-Quelldateien** bereinigt (26 Rezepte, beide `seed_data/`-Verzeichnisse),
damit ein späterer Seed die Regel nicht zurückholt. Skript: `scripts/cleanup_schnell_tag.py`
(`--apply` schreibt, ohne Flag nur Zählung). JSON nach der Änderung geparst und gezählt
(28 + 286 Rezepte je Verzeichnis).

**Rest-Hinweis:** 83 der bereinigten Rezepte existieren nur in der DB, nicht in den
Seed-Dateien — bei einem `seed.py`-Lauf wären sie ohnehin weg (seed.py ist destruktiv).

## 2. Rezept-Dubletten — ANGEWENDET (nur exakte Titel-Dubletten)

Von den 108 Kandidaten-Paaren aus dem Audit sind nur **3 Gruppen** echte Dubletten
(identischer normalisierter Titel); der Rest sind legitime Varianten und wurde **nicht**
angefasst.

Regel: Keeper = die Version mit Bild, längerer Anleitung und mehr Zutaten (Inhalt bleibt
vollständig erhalten). Slots werden auf den Keeper umgehängt, dann wird die schwächere
Version samt Zutaten gelöscht.

| Keeper | gelöscht | umgehängte Slots |
|---|---|---|
| Hähnchen Teriyaki mit Brokkoli und Reis | „Hähnchen Teriyaki mit Reis und Brokkoli", „Teriyaki-Hähnchen mit Reis und Brokkoli" | 12 + 14 |
| Gebratener Reis mit Gemüse und Ei | „Gebratener Reis mit Ei und Gemüse" | 18 |
| Gebratene Nudeln mit Tofu und Gemüse | „Gebratene Nudeln mit Gemüse und Tofu" | 0 |

| | vorher | nachher |
|---|---|---|
| Rezepte | 545 | **541** |
| meal_slots | 10.920 | **10.920** (unverändert) |
| verwaiste Slots | 0 | **0** |
| verwaiste recipe_ingredients | 0 | **0** |

Skript: `scripts/merge_recipe_duplicates.py` (`--apply` schreibt, ohne Flag Dry-Run mit Plan).

## 3. Gesamtzeiten der 53 Rezepte — BEWUSST NICHT ANGEWENDET

Die Messung zeigt, dass sich die Zeiten **nicht maschinell** korrigieren lassen:

| Rezept | angegeben | Summe der Schritt-Timer | Ursache |
|---|---|---|---|
| Krautwickel mit Speck und Kartoffelpüree | 105 Min | 267 Min | zwei Komponenten garen **parallel** (60 + 60 Min) |
| Melanzane alla Parmigiana | 70 Min | 215 Min | mehrere Ofen- und Topfphasen überlappen |
| Focaccia mit Rosmarin | 50 Min | 185 Min | Geh- und Backzeiten doppelt gezählt |

Ein Summen-Fix würde die angegebenen Zeiten künstlich **verdoppeln bis verdreifachen**.
Sauber wäre ein Parser, der Parallel-Hinweise („währenddessen", „gleichzeitig", „in der
Zwischenzeit") erkennt und nur sequenzielle Timer addiert — oder ein redaktioneller Durchgang.
Bis dahin bleiben die Zeiten wie sie sind; die Liste steht in
`docs/rezept-datenqualitaet-audit-2026-12-14.md`.

## 4. Was noch offen ist

- **17 Rezepte** mit leerem `allergens`-Array und unklarer Zutat (Gemüsebrühe, Currypaste) — Sichtprüfung.
- **3 Rezepte** mit erkanntem, aber nicht gespeichertem Allergen (gluten/fisch) — Datenzeilen korrigieren.
- Die 105 übrigen Dubletten-*Kandidaten* sind Varianten; eine Entscheidung „zusammenführen oder
  differenzieren" braucht eine inhaltliche Durchsicht, keine Migration.
