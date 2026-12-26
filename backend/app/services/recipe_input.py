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

    Umrechenbare Einheiten werden zusammengefuehrt (1 kg + 200 g = 1,2 kg,
    0,5 l + 250 ml = 0,75 l): die Summe steht in der Einheit der ersten Zeile.
    """
    ergebnis: list = []
    index: dict[tuple, object] = {}

    def _feld(obj, name, default=None):
        if isinstance(obj, dict):
            return obj.get(name, default)
        return getattr(obj, name, default)

    def _setze(obj, name, wert):
        if isinstance(obj, dict):
            obj[name] = wert
        else:
            setattr(obj, name, wert)

    for z in zeilen:
        zid = _feld(z, "ingredient_id")
        einheit = (_feld(z, "unit") or "").strip().lower()
        menge = float(_feld(z, "quantity", 0) or 0)

        # Dimension der Einheit (None = nicht umrechenbar, z. B. „Stück")
        dimension, faktor = EINHEIT_FAKTOR.get(einheit) or (None, 1.0)
        schluessel = (str(zid), dimension or einheit)

        if schluessel in index:
            vorhanden = index[schluessel]
            alte_einheit = (_feld(vorhanden, "unit") or "").strip().lower()
            _, alt_faktor = EINHEIT_FAKTOR.get(alte_einheit) or (None, 1.0)
            basis = float(_feld(vorhanden, "quantity", 0) or 0) * alt_faktor + menge * faktor
            _setze(vorhanden, "quantity", round(basis / alt_faktor, 3))
            continue

        index[schluessel] = z
        ergebnis.append(z)

    return ergebnis


# REZ-010: Einheiten, die sich ineinander umrechnen lassen.
EINHEIT_FAKTOR = {
    "g": ("masse", 1.0), "kg": ("masse", 1000.0), "mg": ("masse", 0.001),
    "ml": ("volumen", 1.0), "l": ("volumen", 1000.0), "cl": ("volumen", 10.0),
}


def normalisiere_tags(
    tags: list[str] | None,
    kategorien: list[str] | None = None,
    gesamtzeit: int | None = None,
    allergen_status_unbekannt: bool = False,
) -> list[str]:
    """REZ-009: Tags vereinheitlichen und Widersprüche auflösen.

    * Schreibweise: kanonischer Slug („DEUTSCH" → „deutsch", „Veggie" → „vegetarisch").
    * Ernährung wird aus den Zutatenkategorien abgeleitet, nicht geglaubt:
      Fleisch/Fisch drin → „vegetarisch"/„vegan" fliegen raus, „fleisch" kommt rein.
    * „schnell" nur, wenn die Gesamtzeit es hergibt (> 0 und ≤ 30 Minuten).
      REZ-020: ohne Zeitangabe ist ein Rezept nicht „schnell", sondern undatiert.
    * REZ-021: Steckt eine Zutat mit unbekannten Allergenen im Rezept, wird
      keine Ernaehrungsform abgeleitet — lieber nichts behaupten als falsch.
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

    # REZ-021: unbekannte Allergene -> keine Ernaehrungsform behaupten, auch
    # nicht die vom Nutzer eingetippte. „vegan" ist bei einer ungeprueften
    # Zutat eine Behauptung ueber Allergene, die niemand geprueft hat.
    if allergen_status_unbekannt:
        ergebnis = [t for t in ergebnis if t not in {"vegetarisch", "vegan"}]
        if gesamtzeit is not None and 0 < gesamtzeit <= 30 and "schnell" not in ergebnis:
            ergebnis.append("schnell")
        return ergebnis

    # Ableiten, was aus den Zutaten folgt
    if hat_fleisch:
        if "fleisch" not in ergebnis:
            ergebnis.append("fleisch")
    elif kats:
        if not hat_tierisch and "vegan" not in ergebnis and "vegetarisch" not in ergebnis:
            ergebnis.append("vegan")
            # REZ-023: vegan ist immer auch vegetarisch — sonst fehlt es im
            # Filter „Vegetarisch".
        if "vegan" in ergebnis and "vegetarisch" not in ergebnis:
            ergebnis.append("vegetarisch")
        elif "vegan" not in ergebnis and "vegetarisch" not in ergebnis:
            ergebnis.append("vegetarisch")

    if gesamtzeit is not None and 0 < gesamtzeit <= 30 and "schnell" not in ergebnis:
        ergebnis.append("schnell")

    return ergebnis