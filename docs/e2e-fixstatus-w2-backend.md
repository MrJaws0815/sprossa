# E2E-Fixstatus Welle 2 – Backend (SPR-007 / 045 / 047 / 048)

Stand: 14.12.2026 · Branch `main` · Basis `e828de5`
Test-Instanz: `sprossa-test-backend` (Altzustand, Port 8100), Test-DB `sprossa_test`.
Messungen am Fix: lokaler uvicorn auf Port 8101 gegen **probe-DB**
`sprossa_probe_w2` (Kopie von `sprossa_test`), Migrationen dort angewendet.
Container wurden nicht neu gebaut/gestartet, `seed.py` nicht ausgeführt.

| Ticket | Commit | Kurz |
|---|---|---|
| SPR-007 | `e24efbf` | Feiertagskalender, Einkaufstag wird vorgezogen |
| SPR-045 | `2c2df71` | `only_from_tomorrow`, `keep_swaps`, 24-h-Undo |
| SPR-047 | `8a5a5a5` | `role`/`is_admin`, Login-Sperre, `X-Robots-Tag` |
| SPR-048 | `8d3f5bb` | Archiv/Sortierung nach (ISO-Jahr, KW) bzw. Einkaufstag |

Migrations (angelegt, **nicht** angewendet – PM wendet nach Review an):
* `e2f3a4b5c6d7` – `plan_snapshots`, `meal_slots.manually_swapped_at`
* `f3a4b5c6d7e8` – `users.role` (Default `'user'`)

Beide wurden auf der Probe-DB (`sprossa_probe_w2`) erfolgreich angewendet
(`alembic upgrade head` → `f3a4b5c6d7e8`, Spalten/Tabelle verifiziert).
Hinweis: `alembic upgrade head` auf einer **leeren** DB scheitert bereits
vorher in der Alt-Kette (`waitlist` fehlt); das ist ein Bestandsproblem der
früheren Migrationen, nicht dieser beiden Revisionen.

---

## SPR-007 – Feiertage beim Einkaufstag

**Reproduktion (live, Altcode :8100, Konto `w2probe-84f03f64@example.com`):**
`GET /grocery-lists` → `KW53/2026 shopping_date=2026-12-26`,
`covers 2027-01-01..2027-01-03`. Kein Feld für eine Verschiebung.
Der 26.12.2026 (Samstag) ist 2. Weihnachtstag, der 25.12. auch – der letzte
Werktag davor ist Do 24.12.2026.

**Fix:** `grocery_engine.py`
* `_FESTE_FEIERTAGE` + `_BEWEGLICHE_FEIERTAGE` (Karfreitag, Ostermontag,
  Himmelfahrt, Pfingstmontag, Fronleichnam) für alle Jahre; Ostern über den
  Gauß-Algorithmus (`easter_sunday`), Buß- und Bettag berechnet.
* Optionale Länder-Feiertage (u. a. Heilige Drei Könige, Reformationstag,
  Allerheiligen, Frauentag, Fronleichnam) – Bundesland aus dem Profil
  (`bundesland` / `federal_state` / `state`, Kürzel oder Name).
* `shift_shopping_date()` zieht auf den letzten Nicht-Feiertag davor
  (25.12. → 24.12.; 01.01.2027 → 31.12.2026).
* `compute_shopping_date()` wendet das an; `schedule_for_grocery_list()`
  liefert `shopping_date_unshifted`, `shopping_date_shifted_reason='feiertag'`,
  `shopping_date_holiday`; `GroceryListOut` und `_schedule_gl` reichen sie durch.

