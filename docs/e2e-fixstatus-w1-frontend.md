# W-1 (Frontend) – Fixstatus E2E 14.12.2026

Stand: 2026-12-15 · Basis: Repo-HEAD `bc6429d` + 10 Fix-Commits · Umgebung: Testinstanz (`http://192.168.178.188:3100`, Dev-Server mit HMR) · **kein Prod-Deploy, kein Container-Rebuild, keine Backend-Änderung**
`./node_modules/.bin/tsc --noEmit` → **grün** (leere Ausgabe, exit 0)

Scope: nur `frontend/app/**` und `frontend/lib/**`. `frontend/app/lib/format.ts`, `backend/**` und `data/pin_queue.json` wurden nicht angefasst.

## Tickets

| Ticket | Fix-Commit | AK-Nachweis (gemessen) |
|---|---|---|
| **SPR-005** Rezeptlink ohne Multiplier | `6d0df2c` | `GET /today` liefert `servings_multiplier = 1.85`; `GET /recipes/{id}` → `servings 4.0`, `GET /recipes/{id}?multiplier=1.85` → `servings 7.4` (= Planportionen). Beide Dashboard-Links (Heute-Karte, Wochenvorschau) tragen jetzt `?multiplier=`. |
| **SPR-010** Monats-Tabs / Kopplung | `3ac65c1` | API-Reihenfolge `1/2027 · 11/2026 · 12/2026` → UI-Reihenfolge `11/2026 · 12/2026 · 1/2027` (Modulprobe `sortierePlaene`). URL-Schema `?month=2026-12&week=3` im Code (`monatsSchluessel` → `2026-12`). |
| **SPR-011** „Monat aktualisieren” | `3ac65c1` | Dialogzahlen aus Live-Daten: **31 Mahlzeiten** (Slots der 5 Planwochen), **0 abgehakte Artikel** (Summe über die Einkaufslisten der Plan-KWs 49–53). „Fortfahren” rot (`bg-sprossa-error`), getrennt durch `border-t-2`; Seiten-Button sekundär (Outline). |
| **SPR-013** Login-Status auf öffentlichen Seiten | `edf168a` | `GET /auth/me` → 200 mit Cookie, 401 ohne. Ausgelieferte HTML-Seiten: `/` und `/feedback` enthalten **0×** „Anmelden”; 404 mit Cookie **3×** „Zum Dashboard”, **0×** „Anmelden”; ohne Cookie **1×** „Anmelden”, 0× „Zum Dashboard”. |
| **SPR-016** Zahlen-/Datumsformat | `68a21b4`, `2063c7c` | `formatPortions(6.7)` → `6,7`; `formatPortions(7.40000000001)` → `7,4`; `formatMultiplier(1)` → `×1,00`, `formatMultiplier(0.85)` → `×0,85`; `formatNumber(3.3500000001,2,2)` → `3,35`; `formatNumber(1234.5,0,1)` → `1.234,5`. |
| **SPR-018** Tag-Filter mit ~130 Einträgen | `0beb861` | Chips aus `GET /meta/vocabulary` (127 Tags in 4 Gruppen: Küche 31, Ernährung 3, Saison 5, Gang 41) + 14 EU-Allergene als „ohne …”. Mehrfachfilter gemessen: `vegan` 88 → `vegan ohne soja` 80; `ohne gluten` 196; `≤ 45 Min` 413 → `≤ 60 Min` 493. Filter+Suche in der URL (`?q=&tag=&ohne=&time=&geplant=1`). |
| **SPR-019** Suche zu strikt | `0beb861` | Gegen die 545 Live-Rezepte: „käse spätzle” **3 Treffer** (alt: Substring-Suche 0), „haehnchen” **68** (alt 0), „spätzle” 4. Normalisierung: `Käse-Spätzle` → `kaese spaetzle`. |
| **SPR-023** Einkaufsliste (UI/URL) | `96af453` | `?week=…` wird geschrieben und beim Laden bevorzugt. Erledigte: `line-through` + `opacity-90` + einklappbares „✓ Erledigt (n)” je Gang. Dashboard-Zähler KW 51: **33 Artikel → 24** (9 „Hast du da”/Pantry abgezogen, 0 abgehakt). |
| **SPR-024** „Woche 1–5” vs „KW 51” | `a23dcf4` | `kwRange(14.12.2026)` → `KW 51 · 14.–20.12.`; `07.12.2026` → `KW 50 · 7.–13.12.`; Monatswechsel → `KW 53 · 28.12.–03.01.2027`; `04.01.2027` → `KW 1 · 4.–10.01.2027`. Verwendet in Plan-Chips, Einkaufs-Chips und Überschrift. |
| **SPR-029** Seitentitel | `f514f47` | Titel je Route im ausgelieferten HTML: `/dashboard` „Dashboard – Sprossa”, `/dashboard/plan` „Monatsplan – Sprossa”, `/dashboard/grocery` „Einkaufsliste – Sprossa”, `/dashboard/recipes` „Rezepte – Sprossa”, `/feedback` „Wunschliste – Sprossa”, `/feedback/board` „Board-Verwaltung – Sprossa”, `/login` „Anmelden – Sprossa”, `/impressum` „Impressum – Sprossa”, 404 „Seite nicht gefunden – Sprossa”. Dynamisch clientseitig: Einkaufsliste → „Einkaufsliste KW 51 – Sprossa”, Rezept → „{Rezeptname} – Sprossa”. |
| **SPR-031** Admin-Login öffentlich verlinkt | `0a7c43b` | Öffentliches `/feedback`-HTML enthält **0×** „Board-Verwaltung”. `/feedback/board` liefert `robots noindex, nofollow`. Kein Default-User „sprossa” mehr, **kein** `sessionStorage` mehr (nur React-State), Lockout nach 5 Fehlversuchen (60 s). |

