"""AP-11: Kaufmengen — welche Packung man im Supermarkt wirklich mitnimmt.

Idee: Rezeptmengen sind Kochmengen („300 g Butter"), gekauft wird in Packungen
(„2 × 250 g"). Dieses Modul liefert je Zutat eine übliche Packungsgröße des
deutschen Lebensmitteleinzelhandels und rechnet daraus die kaufbare Menge.

Quellenlage: Es gibt keine freie, belastbare Datenbank für Packungsgrößen.
Deshalb zwei Ebenen:

1. `PACK_JE_KATEGORIE` – grobe, konservative Vorgabe je Zutatenkategorie
   (Gewürze 50 g, Milchprodukte 250 g …). Gilt für alle ~940 Zutaten.
2. `PACK_JE_ZUTAT` – gepflegte Einzelwerte für häufige Zutaten, aus
   Shop-/Herstellerseiten belegt (Rewe, Edeka, Lidl, dm …).

Grundsatz: **lieber kein Hinweis als ein falscher.** Ist die Zutat unbekannt
oder die Einheit nicht kompatibel („1 Bund", „nach Geschmack"), bleibt der
Hinweis leer.
"""
from __future__ import annotations

import math
import re
import unicodedata
from typing import Optional

# Zutatenkategorien, wie sie in `ingredients.category` stehen.
PACK_JE_KATEGORIE: dict[str, tuple[float, str]] = {
    "Gewürze": (50.0, "g"),
    "Vorrat & Konserven": (400.0, "g"),
    "Getreide": (500.0, "g"),
    "Tiefkühl": (450.0, "g"),
    "Soßen & Öle": (250.0, "ml"),
    "Getränke": (1000.0, "ml"),
}
# Bewusst NICHT enthalten: Gemüse, Obst, Backwaren, Fleisch, Fisch, Milchprodukte.
# Frischware wird nach Stück oder Gewicht verkauft (ein Weißkohl ist ein Kopf,
# keine 500-g-Einheit); dort zählt nur ein gepflegter Einzelwert unten.

# Belegte Einzelwerte: Name (normalisiert) → (Menge, Einheit).
# Kleinste gängige Packung, weil Familien eher 250–500 g kaufen.
PACK_JE_ZUTAT: dict[str, tuple[float, str]] = {
    # Frischware mit üblicher Verkaufseinheit
    "champignons": (250.0, "g"),
    "babyspinat": (200.0, "g"),
    "kartoffeln": (2000.0, "g"),
    "heidelbeeren": (200.0, "g"),
    "himbeeren": (125.0, "g"),
    # Molkereiprodukte
    "butter": (250.0, "g"),
    "margarine": (250.0, "g"),
    "milch": (1000.0, "ml"),
    "hafermilch": (1000.0, "ml"),
    "sahne": (200.0, "g"),
    "schlagsahne": (200.0, "ml"),
    "schmand": (200.0, "g"),
    "creme fraiche": (200.0, "g"),
    "naturjoghurt": (500.0, "g"),
    "joghurt": (500.0, "g"),
    "griechischer joghurt": (500.0, "g"),
    "quark": (500.0, "g"),
    "frischkase": (200.0, "g"),
    "kase gerieben": (200.0, "g"),
    "parmesan": (100.0, "g"),
    "mozzarella": (125.0, "g"),
    "feta": (200.0, "g"),
    "eier": (6.0, "Stück"),  # 6er-Pack ist die gängige Kleinpackung
    # Backen & Getreide
    "gemüsebrühe": (1000.0, "ml"),
    "fleischbrühe": (1000.0, "ml"),
    "hühnerbrühe": (1000.0, "ml"),
    "mehl": (1000.0, "g"),
    "zucker": (1000.0, "g"),
    "salz": (500.0, "g"),
    # "backpulver" ohne Wert: Rezepte nutzen "Päckchen" – 10x15-g-Packung hilft nicht
    "hefe": (42.0, "g"),
    "haferflocken": (500.0, "g"),
    "reis": (500.0, "g"),
    "basmatireis": (500.0, "g"),
    "nudeln": (500.0, "g"),
    "spaghetti": (500.0, "g"),
    "couscous": (500.0, "g"),
    "bulgur": (500.0, "g"),
    # Vorrat
    "linsen": (500.0, "g"),
    "kichererbsen": (265.0, "g"),
    "kidneybohnen": (240.0, "g"),
    # "tomaten" bewusst ohne Wert: frische Tomaten werden nach Gewicht/Stück
    # verkauft, Dosentomaten laufen über "passierte tomaten"/"tomaten (dose)".
    "passierte tomaten": (500.0, "g"),
    "tomatenmark": (200.0, "g"),
    "kokosmilch": (400.0, "ml"),
    "olivenol": (500.0, "ml"),
    "rapsol": (500.0, "ml"),
    "essig": (500.0, "ml"),
    "sojasauce": (250.0, "ml"),
    "honig": (500.0, "g"),
    "marmelade": (450.0, "g"),
    "konfiture": (450.0, "g"),
    "erdnussbutter": (500.0, "g"),
    "mandeln": (200.0, "g"),
    "walnusse": (200.0, "g"),
    "rosinen": (200.0, "g"),
    # Tiefkühl
    "erbsen": (450.0, "g"),
    "spinat": (450.0, "g"),
    # Frischware
    "hackfleisch": (400.0, "g"),
    "hahnchenbrust": (400.0, "g"),
    "lachsfilet": (250.0, "g"),
    "tofu": (200.0, "g"),
    "seitan": (240.0, "g"),
    "brot": (500.0, "g"),
    "toastbrot": (500.0, "g"),
}

