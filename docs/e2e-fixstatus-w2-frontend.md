# W-2 (Frontend/P2) – Fixstatus E2E 14.12.2026

Stand: 2026-12-15 · Umgebung: Testinstanz `http://192.168.178.188:3100` (Next-Dev-Server :3001, HMR) ·
**kein Prod-Deploy, kein Container-Rebuild, keine Backend-Änderung**
`./node_modules/.bin/tsc --noEmit` (in `frontend/`) → **grün**, exit 0 (nach dem letzten Commit erneut geprüft).

Scope: `frontend/app/**` (ohne `dashboard/recipes/page.tsx`), `frontend/lib/**` (ohne `app/lib/format.ts`,
`lib/recipe-filter.ts`). `backend/**` und `data/pin_queue.json` nicht angefasst.

Ausgangsbasis: `c100b63`-Vorgänger `e828de5`; alle Nachweise wurden nach dem letzten eigenen Commit
(`1da5d90`) am laufenden Dev-Server bzw. im eingeloggten Browser erneut abgerufen.

## Tickets

| Ticket | Fix-Commit | AK-Nachweis (gemessen) |
|---|---|---|
| **SPR-008** Cook-Once-Wortlaut | `cb82913` | Landingpage ausgeliefert (3100): `Reste von Montag` **2×** (RSC-Payload-Dopplung, sichtbar 1×), `zwei Kochtage pro Woche` **0×**, `ein Kochtag, ein Reste-Tag direkt am Folgetag` **2×**, Allergen-Claim `Alle 14 EU-Allergene` **2×** (unverändert, wie vorher). Profil (eingeloggt, Browser): „Gerichte werden doppelt gekocht und am **nächsten Tag als Reste** erneut serviert – das spart Zeit und Geld." Plan: Legende `🔄 = Reste vom Vortag` sichtbar; Slots zeigen `🔄 Reste von Montag` / `🔄 Reste von Mittwoch` (statt nur Icon). Logik unverändert (`is_repeat` aus dem Backend). |
| **SPR-009** Portionsfaktoren | `0a2802c` | Profil mit zwei 7-jährigen Kindern: beide `Vorschlag: ×0,50` (identisch; `ageBasedPortionFactor(7)=0.5`). Gespeicherte Abweichung wird als `manuell angepasst` markiert, Slider-Bewegung setzt die Markierung ebenfalls; „Zurücksetzen" stellt den Altersvorschlag wieder her (Messung: Badge-Kette `automatisch,manuell angepasst,automatisch,automatisch` → nach Reset `automatisch,automatisch,automatisch,automatisch`). |
| **SPR-015** persistente Navigation | `c100b63` | Eingeloggt auf `/dashboard`: **2** `nav[aria-label="Hauptnavigation"]` (Desktop-Top-Nav + Mobile-Tab-Bar, dieselbe Ziel-Liste aus `frontend/lib/app-nav.ts`), aktives Ziel `Heute✓` mit `aria-current="page"`. Doppelte Content-Links entfernt: `Einkaufsliste` **1×**, `Dashboard`-Rücklink **0×** (vorher je Seite einer), Profil-Button im Dashboard-Kopf entfernt. Auf `/dashboard/plan` erscheint `Plan✓` als aktiv. |
| **SPR-017** interne Tag-Slugs | `a908ce8` | Rezeptdetail „Bolognese mit Rotwein und Sellerie": Tags erscheinen als `Cook-Once`, `Familie`, `Kinderfreundlich`, `Saisonal`, `Winter`, `Italienisch`, `Fleisch`, `Meal-Prep` – **keine** Roh-Slugs (`cook_once`, `meal_prep`). Labels kommen aus `GET /meta/vocabulary` (dieselbe Quelle wie im Katalog), Fallback in `frontend/lib/recipe-tags.ts`. Rezept „Amerikanischer Kartoffelsalat" (Tags `gluten`,`laktose`): Allergene **nicht** als Chips, sondern `enthält: Gluten, Laktose`; 0× die Chips `gluten`/`laktose`. |
| **SPR-022** Tausch-Dialog Escape/Fokus | `ea6227b` | Dialog geöffnet → Fokus liegt im Dialog (`document.activeElement` = Dialog-Container). `Escape` → Dialog zu, Fokus zurück auf den auslösenden `Tauschen`-Button (`BUTTON|Tauschen`). Klick auf das Overlay → Dialog zu. |
| **SPR-025** Profil-Semantik/Forms/Dirty-State | `79b1d24` | 48 Chips mit `aria-pressed`, **alle** `type="button"`; Budget-Gruppe grün (kein `sprossa-terracotta` mehr im DOM), Auswahl überall grün + Häkchen. Kein 🇩🇪-Emoji im DOM (Deutsch-Chip mit `Flag`-Icon). Echtes Formular: Enter im Namensfeld (via `requestSubmit`) legt „Probe Kind (9 J.)" an. Sticky-Leiste erscheint bei Änderung („Ungespeicherte Änderungen" + Speichern/Verwerfen, `position:fixed`, auf dem Handy oberhalb der Tab-Bar). Entfernen öffnet Bestätigungsdialog („Probe Kind entfernen?") statt sofortigem Löschen. |
| **SPR-026** Rezept-404-Layout | `f29dd9e` | `/dashboard/recipes/00000000-…-000000000000` (eingeloggt): 404-Layout mit Spross-Marke, `404`, „Dieses Rezept gibt es nicht (mehr)" und Button **„Zu den Rezepten"** (+ „Zum Dashboard"). **Offen:** HTTP-Status ist **200** (Client-Route) – echtes 404 braucht eine Server-Komponente/Middleware, siehe unten. |
| **SPR-027** Kleinigkeiten + Wake-Lock | `047ce0d` | Wunschliste: `{n} Eintrag/Einträge` (Singular bei 1). Kochmodus Schritt 1: `ZUTATEN FÜR DIESEN SCHRITT` mit `800 g Kartoffeln (festkochend)`, `1 TL Salz` (Wortstamm-Match, sonst aufklappbare Gesamtliste). Wake-Lock: `navigator.wakeLock.request("screen")` + `visibilitychange`-Reaktivierung im Code; im Test-Browser ist `'wakeLock' in navigator === false` (Headless ohne API) – Modus bleibt nutzbar. Bewertung: Klick auf 👍 → sichtbarer Status „Danke, wir planen es öfter ein." |
| **SPR-028** Accessibility-Labels | `13ee818` | Einkaufsliste: **35/35** Checkboxen mit `aria-label` („Avocado abhaken", …). Rezeptdetail: **14/14** Zutaten-Checkboxen mit Label. Slider: `Portionsfaktor für <Name>` (4/4), Haushaltsname mit `<label for="haushaltsname">`, Tausch-Optionen mit `aria-label` inkl. Zeit („… wählen, 25 Minuten"). |
| **SPR-039** Undo-Toast | `1da5d90` | Toast-Lebensdauer gemessen (Poller im Seitenkontext): verschwindet nach **13 806 ms** (12 000 ms Timer + API-Latenz; vorher 6 000 ms). Mit `mouseover` auf dem Toast nach **15 s** noch sichtbar (Pause bei Hover/Fokus). „Nächste Aktion" (Dialog öffnen/schließen) räumt ihn ab. Plan-Bereich hat `pb-32 sm:pb-24` → Toast überdeckt die Sonntagszeile nicht mehr. „Zuletzt getauscht: Beyond Burger (veggie BBQ) statt Hähnchen-Taco-Pfanne …" erscheint am Slot, `Original wiederherstellen` setzt das Gericht zurück und entfernt den Verlaufseintrag. |

## Fundstellen (vor dem Fix)

- **SPR-008** `app/dashboard/profile/page.tsx:561` („übernächsten Tag"), `app/page.tsx:55` (`"Curry-Reis-Bowl (Reste)"`), `app/page.tsx:72` („zwei Kochtage pro Woche"), `app/dashboard/plan/page.tsx:617` (nur `🔄`-Icon ohne Legende).
- **SPR-009** `app/dashboard/profile/page.tsx:149-157` (gespeicherter Faktor ohne Kennzeichnung), `:602-623` (Slider ohne „manuell"/Reset).
- **SPR-015** `app/dashboard/TabBar.tsx:29` (`sm:hidden` – Desktop ohne Navigation), `app/dashboard/page.tsx:195-208` (Profil-Button), `:262-284` + `:356-366` (doppelte Link-Blöcke), `← Dashboard`-Links in `plan:466`, `grocery:377`, `recipes:198`, `profile:388`.
- **SPR-017** `app/dashboard/recipes/[id]/page.tsx:197` (`recipe.tag_labels || recipe.tags` – Detail liefert keine `tag_labels` → Roh-Slugs), Allergen-Block nur bei `allergen_labels` (vom Detail nie geliefert).
- **SPR-022** `app/dashboard/plan/page.tsx:639-688` (Dialog ohne Escape/Fokus-Handling; Overlay-Klick schon vorhanden).
- **SPR-025** `app/dashboard/profile/page.tsx:424-437, 502-553, 582-594, 630-633` (Chips ohne `aria-pressed`/`type`, Budget terracotta), `:407-413` (kein `<form>`), `:638-645` (Speichern ganz unten), `:403` (Entfernen ohne Rückfrage), `:41-47` (🇩🇪 im Label).
- **SPR-026** `app/dashboard/recipes/[id]/page.tsx:122` (`<p>Rezept nicht gefunden.</p>`).
- **SPR-027** `app/feedback/page.tsx:328` („{n} Einträge"), `CookMode.tsx` (keine Zutaten im Schritt), `recipes/[id]/page.tsx:282-304` (kein Feedback nach Bewertung).
- **SPR-028** `grocery/page.tsx:496` (Checkbox ohne Namen), `recipes/[id]/page.tsx:230` (Checkbox ohne Namen), `profile/page.tsx:607` (Slider ohne Label), `:395` (Haushaltsname ohne Label), `plan/page.tsx:660` (Optionsbuttons ohne `aria-label`).
- **SPR-039** `plan/page.tsx:415-419` (6 s), `:691-705` (Toast ohne Pause/Abstand), kein Verlauf am Slot.

## Offene Backend-/Server-Abhängigkeiten (nicht in diesem Scope)

1. **SPR-026 – HTTP 404:** Die Route ist eine Client-Komponente; Next antwortet mit 200. Für einen echten 404-Status
   braucht es eine Server-Komponente mit `notFound()` vor dem Rendern (oder Middleware-Validierung der ID).
2. **SPR-017 – strukturierte Allergene im Detail:** `GET /recipes/{id}` liefert weder `allergens` noch
   `allergen_labels` (nur `tags` mit gemischten Slugs). Die UI leitet „enthält: …" derzeit aus den
   Allergen-Slugs der Vokabelliste ab (plus Altbestand `laktose`, `nuesse`). Sobald SPR-002 die Felder liefert,
   greift der vorhandene Zweig `recipe.allergen_labels` ohne weitere UI-Änderung.
3. **SPR-039 – persistenter Tausch-Verlauf:** „Zuletzt getauscht" lebt in der Sitzung (React-State). Ein Verlauf,
   der Reload/Nutzerwechsel überlebt, braucht ein Backend-Feld am Slot (z. B. `previous_recipe_id`).
4. **SPR-027 – Wake Lock:** funktioniert nur in sicheren Kontexten (HTTPS/localhost); die Testinstanz läuft über
   `http://192.168.178.188:3100` (nicht „secure"), der Test-Browser hat `navigator.wakeLock` nicht. Code ist
   defensiv (try/catch), Prod unter HTTPS ist der Wirkungsort.
5. **SPR-008 – Landingpage:** `app/page.tsx` ist ein statischer Export (`scripts/build_landing.sh`). Die
   Testinstanz zeigt den neuen Wortlaut (Dev-Server), der Live-Deploy braucht Rebuild + Deploy – bewusst nicht
   Teil dieses Auftrags.

## Geänderte Dateien

- `frontend/lib/app-nav.ts` (neu), `frontend/lib/recipe-tags.ts` (neu)
- `frontend/app/dashboard/TopNav.tsx` (neu), `frontend/app/dashboard/TabBar.tsx`, `frontend/app/dashboard/layout.tsx`
- `frontend/app/dashboard/page.tsx`, `plan/page.tsx`, `profile/page.tsx`, `grocery/page.tsx`, `recipes/page.tsx`
- `frontend/app/dashboard/recipes/[id]/page.tsx`, `frontend/app/dashboard/recipes/[id]/CookMode.tsx`
- `frontend/app/feedback/page.tsx`, `frontend/app/page.tsx`