## Ist-Zustand je Ticket (Fundstellen vor dem Fix)

- **SPR-005** `frontend/app/dashboard/page.tsx:232` – `href={/dashboard/recipes/${m.recipe_id}}` ohne `?multiplier=`; Wochenvorschau `:308` verlinkte nur den Titeltext, ebenfalls ohne Multiplier.
- **SPR-010** `frontend/app/dashboard/plan/page.tsx:351-367` – Tabs in API-Reihenfolge (`plans.filter((_, i) => i < 12)`), `selectPlan()` setzte `genMonth/genYear` nicht; `<select>` bei `:314` war die zweite, einseitig gekoppelte Quelle; `★` bei `:362`; keine URL-Spiegelung.
- **SPR-011** `frontend/app/dashboard/plan/page.tsx:122-130` – Dialogtext ohne Zahlen; „Fortfahren” `bg-sprossa-green`; Button auf der Seite ebenfalls grün; keine Optionen, kein Toast.
- **SPR-013** `frontend/app/Header.tsx:60-71` – `inApp ? … : Anmelden/Starten`, ohne jede Session-Prüfung; `frontend/app/not-found.tsx:27-32` fester „Anmelden”-Link.
- **SPR-016** `dashboard/page.tsx:228` (`${portionen} Portionen` → „6.7”), `plan/page.tsx:34` (`toFixed(1)`), `profile/page.tsx:614/620` (`toFixed(2)` → „×1.00”, „3.35”), `recipes/[id]/page.tsx:53` eigene `toFixed`-Kette.
- **SPR-018** `frontend/app/dashboard/recipes/page.tsx:169-178` – ein `<select>` mit allen Tag-Slugs aus den Rezepten, ohne Gruppierung, Allergene mit drin; „Max. Zeit” endete bei 45.
- **SPR-019** `frontend/app/dashboard/recipes/page.tsx:96` – `params.set("search", …)` → Backend `Recipe.title.ilike('%…%')` (`backend/app/repositories/recipe.py:62-67`) = Substring über den ganzen Suchstring.
- **SPR-023** `frontend/app/dashboard/grocery/page.tsx:389-430` – keine URL, Erledigte nur `line-through` im selben `<ul>`; `dashboard/page.tsx:138` zählte `items.length` inkl. `is_pantry`.
- **SPR-024** `plan/page.tsx:389` „Woche {week_number}”; `grocery/page.tsx:117-122` „KW {week}”.
- **SPR-029** Nur `app/layout.tsx:16-19` mit `title.default` + Template; keine Route exportierte `metadata`.
- **SPR-031** `frontend/app/feedback/page.tsx:412-416` öffentlicher Link; `feedback/board/page.tsx:46` `useState("sprossa")`, `:72-84` `sessionStorage.getItem("sprossa_board_auth")`, `:106` `setItem`, keine Sperre, kein noindex.

## Offene Backend-Abhängigkeiten (nicht selbst gebaut)

