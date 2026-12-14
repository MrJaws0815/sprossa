# E2E-Fixstatus W-2: Tausch (SPR-014, SPR-043, SPR-044)

Stand: 14.12.2026 · Repo `monatsmenue` (main) · Test-DB `sprossa_test` (Port 5433)

## Messaufbau

Die Live-API auf `localhost:8100` läuft noch mit dem alten Container-Image; ein
Rebuild ist laut Vorgabe PM-Sache. Gemessen wurde deshalb per direktem
Service-Aufruf (`suggest_slot_alternatives`) gegen eine **Kopie** der Live-DB
(`sprossa_measure`, aus `sprossa_test` gedumpt), weil das laufende Schema die
neuen Spalten aus SPR-045 (`users.role`, `meal_slots.manually_swapped_at`)
noch nicht hatte. Messplan: Dezember 2026, `plan_id=1ac48ce4…`, 31 Slots.

Die Baseline wurde mit dem unveränderten Algorithmus aus `HEAD` (Sortierung
nach exakter Minutendifferenz, `limit=3`) über dieselben 31 Slots berechnet.

## SPR-014 — Vorschläge saisonal, zeitbudget- und profilgerecht

| Kennzahl (Dezember-Plan, 31 Slots) | Vorher | Nachher |
|---|---|---|
| Vorschläge pro Slot | 3 | 6 (31/31 Slots gefüllt) |
| Frühlings-/Sommerrezepte als Vorschlag | **23** | **0** |
| Identische Vorschlagslisten zwischen zwei Slots (Paare) | **55** | **0** |
| Verschiedene Rezepte insgesamt angeboten | – | 127 |

Umsetzung (`backend/app/services/swap_service.py`):
- Saisonfenster je Planmonat: Winter = `herbst`/`winter` + ganzjährig
  (Rezept ohne Saison-Tag oder nur `saisonal`). Übrige Monate: aktuelle plus
  Vormonat-Saison.
- Zeitbudget „bis X Min": `round(1,2 × Ziel)`, mindestens `Ziel + 10`
  (45 Min → 55 Min) statt exakt gleicher Dauer; Ausreißer nur als Fallback.
- Ernährungsprofil + Allergien (bestehend) **plus** Abneigungen aus
  Haushaltsprofil und Mitgliedern (`_parse_dislikes` / `_filter_by_dislikes`).
- Rezepte desselben Monatsplans bleiben ausgeschlossen.
- `limit`-Parameter, Default **6**, geklemmt auf 1..20 (Route + Service).
- Deterministische, slot-abhängige Sortierung (`md5(slot_id:recipe_id)`
  innerhalb 15-Minuten-Buckets): gleiche Anfrage → gleiche Liste, anderer Tag
  → andere Liste.

AK-Belege (Tests `backend/tests/test_spr014_swap_alternatives.py`):
- `test_spr014_dezember_ohne_fruehling_sommer_und_slots_verschieden` —
  alle Slots eines Dezember-Plans, kein Frühling/Sommer, Listen paarweise
  verschieden.
- `test_spr014_respektiert_abneigungen_und_diaet` — „Pilze" und Fleisch
  tauchen trotz 24 Alternativen nicht auf.
- `test_spr014_saisonfenster_und_zeitbudget` — Fenster- und Budgetgrenzen.

Commit: `1c5134b fix(SPR-014): Tausch-Vorschlaege saisonal, zeitbudget- und profilgerecht`

## SPR-043 — Kein identisches Gericht am Folgetag

Vorher: Tausch am Cook-once-Kochtag gegen ein **nicht** cook-once-taugliches
Gericht setzte den abhängigen Folgetag auf dasselbe Rezept mit
`is_repeat=False` → zwei identische Abende, beide ohne Reste-Kennzeichnung.

Nachher (`_sync_dependent_repeat_slots`):
- Neues Gericht cook-once-tauglich → Folgetag bleibt Reste, zeigt das neue
  Gericht, 2× Haushaltsmenge (unverändert, SPR-033).
- Sonst → Folgetag bekommt ein **unabhängiges** Gericht aus dem gefilterten
  Pool (nicht das neue, nicht im Plan). Ist kein Kandidat frei → Folgetag
  bleibt ausdrücklich `is_repeat=True` mit **doppelter Menge**.
- Cook-once-Erkennung prüft Tag **oder** Flag (10 Bestandsrezepte tragen nur
  das Flag) und lädt das alte Rezept aus allen statt nur den gefilterten
  Rezepten.

AK-Belege (`backend/tests/test_spr043_swap_followup.py`):
- `test_spr043_folgetag_bekommt_unabhaengiges_gericht` — Folgetag ≠ neues und
  ≠ altes Gericht, `is_repeat=False`.
- `test_spr043_ohne_freies_gericht_wird_folgetag_als_reste_verdoppelt` —
  `is_repeat=True`, Menge = 2 × Kochtag.

Commit: `ab6d8c0 fix(SPR-043): Folgetag nach Tausch am Cook-once-Tag nie als Dublette`
(+ `52b0b03 test(SPR-043): Fallback-Zweig deterministisch pruefen`)

## SPR-044 — Unbekannte Felder → 422

`SwapRequest` hat `model_config = ConfigDict(extra="forbid")`. Ein vertipptes
Feld (`recipeId`, `recipe_ids`) wird nicht mehr still verworfen, sondern von
FastAPI mit **422** abgelehnt; vorher tauschte der Server in dem Fall zufällig.

AK-Belege (`backend/tests/test_spr044_swap_request.py`):
- Pydantic: `SwapRequest(recipeId=…)` → `ValidationError`.
- HTTP: `POST /api/v1/plans/{id}/slots/{id}/swap` mit `{"recipeId": …}` →
  Status 422 (`extra_forbidden`).

Commit: `2b1362c fix(SPR-044): unbekannte Felder im Swap-Body liefern 422`

## Testlauf

`flock /tmp/sprossa-pytest.lock ../venv/bin/python -m pytest -q` (Swap-Suite):
25 passed. Voller Lauf: **495 passed, 7 skipped**; einzig ein Teardown-Error in
`test_plan_generator_db.py::test_generate_plan_route_upsert_flags_und_grocery`
(der Test selbst: passed) — `plan_snapshots_monthly_plan_id_fkey` aus dem
parallelen SPR-045-Strang, nicht aus den hier geänderten Dateien.

## Offen / Hinweis

- Live-Container muss neu gebaut werden, damit die Fixes auf `:8100` greifen.
- Neue Alembic-Migrationen für `users.role`/`meal_slots.manually_swapped_at`
  liegen aus dem parallelen SPR-045-Strang vor; nicht Teil dieses Tickets.
- Mess-Kopie der Datenbank liegt noch als `sprossa_measure` im Dev-Cluster
  (DROP war aus dem Subagent-Kontext nicht freigabefähig):
  `DROP DATABASE sprossa_measure;`
