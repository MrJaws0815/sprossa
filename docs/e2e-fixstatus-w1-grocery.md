# E2E-Fixstatus W-1 – Einkauf-Cluster (Backend)

Stand: 14.12.2026 · Tickets SPR-006, SPR-037, SPR-012, SPR-036, SPR-035
Quelle: `05 Reviews/Sprossa – E2E-Test sprossa.de 14.12.2026 (Claude).md`

Alle Messungen gegen die Test-DB (`sprossa_test`) bzw. per pytest gegen
`sprossa_pytest`; Mess-Skripte rollen ihre Transaktion zurück, es wurden keine
Produktivdaten verändert. Kein Container-Rebuild, kein `seed.py`, keine
Migration nötig (keine Schemaänderung: Einkaufstag wird aus den MealSlot-Daten
berechnet, nicht gespeichert).

| Ticket | Reproduziert | Fix-Commit | AK-Messung |
|---|---|---|---|
| SPR-006 + SPR-037 | ja | `c5d7f94` | 0 Verstöße (vorher 31 Gerichtstage) |
| SPR-012 | ja | `67ef639` | 0 doppelte Zutaten (vorher 1–4 pro Liste) |
| SPR-036 | ja | `67ef639` | 0 Werte > 1 Nachkommastelle (vorher 1–2 je Liste) |
| SPR-035 | ja | `29d7739` | 4/4 Häkchen erhalten (vorher 0/4) |

`pytest -q` (backend, HEAD): **444 passed, 9 skipped** (0 failed, 34,59 s).

---

## SPR-006 + SPR-037 – Einkaufstag lag NACH den Gerichten

**Reproduziert: ja.**
Messung an einem echten Januar-Plan (Haushalt `7f069376-…`, Plan `4bf37446-…`,
Einkaufstage `[6]` = Samstag):

| Liste | Gerichte | alter Kopf (ISO-Samstag) | neuer Einkaufstag |
|---|---|---|---|
| KW 1 | 04.01.–10.01.2027 | Sa 09.01. | Sa 02.01. |
| KW 2 | 11.01.–17.01. | Sa 16.01. | Sa 09.01. |
| KW 3 | 18.01.–24.01. | Sa 23.01. | Sa 16.01. |
| KW 4 | 25.01.–31.01. | Sa 30.01. | Sa 23.01. |
| KW 53 | 01.01.–03.01. | Sa 02.01. | Sa 26.12.2026 |

Summe: **31 Gerichtstage** lagen im Bestand vor dem Einkaufstag. Der
Dezember-Plan zeigte dasselbe Bild (KW 51, 14.–20.12., Kopf „Einkauf Sa 19.12.“
→ sechs von sieben Tagen werden vor dem Einkauf gekocht).

Ursache: der Einkaufstag wurde aus dem Wochentag der ISO-Woche abgeleitet
(Samstag *derselben* Woche) statt aus dem letzten Einkaufstag *vor* dem ersten
Gericht.

**Fix (`c5d7f94`):** `grocery_engine.compute_shopping_date()` nimmt den
jüngsten geplanten Einkaufstag ≤ früheste Mahlzeit der Liste; alle Zeiträume
kommen aus den echten `MealSlot.date`-Werten. Die API liefert neu
`shopping_date`, `covers_from`, `covers_until` (Einzelabruf, Liste,
Generieren), damit die Kopfzeile nicht mehr selbst rechnen muss.

**AK-Messung:** „Alle Gerichte einer Liste liegen am oder nach dem
Einkaufsdatum“ → über KW 49, 50, 51, 52, 53 und KW 1 (inkl. Monatsgrenze
30.11.2026 und Jahreswechsel 28.12.2026→03.01.2027): **0 Verstöße**.
KW 51/2026: Gerichte 14.12.–20.12., `shopping_date = 12.12.2026`.
Tests: `tests/test_spr006_einkaufsdatum.py` (12 Tests, Wochen-/Monats-/
Jahresgrenzen + API-Feld).

---

## SPR-012 – Dubletten, Normalisierung, Plural, Kategorien

