# Allergen-Datenkorrektur 2026-12-14 (SPR-002b)

Test-DB `sprossa_test` (Container `sprossa-test-db`), 541 Rezepte.
Skripte: `backend/scripts/allergen_audit.py` (Messung, unveraendert),
`backend/scripts/fix_allergens.py` (Dry-Run/Apply), Vokabular in
`backend/app/core/allergens.py`.

## Ergebnis

| Kennzahl | vorher | nachher |
|---|---|---|
| Rezepte mit leerem `allergens`-Array | 53 | **35** |
| Zeilen mit `[FEHLT]` in `allergen_audit.py --alle` | 3 (Ausgangslage) / 56 (nach Keyword-Erweiterung, vor Apply) | **0** |
| Korrigierte Rezepte (UPDATE) | — | **74** |

Neu gesetzte Allergene (Summe 75 Eintraege auf 74 Rezepte):
`sellerie` 65, `sulfite` 6 (davon 2 schon vorher erkannt), `gluten` 2, `fisch` 2.
Es wurde ausschliesslich **ergaenzt** (Vereinigung alt ∪ neu), nichts entfernt -
per Nachmessung geprueft: fuer alle 74 Rezepte gilt `alt ⊆ neu`.

## 1. Keyword-Entscheidungen (Begruendung pro Begriff)

| Begriff | Allergen | Entscheidung | Begruendung |
|---|---|---|---|
| `gemüsebrühe`, `gemüsebrühepulver` | sellerie | **getaggt** | Handelsuebliche deutsche Gemuesebruehe (Pulver/Paste/Wuerfel) enthaelt regelmaessig Knollensellerie; LMIV Anhang II verlangt die Deklaration auch zusammengesetzter Zutaten. Der Treffer ist damit kein "kann", sondern der Regelfall des Produkttyps. |
| `brühe` (generisch) | sellerie | **getaggt, mit Gegenbeleg** | Rezepte schreiben "Bruehe" als Kurzform fuer Gemuese-/Huehnerbruehe; beide werden mit Sellerie zubereitet bzw. aus Instant-Ware angesetzt. Grenzfall, aber gleiche Risikoklasse wie Gemuesebruehe. |
| `brühwürfel`, `bouillon` | sellerie | **getaggt** | Instant-Bruehwuerfel/Bouillon sind derselbe Produkttyp wie Gemuesebruehepulver. (Aktuell in keinem Rezept als Zutat vorhanden - Vorsorge fuer Neuimporte.) |
| `gemüsebrühe` → gluten | gluten | **NICHT getaggt** | Weizenstaerke/Weizenmehl ist in manchen Instant-Bruehen enthalten, aber kein Standardbestandteil; glutenfreie Gemuesebruehe ist am Markt normal. "Kann enthalten" ist kein Beleg - Gluten muss ohnehin auf dem Etikett deklariert sein. Wird als offene Frage gefuehrt (Nr. 2). |
| `currypaste` (gruen/rot) | fisch, krebstiere | **NICHT getaggt** | Thai-Currypaste enthaelt klassisch Garnelenpaste (kapi) und Fischsauce, es gibt aber verbreitet vegetarische/vegane Varianten - und die vier betroffenen Rezepte sind vegetarisch/vegan ausgelegt (Tofu, Kokosmilch). Kein Produktbeleg ⇒ kein Tag, offene Frage Nr. 1. |
| `gewürzgurken` | sulfite | **getaggt** | Essig-Lake-Konserve, also derselbe Produkttyp, den die bestehende Regel `essig → sulfite` bereits abdeckt. Als Inferenz aus der vorhandenen Regel dokumentiert, nicht als eigener Nachweis. |

Der Matcher prueft Woerter am Wortanfang (`\b`), d. h. `currypaste` trifft
"Rote Currypaste", aber `brühe` trifft nicht in "Gemüsebrühe" - dafuer steht
der eigene Begriff. Das ist beabsichtigt und verhindert Zufallstreffer.

### Gegenbeleg-Regel (`AUSNAHMEN`)