# Einheiten, die wir nicht in Packungen ausdrücken (Bund, Prise, Stück …).
_NICHT_PACKBAR = {"bund", "zehe", "zehen", "prise", "prisen", "tl", "el", "etwas"}


def _norm(wert: str) -> str:
    t = (wert or "").lower().replace("ß", "ss")
    t = unicodedata.normalize("NFKD", t)
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r"[^a-z0-9 ]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def packung(name: str, category: Optional[str], unit: Optional[str]) -> Optional[tuple[float, str]]:
    """Übliche Packungsgröße (Menge, Einheit) für eine Zutat — oder None."""
    u = _norm(unit or "")
    if not u or u in _NICHT_PACKBAR:
        return None

    zutat = _norm(name)
    # Klammerzusätze abschneiden: „Tomatenmark (Tube)" → „tomatenmark"
    basis = re.sub(r"\s*\(.*$", "", zutat).strip()

    for kandidat in (zutat, basis):
        treffer = PACK_JE_ZUTAT.get(kandidat)
        if treffer:
            return treffer

    # Kategorie-Vorgabe nur, wenn die Einheiten zusammenpassen.
    vorgabe = PACK_JE_KATEGORIE.get(str(category or ""))
    if vorgabe:
        pack_menge, pack_einheit = vorgabe
        if _norm(pack_einheit) == u:
            return (pack_menge, pack_einheit)
        # Gramm und Milliliter gelten praktisch als gleich (Dichte ~1).
        if {_norm(pack_einheit), u} == {"g", "ml"}:
            return (pack_menge, pack_einheit)
    return None


def kaufmenge(
    menge: float,
    unit: Optional[str],
    name: str,
    category: Optional[str],
) -> Optional[dict]:
    """Rechnet eine Kochmenge in kaufbare Packungen um.

    Rückgabe (oder None, wenn kein Hinweis sinnvoll ist):
      packs, pack_size, pack_unit, total, hint
    Beispiel: 300 g Butter → packs=2, pack_size=250, hint="2 × 250 g".
    """
    try:
        q = float(menge)
    except (TypeError, ValueError):
        return None
    if q <= 0:
        return None
    fund = packung(name, category, unit)
    if not fund:
        return None
    pack_menge, pack_einheit = fund
    if pack_menge <= 0:
        return None

    # Einheit der Zeile muss zur Packung passen (g/ml als gleichwertig).
    u = _norm(unit or "")
    p = _norm(pack_einheit)
    if u != p and {u, p} != {"g", "ml"}:
        return None

    packs = int(math.ceil(q / pack_menge - 1e-9))
    if packs <= 0:
        return None
    # Plausibilitätsgrenze: 36 × 50 g Gemüsebrühe hilft niemandem. Ab 9 Packungen
    # ist die Packungsgröße für diese Zutat offensichtlich nicht die richtige.
    if packs > 8:
        return None
    total = packs * pack_menge
    # Kein Hinweis, wenn die Menge ohnehin genau einer Packung entspricht.
    if packs == 1 and abs(total - q) < 1e-6:
        return None
    # Anzeige-Einheit gewinnt: „Sahne 150 ml" bekommt „1 × 200 ml", nicht
    # „1 × 200 g" (Dichte ~1, aber eine Zeile soll einheitlich lesen).
    if u in ("ml", "g") and p in ("ml", "g") and u != p:
        pack_einheit = u
    return {
        "packs": packs,
        "pack_size": pack_menge,
        "pack_unit": pack_einheit,
        "total": total,
        "hint": f"{packs} × {_kurz(pack_menge)} {pack_einheit}".strip(),
    }


def _kurz(wert: float) -> str:
    """250.0 → „250", 1000.0 → „1.000" (deutsche Schreibweise ohne Nullen)."""
    if abs(wert - round(wert)) < 1e-6:
        ganz = int(round(wert))
        if ganz >= 1000:
            return f"{ganz:,}".replace(",", ".")
        return str(ganz)
    return f"{wert:.1f}".replace(".", ",")