**Reproduziert: ja.**
Bestand (Plan `4bf37446-…`): KW 1 33 Posten mit **1 Dubletten-Gruppe (Öl)**,
KW 2 38 Posten / **1** (Öl), KW 3 39 Posten / **1** (Öl).
Im Dezember-Plan zusätzlich in *einer* Liste: `Paprikapulver 0,55 TL`,
`Paprikapulver (edelsüss) 0,28 TL`, `Paprikapulver (edelsüß) 0,83 TL`,
`Paprikapulver edelsüß 0,55 TL` (vier Zeilen für ein Gewürz), `Pfeffer` +
`Pfeffer (grob)` + `Schwarzer Pfeffer`, `Knoblauch 2 Zehe` (Singular),
`Gekochter Reis (vom Vortag)` als Einkaufsposten, `Kabeljaufilet` unter
`Fleisch`, `Zitronensaft` unter `Obst`, `Rinderbrühe` unter `Gewürze`.

**Fix (`67ef639`):**
- `canonical_ingredient()` / `canonical_category()`: Synonyme und
  Schreibweisen landen auf einem Artikel (Ei/Eier, Paprika edelsüß ↔
  Paprikapulver (edelsüß), Öl/Olivenöl/Rapsöl/Pflanzenöl, Schwarzer Pfeffer ↔
  Pfeffer, Kreuzkümmelsamen ↔ Kreuzkümmel), Umlaute statt ae/oe/ue,
  Klammerzusätze mit Menge/Zubereitung fliegen raus.
- Kategorie-Korrekturen (Knoblauch → Gemüse, Zitronensaft/Rinderbrühe →
  Vorrat & Konserven, Kabeljau/Lachs → Fisch).
- Pluralformen (`5 Dosen`, `10 Zehen`, `2 Prisen`), gemischte Einheiten in
  eine Einheit (`Karotten 250 g + 3 Stück` → `450 g`).
- Vorratsabgleich über den kanonischen Namen; „Gekochter Reis (vom Vortag)“
  ist ein Rest.

**AK-Messung:** neu aggregierte Liste (28 Posten): **0 doppelte Namen**
(vorher 1–4). Stichproben: `Ei 1 Stück + Eier 3 Stück` → `Eier 4 Stück`;
`5 Dose` → `5 Dosen`; `10 Zehe` → `10 Zehen`; `Kaese (geriebener käse)` →
`Käse`; `Kidneybohnen (dose) (1 Dose)` → `Kidneybohnen`.
Tests: `tests/test_spr012_normalisierung.py` (36 Tests, u. a. 7
Ersatzschreibungen, 6 Pluralfälle, 8 Kategorie-Fälle).

---

## SPR-036 – Rundung/Einheiten nach Tausch & Neuplanung

**Reproduziert: ja.** Bestand: KW 1 **1 von 33** Posten mit mehr als einer
Nachkommastelle, KW 2 **2 von 38**, KW 3 **2 von 39**; zusätzlich 5/4/3
Posten mit `TL ≥ 6` („Tomatenmark (10 TL)“) und 1–3 Misch-Einheiten
(`Zwiebeln (40 g + 0,25 Stück)`). Die gemeldeten Fälle
(`Karotten (251,25 g + 3,35 Stück)`, `Naturjoghurt (3, 5%)`) entstehen, weil
der Persist-Pfad Rohsummen ungerundet übernahm und Klammern mit Komma als
Varianten-Zusatz wieder anhängte.

Ursache: wie im Ticket vermutet zwei Codepfade – Aggregation/Formatierung war
zwischen Listenerstellung und Nachgenerierung dupliziert.

**Fix (`67ef639`, gemeinsam mit SPR-012, weil beide denselben Codepfad
betreffen):** ein `GroceryAggregator` für *alle* Wege (Listenerstellung,
Neuplanung, Tausch). Rundung, Einheitenumrechnung, Plural und Benennung
passieren nur in `finish()`. `_format_quantity` liefert max. eine
Nachkommastelle, TL ab 2 EL wird als EL ausgedrückt.