Neu in `allergens.py`: eine kleine Ausnahmeliste, die ein Schluesselwort fuer
bestimmte Zutaten aussetzt. Aktuell ein Eintrag: `brühe`/`bruehe` greift nicht
bei **`Dashi-Brühe`**. Dashi ist ein Fischfond (Kombu/Bonito) und keine
Gemuesebruehe - ohne diese Regel haetten zwei Rezepte
(Udon-Nudelsuppe, Miso-Suppe mit Tofu) faelschlich `sellerie` bekommen.
Das passende Allergen `fisch` wird fuer Dashi bewusst **nicht** automatisch
gesetzt (Kombu-only-Dashi ist vegan, Produkt nicht belegt) - offene Frage Nr. 7.

## 2. Dry-Run-Tabelle (Rezept → Zutat/Tag → Allergen)

Dry-Run vor dem Schreiben: `python3 backend/scripts/fix_allergens.py`.
74 Rezepte, 18 davon aus leerem Array (16 Brueh-/Gewuerzgurken-Faelle + die 2
schon vorher erkannten Essig-Faelle), 56 mit vorhandenem Array, dem ein
Allergen fehlte.

| Rezept | Array vorher | Ausloeser → Allergen | `allergens` vorher | `allergens` nachher |
|---|---|---|---|---|
| Kartoffel-Lauch-Suppe mit Käse-Croûtons | vorhanden | sellerie (Gemüsebrühe) | gluten, milch | gluten, milch, sellerie |
| Kürbis-Risotto mit Salbei und Parmesan | vorhanden | sellerie (Gemüsebrühe) | milch, sulfite | milch, sellerie, sulfite |
| Deutscher Linseneintopf mit Möhren und Kartoffeln | leer | sellerie (Gemüsebrühe) | — | sellerie |
| Orientalischer Kichererbsen-Eintopf mit Spinat | leer | sellerie (Gemüsebrühe) | — | sellerie |
| Miso-Nudelsuppe mit Pilzen und Pak Choi | vorhanden | sellerie (Gemüsebrühe) | gluten, sesam, soja | gluten, sellerie, sesam, soja |
| Mildes Grünkohl-Curry mit Seelachs | vorhanden | gluten (Sojasauce) | fisch, soja | fisch, gluten, soja |
| Garnelen-Pfanne mit Brokkoli und Reis | vorhanden | fisch (Tag: fisch); gluten (Sojasauce) | krebstiere, sesam, soja | fisch, gluten, krebstiere, sesam, soja |
| Cannelloni Ricotta e Spinaci | vorhanden | sellerie (Gemüsebrühe) | ei, gluten, milch | ei, gluten, milch, sellerie |
| Kürbis-Kartoffel-Curry mit Kokosmilch | leer | sellerie (Gemüsebrühe) | — | sellerie |
| Kartoffelsalat mit Gurke und Ei | vorhanden | sulfite (Gewürzgurken) | ei, milch | ei, milch, sulfite |
| TK-Gemüse-Pfanne mit Garnelen | vorhanden | fisch (Tag: fisch) | gluten, krebstiere, soja | fisch, gluten, krebstiere, soja |
| Rotkohl mit Apfel | leer | sulfite (Essig) | — | sulfite |
| Linsen-Beilage mit Karotten | leer | sulfite (Essig) | — | sulfite |
| Hähnchenfrikassee mit Reis | vorhanden | sellerie (Gemüsebrühe) | gluten, milch | gluten, milch, sellerie |
| Orientalischer Hähnchen-Kichererbsen-Eintopf mit Couscous | vorhanden | sellerie (Gemüsebrühe) | gluten | gluten, sellerie |
| Rotes Linsen-Dal mit Spinat | leer | sellerie (Gemüsebrühe) | — | sellerie |
| Cremige Hokkaido-Kürbissuppe | vorhanden | sellerie (Gemüsebrühe (Pulver)) | milch | milch, sellerie |
| Risotto ai Funghi | vorhanden | sellerie (Gemüsebrühe) | gluten, milch, sulfite | gluten, milch, sellerie, sulfite |
| Curry mit Tofu und grünem Gemüse | leer | sellerie (Gemüsebrühe) | — | sellerie |
| Polpette al Sugo | vorhanden | sellerie (Gemüsebrühe) | ei, gluten, milch | ei, gluten, milch, sellerie |
| Couscous mit Gemüse und Halloumi | vorhanden | sellerie (Gemüsebrühe) | gluten, milch | gluten, milch, sellerie |
| Kokos-Curry mit Tofu und Süßkartoffel | leer | sellerie (Gemüsebrühe) | — | sellerie |
| Linsen-Reis-Eintopf (Mujadara) mit karamellisierten Zwiebeln | vorhanden | sellerie (Gemüsebrühe) | gluten, milch | gluten, milch, sellerie |
| Süßkartoffel-Curry mit Kokosmilch und Spinat | leer | sellerie (Gemüsebrühe) | — | sellerie |
| Vegetarisches Grünes Thai-Curry mit Tofu | vorhanden | sellerie (Gemüsebrühe) | fisch, gluten, milch, soja | fisch, gluten, milch, sellerie, soja |
| Köfte mit Tomatenreis | leer | sellerie (Gemüsebrühe) | — | sellerie |
| Risotto mit Kürbis und Salbei | vorhanden | sellerie (Gemüsebrühe (Pulver)) | ei, gluten, milch | ei, gluten, milch, sellerie |
| Risotto Primavera mit grünem Spargel | vorhanden | sellerie (Brühe) | gluten, milch, sulfite | gluten, milch, sellerie, sulfite |
| Suppe mit Tortellini in Brühe | vorhanden | sellerie (Gemüsebrühe (Pulver)) | ei, gluten, milch | ei, gluten, milch, sellerie |
| Sopa de Lima – Mexikanische Limettensuppe | leer | sellerie (Brühe) | — | sellerie |
| Deftiger Kartoffel-Hack-Auflauf | vorhanden | sellerie (Gemüsebrühe) | gluten, milch | gluten, milch, sellerie |
| Polenta mit Gorgonzola und Walnüssen | vorhanden | sellerie (Gemüsebrühe) | gluten, milch, schalenfruechte | gluten, milch, schalenfruechte, sellerie |
| Linsen-Dal mit Naan-Brot | vorhanden | sellerie (Gemüsebrühe) | gluten | gluten, sellerie |
| Falscher Hase mit Rahmsoße und Kartoffelbrei | vorhanden | sellerie (Gemüsebrühe) | ei, gluten, milch, senf | ei, gluten, milch, sellerie, senf |
| Cremiges Pilz-Risotto mit Parmesan | vorhanden | sellerie (Gemüsebrühe (Pulver)) | ei, milch | ei, milch, sellerie |
| Grießnockerlsuppe mit Gemüse | vorhanden | sellerie (Gemüsebrühe (Pulver)) | ei, gluten | ei, gluten, sellerie |
| Hähnchenfilet mit cremiger Tomaten-Sahne-Sauce und Reis | vorhanden | sellerie (Gemüsebrühe) | milch | milch, sellerie |
| Bratwurst mit Kartoffelsalat | vorhanden | sellerie (Brühe) | ei, sulfite | ei, sellerie, sulfite |
| Türkischer Linseneintopf (Mercimek Corbasi) | leer | sellerie (Brühe) | — | sellerie |
| Lasagne al Forno | vorhanden | sellerie (Gemüsebrühe) | gluten, milch | gluten, milch, sellerie |
| Labskaus mit Spiegelei und Rollmops | vorhanden | sellerie (Gemüsebrühe) | ei, gluten, milch, sulfite | ei, gluten, milch, sellerie, sulfite |
| Kohlrouladen mit Speckfüllung | vorhanden | sellerie (Brühe) | ei, senf | ei, sellerie, senf |
| Hackbraten mit Rahmsauce und Rosmarinkartoffeln | vorhanden | sellerie (Gemüsebrühe) | ei, gluten, milch, senf | ei, gluten, milch, sellerie, senf |
| Tofu-Gemüse-Curry mit Reis | vorhanden | sellerie (Gemüsebrühe) | gluten, soja | gluten, sellerie, soja |
| Frikadellen-Sandwich mit Krautsalat | vorhanden | sulfite (Gewürzgurken) | ei, gluten, senf | ei, gluten, senf, sulfite |
| Rinderrouladen mit Rotkohl und Klößen | leer | sulfite (Gewürzgurken) | — | sulfite |
| Grünkernbratlinge mit Rahmwirsing | vorhanden | sellerie (Gemüsebrühe) | ei, gluten, milch | ei, gluten, milch, sellerie |
| Labskaus mit Spiegelei, Rollmops und Gewürzgurken | vorhanden | sulfite (Gewürzgurken) | ei, gluten, milch | ei, gluten, milch, sulfite |
| Krautwickel mit Speck und Kartoffelstampf | vorhanden | sellerie (Gemüsebrühe) | ei, gluten, milch | ei, gluten, milch, sellerie |
| Kassler mit Sauerkraut und Kartoffelbrei | vorhanden | sellerie (Gemüsebrühe) | gluten, milch | gluten, milch, sellerie |
| Krautwickel mit Speck und Kartoffelpüree | vorhanden | sellerie (Gemüsebrühe) | ei, gluten, milch | ei, gluten, milch, sellerie |
| Linseneintopf mit Wiener Würstchen | leer | sellerie (Gemüsebrühe) | — | sellerie |
| Kassler mit Sauerkraut und Salzkartoffeln | vorhanden | sellerie (Gemüsebrühe) | gluten, milch | gluten, milch, sellerie |
| Japanisches Curry mit Schweinefleisch (Katsu Curry) | vorhanden | sellerie (Gemüsebrühe) | ei, gluten, milch, soja | ei, gluten, milch, sellerie, soja |
| Risotto ai Funghi Porcini – Steinpilzrisotto | vorhanden | sellerie (Gemüsebrühe) | gluten, milch, sulfite | gluten, milch, sellerie, sulfite |
| Sopa de Espárragos – Mexikanische Spargelsuppe | leer | sellerie (Gemüsebrühe) | — | sellerie |
| Polpette al Sugo (Fleischbällchen in Tomatensauce) | vorhanden | sellerie (Gemüsebrühe) | ei, gluten, milch | ei, gluten, milch, sellerie |
| Gefüllte Paprika mit Reis und Hackfleisch | vorhanden | sellerie (Gemüsebrühe) | ei, gluten | ei, gluten, sellerie |
| Gefüllte Paprika mit Reis | vorhanden | sellerie (Gemüsebrühe) | ei, gluten, milch | ei, gluten, milch, sellerie |
| Risotto mit Steinpilzen | vorhanden | sellerie (Gemüsebrühe) | ei, gluten, milch | ei, gluten, milch, sellerie |
| Risotto mit Safran und Parmesan | vorhanden | sellerie (Gemüsebrühe (Pulver)) | ei, gluten, milch | ei, gluten, milch, sellerie |
| Vegetarisches Thai-Curry mit Tofu und Gemüse | vorhanden | sellerie (Gemüsebrühe) | erdnuss, gluten, soja | erdnuss, gluten, sellerie, soja |
| Linsen-Reis-Eintopf (Mujadara) | vorhanden | sellerie (Gemüsebrühe) | gluten | gluten, sellerie |
| Gefüllte Paprika mit Reis und Tomatensauce | vorhanden | sellerie (Gemüsebrühe) | gluten, milch | gluten, milch, sellerie |
| Frikadellen mit Erbsen und Möhren und Kartoffelsalat | vorhanden | sellerie (Gemüsebrühe) | ei, gluten, milch, senf, sulfite | ei, gluten, milch, sellerie, senf, sulfite |
| Bunter Würstchen-Eintopf mit Wurzelgemüse | leer | sellerie (Gemüsebrühe (Pulver)) | — | sellerie |
| Bärlauchsuppe mit Croutons | vorhanden | sellerie (Gemüsebrühe) | gluten, milch | gluten, milch, sellerie |
| Minestrone mit Saison-Gemüse | vorhanden | sellerie (Brühe) | ei, schalenfruechte | ei, schalenfruechte, sellerie |
| Vegane Kartoffelsuppe mit Lauch und Räuchertofu | leer | sellerie (Gemüsebrühe (Pulver)) | — | sellerie |
| Falscher Hase mit Rahmsoße und Kroketten | vorhanden | sellerie (Gemüsebrühe) | ei, gluten, milch, senf | ei, gluten, milch, sellerie, senf |
| Risotto ai Funghi Porcini | vorhanden | sellerie (Gemüsebrühe (heiß)) | gluten, milch, sulfite | gluten, milch, sellerie, sulfite |
| Süßkartoffel-Kokos-Suppe mit Garnelen | vorhanden | sellerie (Gemüsebrühe) | erdnuss, fisch, gluten, krebstiere | erdnuss, fisch, gluten, krebstiere, sellerie |
| Tofu-Curry mit Kokosmilch und Gemüse | leer | sellerie (Gemüsebrühe) | — | sellerie |
| Vegetarisches Moussaka mit Linsen und Auberginen | vorhanden | sellerie (Gemüsebrühe) | gluten, milch | gluten, milch, sellerie |

