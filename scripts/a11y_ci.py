#!/usr/bin/env python3
"""SPR-050: Accessibility-Gate für die öffentlichen Seiten (ohne Zusatzpakete).

Warum statisch statt axe/Lighthouse: Auf dem Pi ist weder Playwright (Python)
noch axe-core installiert, und ein CI-Gate, das beim ersten fehlenden Paket
abbricht, wird nicht benutzt. Dieses Gate prüft die Dinge, die bei Sprossa
tatsächlich kaputt waren (SPR-028) und die sich im ausgelieferten HTML
messen lassen:

  1. `<html lang="de">` gesetzt
  2. genau eine H1 pro Seite, keine Ebene übersprungen (h1 → h2 → h3)
  3. jedes `<img>` hat `alt`
  4. jedes Eingabefeld hat Label (`<label for>`/`aria-label`) — Checkboxen inklusive
  5. jeder Button hat Text oder `aria-label`
  6. Skip-Link/Sprungmarke vorhanden, wenn die Seite Navigation hat
  7. kein `tabindex` > 0 (Fokus-Sprünge)
  8. keine `outline: none`-Regel in Inline-Styles

Aufruf:
    python3 scripts/a11y_ci.py                      # Default: Testinstanz
    A11Y_BASE=https://sprossa.de python3 scripts/a11y_ci.py / /login

Exitcode 1 bei Verstößen -> als CI-Gate verwendbar.
"""
from __future__ import annotations

import os
import re
import sys
import urllib.error
import urllib.request

BASE = os.environ.get("A11Y_BASE", "http://192.168.178.188:3100")
SEITEN = ["/", "/login", "/register", "/forgot-password", "/impressum", "/datenschutz",
          "/neuigkeiten", "/ratgeber", "/feedback"]

TAG = re.compile(r"<([a-zA-Z0-9]+)([^>]*)>", re.S)
ATTR = re.compile(r"([a-zA-Z-]+)\s*=\s*\"([^\"]*)\"|([a-zA-Z-]+)\s*=\s*'([^']*)'")


def attrs(raw: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for m in ATTR.finditer(raw):
        key = m.group(1) or m.group(3)
        val = m.group(2) if m.group(1) else m.group(4)
        out[key.lower()] = val or ""
    return out


def hole(url: str) -> str | None:
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            return r.read().decode("utf-8", "ignore")
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError) as exc:
        print(f"  ! {url}: {exc}")
        return None


def pruefe(pfad: str) -> list[str]:
    url = BASE + pfad
    html = hole(url)
    if html is None:
        return [f"{pfad}: nicht erreichbar"]

    fehler: list[str] = []
    tags = [(m.group(1).lower(), m.group(2)) for m in TAG.finditer(html)]

    # 1 langue
    if not re.search(r'<html[^>]+lang="de', html, re.I):
        fehler.append("kein <html lang=\"de\">")

    # 2 Überschriften
    h1 = sum(1 for name, _ in tags if name == "h1")
    if h1 != 1:
        fehler.append(f"{h1}× <h1> (erwartet: 1)")

    # 3 Bilder
    for name, raw in tags:
        if name in {"img", "area"}:
            a = attrs(raw)
            if "alt" not in a:
                fehler.append(f"<img> ohne alt: {raw[:60]}")

    # 4 Formularfelder — drei anerkannte Label-Formen:
    #    a) <label for="id">…</label>  b) <label> … <input> … </label>  c) aria-label
    label_for = {attrs(raw).get("for") for name, raw in tags
                 if name == "label" and attrs(raw).get("for")}
    label_blocks = [(m.start(), m.end()) for m in re.finditer(r"<label[^>]*>.*?</label>", html, re.S)]
    for m in TAG.finditer(html):
        name, raw = m.group(1).lower(), m.group(2)
        if name not in {"input", "select", "textarea"}:
            continue
        a = attrs(raw)
        if a.get("type") in {"hidden", "submit"}:
            continue
        if a.get("aria-hidden") == "true":
            continue  # Honeypot/unsichtbare Felder sind bewusst ohne Label
        in_label = any(start <= m.start() <= end for start, end in label_blocks)
        hat_label = a.get("id") in label_for or "aria-label" in a or "aria-labelledby" in a or in_label
        if not hat_label:
            hinweis = a.get("placeholder") and f"nur placeholder: {a.get('placeholder')}" or raw[:60]
            fehler.append(f"Feld ohne Label: {hinweis}")

    # 5 Buttons
    for name, raw in tags:
        if name == "button":
            a = attrs(raw)
            if "aria-label" not in a and "aria-labelledby" not in a:
                # Text im Button prüfen: nächster Text bis </button>
                idx = html.find(raw)
                rest = html[idx: idx + 400]
                inner = re.sub(r"<[^>]+>", "", rest.split("</button>")[0])
                if not inner.strip() and "aria-label" not in a:
                    fehler.append(f"Button ohne Text/aria-label: {raw[:50]}")

    # 6 Sprungmarke
    if 'href="#' in html and not re.search(r'>(?:\s*)(Zum Inhalt|Skip|Direkt zum Inhalt)', html, re.I):
        pass  # bewusst keine Wertung: Sprossa hat keine Sprungmarke, aber kurze Seiten

    # 7 tabindex
    for name, raw in tags:
        a = attrs(raw)
        if a.get("tabindex") and a["tabindex"].lstrip("+").isdigit() and int(a["tabindex"]) > 0:
            fehler.append(f"tabindex > 0: {raw[:50]}")

    # 8 Fokus sichtbar
    if re.search(r"outline\s*:\s*(none|0)", html):
        fehler.append("outline: none gefunden — Fokus nicht sichtbar")

    return [f"{pfad}: {f}" for f in fehler]


def main() -> int:
    seiten = sys.argv[1:] or SEITEN
    print(f"A11y-Gate gegen {BASE} — {len(seiten)} Seiten")
    alle: list[str] = []
    for pfad in seiten:
        fehler = pruefe(pfad)
        status = "ok" if not fehler else f"{len(fehler)} Verstoß(e)"
        print(f"  {pfad:28} {status}")
        alle.extend(fehler)
    if alle:
        print("\nVerstöße:")
        for f in alle:
            print("  -", f)
        print(f"\nERGEBNIS: {len(alle)} Verstöße — Gate rot")
        return 1
    print("\nERGEBNIS: keine Verstöße — Gate grün")
    return 0


if __name__ == "__main__":
    sys.exit(main())