**AK-Messung (live, Fix :8101):**
```
KW53/2026 shopping=2026-12-24  unshifted=2026-12-26  reason=feiertag
          holiday="2. Weihnachtstag"  covers=2027-01-01..2027-01-03
KW52/2026 shopping=2026-12-19  unshifted=None  (unverändert)
```
Unit-Tests: `tests/test_spr007_feiertage.py` (Dez/Jan, Ostern 2026–2028,
regionale Feiertage, Eigenschaft „kein Gericht vor dem Einkaufstag“).
`tests/test_spr006_einkaufsdatum.py` an die neue Regel angepasst
(KW 53 → 24.12.). `pytest -q`: **29 passed** (beide Dateien).

**Offen:** Frontend muss `shopping_date_shifted_reason`/`_holiday` anzeigen
(„wegen Feiertag vorgezogen“); Bundesland-Eingabe im Profil (Frontend).

---

## SPR-045 – Neuplanung: `only_from_tomorrow`, `keep_swaps`, Undo

**Reproduktion (live, Altcode :8100):**
* `POST /plans/generate` mit `only_from_tomorrow=true, keep_swaps=true`
  → 201, Antwort ohne diese Felder; nach der Neuplanung waren nur **5 von 31**
  Slots unverändert (alles neu gewürfelt).
* `POST /plans/{id}/restore` → **404 Not Found** (Route existierte nicht).

**Fix:** `routes/family.py`
* `MonthlyPlanCreate.only_from_tomorrow`, `.keep_swaps`.
* Vor jeder Neuplanung wird der alte Stand (Plan-Meta, Wochen, Slots,
  Einkaufslisten inkl. Häkchen) als JSON in `plan_snapshots` gesichert,
  24 h gültig; abgelaufene Snapshots werden beim Zugriff gelöscht.
* `only_from_tomorrow`: Slots mit Datum ≤ Ende der laufenden Woche werden aus
  dem Snapshot zurückgeschrieben (Rest gelöscht/ersetzt).
* `keep_swaps`: zusätzlich alle Slots mit `manually_swapped_at` (Event-Listener
  setzt den Zeitstempel, sobald `recipe_id` eines persistenten Slots geändert
  wird – `swap_service.py` blieb unangetastet).
* Einkaufslisten werden danach über denselben Aggregator neu berechnet
  (Wochenlisten per Diff → Häkchen bleiben; Monatslisten neu aufgebaut).
* `POST /plans/{id}/restore`: spielt den jüngsten gültigen Snapshot zurück
  (gleiche Plan-ID, IDs der Wochen/Slots/Listen bleiben), verbraucht ihn;
  ohne gültigen Stand → 404. Response enthält `undo`-Block.

**AK-Messung (live, Fix :8101, Plan `48c06fde…`, getauschter Slot 29.12.):**
```
generate (only_from_tomorrow+keep_swaps, reshuffle)
  → kept_days=20  kept_swaps=3  undo.available=true
vergangene Tage + laufende Woche identisch: 20/20
getauschter Slot 29.12. unverändert: ja
Zukunft neu: 8 von 11 Slots geändert
restore → 200, meal_slots_total=31, Stand 1:1 wie vor der Neuplanung
2. restore → 404 (Snapshot verbraucht)
```
Tests: `tests/test_spr045_neuplanung.py` (4 Tests, grün).

**Offen:** UI-Button „Rückgängig“ + 24-h-Hinweis (Frontend); Undo-Fenster ist
pro Plan, nicht pro Nutzer.

---

## SPR-047 – Admin-Rolle, Login-Sperre, `noindex`

**Reproduktion (live, Altcode :8100):**
* `GET /auth/me` → `{id,email,display_name,is_active,created_at}` – **kein**
  `role`/`is_admin`.
* 7× `PATCH /feedback/items/…` mit falschem Basic-Auth → `401,401,401,401,401,401,401`
  (kein 429/Lockout).
* `GET /feedback/items` → Header `x-robots-tag` **fehlt**.

**Fix:**
* `users.role` (String(20), Default `'user'`), `UserOut.role` + `is_admin`;
  `/auth/me` liest beides aus der DB (`is_admin = role == "admin"`).