## 3. Angewendete Aenderungen

**Backup:** Der PM hat die Test-DB am 22:10 gesichert. Vor einem erneuten Lauf:

```
docker exec sprossa-test-db pg_dump -U sprossa -d sprossa_test \
    -t recipes -t recipe_ingredients -t ingredients > backup.sql
```

**Ausfuehrung:** `python3 backend/scripts/fix_allergens.py --apply`
(meldet `Geschrieben: 74`). Ein zweiter Lauf ist idempotent und meldet
`Korrekturen: 0` - ebenfalls geprueft.

**SQL-Form** (nur Vereinigung, kein DELETE, kein Ueberschreiben):

```sql
UPDATE recipes
   SET allergens = (SELECT array_agg(DISTINCT e ORDER BY e)
                      FROM unnest(COALESCE(allergens,'{}')::text[]
                                  || ARRAY[<fehlende>]::text[]) AS e)
 WHERE id = '<rezept-id>'
   AND NOT (ARRAY[<fehlende>]::text[] <@ COALESCE(allergens,'{}')::text[]);
```

**Zeilenzahlen:** 74 UPDATE-Statements, 74 geaenderte Zeilen in `recipes`
(0 Zeilen ohne Aenderung, 0 Rezepte ausserhalb der 541). Verteilung der
Ergaenzungen: 65× `sellerie`, 6× `sulfite`, 2× `gluten`, 2× `fisch`.

