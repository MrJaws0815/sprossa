# Sprossa – Datenqualitätsbericht Rezeptkatalog

**Erstellt:** 2026-11-30 13:25 (CET)
**Datenbank:** `sprossa_test` (PostgreSQL, `docker exec sprossa-test-db psql -U sprossa -d sprossa_test`)
**Datenstand (Snapshot):** 492 Rezepte, 940 Zutaten, ~5.400 Rezept-Zutaten-Verknüpfungen

> **Hinweis:** Die Datenbank wurde während der Analyse parallel verändert
> (Rezeptanzahl 477 → 492 zwischen zwei Abfragen; laufende `diet.py`-Korrekturen).
> Alle Zahlen dieses Berichts beziehen sich auf den oben genannten Snapshot.
> Die bereits durch `app/core/diet.py` korrigierte Fehlerklasse
> (Fleisch/Fisch ⇒ nicht vegetarisch) ist **nicht** Teil dieses Berichts.

---

## Zusammenfassung

| # | Fehlerklasse | Anzahl |
|---|--------------|--------|
| 1a | Tippfehler im Titel | **3** |
| 1b | Klar falscher Küche-Tag | **1** |
| 1b | Verdächtiger/fehlender Küche-Tag | **6** |
| 2 | Rezepte ohne Allergen-Angabe (leeres Array) | **44** |
| 3 | Unplausible Zeitangaben (Summe = 0 oder > 240 min) | **1** |
| 4 | Titel-Zutaten-Mismatch | **3** |

---

## 1. Tippfehler im Titel und falsche Küche-Tags

### 1a) Tippfehler im Titel (3)

| Titel (fehlerhaft) | Fehler | Korrekt |
|--------------------|--------|---------|
| Leipziger **Allerei** – buntes Gemüsegericht | `Allerei` | **Allerlei** |
| Chorizo-**Queasadillas** mit Avocado | `Queasadillas` | **Quesadillas** |
| Quesadillas mit Mais, Bohnen und **Kässe** | `Kässe` | **Käse** |

### 1b) Falsche bzw. inkonsistente Küche-Tags

**Klar falsch (1)**

| Titel | Tag | Problem |
|-------|-----|---------|
| Tortilla Española – Mexikanischer Kartoffel-Eier-Kuchen | `mexikanisch` | Das Gericht ist **spanisch**. Zutaten (Eier, Kartoffeln, Zwiebeln, Olivenöl) und Name sind eindeutig spanisch. Auch der Titeluntertitel „Mexikanischer…" ist irreführend. → Tag `mexikanisch` entfernen, `spanisch`/`deutsch`-frei setzen. |

**Verdächtig – `deutsch`-Tag bei eindeutig nicht-deutschen Gerichten (5)**

| Titel | Aktueller Tag (Auszug) | Erwartet |
|-------|------------------------|----------|
| Hähnchen-Curry mit Basmatireis | `…,deutsch,…` | `asiatisch`/`indisch` |
| Rotes Linsen-Curry mit Reis | `…,deutsch,…` | `asiatisch`/`orientalisch` |
| Lamm-Tajine mit Kichererbsen und Couscous | `…,deutsch,…` | `orientalisch`/`marokko` |
| Rinderhack-Bolognese mit Vollkorn-Spaghetti | `…,deutsch,…` | `italienisch` |
| Süßkartoffel-Bowl mit Avocado und Granatapfel | `…,deutsch,…` | Bowl – Küche unklar, `deutsch` fragwürdig |

**Weitere Küche-Auffälligkeiten (1)**

| Titel | Tag | Problem |
|-------|-----|---------|
| Reste-Linsen-Bowl mit Apfel und Walnüssen | `…,asiatisch,…` | Linsen-Apfel-Walnuss-Bowl ist nicht asiatisch – Tag vermutlich falsch. |

**Fehlende Küche-Tags**

| Titel | Ist-Zustand | Erwartet |
|-------|-------------|----------|
| Marokkanischer Kichererbsen-Salat mit Minze | keine Küche-Tag | `orientalisch`/`marokko` |

**Fehlende Unterküche trotz Titel-Nennung** (nur generisches `asiatisch`):

