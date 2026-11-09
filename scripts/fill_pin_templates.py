#!/usr/bin/env python3
"""Setzt echte Rezepte in die Pin-Vorlagen ein.

Die Vorlagen im Vault enthalten Beispielgerichte ("Pasta al Pomodoro"), die es
im Katalog nicht gibt. Hier werden die fuenf Rezept-Karten mit echten Rezepten
aus der Datenbank gefuellt (Titel, Zeit, Portionen), damit ein Pin nicht auf
ein Gericht verweist, das niemand nachkochen kann.

Quelle bleibt unveraendert; Ergebnis ist eine Arbeitskopie in dist/.
"""
import re
from pathlib import Path

SRC = Path("/home/mrjaws/Documents/Obsidian/Main Vault/Sprossa/03 Marke & Design/"
           "Sprossa - Pinterest-Pin-Vorlagen.html")
DST = Path("/home/mrjaws/monatsmenue/dist/pins-vorlagen-content.html")

# pin -> (headline_html_alt, headline_html_neu, title_alt, title_neu, zeit_alt, zeit_neu,
#         subline_alt, subline_neu)
AEND = {
    1: ("Saisonaler<br><span class=\"accent\">Kürbis-Auflauf</span>",
        "Cremige<br><span class=\"accent\">Kürbissuppe</span>",
        "Kürbis-Auflauf", "Hokkaido-Kürbissuppe", "40 Min", "45 Min",
        "Cremig, würzig, ohne Schnickschnack.<br>Fertig in 40 Minuten.",
        "Süß, cremig, ohne Sahne.<br>Fertig in 45 Minuten."),
    5: ("30-Minuten-<br><span class=\"accent\">Pasta</span>",
        "22-Minuten-<br><span class=\"accent\">Carbonara</span>",
        "Pasta al Pomodoro", "Spaghetti Carbonara", "30 Min", "22 Min", None, None),
    9: ("Meal-Prep-<br><span class=\"accent\">Sonntag</span>",
        "Bowl für<br><span class=\"accent\">zwei Tage</span>",
        "Bunte Prep-Boxen", "Quinoa Bowl", None, "35 Min", None, None),
    13: (None, None, "Chili con Carne", "Chili con Carne", None, "65 Min", None, None),
    17: ("Herbst-<br><span class=\"accent\">Kürbissuppe</span>",
         "Kürbis-Pasta<br><span class=\"accent\">mit Salbei</span>",
         "Kürbissuppe", "Kürbis-Pasta", None, "15 Min", None, None),
}


def main() -> int:
    s = SRC.read_text(encoding="utf-8")
    teile = re.split(r'(<div class="pin-container">)', s)
    positionen = [i for i, t in enumerate(teile) if t == '<div class="pin-container">']
    karte_pos = {n + 1: positionen[n] + 1 for n in range(len(positionen))}
    print(f"{len(positionen)} Pin-Karten")

    for pin, (hl_alt, hl_neu, t_alt, t_neu, z_alt, z_neu, sub_alt, sub_neu) in AEND.items():
        i = karte_pos.get(pin)
        if i is None:
            print(f"  Pin {pin}: nicht gefunden")
            continue
        k, vorher = teile[i], teile[i]

        if hl_alt and hl_alt in k:
            k = k.replace(hl_alt, hl_neu)
        elif hl_alt:
            print(f"  Pin {pin}: Headline nicht gefunden ({hl_alt[:40]})")

        if t_alt and t_neu != t_alt:
            k = k.replace(f'class="title">{t_alt}<', f'class="title">{t_neu}<')

        # Immer ersetzen: die Zeit ist im Template ein Beispielwert, auch wenn
        # in AEND kein alter Wert hinterlegt ist (sonst bleibt "60 Min" stehen).
        if z_neu:
            k = re.sub(r"⏱️ \d+ Min", f"⏱️ {z_neu}", k, count=1)

        if sub_alt and sub_neu and sub_alt in k:
            k = k.replace(sub_alt, sub_neu)

        teile[i] = k
        print(f"  Pin {pin}: {'geändert' if k != vorher else 'UNVERÄNDERT'} -> {t_neu}")

    DST.parent.mkdir(parents=True, exist_ok=True)
    DST.write_text("".join(teile), encoding="utf-8")
    print("geschrieben:", DST)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