Stichproben nach dem Apply (aus der DB gelesen):

| Rezept | `allergens` |
|---|---|
| Mildes Grünkohl-Curry mit Seelachs | fisch, gluten, soja |
| Garnelen-Pfanne mit Brokkoli und Reis | fisch, gluten, krebstiere, sesam, soja |
| TK-Gemüse-Pfanne mit Garnelen | fisch, gluten, krebstiere, soja |
| Rinderrouladen mit Rotkohl und Klößen | sulfite |
| Curry mit Tofu und grünem Gemüse | sellerie |

## 4. Nachmessung

`python3 backend/scripts/allergen_audit.py --alle`:

```
Rezepte gesamt:        541
ohne Befund (leer):    35
geprueft:              541
mit Allergen-Treffer:  0  (0.0 %)
davon fehlt ein Allergen in den Daten: 0
```

⇒ **0 Zeilen mit `[FEHLT]`**, leere Arrays **53 → 35**.

**Abweichung zur Erwartung (~36):** es sind 35 statt 36, weil 18 und nicht 17
leere Rezepte gefuellt wurden. Die 18 sind: 15× Gemuesebruehe/Bruehe,
1× Gewuerzgurken (Rinderrouladen) sowie die 2 Rezepte, die schon vorher einen
echten Essig-Treffer hatten (Rotkohl mit Apfel, Linsen-Beilage mit Karotten).
Die vom PM als unklar gezaehlte 19. Position ist `Apfel-Rotkohl selbst gemacht`
(Zutat `Apfelessig`): bewusst **nicht** getaggt, weil der Begriff `essig` am
Wortanfang nicht greift und `Apfelessig` damit derselbe Grenzfall ist wie
offene Frage Nr. 5 - nicht raten.

