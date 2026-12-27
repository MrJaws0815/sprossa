"""F3: Nährwerte eines Rezepts aus den Zutatenwerten rechnen.

Die Rechnung ist einfach, die Umrechnung ist die Arbeit. Aus der Zutat kommen
Werte je 100 g; aus der Rezeptzeile kommt eine Küchenmenge („2 EL", „3 Stück",
„250 ml"). `_gramm()` macht daraus Gramm — oder `None`, wenn die Einheit nicht
belegbar ist. Fehlende Zutaten senken nicht die Qualität der Anzeige, sondern
werden als `coverage` ausgewiesen: „85 % der Zutaten belegt".

Rechenregeln, bewusst konservativ:
* g → direkt, kg → ×1000
* ml → × Dichte (Wasser 1,0; aus den Nährwertdaten bekannt, sonst 1,0)
* Stück → `grams_per_unit["Stück"]`, sonst unbekannt
* EL/TL → `grams_per_unit` (aus Dichte oder Schüttgut-Näherung)
* Prise → 0,5 g (Salz/Gewürz, praktisch vernachlässigbar)
* Bund/Zehe/Dose/Scheibe → unbekannt, wenn kein Eintrag

`coverage` ist mengengewichtet: eine Zutat mit 500 g zählt mehr als eine mit
einer Prise. Das ist die ehrlichere Zahl als „70 % der Zutaten".
"""
from __future__ import annotations

from typing import Any, Iterable, Optional

# Einheiten, die ohne Zutatentabelle in Gramm gehen.
MASSE: dict[str, float] = {"g": 1.0, "gr": 1.0, "gramm": 1.0, "kg": 1000.0}
VOLUMEN: dict[str, float] = {"ml": 1.0, "milliliter": 1.0, "l": 1000.0, "liter": 1000.0}
PRISE_GRAMM = 0.5


def _norm(einheit: Optional[str]) -> str:
    """Einheit vergleichbar machen: „Stueck" == „Stück", „El." == „el"."""
    text = str(einheit or "").strip().lower().replace(".", "")
    for ersatz, zeichen in (("ue", "ü"), ("oe", "ö"), ("ae", "ä"), ("ss", "ß")):
        text = text.replace(ersatz, zeichen)
    return text


def gramm(
    menge: float,
    einheit: Optional[str],
    grams_per_unit: Optional[dict] = None,
    dichte: Optional[float] = None,
) -> Optional[float]:
    """Küchenmenge in Gramm — oder None, wenn nicht belegbar."""
    try:
        q = float(menge)
    except (TypeError, ValueError):
        return None
    if q <= 0:
        return 0.0
    e = _norm(einheit)
    gpu = grams_per_unit or {}

    if e in MASSE:
        return q * MASSE[e]
    if e in VOLUMEN:
        faktor = dichte if (dichte and dichte > 0) else 1.0
        return q * VOLUMEN[e] * faktor
    if e in ("prise", "prisen", "prüse"):
        return q * PRISE_GRAMM

    # Zutatentabelle: Schlüssel wie "EL", "TL", "Stück", "Bund"
    for schluessel, wert in gpu.items():
        if _norm(schluessel) == e and wert:
            return q * float(wert)
    # Mehrzahlformen
    for schluessel, wert in gpu.items():
        if _norm(schluessel).rstrip("s") == e.rstrip("s") and wert:
            return q * float(wert)
    return None


def _summe(zeilen: Iterable[dict], schluessel: str) -> float:
    return sum(float(z.get(schluessel) or 0) for z in zeilen)


def rezept_naehrwerte(
    zutaten: list[dict],
    werte: dict[str, dict],
    portionen: int = 4,
) -> dict:
    """Nährwerte je Portion aus Rezeptzutaten.

    `zutaten`: [{"ingredient_id": str, "quantity": float, "unit": str}]
    `werte`:   {ingredient_id: {"kcal_100g": …, "grams_per_unit": {...}, "specific_gravity": …}}
    """
    gesamt = {"kcal": 0.0, "protein": 0.0, "carbs": 0.0, "fat": 0.0}
    gewicht_gesamt = 0.0
    gewicht_belegt = 0.0
    fehlend: list[str] = []

    for z in zutaten:
        kennung = str(z.get("ingredient_id") or "")
        daten = werte.get(kennung)
        gramm_zutat = gramm(
            z.get("quantity"),
            z.get("unit"),
            (daten or {}).get("grams_per_unit"),
            (daten or {}).get("specific_gravity"),
        )
        if gramm_zutat is None:
            fehlend.append(str(z.get("name") or kennung))
            continue

        gewicht_gesamt += gramm_zutat
        if not daten or daten.get("kcal_100g") is None:
            continue
        gewicht_belegt += gramm_zutat
        anteil = gramm_zutat / 100.0
        gesamt["kcal"] += (daten.get("kcal_100g") or 0) * anteil
        gesamt["protein"] += (daten.get("protein_100g") or 0) * anteil
        gesamt["carbs"] += (daten.get("carbs_100g") or 0) * anteil
        gesamt["fat"] += (daten.get("fat_100g") or 0) * anteil

    coverage = (gewicht_belegt / gewicht_gesamt) if gewicht_gesamt else 0.0
    portionen = max(1, int(portionen or 1))
    return {
        "kcal_per_serving": round(gesamt["kcal"] / portionen, 1),
        "protein_per_serving": round(gesamt["protein"] / portionen, 1),
        "carbs_per_serving": round(gesamt["carbs"] / portionen, 1),
        "fat_per_serving": round(gesamt["fat"] / portionen, 1),
        "coverage": round(coverage, 2),
        # Unter 70 % der Menge belegt: die Anzeige nennt es „Schätzung".
        "is_estimate": coverage < 0.7,
        "missing": fehlend[:12],
    }
