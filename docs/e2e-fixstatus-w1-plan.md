# W-1 (P1) – Fixstatus SPR-038: Vielfalt im generierten Monatsplan

Stand: 2026-12-15 · Basis: Repo-HEAD `bc6429d` · Änderung nur in
`backend/app/services/plan_generator.py` + `backend/tests/test_spr038_vielfalt.py`
· keine DB-Schreibung, keine Migration, kein Container-Rebuild

## Befund (Ticket)

Januar 2027 nach Neuplanung: Burrito Bowl 3× (02./08./29.01.) + Taco Bowl
(15.01.) + Taco Lasagne (31.01.); Focaccia 2× als **Abendessen** (03.01.
„… (Hauptgericht-Version)“, 17.01.); Linsen an 4 Tagen in Folge
(Linsen-Bolognese 11./12.01. + Linsen-Dal 13./14.01.); Gnocchi 2×,
Fischstäbchen 2×, Bolognese 2×.

## Soll-Regeln im Generator (implementiert)

| Regel | Umsetzung | Klasse |
|---|---|---|
| Rezept-Familien (gleiche Basis, z. B. Burrito/Taco-Bowl, Bolognese) max. 1× pro 14 Tage | `RECIPE_FAMILY_RULES` + `_recipe_family`, Zustand `family_last` über den Monat | **Vielfalt (weich)** |
| Hauptzutat (Linsen, Hackfleisch, Fisch) max. 2 Tage in Folge | `MAIN_INGREDIENT_RULES` + `_recipe_main_ingredient`, Zustand `ingredient_last` (Streak, Reste-Tage zählen mit) | **Vielfalt (weich)** |
| Brot/Beilage/Snack nicht als Abendessen | `_is_dinner_bread` (recipe_role, Tags, Brot-Titel wie Focaccia) auf Wochen- und Kochtag-Pool | **Vielfalt (weich)** |
| Titel-Suffixe wie „(Hauptgericht-Version)“ entfernen | `_strip_variant_suffix` normalisiert **nur für Vergleiche/Anzeige**; kein DB-Write | Datenpflege |

Weich heißt: `_filter_diversity` lockert bei Konflikt zuerst die Familien-,
dann die Zutaten-Regel und gibt zur Not den unveränderten Pool zurück
(Stufen 0–3 in `state["relaxations"]`). Ein Vielfalt-Konflikt erzeugt **nie**
einen leeren Slot. Die Sicherheitsfilter (Ernährungsform, Allergene,
Saison, Fokus-Tags) bleiben unangetastet und fallen weiterhin **nicht** auf
`all_recipes` zurück.

Kochtage werden gesondert geprüft (`_diversity_cook_once_ok`): sie belegen
zwei Tage (Kochtag + Reste-Tag), sonst entsteht aus „gestern Fisch + heute
Fisch-Kochtag“ eine Dreier-Kette.

## Ist-Zahlen vor dem Fix (**gemessen**, nicht geschätzt)

Messung: 12 Monatspläne ab 01/2027, echter Rezeptkatalog aus `sprossa_test`
(545 Rezepte, read-only per `psql` exportiert), Generator in derselben
Schleife wie `generate_and_persist_monthly_plan` (ohne DB-Schreibung),
Verstoß-Prüfung unabhängig vom Generator implementiert.
Quelle Vorher-Stand: `git show HEAD:backend/app/services/plan_generator.py`.

| Szenario | Familien >1×/14 d | Zutat >2 Tage in Folge | Brot/Beilage als Abendessen |
|---|---|---|---|
| `fleisch` (E2E-Haushalt 6fea01d0, 1×/Woche) | **31** | **5** | **5** |
| `vegetarisch` | **39** | **1** | **4** |
| `vegan` | **39** | **1** | **4** |

## Fix-Commit

Dieser Commit (`git log --oneline --grep SPR-038`) – Regeln + Regressionstest,
nur `plan_generator.py`, `test_spr038_vielfalt.py` und dieser Bericht.

## AK-Messung nach dem Fix

### 1. Generator-Unit-Test über 12 Monate (AK)

`backend/tests/test_spr038_vielfalt.py::test_12_monate_ohne_vielfalt_verstoesse`
– 12 Monate ab 01/2027, 365 Abendessen, Katalog mit den Befund-Provokationen
(Burrito Bowl ×2 + Taco Bowl + Taco Lasagne, Bolognese-Varianten, Focaccia +
Focaccia „(Hauptgericht-Version)“, Linsen-, Gnocchi-, Fischstäbchen-Rezepte).

| Prüfung | Vorher-Stand (Test gegen `HEAD`) | Nachher |
|---|---|---|
| Familien >1×/14 Tage | **35** | **0** |
| Hauptzutat >2 Tage in Folge | **10** | **0** |
| Brot/Beilage/Snack als Abendessen | **9** | **0** |

Der Test ist auf dem Vorher-Stand rot (35/10/9) und auf dem Fix-Stand grün –
er prüft also die Regel und nicht sich selbst.

### 2. Nachmessung am echten Katalog (12 Monate, 3 Szenarien)

| Szenario | Familien >1×/14 d | Zutat >2 Tage in Folge | Brot/Beilage als Abendessen |
|---|---|---|---|
| `fleisch` (E2E-Haushalt 6fea01d0, 1×/Woche) | 31 → **0** | 5 → **0** | 5 → **0** |
| `vegetarisch` | 39 → **0** | 1 → **0** | 4 → **0** |
| `vegan` | 39 → **0** | 1 → **0** | 4 → **0** |

Zusätzlich geprüft: 365/365 Slots in allen Szenarien (kein leerer Plan),
`rezept_doppelt_im_monat` im `fleisch`-Szenario 0.

### 3. Suite

`pytest -q` in `backend/`: **442 passed, 9 skipped** (51 s).
Enthält die 9 neuen SPR-038-Tests; alle 74 bestehenden Plan-Generator-Tests
bleiben grün.

## Datenpflege-Hinweis (kein DB-Schreibzugriff)

`recipes.title` enthält weiterhin Varianten-Suffixe:

- `Focaccia mit Rosmarin und grobem Meersalz (Hauptgericht-Version)` (1 Rezept
  in `sprossa_test`, `recipe_role='main'`) – Dublette zu
  `Focaccia mit Rosmarin und grobem Meersalz` (main). Empfehlung: Suffix
  entfernen **oder** Rezept auf `recipe_role='side'` setzen; der Generator
  erkennt beide derzeit als **eine** Familie (max. 1×/14 Tage) und behandelt
  Focaccia generell nicht mehr als Abendessen.
- Der Generator entfernt das Suffix nur für Vergleiche (`_strip_variant_suffix`),
  nicht in der Anzeige.

## Einschränkungen (ehrlich)

- Der Vielfalt-Zustand startet pro Generierungsaufruf. Die 14-Tage-Regel gilt
  damit **innerhalb** eines Monatsplans; über die Monatsgrenze hinweg wird sie
  nicht gegen den Vormonat geprüft (das wäre ein eigener Schritt über
  `_get_recent_recipe_ids`).
- Die Live-Instanz (`:8100`) lief während der Messung noch auf dem alten
  Image; der Januar-2027-Plan in `sprossa_test` wurde **nicht** neu generiert
  (keine DB-Schreibung). Belegt sind Test- und Generator-Messung, nicht der
  Browser-Klicktest.
- `test_plan_reshuffle.py` läuft gegen die geteilte Live-Testinstanz und war
  während paralleler Arbeiten einmal rot (Plan-Generierung durch andere
  Sessions), bei Einzelausführung grün – kein Zusammenhang mit SPR-038.
