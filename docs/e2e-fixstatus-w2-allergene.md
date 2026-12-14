# W-2 – SPR-002a: Allergen-Ausschluss auf `allergens` umgestellt

Stand: 2026-12-14 · Fix-Commit **`9fe5d13`** · Test-DB `sprossa_test` (545 Rezepte) · pytest-DB `sprossa_pytest`
Kein Container-Rebuild/Restart, kein `seed.py`. `backend/app/schemas/api.py`, `frontend/app/dashboard/**`, `swap_service.py`, `grocery_engine.py` und `data/pin_queue.json` wurden nicht angefasst.

## Befund vor dem Fix

`backend/app/services/plan_generator.py:668` (`_filter_by_allergens`) las **nur** `r.tags` plus die
Zutaten-Heuristik. Das kanonische Feld `Recipe.allergens` (F-06, 14 EU-Allergene) wurde von der
Plan-Engine an keiner Stelle benutzt — der Filter war blind für Rezepte, deren Allergen nur im
strukturierten Feld stand.

Reproduktion im Katalog: „Spätzle-Pfanne mit Käse und Röstzwiebeln“ (`tags` ohne Allergen-Tag,
`allergens=["gluten","milch","ei"]`) überlebte einen Gluten-Ausschluss.

## Messung (Test-DB `sprossa_test`, 545 Rezepte)

Gemessen mit der jeweils echten Filterfunktion gegen alle 545 Katalog-Rezepte inkl. Zutaten-Index
(`_filter_by_allergens(recipes, [<allergen>], …)`), „durchgerutscht“ = überlebt den Ausschluss,
obwohl das Allergen in `allergens` steht.

| Allergen | vorher durchgelassen | vorher durchgerutscht | nachher durchgelassen | nachher durchgerutscht |
|---|---:|---:|---:|---:|
| **gluten** | **183** | **1** (Spätzle-Pfanne) | 182 | **0** |
| ei | 302 | 10 | 292 | 0 |
| sellerie | 527 | 6 | 521 | 0 |
| senf | 512 | 2 | 510 | 0 |
| krebstiere / fisch / erdnuss / soja / milch / schalenfruechte / sesam / sulfite / lupinen / weichtiere | … | 0 | … | 0 |
| **Summe** | | **19** | | **0** |

Gluten im Katalog: **349** Rezepte tragen `gluten` in `allergens`. Vorher ließ der Filter **183**
Rezepte durch, davon **1** mit `gluten` im strukturierten Feld. Nachher: **182** durchgelassen,
**0** mit `gluten` in `allergens`.

Nomenklatur (Alt-Eingaben, gemessen): `milch` ≡ `laktose` (beide 207 durchgelassen),
`schalenfruechte` ≡ `nuesse` (beide 510). `lupinen` bleibt im Vokabular
(`backend/app/core/allergens.py:59`), hat aber weiterhin 0 Katalog-Treffer (keine Lupinen-Zutat im
Katalog) — kein Filterfehler, reine Datenlage.

## Fix

`backend/app/services/plan_generator.py`
- **1. Stufe:** `_recipe_allergen_keys()` liest `r.allergens`, Schlüssel über
  `app/core/allergens.kanonisch()`. `_build_allergen_keys()` baut die Profil-Seite ebenso kanonisch —
  damit treffen `laktose`↔`milch` und `nuesse`↔`schalenfruechte` in **beide** Richtungen.
- **2. Stufe:** `TAG_HINWEISE` nur noch **Fallback für Rezepte ohne Befund** (leeres/fehlendes
  `allergens` + kein Allergen-Tag → `None` = unbekannt). Ein leeres Array gilt ausdrücklich **nicht**
  als Freigabe.
- **3. Stufe:** Zutaten-Heuristik unverändert als Sicherheitsnetz für alle Rezepte.

`frontend/lib/recipe-filter.ts`
- Der Katalogfilter verglich `ohne` schon gegen `r.allergens`, aber mit exaktem Slug-Vergleich. Neu:
  `kanonischesAllergen()` löst Alt-Schreibweisen (`laktose`, `nuesse`, `eier`, `garnelen`, …) und
  Umlaute auf; `ohne`-Filter matcht kanonisch auf beiden Seiten.

## Tests

- Neu: `backend/tests/test_spr002a_allergen_ausschluss.py` — **12 Tests** (Nomenklatur beide
  Richtungen, allergens-vor-Tags-Reihenfolge, leeres Array ≠ sicher, Gluten-Plan mit
  Lasagne/Spaghetti, Negativprobe „Genussmittel“ kein Nuss-Treffer).
- `flock /tmp/sprossa-pytest.lock ../venv/bin/python -m pytest -q` →
  **460 passed, 9 skipped, 2 failed** in 74 s.
  Die 2 Fehler liegen in `tests/test_spr006_einkaufsdatum.py` (`2026-12-26` erwartet, `2026-12-24`
  geliefert — Feiertagsverschiebung im Einkaufsdatum-Strang SPR-006). Sie berühren keinen
  Allergen-Pfad; `_filter_by_allergens` und `recipe-filter.ts` sind daran unbeteiligt.
- Nur die beiden Allergen-Testdateien: **26 passed**.
- Frontend: `./node_modules/.bin/tsc -p tsconfig.json --noEmit` → **grün** (leere Ausgabe).
  Modulprobe des echten `filtereRezepte` (Node 22, type-stripping): `ohne gluten` → Lasagne und
  Nudelsalat raus, `ohne laktose`/`ohne milch` → Lasagne raus, `ohne nuesse`/`ohne Nüsse` → kein
  Fehltreffer; `kanonischesAllergen("Laktose") = "milch"`,
  `kanonischesAllergen("schalenfrüchte") = "schalenfruechte"`.

## Übergabepunkte (nicht angefasst)

1. **`frontend/app/dashboard/recipes/page.tsx`** (paralleler Frontend-Strang): Die Seite reicht
   `recipes` unverändert an `filtereRezepte` durch und holt die Allergen-Slugs aus
   `GET /meta/vocabulary` (kanonisch: `milch`, `schalenfruechte`, …). Das funktioniert nur, solange
   das Listen-Mapping `allergens` aus `RecipeOut` weiterreicht — `GET /recipes` liefert es
   (`backend/app/routes/family.py:351`). Wenn dort ein eigenes Mapping eingeführt wird, `allergens`
   mitnehmen.
2. **`backend/app/services/swap_service.py`** ruft `_filter_by_allergens` an zwei Stellen auf
   (`:207`, `:318`) und erbt die neue Logik automatisch — bewusst nicht editiert.
3. **Landingpage-Text** bleibt unverändert (Entscheidung des Users), bis die Datenlage das
   Versprechen „alle 14 EU-Allergene pro Rezept“ wirklich deckt: 53 Rezepte haben ein leeres
   `allergens`-Array; sie werden jetzt nicht mehr als sicher behandelt, sind aber auch nicht befundet.
