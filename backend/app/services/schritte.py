"""REZ-018: Zubereitungsschritte strukturiert ablegen.

Bisher war `instructions` ein Rohtext. Kochmodus, Timer-Erkennung und spaetere
Bearbeitung mussten ihn jedes Mal neu interpretieren. Jetzt steht zusaetzlich
eine Liste in `recipe.steps`:

    [{"index": 1, "text": "Zwiebeln anbraten.", "timer_minutes": None},
     {"index": 2, "text": "Alles 20 Minuten köcheln.", "timer_minutes": 20}]

`instructions` bleibt als Text erhalten (eine Zeile pro Schritt) — alte Clients,
Exporte und die Textsuche funktionieren weiter.

Die Timer-Erkennung ist bewusst dieselbe wie im Kochmodus (`20 Min`,
`20 Minuten`, `1,5 Stunden`, `1-2 Stunden`), nur eben serverseitig.
"""
from __future__ import annotations

import re

# „20 Min", „20 Minuten", „1,5 Stunden", „1-2 Stunden", „90 Min."
_MINUTEN = re.compile(
    r"(\d{1,3}(?:[.,]\d{1,2})?)\s*(?:-|bis\s*)?(\d{1,3})?\s*(min|minuten|std|stunden)",
    re.I,
)


def _minuten_aus_text(text: str) -> int | None:
    """Erste Zeitangabe im Schritt als Minuten (Obergrenze bei „1-2 Std")."""
    treffer = _MINUTEN.search(text)
    if not treffer:
        return None
    wert = float(treffer.group(1).replace(",", "."))
    einheit = (treffer.group(3) or "").lower()
    if einheit.startswith(("std", "stunde")):
        wert *= 60
    elif treffer.group(2):
        # „20-25 Minuten" -> die laengere Angabe, damit der Timer nicht zu frueh klingelt
        wert = max(wert, float(treffer.group(2)))
    return int(round(wert))


def zerlege_schritte(text: str | None) -> list[dict]:
    """Rohtext -> strukturierte Schritte. Leere Zeilen fallen weg."""
    if not text:
        return []
    zeilen = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    schritte: list[dict] = []
    for zeile in zeilen:
        kandidat = zeile.strip()
        if not kandidat:
            continue
        schritte.append(
            {
                "index": len(schritte) + 1,
                "text": kandidat,
                "timer_minutes": _minuten_aus_text(kandidat),
            }
        )
    return schritte


def schritte_als_text(schritte: list | None) -> str | None:
    """Strukturierte Schritte -> Rohtext (eine Zeile pro Schritt)."""
    if not schritte:
        return None
    zeilen: list[str] = []
    for schritt in schritte:
        text = (schritt.get("text") if isinstance(schritt, dict) else str(schritt)) or ""
        text = text.strip()
        if text:
            zeilen.append(text)
    return "\n".join(zeilen) if zeilen else None