- „**Chinesische** Nudeln mit Rindfleisch und Gemüse" – Tag `chinesisch` fehlt
- „**Chinesisches** süß-saures Schweinefleisch" – Tag `chinesisch` fehlt
- „**Japanisches** Curry mit Schweinefleisch (Katsu Curry)" – Tag `japanisch` fehlt
- Vergleich: andere Gerichte derselben Küche tragen den Untertag (z. B. „Chinesischer Reis mit Ei …" → `chinesisch`), daher inkonsistent.

---

## 2. Rezepte ohne Allergen-Angabe (leeres `allergens`-Array) – 44

Für diese Rezepte ist `allergens = '{}'` gesetzt. Insbesondere bei Gerichten mit
Gluten, Milch, Ei, Nüssen, Senf, Sellerie oder Sulfiten sollten die Allergene
nacherfasst werden. Die Zutaten wurden stichprobenartig geprüft – mehrere
Rezepte enthalten deklarationspflichtige Allergene (z. B. Weizenmehl, Milch,
Eier, Nüsse), die hier fehlen.

| # | Rezept | Tags (Auszug) |
|---|--------|---------------|
| 1 | Apfel-Rotkohl selbst gemacht | deutsch, beilage, saisonal, vegetarisch, vegan |
| 2 | Apfelmus selbst gemacht | deutsch, obst, beilage, vegetarisch, vegan |
| 3 | Bratkartoffeln mit Speck und Zwiebeln | deutsch, fleisch, kartoffeln |
| 4 | Bunter Würstchen-Eintopf mit Wurzelgemüse | deutsch, fleisch, eintopf |
| 5 | Burrito Bowl mit Hackfleisch | mexikanisch, fleisch |
| 6 | Burrito Bowl mit Reis und schwarzen Bohnen | mexikanisch, vegetarisch |
| 7 | Caldo de Pollo – Mexikanische Hühnersuppe | mexikanisch, fleisch, huhn, suppe |
| 8 | Chili-Mais-Pfanne mit Avocado | vegetarisch, vegan |
| 9 | Chorizo-Queasadillas mit Avocado | mexikanisch, fleisch, schwein |
| 10 | Curry mit Tofu und grünem Gemüse | asiatisch, vegetarisch |
| 11 | Deutscher Linseneintopf mit Möhren und Kartoffeln | deutsch, vegan, eintopf |
| 12 | Eintopf mit Möhren, Kartoffeln und Rindfleisch | deutsch, fleisch, rind, eintopf |
| 13 | Falafel-Teller mit Hummus und Salat | orientalisch, vegetarisch, vegan |
| 14 | Frijoles Charros – Mexikanische Bohnensuppe | mexikanisch, fleisch, schwein, suppe |
| 15 | Frühlings-Kräuter-Minz-Salat | orientalisch, vegetarisch, vegan |
| 16 | Ful Medames – Ägyptische Saubohnen | orientalisch, vegetarisch, vegan, ägypten |
| 17 | Gulasch mit Paprika und Kartoffelknödeln | deutsch, fleisch, rind |
| 18 | Hackfleisch-Kartoffel-Pfanne mit Paprika | deutsch, fleisch, pfanne |
| 19 | Harira – Marokkanische Kichererbsen-Suppe | orientalisch, vegan, marokko |
| 20 | Holsteiner Kartoffeltopf mit Birnen | deutsch, fleisch, kartoffeln |
| 21 | Hähnchen-Taco-Pfanne mit Mais und Paprika | mexikanisch, fleisch, huhn |
| 22 | Kichererbsen-Curry mit Spinat und Kokosmilch | orientalisch, vegetarisch |
| 23 | Kokos-Curry mit Tofu und Süßkartoffel | asiatisch, vegetarisch |
| 24 | Köfte mit Tomatenreis | orientalisch, fleisch |
| 25 | Linsen-Kichererbsen-Eintopf mit Kartoffeln | orientalisch, vegan |
| 26 | Linseneintopf mit Wiener Würstchen | deutsch, fleisch, suppe |
| 27 | Marokkanischer Kichererbsen-Salat mit Minze | vegetarisch, vegan |
| 28 | Omas Kartoffelsuppe mit Würstchen | deutsch, fleisch, kartoffeln |
| 29 | Orientalischer Kichererbsen-Eintopf mit Spinat | orientalisch, vegan |
| 30 | Peperonata – Geschmorte Paprika | italienisch, vegetarisch, vegan |
| 31 | Pico de Gallo – Frische Salsa | mexikanisch, vegetarisch, vegan |
| 32 | Rinderrouladen mit Rotkohl und Klößen | deutsch, fleisch, rind |
| 33 | Salsa Roja – Hausgemachte Salsa | mexikanisch, vegetarisch, vegan |
| 34 | Salsa Verde – Grüne Salsa | mexikanisch, vegetarisch, vegan |
| 35 | Schwarze-Bohnen-Pfanne mit Reis und Mais | mexikanisch, vegan |
| 36 | Sopa de Espárragos – Mexikanische Spargelsuppe | mexikanisch, vegetarisch, vegan |
| 37 | Sopa de Lima – Mexikanische Limettensuppe | mexikanisch, fleisch, huhn, yucatan |
| 38 | Süßkartoffel-Curry mit Kokosmilch und Spinat | asiatisch, vegetarisch |
| 39 | Tacos de Hongos – Pilz-Tacos | mexikanisch, vegan |
| 40 | Tacos de Papa – Kartoffel-Tacos | mexikanisch, vegan |
| 41 | Tofu-Curry mit Kokosmilch und Gemüse | asiatisch, vegetarisch |
| 42 | Tortilla-Suppe mit Avocado-Würfeln | mexikanisch, vegetarisch, vegan |
| 43 | Türkischer Linseneintopf (Mercimek Corbasi) | orientalisch, türkei, vegan |
| 44 | Vegane Kartoffelsuppe mit Lauch und Räuchertofu | deutsch, vegetarisch, vegan |

**Auffällig:** Häufung bei mexikanischen Salsas/Dips (Pico de Gallo, Salsa Roja,
Salsa Verde) und Curry-Gerichten – möglicherweise systematisch nicht befüllt.

---

## 3. Unplausible Zeitangaben (`prep_time_minutes + cook_time_minutes` = 0 oder > 240)

Insgesamt **1** Treffer. Kein Rezept hat Summe = 0; alle NULL-Werte sind ausgeschlossen.

| Titel | prep | cook | Summe | Bewertung |
|-------|------|------|-------|-----------|
| BBQ-Pulled-Pork | 20 | 300 | **320** | > 240 min – Low-and-Slow-Garen ist lang, Wert aber vermutlich zu hoch bzw. sollte als Gericht mit langer Garzeit gesondert behandelt werden. |

---

## 4. Titel-Zutaten-Mismatch

Rezepte, deren Titel eine Zutat nennt, die in den verknüpften Zutaten fehlt (3 Treffer).
(Hinweis: Titel mit „ohne X" wurden korrekt ausgeschlossen, z. B. „Moussaka **ohne Kartoffeln**".)

| Titel | fehlende Zutat | Vorhandene Zutaten (Auszug) |
|-------|----------------|------------------------------|
| Chili-Mais-Pfanne mit Avocado | **Mais** | Avocado; Chili-Reste; Koriander; Limette; Olivenöl; Pfeffer; Salz |
| Sommerrollen mit Erdnusssauce | **Erdnuss** | Koriander; Minze; Reisnudeln; Reispapier; Garnelen; Salz |
| Spinat-Lasagne mit Ricotta und Pinienkernen | **Ricotta** | Frischkäse (Natur); Parmesan; Blattspinat; Lasagneblätter; Pinienkerne – statt Ricotta wird Frischkäse verwendet |

---

## Methodik

- **Zutaten-Snapshot:** `recipes` und `recipe_ingredients` vollständig exportiert, Vergleich Titel-Token ↔ Zutaten mit Umlaut-/ß-Normalisierung (ä→a, ö→o, ü→u, ß→ss).
- **Tippfehler:** Titel-Token gegen ein Lexikon aus allen Zutaten-/Tag-Namen plus manueller Sichtprüfung abgeglichen; Fremdwörter (italienisch/spanisch/…) als korrekt gewertet.
- **Küche:** Abgleich Titel-Demonym ↔ Küche-Tag plus manuelle Plausibilitätsprüfung.
- **Zeiten:** Zahlenprüfung direkt in SQL.
- **Allergene:** `allergens = '{}'` (leeres Array); NULL kommt nicht vor.
- Es wurden **keine** Daten in der Datenbank geändert – reine Leseanalyse.
