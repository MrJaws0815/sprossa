# E2E-Fixstatus Welle 3 – Rezepte (SPR-049 / SPR-046)

Stand: 14.12.2026 · Branch `main`
Test-Instanz: `sprossa-test-backend` (Altzustand, Port 8100), Test-DB `sprossa_test` (541 Rezepte).
Messungen am Fix: lokaler uvicorn auf Port **8110** gegen dieselbe Test-DB
(`backend/.env`, keine Container-Rebuilds/-Restarts, kein `seed.py`).

| Ticket | Commit | Kurz |
|---|---|---|
| SPR-049 | `bec937d` | Detail liefert `allergens` + `allergen_labels` |
| SPR-046 | siehe `git log` | `q`/`tags`/`without_allergens`/`max_time` serverseitig |

---

## SPR-049 – Rezeptdetail zeigt Allergene aus Tags statt aus `allergens`

**Reproduktion (vorher, live :8100, frisch registriertes Konto):**
```
GET /api/v1/recipes/… (Liste)  → allergens: ["ei","gluten","milch",…], allergen_labels: […]
GET /api/v1/recipes/{id}      → allergens: [], allergen_labels: null
```
Konkret „Amerikanischer Kartoffelsalat“ (Liste: 6 Slugs) lieferte im Detail
`allergens: []` / `allergen_labels: null`. Ursache: die Detailroute baute
`RecipeOut(...)` ohne diese beiden Felder; die Pydantic-Defaults griffen.
Das Frontend (`recipes/[id]/page.tsx`) zog die „enthält: …“-Zeile deshalb aus
Tags + Allergen-Vokabular (`LEGACY_ALLERGEN_SLUGS`).

**Fix:**
* `schemas/api.py`: `RecipeOut` additiv auf `list[str]`-Defaults (`[]` statt
  `None`), neuer `RecipeDetailOut(RecipeOut)` – die Detailroute garantiert
  beide Felder.
* `routes/recipes.py` (neu): eigene GET-Routen `/recipes` und `/recipes/{rid}`,
  in `main.py` **vor** dem Family-Router registriert (die Alt-Definitionen in
  `family.py` bleiben unangetastet, greifen aber nicht mehr).
  Detail befüllt `allergens` aus `Recipe.allergens` und `allergen_labels`
  über `services.enrich.allergene_anzeigen` (`core.allergens.anzeige`).
* Frontend-Detailseite: rendert `recipe.allergens`/`recipe.allergen_labels`
  direkt; ohne Feld bleibt die Liste leer (kein Raten aus Tags). Nur wenn
  Labels fehlen, werden die **gelieferten Slugs** übersetzt.

**AK-Messung (live :8110, Fix):**
```
GET /recipes/{Kartoffelsalat}
  allergens       = ["ei","gluten","milch","sellerie","senf","sulfite"]
  allergen_labels = ["Eier","Gluten","Milch","Sellerie","Senf","Sulfite"]
GET /recipes/{Apfel-Rotkohl}   (ohne Befund)
  allergens = []   allergen_labels = []
```
Unit-Tests: `tests/test_recipe_detail_allergens.py` (3 passed).

---

## SPR-046 – Katalogsuche/-filter laufen rein clientseitig

**Reproduktion (vorher, live :8100):** `GET /recipes?q=…` ignorierte `q`
(unbekannte Parameter werden von FastAPI verworfen) → immer 541 Treffer.
Zutatensuche war unmöglich, weil die Listenantwort keine Zutaten enthält;
gefiltert wurde in `frontend/lib/recipe-filter.ts` im Browser.

**Fix:**
* `repositories/recipe.py` – `list_filtered` um `q`, `tags`, `without_allergens`
  erweitert, alles UND-verknüpft:
  * `q`: Token-Suche (alle Wörter müssen vorkommen) über **Titel und
    Zutatennamen** (korrelierte `EXISTS`-Subquery auf `recipe_ingredients`/
    `ingredients`), Normalisierung wie im Frontend
    (`ä/ö/ü/ß → ae/oe/ue/ss`, Kleinbuchstaben) auf beiden Seiten via
    `replace(lower(spalte), …)`.
  * `tags` (mehrfach): jede gewählte Tag muss am Rezept stehen
    (Alt-Parameter `tag` bleibt).
  * `without_allergens` (mehrfach): Ausschluss über das kanonische
    `Recipe.allergens`-Feld, Alt-Namen via `core.allergens.kanonisch`
    (z. B. `laktose → milch`); NULL-Arrays zählen als „enthält nichts“.
  * `max_time`: unverändert Gesamtzeit (`prep + cook`).
* `routes/recipes.py`: Query-Parameter `q`, `tags[]`, `without_allergens[]`,
  `max_time`; ohne Parameter identische Antwort (541).

**AK-Messung (live :8110, 541 Rezepte):**
```
ohne Parameter                    541
q=käse spätzle                      3  (Käsespätzle mit Röstzwiebeln, …)
q=haehnchen                        72
q=zucchini                         23  davon 18 nur über Zutaten
without_allergens=gluten          194  Verstöße 0   (541 − 347 mit gluten)
without_allergens=gluten&…=milch  122  Verstöße 0   (541 − 419 mit gluten|milch)
max_time=30                       204  Verstöße 0
tags=schnell                      163  Verstöße 0
tags=schnell&tags=vegetarisch      99  Verstöße 0
q=haehnchen&without_allergens=gluten&max_time=45
                                   22  gluten 0, >45 Min 0
```
Unit-Tests: `tests/test_recipe_search_filters.py` (4 passed) gegen die leere
pytest-DB mit drei angelegten Rezepten; gemeinsame Fixture in
`tests/recipe_testdata.py`.
`pytest -q` gesamt: **511 passed, 9 skipped, 1 failed**
(`test_spr038_vielfalt.py::test_12_monate_ohne_vielfalt_verstoesse` –
Einzellauf grün, reihenfolgeabhängiger Bestands-Flake, nicht im Scope).
`tsc --noEmit` (Frontend): keine Fehler.

---

## Offene Punkte

* **Container-Restart fehlt:** die Fixes laufen bisher nur auf dem lokalen
  uvicorn :8110; `sprossa-test-backend` (:8100) und das Frontend-Image müssen
  vom PM neu gebaut/gestartet werden.
* **Doppelte Routen:** `family.py` enthält weiterhin GET `/recipes` und
  `/recipes/{id}` (werden durch die Registrierungsreihenfolge verdeckt).
  Nach Review sauber entfernen.
* **Katalog-UI:** `frontend/lib/recipe-filter.ts` und die Katalogseite sind
  bewusst nicht angefasst (anderer Scope); die Serverparameter sind da, das
  Frontend muss sie noch nutzen.
* `data/pin_queue.json` war bereits vor der Arbeit geändert und wurde **nicht**
  committet.