1. **SPR-011 – „nur ab morgen neu planen” / „getauschte Gerichte behalten”.** Der Dialog sendet `only_from_tomorrow` und `keep_swaps`; `MonthlyPlanCreate` (`backend/app/schemas/api.py:226`) kennt beide Felder nicht, Pydantic verwirft sie still. Der Generator (`app/services/plan_generator.py`) baut den Monat komplett neu, inklusive vergangener Tage. **AK-Teil „laufender Monat lässt vergangene Tage unverändert” ist damit noch offen** – dafür braucht `POST /plans/generate` ein `from_date` und Swap-Erhalt.
2. **SPR-011 – „Rückgängig” nach der Neuplanung.** Der Toast existiert, hat aber bewusst keinen Undo-Knopf: der alte Plan wird per Upsert ersetzt (`generate_and_persist_monthly_plan`), es gibt keinen Endpunkt, der ihn 24 h vorhält. Nötig: Plan-Versionierung + `POST /plans/{id}/restore`.
3. **SPR-019 – Suche in Zutaten.** `RecipeOut` der Listen-Route enthält keine Zutaten, und `/recipes` kennt nur einen `tag` plus eine Substring-Suche. Clientseitig ist das Maximum umgesetzt (Titel, Beschreibung, Tag-Labels). Für Zutaten + Fuzzy braucht es `pg_trgm`/`ILIKE` über `RecipeIngredient` und Token-Parameter.
4. **SPR-018 – serverseitige Filterung.** Mehrfach-Tags und Allergen-Ausschluss laufen über den einmal geladenen Katalog (545 Rezepte). Bei deutlich größerem Katalog gehört das als `tags[]=…&without_allergens=…` ins Backend.
5. **SPR-031 – Admin-Rolle und Rate-Limit.** `UserOut` (`schemas/api.py:39`) hat kein `role`/`is_admin`; der Link bleibt deshalb für alle verborgen (fail-safe, er erscheint derzeit bei niemandem). Das Rate-Limit/Lockout auf den Board-Login ist nur clientseitig (5 Versuche/60 s) – ein echter Schutz über IP/Account muss in `app/routes/feedback_board.py` sitzen.
6. **SPR-031 – eigenes Login statt Basic-Auth.** Empfehlung aus dem Ticket (Admin-Rolle am normalen Konto) ist ein Backend-Thema.
7. **SPR-023 – Archiv-Sortierung nach Jahr.** Die Archiv-/KW-Sortierung der Einkaufslisten (`grocery-lists`, `iso_year`) läuft laut Ticket in einem anderen Strang im Backend; die UI-Schreibweise ist gefixt, die Sortierung selbst nicht.

## Einschränkungen (ehrlich)

- **Kein Browser-Login möglich.** Der Browser-Vault hat keine gespeicherten Zugänge, und Passworteingabe ist in diesem Tool unzulässig. Alle AKs zu eingeloggten Ansichten sind deshalb über (a) Live-API-Proben mit Session-Cookie (`curl`), (b) ausgelieferte HTML-Proben und (c) Modulproben der tatsächlich ausgelieferten Frontend-Module (`node --experimental-strip-types` gegen `frontend/lib/*.ts` und `app/lib/*.ts` mit Live-JSON) belegt – **nicht** durch einen Klick-Test im DOM. Konkret nicht per DOM geprüft: Optik des Neuplanungs-Dialogs, das Aufklappen von „Erledigt (n)”, die Chip-Auswahl.
- **SPR-011 AK 2** (vergangene Tage unverändert) ist ohne Backend-Support nicht erreichbar – siehe Abhängigkeit 1.
- **SPR-013** ist auf `/` und `/feedback` durch „die Zeichenfolge kommt im HTML nicht mehr vor” belegt (der Header rendert erst nach der Session-Prüfung). Das ist die stärkere Aussage als „bei mir war es richtig”, aber kein Screenshot.
- **`/dashboard`-Titel**: Das Root-Template (`%s · Sprossa`) wird für die neuen Routen nicht genutzt – die Layouts setzen `absolute`-Titel, weil das Ticket „– Sprossa” verlangt.

## Verifikationsbefehle (Nachvollziehen)

```bash
cd /home/mrjaws/monatsmenue/frontend && ./node_modules/.bin/tsc --noEmit   # grün

# Titel je Route
for u in /dashboard /dashboard/plan /dashboard/grocery /dashboard/recipes /feedback /feedback/board /login /gibt-es-nicht; do
  printf '%-22s ' "$u"; curl -s "http://192.168.178.188:3100$u" | grep -o '<title>[^<]*' | head -1; echo; done

# SPR-013: „Anmelden" im HTML
curl -s http://192.168.178.188:3100/ | grep -c '>Anmelden<'          # 0
curl -s -b <cookie> http://192.168.178.188:3100/nichtda | grep -c 'Zum Dashboard'  # 3

# SPR-031: noindex + kein öffentlicher Link
curl -s http://192.168.178.188:3100/feedback/board | grep -o 'name="robots"[^/]*'
curl -s http://192.168.178.188:3100/feedback | grep -c 'Board-Verwaltung'   # 0

# SPR-019/010/016/024: Modulproben
node --experimental-strip-types <messung.mjs>   # Skripte: cache/scratch/messung*.mjs
```
