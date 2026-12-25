"""Eingabe-Normalisierung für eigene Rezepte (REZ-002, REZ-009, REZ-010).

Die drei Regeln standen vorher nirgends: Schritte wurden als Rohtext gespeichert
(und beim Anzeigen an Leerzeilen getrennt — also falsch), Tags kamen ungeprueft
durch („Vegetarisch" bei Wiener Würstchen), und dieselbe Zutat konnte doppelt in
einem Rezept landen (Kartoffeln 800 g + 200 g).
"""
from __future__ import annotations

from app.core.tags import kanonisch

# Kategorien, die eine vegetarische/vegane Kennzeichnung ausschliessen.
FLEISCH_KATEGORIEN = {"Fleisch", "Fisch", "Wurst", "Meeresfrüchte"}
TIERISCHE_KATEGORIEN = FLEISCH_KATEGORIEN | {"Milchprodukte & Eier", "Milchprodukte", "Käse"}


def normalisiere_schritte(text: str | None) -> str | None:
    """REZ-002: eine Zeile = ein Schritt.

    Leerzeilen und reine Leerzeichen-Zeilen fallen weg, jede Zeile wird
    getrimmt. Gespeichert wird mit einfachem Zeilenumbruch — genau so, wie der
    Wizard es verspricht („Schritte — einer pro Zeile").
    """
    if not text:
        return None
    zeilen = [z.strip() for z in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    schritte = [z for z in zeilen if z]
    return "\n".join(schritte) if schritte else None


def fasse_zutaten_zusammen(zeilen: list) -> list:
    """REZ-010: gleiche Zutat + gleiche Einheit wird summiert.

    Erwartet Objekte mit `ingredient_id`, `unit`, `quantity` (Pydantic-Modelle
    oder dicts). Die Reihenfolge des ersten Vorkommens bleibt erhalten, damit
    die Zutatenliste stabil bleibt.
    """
    ergebnis: list = []
    index: dict[tuple, object] = {}

    for z in zeilen:
        zid = getattr(z, "ingredient_id", None) if not isinstance(z, dict) else z.get("ingredient_id")
        einheit = (getattr(z, "unit", None) if not isinstance(z, dict) else z.get("unit")) or ""
        menge = float(getattr(z, "quantity", 0) if not isinstance(z, dict) else z.get("quantity", 0) or 0)
        schluessel = (str(zid), einheit.strip().lower())

        if schluessel in index:
            vorhanden = index[schluessel]
            if isinstance(vorhanden, dict):
                vorhanden["quantity"] = float(vorhanden.get("quantity", 0)) + menge
            else:
                vorhanden.quantity = float(vorhanden.quantity) + menge
            continue

        index[schluessel] = z
        ergebnis.append(z)

    return ergebnis


def normalisiere_tags(
    tags: list[str] | None,
    kategorien: list[str] | None = None,
    gesamtzeit: int | None = None,
) -> list[str]:
    """REZ-009: Tags vereinheitlichen und Widersprüche auflösen.

    * Schreibweise: kanonischer Slug („DEUTSCH" → „deutsch", „Veggie" → „vegetarisch").
    * Ernährung wird aus den Zutatenkategorien abgeleitet, nicht geglaubt:
      Fleisch/Fisch drin → „vegetarisch"/„vegan" fliegen raus, „fleisch" kommt rein.
    * „schnell" nur, wenn die Gesamtzeit es hergibt (≤ 30 Minuten).
    """
    kats = {k for k in (kategorien or []) if k}
    hat_fleisch = bool(kats & FLEISCH_KATEGORIEN)
    hat_tierisch = bool(kats & TIERISCHE_KATEGORIEN)

    ergebnis: list[str] = []
    for roh in tags or []:
        slug = kanonisch(str(roh))
        if not slug:
            continue
        if slug in {"vegetarisch", "vegan"} and hat_fleisch:
            continue
        if slug == "vegan" and hat_tierisch and not hat_fleisch:
            continue
        if slug == "fleisch" and not hat_fleisch:
            continue
        if slug == "schnell" and gesamtzeit is not None and gesamtzeit > 30:
            continue
        if slug not in ergebnis:
            ergebnis.append(slug)

    # Ableiten, was aus den Zutaten folgt
    if hat_fleisch:
        if "fleisch" not in ergebnis:
            ergebnis.append("fleisch")
    elif kats:
        if not hat_tierisch and "vegan" not in ergebnis and "vegetarisch" not in ergebnis:
            ergebnis.append("vegan")
        elif "vegan" not in ergebnis and "vegetarisch" not in ergebnis:
            ergebnis.append("vegetarisch")

    if gesamtzeit is not None and gesamtzeit <= 30 and "schnell" not in ergebnis:
        ergebnis.append("schnell")

    return ergebnis
