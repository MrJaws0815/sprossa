# W-3 (Infra/SEO/Backend, P3) – Fixstatus E2E 14.12.2026

Stand: 2026-12-14 · Umgebung: Testinstanz `http://192.168.178.188:3100`
(nginx → `sprossa-test-frontend` :3001, `npm run dev`/HMR; Backend `sprossa-test-backend` :8100,
DB `sprossa_test` :5433). **Kein Prod-Deploy, kein Container-Rebuild/-Restart.**
`./node_modules/.bin/tsc --noEmit` (in `frontend/`) → **grün, exit 0** (nach den Commits erneut geprüft).

Scope: `frontend/app/sitemap.ts`, `frontend/app/robots.txt` (nicht vorhanden – siehe unten),
`frontend/app/layout.tsx`, `frontend/app/{impressum,datenschutz,agb,bildnachweis,feedback,features}/layout.tsx`,
`frontend/next.config.ts`, `frontend/middleware.ts` (neu), `backend/app/jobs/**` (neu),
`backend/app/routes/family.py` (nur Plan-Lese-Endpunkte), `backend/tests/**`.

| Ticket | Commit | AK | Stand |
|---|---|---|---|
| SPR-030 Sitemap/Canonical | `79811dc` | erfüllt | ausgeliefert, gemessen |
| SPR-032 CSP ohne `unsafe-inline` | `2746adc` | erfüllt | ausgeliefert, gemessen |
| SPR-040 Plan-Lebenszyklus | `9d099be` | erfüllt (Quell-Instanz) | **im Container erst nach Rebuild sichtbar** – siehe Restlücke 1 |

---

## SPR-030 – Sitemap, Canonicals, Trailing Slash

### Ist-Zustand (vorher, gemessen)

`GET /sitemap.xml` kam aus der Handdatei `frontend/public/sitemap.xml` (4 `<loc>`):

```
https://sprossa.de/            (ok)
https://sprossa.de/impressum/  ← Trailing Slash
https://sprossa.de/datenschutz/ ← Trailing Slash
https://sprossa.de/agb/         ← Trailing Slash
```

`/feedback` und `/bildnachweis` (beide HTTP 200, öffentlich) fehlten; `/features` ebenfalls.
Canonical jeder Unterseite war die Startseite – Ursache: `alternates.canonical: "/"` im
Root-Layout, das alle Routen erbten:

```
$ curl -s http://192.168.178.188:3100/impressum | grep canonical
<link rel="canonical" href="https://sprossa.de"/>
```

Da die App ohne Trailing Slash arbeitet (`trailingSlash` nicht gesetzt = `false`), lief jeder
Sitemap-Treffer über eine 308-Weiterleitung:

```
$ curl -s -o /dev/null -w "%{http_code} -> %{redirect_url}" http://192.168.178.188:3100/impressum/
308 -> http://192.168.178.188:3100/impressum
```

### Fix

- `frontend/app/sitemap.ts` (neu) erzeugt die Sitemap aus einer Liste
  `PUBLIC_ROUTES` – alle ohne Trailing Slash. `frontend/public/sitemap.xml` **entfernt**
  (sonst verdeckt die statische Datei die Route).
- Canonical je Seite in den sechs Layouts (`/features`, `/feedback`, `/impressum`,
  `/datenschutz`, `/agb`, `/bildnachweis`); Root-Layout bleibt `/` für die Startseite.
- Interne Links waren bereits slash-frei (`Header.tsx`, Footer) – nicht geändert.

### AK-Nachweis (nachher, ausgeliefert)

```
$ curl -s http://192.168.178.188:3100/sitemap.xml
<loc>https://sprossa.de/</loc>
<loc>https://sprossa.de/features</loc>
<loc>https://sprossa.de/feedback</loc>
<loc>https://sprossa.de/impressum</loc>
<loc>https://sprossa.de/datenschutz</loc>
<loc>https://sprossa.de/agb</loc>
<loc>https://sprossa.de/bildnachweis</loc>
```

7 Routen, **keine** mit Trailing Slash, `/feedback` und `/bildnachweis` enthalten.

```
$ for p in impressum datenschutz agb bildnachweis feedback features; do curl -s .../$p | grep canonical; done
<link rel="canonical" href="https://sprossa.de/impressum"/>
<link rel="canonical" href="https://sprossa.de/datenschutz"/>
<link rel="canonical" href="https://sprossa.de/agb"/>
<link rel="canonical" href="https://sprossa.de/bildnachweis"/>
<link rel="canonical" href="https://sprossa.de/feedback"/>
<link rel="canonical" href="https://sprossa.de/features"/>
```

Startseite: `<link rel="canonical" href="https://sprossa.de"/>` – identisch mit der `<loc>`
(leerer Pfad ≡ `/` nach RFC 3986; Next normalisiert die Wurzel ohne Slash).
Alle sechs Routen antworten 200. Interne Links der Startseite (`grep href="/…"`):
`/`, `/agb`, `/bildnachweis`, `/datenschutz`, `/feedback`, `/impressum`, `/login`, `/register` –
**alle ohne Trailing Slash**, also keine 308-Kette. `/impressum/` leitet in **einem** Hop auf
`/impressum` um (kein Kettenlauf).