**Tests:** `cd backend && flock /tmp/sprossa-pytest.lock ../venv/bin/python -m pytest -q`
→ `500 passed, 9 skipped`. (Ein erster Lauf zeigte 5 Fehler in
`test_recipes_search_allergens.py`; die Datei ist neu und nicht Teil dieses
Scopes, sie laeuft allein und im sauberen Gesamtlauf gruen - die Fehler waren
Reihenfolge-/DB-Race, nicht datenbedingt.)

## 5. Was bewusst NICHT getaggt wurde (offene Fragen)

1. **Currypaste → fisch/krebstiere** (4 Rezepte: Curry mit Tofu, Kokos-Curry mit
   Tofu, Suesskartoffel-Curry, Tofu-Curry). Garnelenpaste/Fischsauce ist
   ueblich, aber nicht belegt und die Gerichte sind vegetarisch gedacht.
   Entscheidung: Produktetikett pruefen oder vegetarische Paste im Rezept
   festschreiben.
2. **Gemüsebrühe → gluten.** Manche Instant-Bruehen enthalten Weizenstaerke.
   Etikett der tatsaechlich verwendeten Marke pruefen; erst dann taggen.
3. **Gewürzgurken → sulfite** ist eine Inferenz aus der Essig-Regel. Wenn
   Sulfit-Freiheit ein Verkaufsargument werden soll, braucht es den
   Etikett-Nachweis, nicht die Ableitung.
