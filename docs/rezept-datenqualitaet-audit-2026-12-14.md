# Rezept-Datenqualität — Audit 14.12.2026 (SPR-020 / SPR-021)

Read-only Audit gegen die Test-DB (`sprossa_test`, 545 Rezepte). Kein Schreibvorgang.
Erstellt von @sprossa-pm; Skript: `~/.hermes/profiles/sprossa-pm/cache/scratch/rezept_audit.py`.

**Zweck:** Belegen, wie groß der Dubletten- und Metadaten-Aufwand wirklich ist, bevor
Datenpflege (Migration/Retag) beauftragt wird.

---

## SPR-020 — Rezept-Dubletten: 108 Kandidaten-Paare

Methode: Titel-Token-Jaccard ≥ 0.6 **oder** (Titel ≥ 0.4 **und** Zutaten-Überlappung ≥ 0.6).
Das ist eine **Kandidatenliste, kein Fehlerurteil** — Varianten können gewollt sein.

Härteste Fälle (Titel praktisch identisch):

| Titelähnlichkeit | Zutatenüberlappung | Paar |
|---|---|---|
| 1.00 | 0.54 | „Pizza Prosciutto e Funghi (Schinken und Pilze)" ↔ „Pizza Prosciutto e Funghi" |
| 1.00 | 0.50 | „Teriyaki-Hähnchen mit Reis und Brokkoli" ↔ „Hähnchen Teriyaki mit Reis und Brokkoli" |
| 1.00 | 0.50 | „Hähnchen Teriyaki mit Reis und Brokkoli" ↔ „Hähnchen Teriyaki mit Brokkoli und Reis" |
| 1.00 | 0.47 | „Teriyaki-Hähnchen mit Reis und Brokkoli" ↔ „Hähnchen Teriyaki mit Brokkoli und Reis" |
| 1.00 | 0.38 | „Chili con Carne (klassisch)" ↔ „Chili con Carne" |
| 1.00 | 0.36 | „Gebratener Reis mit Ei und Gemüse" ↔ „Gebratener Reis mit Gemüse und Ei" |
| 1.00 | 0.35 | „Polpette al Sugo" ↔ „Polpette al Sugo (Fleischbällchen in Tomatensauce)" |
| 1.00 | 0.18 | „Gebratene Nudeln mit Tofu und Gemüse" ↔ „Gebratene Nudeln mit Gemüse und Tofu" |
| 0.86 | 0.54 | „Falafel mit Hummus und Gemüse-Wrap" ↔ „Falafel-Patties mit Hummus und Gemüse-Wrap" |
| 0.83 | 0.29 | „Gebratene Nudeln mit Ei und Gemüse (Chow Mein Style)" ↔ „Gebratene Nudeln mit Gemüse und Tofu" |
| 0.83 | 0.00 | „Kürbis-Risotto mit Salbei und Parmesan" ↔ „Risotto mit Kürbis und Salbei" |

**Einordnung:** Die Teriyaki-Gruppe (3 Titel, 3 Paare) und die Nudel-Gruppe sind echte
Dubletten im Katalog. Die Lasagne-/Käsespätzle-Fälle aus dem E2E-Bericht (SPR-020 dort)
stecken ebenfalls in der Liste, sind aber über den Titel allein nicht eindeutig — sie
brauchen eine Zutaten-Sichtprüfung.

**Nächster Schritt (Entscheidung nötig):** zusammenführen (ein Rezept behalten, Referenzen
auf meal_slots umhängen) oder differenzieren (Titel/Beschreibung schärfen). Das ist eine
Daten-Migration mit FK-Umhängung — **nur mit Freigabe**, nicht im Rahmen eines Fix-Sprints.

---

## SPR-021 — fehlerhafte Metadaten

| Befund | Anzahl | Bewertung |
|---|---|---|
| **„schnell" bei > 30 Min Gesamtzeit** | **109** | klare Datenverletzung der Regel „schnell ≤ 30 Min"; Fix = Tag entfernen (UPDATE, keine Löschung) |
| **Zeit-Plausibilität: Schritt-Timer > 1,6× der angegebenen Gesamtzeit** | **53** | Untergrenze; „20 Min ruhen" zählt mit. Beispiele: Chili con Carne 80 Min angegeben / 155 Min in Schritten, Enchiladas Rojas 60/125, Risotto ai Funghi 45/77, Focaccia 40/80 |
| **Diät-Widersprüche (vegetarisch/vegan + Fleisch/Fisch)** | **0** | nach geschärfter Prüfung (siehe Lehre unten) |
| Fisch-Tag unter Fleisch-Kategorie | 0 | nicht reproduziert |

**Lehre (wichtig für alle künftigen Audits):** Die erste, naive Keyword-Prüfung meldete
**31** angebliche Diät-Widersprüche. Stichprobe von drei Fällen zeigte Fehlalarme durch
Teilstring-Treffer — „gehackte Tomaten" traf das Stichwort `hack`, „Rührei" das Stichwort
`ei`-Umfeld. Mit Wortgrenzen (`\b`) und ohne `hack`-Teiltreffer blieben **0**. Eine
Kennzahl aus einer Keyword-Heuristik ist erst dann meldbar, wenn geflaggte Fälle gelesen
wurden.

**Saison-Stichprobe (Ergänzung zu SPR-014):** 15 Rezepte im Katalog enthalten Spargel — sie
dürfen im Dezember/Januar nicht als Tausch-Vorschlag auftauchen (genau der E2E-Befund).

---

## Offene Entscheidungen

1. „schnell"-Tag: 109 Rezepte per UPDATE bereinigen? (Tag entfernen, Rezept bleibt)
2. Gesamtzeiten: 53 Rezepte korrigieren — Werte aus den Schritt-Timern neu berechnen oder
   händisch prüfen?
3. Dubletten: zusammenführen oder differenzieren? (Migration mit FK-Umhängung)
