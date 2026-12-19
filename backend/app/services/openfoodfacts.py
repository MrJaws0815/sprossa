"""AP-20 (Idee B): Produktvorschläge aus Open Food Facts mit eigenen Kriterien.

Warum OFF: Die Datenbank steht unter der Open Database License (ODbL) und ist
auch kommerziell nutzbar (Quellenangabe + Share-Alike bei Weitergabe einer
abgeleiteten Datenbank). Testergebnisse von Stiftung Warentest/Öko-Test sind
dagegen lizenzpflichtig und werden hier bewusst NICHT verwendet.

Bewertung = eigene, nachvollziehbare Kriterien (keine Testnote, keine
Gesundheitsaussagen):
  + Nutri-Score a/b
  + NOVA-Gruppe <= 3 (wenig ultraverarbeitet)
  + Bio-/Öko-Siegel in den Labels
  + kurze Zutatenliste (<= 8 Zutaten)
  - Zucker/Fett an erster oder zweiter Zutatenstelle
  - sehr lange Zutatenliste (> 15)

Ausgabe: Punktzahl 0-100, Ampel (gruen/gelb/grau) und die Kriterien im
Klartext, damit die Empfehlung erklärbar bleibt.
"""
from __future__ import annotations

import re
import time
from typing import Any, Optional

import httpx

OFF_SEARCH = "https://world.openfoodfacts.org/cgi/search.pl"
OFF_PRODUCT = "https://world.openfoodfacts.org/product/{code}"
# OFF bittet um einen aussagekräftigen User-Agent mit Kontaktadresse.
USER_AGENT = "Sprossa/1.0 (hallo@sprossa.de)"
FELDER = "code,product_name,product_name_de,brands,quantity,nutriscore_grade,nova_group,labels_tags,ingredients_text_de,ingredients_text,categories_tags"

BIO_LABELS = {
    "en:organic", "de:bio", "de:bio-siegel", "en:eu-organic", "fr:ab-agriculture-biologique",
}

_CACHE: dict[str, tuple[float, list[dict[str, Any]]]] = {}
CACHE_TTL = 6 * 60 * 60  # 6 Stunden: OFF-Daten ändern sich langsam, Rücksicht auf die API


def _zutaten_liste(produkt: dict[str, Any]) -> list[str]:
    """Zutaten aus dem Text holen (deutsch bevorzugt), grob zerlegt."""
    text = produkt.get("ingredients_text_de") or produkt.get("ingredients_text") or ""
    teile = [t.strip().lower() for t in re.split(r"[,;()]", text) if t.strip()]
    return teile


def bewerte(produkt: dict[str, Any]) -> dict[str, Any]:
    """Bewertet ein OFF-Produkt. Reine Funktion – ohne Netz, gut testbar."""
    punkte = 0
    max_punkte = 0
    kriterien: list[str] = []
    warnungen: list[str] = []

    nutriscore = (produkt.get("nutriscore_grade") or "").lower().strip()
    if nutriscore in {"a", "b", "c", "d", "e"}:
        max_punkte += 30
        if nutriscore in {"a", "b"}:
            punkte += 30
            kriterien.append(f"Nutri-Score {nutriscore.upper()}")
        elif nutriscore == "c":
            punkte += 15
            kriterien.append("Nutri-Score C")

    nova = produkt.get("nova_group")
    try:
        nova_int = int(nova) if nova is not None else None
    except (TypeError, ValueError):
        nova_int = None
    if nova_int:
        max_punkte += 25
        if nova_int <= 3:
            punkte += 25
            kriterien.append("wenig verarbeitet (NOVA ≤ 3)")
        elif nova_int == 4:
            warnungen.append("stark verarbeitet (NOVA 4)")

    labels = {str(x).lower() for x in (produkt.get("labels_tags") or [])}
    max_punkte += 25
    if labels & BIO_LABELS:
        punkte += 25
        kriterien.append("Bio-Siegel")
    if "en:fair-trade" in labels or "en:fairtrade-international" in labels:
        kriterien.append("Fairtrade")

    zutaten = _zutaten_liste(produkt)
    if zutaten:
        max_punkte += 20
        if len(zutaten) <= 8:
            punkte += 20
            kriterien.append(f"kurze Zutatenliste ({len(zutaten)} Zutaten)")
        elif len(zutaten) > 15:
            warnungen.append(f"lange Zutatenliste ({len(zutaten)} Zutaten)")
        # Zucker/Fett weit vorne?
        for i, z in enumerate(zutaten[:2]):
            if re.search(r"zucker|sirup|glukose|fructose", z):
                warnungen.append(f"Zucker an Stelle {i + 1} der Zutaten")
            if re.search(r"palmfett|pflanzenfett|rapsöl|sonnenblumenöl", z):
                warnungen.append(f"Fett/Öl an Stelle {i + 1} der Zutaten")

    quote = round(punkte / max_punkte * 100) if max_punkte else 0
    if max_punkte < 50:
        ampel = "grau"  # zu wenig Daten für ein Urteil
    elif quote >= 70:
        ampel = "gruen"
    elif quote >= 45:
        ampel = "gelb"
    else:
        ampel = "rot"

    return {
        "punkte": quote,
        "ampel": ampel,
        "kriterien": kriterien,
        "warnungen": warnungen,
        "datenlage": max_punkte,
    }


async def suche_produkte(begriff: str, limit: int = 4) -> list[dict[str, Any]]:
    """Sucht Produkte bei OFF und liefert die bestbewerteten zurück."""
    key = f"{begriff.strip().lower()}|{limit}"
    jetzt = time.time()
    cached = _CACHE.get(key)
    if cached and jetzt - cached[0] < CACHE_TTL:
        return cached[1]

    params = {
        "search_terms": begriff,
        "search_simple": 1,
        "action": "process",
        "json": 1,
        "page_size": 24,
        "countries_tags": "en:germany",
        "fields": FELDER,
    }
    try:
        async with httpx.AsyncClient(timeout=12.0, headers={"User-Agent": USER_AGENT}) as client:
            r = await client.get(OFF_SEARCH, params=params)
            r.raise_for_status()
            rohdaten = r.json().get("products") or []
    except Exception:
        return []

    ergebnisse: list[dict[str, Any]] = []
    for p in rohdaten:
        name = (p.get("product_name_de") or p.get("product_name") or "").strip()
        if not name:
            continue
        bewertung = bewerte(p)
        if bewertung["datenlage"] < 50:
            continue  # ohne ausreichende Daten kein Urteil abgeben
        ergebnisse.append(
            {
                "name": name,
                "marke": (p.get("brands") or "").split(",")[0].strip() or None,
                "menge": p.get("quantity"),
                "nutriscore": (p.get("nutriscore_grade") or "").upper() or None,
                "nova": p.get("nova_group"),
                "code": p.get("code"),
                "off_url": OFF_PRODUCT.format(code=p.get("code")) if p.get("code") else None,
                **bewertung,
            }
        )

    # Beste zuerst, bei Gleichstand der mit weniger Warnungen
    ergebnisse.sort(key=lambda e: (-e["punkte"], len(e["warnungen"]), e["name"]))
    ergebnisse = ergebnisse[:limit]
    _CACHE[key] = (jetzt, ergebnisse)
    return ergebnisse