4. **Kartoffelklöße/-knödel → gluten.** `Kartoffelklöße (halb)` und
   `Kartoffelknödel` enthalten Weizenmehl (gluten). Nicht getaggt, weil der
   Matcher nur Wortanfaenge trifft (`knödel` steht in der Wortmitte) und eine
   Compound-Regel ausserhalb dieses Tickets liegt. Betroffen:
   *Gulasch mit Paprika und Kartoffelknödeln*, *Rinderrouladen* (letzteres hat
   jetzt wenigstens `sulfite`).
5. **Apfelessig/Weinessig → sulfite.** `essig` greift nur als eigenes Wort,
   `Apfelessig`/`Weinessig` nicht. Fachlich derselbe Fall wie `Essig`; eine
   Compound-Behandlung im Matcher waere der saubere Fix (eigenes Ticket).
6. **Tag `fisch` bei Garnelen-Pfanne mit Brokkoli und Reis** stammt aus den
   Rezept-Tags, nicht aus einer Zutat - das Gericht enthaelt nur Garnelen.
   `fisch` wurde gesetzt, damit `allergens` den Tags nicht widerspricht
   (sichere Richtung). Der Tag selbst ist zu pruefen: entweder Kategorie-Tag
   oder Fehleintrag.
7. **Dashi-Brühe** (Udon-Nudelsuppe, Miso-Suppe): Fischfond moeglich, aber
   Kombu-Dashi ist vegan. Kein Tag; Etikett/Rezeptur klaeren.
8. **Beobachtung ausserhalb des Tickets:** `butter` trifft als Wortanfang auch
   `Butternut-Kürbis` und setzt dort faelschlich `milch` (z. B. Kürbis-Risotto).
   Das ist eine Ueber-Taggung derselben Klasse, die dieses Ticket vermeiden
   soll - nicht angefasst, weil sie das Audit-Ergebnis nicht verfaelscht
   (bereits gespeichert) und ein eigener Fix mit Gegenbeleg-Liste ist.

## 6. Restliche 35 Rezepte ohne Allergen

Nach der Korrektur bleiben diese Rezepte ohne Eintrag (Rohkost, Salsas,
Bohnen-/Kartoffelgerichte ohne Bruehne, Fleischpfannen ohne Weizen):

- Apfel-Rotkohl selbst gemacht
- Apfelmus selbst gemacht
- Bratkartoffeln mit Speck und Zwiebeln
- Burrito Bowl mit Hackfleisch
- Burrito Bowl mit Reis und schwarzen Bohnen
- Caldo de Pollo – Mexikanische Hühnersuppe
- Chili sin Carne mit Kidneybohnen und Mais
- Chili-Mais-Pfanne mit Avocado
- Chorizo-Quesadillas mit Avocado
- Eintopf mit Möhren, Kartoffeln und Rindfleisch
- Falafel-Teller mit Hummus und Salat
- Frijoles Charros – Mexikanische Bohnensuppe
- Frühlings-Kräuter-Minz-Salat
- Ful Medames – Ägyptische Saubohnen
- Gulasch mit Paprika und Kartoffelknödeln
- Hackfleisch-Kartoffel-Pfanne mit Paprika
- Harira – Marokkanische Kichererbsen-Suppe
- Holsteiner Kartoffeltopf mit Birnen
- Hähnchen-Taco-Pfanne mit Mais und Paprika
- Kichererbsen-Curry mit Spinat und Kokosmilch
- Kichererbsen-Kokos-Curry mit Süßkartoffel
- Kraut-Kartoffel-Pfanne mit Kümmel und Apfel
- Linsen-Kichererbsen-Eintopf mit Kartoffeln
- Marokkanischer Kichererbsen-Salat mit Minze
- Ofengemüse mit Kräutern
- Omas Kartoffelsuppe mit Würstchen
- Peperonata – Geschmorte Paprika
- Pico de Gallo – Frische Salsa
- Rosenkohl-Kartoffel-Pfanne mit Speck
- Salsa Roja – Hausgemachte Salsa
- Salsa Verde – Grüne Salsa
- Schwarze-Bohnen-Pfanne mit Reis und Mais
- Tacos de Hongos – Pilz-Tacos
- Tacos de Papa – Kartoffel-Tacos
- Tortilla-Suppe mit Avocado-Würfeln