`frontend/app/robots.txt` existiert nicht; `public/robots.txt` (Allow `/`, Disallow der
App-Routen, Sitemap-Verweis) ist unverändert korrekt und wird weiter ausgeliefert.

---

## SPR-032 – CSP mit Nonce statt `unsafe-inline`

### Ist-Zustand (vorher, gemessen)

`curl -sI http://192.168.178.188:3100/` (Auszug):

```
content-security-policy: default-src 'self'; script-src 'self' 'unsafe-inline' 'unsafe-eval';
  style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:;
  connect-src 'self' http://127.0.0.1:8100 …; frame-ancestors 'none'; …
```

Die Policy stand statisch in `next.config.ts#headers()` – ohne Nonce, also ohne
XSS-Schutz für Inline-Scripts (`'unsafe-inline'` erlaubt jedes eingeschleuste `<script>`).

### Fix

- `frontend/middleware.ts` (neu): pro Request `nonce = base64(randomUUID())`.
  Nonce geht als `x-nonce` **und** als `Content-Security-Policy`-Request-Header an die App;
  Next.js liest die Policy aus dem Request und stempelt die Nonce an seine Inline-Scripts
  (dokumentierter Weg, Next 15.3). Antwort-Header wird in der Middleware gesetzt
  (`CSP_ENFORCE=1` → erzwingend, sonst Report-Only).
- `script-src 'self' 'nonce-…' 'strict-dynamic'` – **kein `'unsafe-inline'`**.
- CSP aus `next.config.ts#headers()` entfernt (übrige Security-Header bleiben). Grund: eine
  zweite, statische Policy würde vom Browser separat durchgesetzt – die schwächere mit
  `'unsafe-inline'` hätte Inline-Scripts weiter erlaubt.

### AK-Nachweis (nachher, ausgeliefert)

```
$ curl -sI http://192.168.178.188:3100/ | grep -i content-security-policy
content-security-policy: default-src 'self'; script-src 'self' 'nonce-NzI4MzQwNjQtYzI1NS00MmQ2LTkzZWUtNzYxYmM4ZGUzNzEw'
  'strict-dynamic' 'unsafe-eval'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:;
  font-src 'self' data:; connect-src 'self' http://127.0.0.1:8100 …; worker-src 'self' blob:;
  manifest-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'
```

- Nonce **pro Request neu** (zwei Aufrufe: `…NjQtYzI1NS00MmQ2…` und `…MGEtOWUwZi00YmJk…`).
- `script-src` ohne `'unsafe-inline'` (der einzige `unsafe-inline`-Treffer im Header ist `style-src`).
- Body: 50 `<script>`-Tags, alle ausführbaren mit derselben Nonce; ohne Nonce nur
  `<script type="application/ld+json">` (Datenblock, wird nicht ausgeführt → keine CSP-Wirkung).
- Hydration/Belastbarkeit im Browser (CDP, `Page.addScriptToEvaluateOnNewDocument` mit
  `securitypolicyviolation`-Listener):

| Route | `securitypolicyviolation`-Events | Seite |
|---|---|---|
| `/` | **0** | 200, `<main>` vorhanden, 6 `_next`-Ressourcen alle HTTP 200, `window.__next_f` 39 Chunks |
| `/login` | **0** | 200 |
| `/feedback` | **0** | 200 |
| `/impressum` | **0** | 200 |

`tsc --noEmit` grün; die Middleware wurde vom laufenden Next-Dev-Server ohne Container-Restart
übernommen (Frontend-Verzeichnis ist gemountet).

### Restlücken (bewusst, dokumentiert)

1. `'unsafe-eval'` bleibt **in der Entwicklungsumgebung** in `script-src`, weil der
   Webpack-Dev-Server/HMR seinen Code per `eval` auswertet. Im Produktions-Build
   (`NODE_ENV=production`) fällt der Eintrag weg – im Dev-Container ist er also sichtbar.
2. `style-src` behält `'unsafe-inline'`: React setzt `style`-Attribute, Next injiziert
   CSS-in-JS. Kein Script-Ausführungsvektor, aber kein „strict" im Style-Bereich.
3. Die Middleware schützt nur die Next-App. Die **Produktions-Landingpage ist ein statischer
   Export hinter Caddy** – dort läuft keine Middleware; deren CSP-Header kommen weiterhin aus
   der Caddy-Konfiguration (nicht angefasst). Für Prod muss derselbe Nonce-Ansatz im
   Landing-Build/Caddy nachgezogen werden, sonst gilt dort weiter die alte Policy.

---

## SPR-040 – Plan-Lebenszyklus `draft` → `active` → `archived`

### Ist-Zustand (vorher, gemessen)