**AK-Messung:** neu aggregiert: **0 von 28** Posten mit mehr als einer
Nachkommastelle (vorher bis 2 pro Liste), **0** Posten mit `TL ≥ 6`
(vorher 3–5), 3 Misch-Einheiten – ausschließlich nicht umrechenbare Paare
(`Petersilie 3,8 TL + 1 Bund`, `Pfeffer 0,5 TL + 2 Prisen`,
`Salz 0,6 TL + 2 Prisen`), also keine `g + Stück`-Zeilen mehr.
Liste vor/nach einem Tausch: identische Regeln (Test
`test_liste_nach_tausch_hat_gleiche_formatierungsregeln`), `Tomatenmark`
bleibt in `EL`.
Tests: `tests/test_spr036_aggregation.py` (7 Tests).

---

## SPR-035 – Tausch setzte die Häkchen zurück

**Reproduziert: ja.** Kontrollmessung mit dem alten Pfad (Liste + Items löschen,
neu erzeugen) auf der Test-DB: 4 von 4 abgehakten Artikeln → **0 von 4**
Häkchen erhalten, neue Listen-ID.

**Fix (`29d7739`):** `sync_grocery_list_for_week()` vergleicht die neu
aggregierten Posten mit der bestehenden Liste (Schlüssel: kanonischer
Zutatenname) und schreibt nur die Differenz: unveränderte Zeilen bleiben
komplett unangetastet, kleinere Mengen behalten den Haken, größere Mengen bei
abgehakten Artikeln setzen den Artikel wieder offen mit Hinweis
`+X <Einheit> nachkaufen`, neue Artikel kommen dazu, wegfallende verschwinden.
Der Swap ruft nur noch diesen Pfad auf; die Liste selbst bleibt bestehen.

**AK-Messung:** 8-Posten-Liste, 4 Artikel des *nicht* getauschten Gerichts
abgehakt → nach dem Tausch **4/4 Häkchen erhalten**, gleiche Listen-ID,
weiterhin 8 Posten (4 Zutaten des getauschten Gerichts entfernt, 4 neue
ergänzt). Mengenerhöhung: abgehakter Artikel wird wieder offen und trägt
`+<Delta> g nachkaufen` (Test `test_erhoehte_menge_setzt_haken_zurueck_mit_hinweis`).
Tests: `tests/test_spr035_haken.py` (3 Tests).

---

## Hinweise / Abweichungen vom Scope

- **`backend/app/services/swap_service.py`** musste mit angefasst werden: der
  Fix für SPR-035 ist ein Löschblock in genau dieser Datei (Liste + Items
  wurden dort gelöscht, bevor die Engine lief). Der Eingriff ist auf diesen
  Block begrenzt (Delete → `sync_grocery_list_for_week`); `plan_generator.py`
  und alles unter `frontend/` blieben unverändert.
- **`backend/app/schemas/api.py`**: drei optionale Felder
  (`shopping_date`, `covers_from`, `covers_until`) am `GroceryListOut`, nötig
  für die Kopfzeile „Einkauf Sa 12.12.“. Rein additiv.
- **Ein Commit für SPR-012 und SPR-036**: beide Tickets sind derselbe
  Codepfad (Normalisierung ist Voraussetzung der Aggregation); getrennte
  Commits hätten einen Zwischenstand erzeugt, in dem die Tests des jeweils
  anderen Tickets rot sind. Commit-Nachricht nennt beide IDs; je Ticket gibt
  es eine eigene Testdatei und einen eigenen AK-Messwert.
- **`data/pin_queue.json`** wurde nicht committet (fremde Änderung im
  Working Tree).
- **Keine Migration**: der Einkaufstag wird berechnet, nicht gespeichert.
- Bekannte Restpunkte außerhalb dieser Tickets: Feiertagsverschiebung des
  Einkaufstags (SPR-007, nicht im Auftrag) und die Frontend-Kopfzeile, die
  `shopping_date` noch nicht nutzt (Frontend-Scope eines anderen Agenten).