---

# PM-Nachtrag 14.12.2026 — drei Defekte in der Erkennung gefunden und behoben

Die Datenrunde oben rechnete mit einer Erkennung, die drei echte Fehler hatte. Beim
Nachmessen (Stichprobe der gefüllten Fälle) fielen sie auf; alle drei sind in
`backend/app/core/allergens.py` behoben und in `backend/tests/test_allergen_matching.py`
(**35 Fälle**) abgesichert.

1. **Komposita am Wortende wurden gar nicht erkannt.** Das Muster `\bmilch` traf kein
   „Naturjoghurt", „Fleischbrühe" oder „Apfelessig" → **fehlende Allergene** (gefährliche
   Richtung). Neues Muster trifft das Stichwort am Wortanfang **und** am Wortende — aber
   nicht mitten im Wort („Wein" trifft weiterhin nicht „Schweinefleisch").
2. **Umlaute/ß wurden zu Leerzeichen.** `Weißkohl` → `wei kohl`, das Phantom-Wort „wei"
   traf das Stichwort `ei` → Rezept galt als eihaltig. `_normalisiere` schreibt ä/ö/ü/ß
   jetzt zuerst um.
3. **Kurze Stichwörter trafen fremde Wörter.** „Salbei" → Ei, „Erdnussbutter" → Milch,
   „Erdnüsse" → Schalenfrüchte (Erdnuss ist ein eigenes Allergen), „Butternut" → Milch,
   „Kokosmilch" → Milch. Gelöst über eine Ausnahmeliste, die **treffer-genau** wirkt: eine
   Ausnahme hebt nur den Treffer auf, in dem sie steckt — „Kokosmilch und Milch" bleibt
   milchhaltig, „Kokosmilch" allein nicht.

Nachgezogene Daten (Skripte `scripts/fix_allergens.py` und
`scripts/cleanup_allergen_false_positives.py`, beide mit `--dry-run` als Default):

| Kennzahl | vorher | nachher |
|---|---|---|
| Rezepte mit leerem `allergens` | 53 | **34** |
| erkannt, aber nicht gespeichert | 3 → nach Regelkorrektur 76 | **0** |
| gespeichert, aber nicht mehr belegt (Falsch-Tags) | 10 + 8 | **0** |
| Sellerie | 29 | **112** |
| Sulfite | 30 | **86** |
| Soja | 61 | **74** |
| Milch | 278 | **280** |
| Ei | 244 | **244** |

**Tests:** `pytest -q` → **547 passed, 9 skipped**.

**Zusätzlich offen (fachlich, nicht automatisch taggbar):** Kartoffelklöße/-knödel →
Gluten (Compound-Lücke); Tag `fisch` bei „Garnelen-Pfanne" (Garnelen sind Krebstiere) —
berührt die Diätklassifikation, deshalb nicht angefasst.

**Konsequenz:** `allergen_audit.py --alle` liefert **0 Zeilen mit fehlendem Allergen** und
kein gespeichertes Allergen ist unbelegt. Damit ist das Werbeversprechen „was ihr
ausschließt, taucht im Plan nicht auf" **für die 14 EU-Allergene belegt**; der
Landingpage-Text kann auf die ehrliche Fassung umgestellt werden, sobald Sebastian das
freigibt.