`monthly_plans.status` wird nur vom Plan-Generator beim Anlegen auf `'draft'` gesetzt und
danach nie fortgeschrieben. DB und API zeigten für **alle** Pläne `draft`:

```
sprossa_test=# select year, month, status, count(*) from monthly_plans group by 1,2,3;
 2027 |  1 | draft |  45
 2026 | 12 | draft | 170
 2026 | 11 | draft | 128

$ curl -H "Authorization: Bearer …" http://127.0.0.1:8100/api/v1/plans
[(2026, 11, 'draft'), (2026, 12, 'draft')]
```

### Fix

- `backend/app/jobs/plan_lifecycle.py` (neu): reine Funktion
  `plan_lifecycle_status(month, year, today=None)`
  – `archived` wenn `(year, month) < (heute.year, heute.month)`,
  `active` bei Gleichheit, sonst `draft` (= „geplant").
  „Heute" kommt aus `Europe/Berlin`, damit der Monatswechsel für Nutzer gilt und nicht für
  den (UTC-)Server.
- `backend/app/routes/family.py`: `GET /plans` und `GET /plans/{id}` liefern den berechneten
  Zustand statt `plan.status`. Der gespeicherte Wert bleibt unangetastet (Generator-Zustand) →
  **keine Migration, kein Job**.
- `backend/tests/test_plan_lifecycle.py`: Grenzfälle (Monatsletzter/-erster, Jahreswechsel),
  ungültige Monate/Jahre. `pytest -q tests/test_plan_lifecycle.py` → **12 passed**.

### AK-Nachweis (Live-Probe)

Die Backend-Quelle ist **nicht** in den Container gemountet (Image ohne Volume, siehe
Restlücke 1). Deshalb wurde eine Quell-Instanz auf `127.0.0.1:8120` gestartet
(`../venv/bin/python -m uvicorn app.main:app`, dieselbe DB `sprossa_test`) und live geprobt.
Haushalt `554b5f13-…` hatte für 11/2026 und 12/2026 Pläne, für 01/2027 wurde ein Plan mit
`status='draft'` ergänzt (nach der Probe wieder gelöscht) – alle drei gespeichert `draft`:

```
$ curl -H "Authorization: Bearer …" http://127.0.0.1:8120/api/v1/plans
2026-11  archived
2026-12  active
2027-01  draft

$ curl … /api/v1/plans/06fc9388-…    → 2026 11 archived
$ curl … /api/v1/plans/1ac48ce4-…    → 2026 12 active
$ curl … /api/v1/plans/11111111-…    → 2027 1 draft
```

`GET /plans` und `GET /plans/{id}` stimmen überein; die Werte weichen vom gespeicherten
`draft` ab, sind also nachweislich berechnet.

### Restlücke

**Der laufende Container `sprossa-test-backend` (:8100) liefert noch die alten Werte** –
er hat den Stand vor diesem Commit im Image (`docker exec … grep plan_lifecycle` → 0 Treffer)
und mountet keinen Quellcode. Nach der Probe:

```
$ curl -H "Authorization: Bearer …" http://127.0.0.1:8100/api/v1/plans
[(2026, 11, 'draft'), (2026, 12, 'draft')]
```

Ein Rebuild/Restart des Backends ist laut Auftrag Sache des PM. Nach `docker compose -f
docker-compose.test.yml up -d --build backend` liefert :8100 dieselben Werte wie oben.

---

## Restlücken / offene Punkte (Gesamt)

1. **SPR-040 im Container:** Backend-Image ohne Code-Mount → Fix ist erst nach PM-Rebuild des
   `sprossa-test-backend` auf `:8100` live. Quell-Instanz-Nachweis liegt vor.
2. **SPR-032 `'unsafe-eval'` (nur Dev)** und `style-src 'unsafe-inline'` bleiben.
3. **SPR-032 Prod-Landingpage:** statischer Export hinter Caddy, keine Middleware → dort gilt
   weiterhin die alte CSP; separat nachzuziehen.
4. **SPR-030 Prod:** `sprossa.de` wird aus dem statischen Landing-Export bedient. Die neue
   `sitemap.ts` wirkt im Next-Build (Dev/Testinstanz) und in einem künftigen Landing-Build;
   bis zum nächsten Deploy liegt auf Prod noch `public/sitemap.xml`-Inhalt von vorher.
5. `robots.txt` blieb unverändert (keine Datei unter `app/`, statische Datei ist korrekt und
   listet dieselben Disallows wie zuvor).

## Geänderte Dateien

- `frontend/app/sitemap.ts` (neu), `frontend/public/sitemap.xml` (gelöscht),
  `frontend/app/layout.tsx`,
  `frontend/app/{impressum,datenschutz,agb,bildnachweis,feedback,features}/layout.tsx`
- `frontend/middleware.ts` (neu), `frontend/next.config.ts`
- `backend/app/jobs/plan_lifecycle.py` (neu), `backend/app/routes/family.py`,
  `backend/tests/test_plan_lifecycle.py` (neu)