* `feedback_board.py`: `require_board_admin` – 5 Fehlversuche / 15 Min pro
  IP-**Hash** (SHA-256, nie Klartext), dann 15 Min Sperre → **429** +
  `Retry-After: 900`; Erfolg setzt den Zähler zurück; andere IPs unberührt.
  Über `MM_BOARD_LOGIN_LIMIT` abschaltbar (Tests).
* `X-Robots-Tag: noindex, nofollow` serverseitig über eigene `APIRoute`-Klasse
  auf **allen** Board-Routen.

**AK-Messung (live, Fix :8101):**
```
/auth/me: role=user is_admin=False ; nach UPDATE users SET role='admin'
          → role=admin is_admin=True
Feedback-Fehlversuche: 401 401 401 401 401 429(Retry-After 900) 429
richtiges Passwort während der Sperre: 429 ; andere IP: 404 (Auth ok)
GET /feedback/items → X-Robots-Tag: noindex, nofollow
```
Tests: `tests/test_spr047_admin.py` (6 Tests, grün).

**Offen:** `DASHBOARD_PASSWORD` bleibt die Quelle für den Board-Login
(unverändert); Admin-Rolle ist noch nicht an eine Admin-UI gekoppelt
(Frontend). Der Sperr-Zähler liegt pro Prozess (In-Memory) – bei mehreren
Workern/Neustart zurückgesetzt; für den internen Login ausreichend, bei Bedarf
später nach Redis/DB.

---

## SPR-048 – Einkaufs-Archiv nach Jahr/Datum

**Reproduktion (live, Altcode :8100, Konto `w2probe-…`, 9 Listen Dez 2026 +
Jan 2027):** Frontend-Regel `week_number < aktuelle KW (51)` zählt **6** Listen
als „Archiv“ – darunter **alle vier Januar-2027-Listen (KW 1–4)**. Richtig
wären 2 (KW 50/2026, KW 49/2026). API lieferte kein `is_archive`, Sortierung
nur nach `generated_at`.

**Fix:** `routes/family.py`
* `is_archive` serverseitig = `covers_until < heute` – nicht „KW kleiner“.
* Sortierung absteigend: Einkaufstag, dann `(iso_year, week_number)`,
  bei gleicher Woche nach Segment; `GET /grocery-lists/{id}` trägt dasselbe Flag.
* `GroceryListOut.is_archive`.

**AK-Messung (live, Fix :8101):**
```
Archiv-Listen (is_archive): 2   (KW50/2026, KW49/2026)
Jan-2027-Listen im Archiv:  0
Reihenfolge: (2027,4) (2027,3) (2027,2) (2027,1) (2026,53) … (2026,49)
```
Tests: `tests/test_spr048_archiv.py` (3 Tests, grün).

**Offen:** Das Frontend filtert weiterhin selbst über `week_number < cw`
(`frontend/app/dashboard/grocery/page.tsx`) – es muss `is_archive` bzw.
`iso_year` verwenden, sonst bleibt der Archiv-Bucket im UI falsch. Backend-
Daten sind korrekt.

---

## Testlauf

`cd backend && flock /tmp/sprossa-pytest.lock ../venv/bin/python -m pytest -q`
→ **493 passed, 9 skipped** (0 failed).

Beobachtung: `tests/test_spr038_vielfalt.py::test_januar_2027_hat_keine_burrito_focaccia_linsen_haeufung`
war in einem von drei Volläufen rot, einzeln und im nächsten Vollauf grün –
Flake der Generator-Zufallsvariante (nicht Teil dieses Strangs, unverändert).

## Nicht committet / bewusst offen

* `data/pin_queue.json` (Arbeitsdatei, nicht Teil der Fixes).
* Probe-DB `sprossa_probe_w2` liegt noch im Test-Container (nur für die
  Messungen; Drop erfordert Freigabe). Kein Einfluss auf `sprossa_test`.
* Migrationen sind **nicht** auf `sprossa_test` angewendet.
