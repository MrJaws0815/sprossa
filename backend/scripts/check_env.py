"""Prüft die .env auf zusammengeklebte Zeilen (Befund 01.12.2026).

Hintergrund: In der Produktions-.env stand

    MM_SMTP_FROM=hallo@sprossa.deMM_REGISTRATION_OPEN=false

zwei Variablen in einer Zeile (fehlender Zeilenumbruch beim Anhängen). Folge:
Die Absenderadresse war unbrauchbar und die Registrierung blieb zu, weil
MM_REGISTRATION_OPEN scheinbar gesetzt war, aber als Teil des Werts von
SMTP_FROM verschwand.

Aufruf (im Backend-Container oder lokal):

    python scripts/check_env.py /opt/sprossa/.env

Exit-Code 1 bei Verdacht, 0 wenn sauber.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

# Verdächtig: eine bekannte Variable beginnt direkt nach einem Wert.
GLUED = re.compile(r"MM_[A-Z0-9_]+\s*=|DASHBOARD_[A-Z]+\s*=")
KEYS = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)=")


def pruefe(pfad: Path) -> list[str]:
    fehler: list[str] = []
    gesehen: dict[str, int] = {}

    for nummer, roh in enumerate(pfad.read_text(encoding="utf-8").splitlines(), start=1):
        zeile = roh.strip()
        if not zeile or zeile.startswith("#"):
            continue
        match = KEYS.match(zeile)
        if not match:
            fehler.append(f"Zeile {nummer}: keine Zuweisung (VAR=wert): {zeile[:60]}")
            continue

        schluessel = match.group(1)
        wert = zeile[match.end():]
        if schluessel in gesehen:
            fehler.append(
                f"Zeile {nummer}: {schluessel} ist doppelt (schon in Zeile {gesehen[schluessel]})"
            )
        gesehen[schluessel] = nummer

        # Zusammengeklebte Variable im Wert erkennen
        for treffer in GLUED.finditer(wert):
            fehler.append(
                f"Zeile {nummer}: Wert von {schluessel} enthält eine weitere Variable "
                f"('{treffer.group(0).strip()}') - fehlender Zeilenumbruch? {zeile[:80]}"
            )

        if "=" in wert and not schluessel.endswith(("SECRET", "KEY", "PASSWORD")):
            fehler.append(
                f"Zeile {nummer}: Wert von {schluessel} enthält '=' - Tippfehler? {zeile[:80]}"
            )

    return fehler


def main() -> int:
    pfad = Path(sys.argv[1] if len(sys.argv) > 1 else "/opt/sprossa/.env")
    if not pfad.exists():
        print(f"{pfad} nicht gefunden")
        return 1

    fehler = pruefe(pfad)
    if fehler:
        print(f"{len(fehler)} Auffälligkeit(en) in {pfad}:")
        for f in fehler:
            print(f"  - {f}")
        return 1
    print(f"{pfad}: unauffällig")
    return 0


if __name__ == "__main__":
    sys.exit(main())
