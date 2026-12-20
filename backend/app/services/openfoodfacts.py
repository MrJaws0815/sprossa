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

import asyncio
import re
import time
from typing import Any, Optional

import httpx

from app.services.supermarkets import sortiere_und_filtere

OFF_SEARCH = "https://search.openfoodfacts.org/search"
OFF_PRODUCT = "https://world.openfoodfacts.org/product/{code}"
# OFF bittet um einen aussagekräftigen User-Agent mit Kontaktadresse.
USER_AGENT = "Sprossa/1.0 (hallo@sprossa.de)"
FELDER = "code,product_name,product_name_de,brands,quantity,nutriscore_grade,nova_group,labels_tags,ingredients_text_de,ingredients_text,categories_tags,stores_tags"

# Kettenslugs, wie sie in OFF (`stores_tags`) vorkommen können.
MARKT_ALIASE = {
    "rewe": {"rewe", "rewe-markt", "rewe-city"},
    "edeka": {"edeka", "edeka-center", "edeka-markt"},
    "aldi": {"aldi", "aldi-sued", "aldi-sued-filiale", "aldi-nord"},
    "lidl": {"lidl", "lidl-markt"},
    "kaufland": {"kaufland"},
    "penny": {"penny"},
    "netto": {"netto", "netto-marken-discount"},
    "dm": {"dm", "dm-drogerie-markt"},
    "rossmann": {"rossmann"},
}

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
    if max_punkte < 75:
        ampel = "grau"  # zu wenig Signale für ein Urteil
    elif quote >= 70:
        ampel = "gruen"
    elif quote >= 45:
        ampel = "gelb"
    else:
        ampel = "rot"

    # Ohne Nutri-Score fehlt das wichtigste Nährwert-Signal (z. B. bei Butter,
    # Öl, Honig). Dann nie „rot" – höchstens „gelb", sonst wäre das Urteil
    # allein aus Verarbeitungsgrad und Zutatenliste unfair.
    if nutriscore not in {"a", "b", "c", "d", "e"}:
        warnungen.append("kein Nutri-Score hinterlegt – Nährwerte unbewertet")
        if ampel == "rot":
            ampel = "gelb"

    return {
        "punkte": quote,
        "ampel": ampel,
        "kriterien": kriterien,
        "warnungen": warnungen,
        "datenlage": max_punkte,
    }


def _namensfilter(produkte: list[dict[str, Any]], begriff: str) -> list[dict[str, Any]]:
    """Behält nur Produkte, deren Name den Suchbegriff enthält.

    OFF liefert bei Freitext oft thematisch verwandte Treffer (zu „butter"
    auch Schokolade). Für Produktvorschläge zählt aber der Artikel selbst.
    """
    wort = begriff.strip().lower()
    if not wort:
        return produkte
    treffer = []
    for p in produkte:
        name = f"{p.get('product_name_de') or ''} {p.get('product_name') or ''}".lower()
        if wort in name:
            treffer.append(p)
    return treffer


def _marke(produkt: dict[str, Any]) -> Optional[str]:
    """Marke robust lesen: Search-a-licious liefert Listen, der alte Endpunkt Strings."""
    brands = produkt.get("brands")
    if isinstance(brands, list):
        for b in brands:
            if b:
                return str(b).replace("xx:", "").split(",")[0].strip()
        return None
    if isinstance(brands, str):
        return brands.split(",")[0].strip() or None
    return None


def _im_markt(produkt: dict[str, Any], supermarket: Optional[str]) -> Optional[bool]:
    """Prüft, ob das Produkt laut OFF in der Kette verkauft wird.

    Rückgabe: True = Kette in `stores_tags`, False = Kette nicht genannt,
    None = kein Markt gewünscht. OFF-Daten dazu sind lückenhaft, deshalb wird
    das Ergebnis nur als Zusatzinfo verwendet (kein Ausschlusskriterium).
    """
    if not supermarket:
        return None
    aliase = MARKT_ALIASE.get(str(supermarket).strip().lower())
    if not aliase:
        return None
    stores = {str(s).lower().replace("en:", "") for s in (produkt.get("stores_tags") or [])}
    if not stores:
        return None
    return bool(stores & aliase)


def _relevanz(produkt: dict[str, Any], begriff: str) -> int:
    """Namensnähe zum Suchbegriff: 3 = identisch, 2 = beginnt damit, 1 = Wort enthalten."""
    name = f"{produkt.get('product_name_de') or ''} {produkt.get('product_name') or ''}".strip().lower()
    wort = begriff.strip().lower()
    if not wort:
        return 0
    if name == wort:
        return 3
    if name.startswith(wort):
        return 2
    if f" {wort}" in f" {name}" or f"{wort} " in name:
        return 1
    return 0


async def _marktinfo_nachladen(
    client: httpx.AsyncClient, code: str, supermarket: Optional[str]
) -> Optional[bool]:
    """Holt `stores_tags` für ein Produkt nach (Search-API liefert sie nicht).

    Pro Suche sind das maximal `limit` Zusatzaufrufe; Fehler werden still
    ignoriert, denn der Markthinweis ist nur eine Zusatzinformation.
    """
    if not supermarket or not code:
        return None
    try:
        r = await client.get(
            f"https://world.openfoodfacts.org/api/v2/product/{code}.json",
            params={"fields": "stores_tags"},
        )
        if r.status_code != 200:
            return None
        daten = (r.json() or {}).get("product") or {}
        return _im_markt(daten, supermarket)
    except Exception:
        return None


async def suche_produkte(
    begriff: str, limit: int = 4, supermarket: Optional[str] = None
) -> list[dict[str, Any]]:
    """Sucht Produkte bei OFF und liefert die bestbewerteten zurück."""
    key = f"{begriff.strip().lower()}|{limit}|{(supermarket or '').lower()}"
    jetzt = time.time()
    cached = _CACHE.get(key)
    if cached and jetzt - cached[0] < CACHE_TTL:
        return cached[1]

    params = {
        "q": begriff,
        # `langs=de` liefert Produkte mit deutschsprachigen Einträgen – der
        # klassische /cgi/search.pl verlangt inzwischen ein OFF-Konto (HTTP 503),
        # die Search-a-licious-API (search.openfoodfacts.org) nicht.
        "langs": "de",
        "page_size": 50,
        "fields": FELDER,
    }
    try:
        async with httpx.AsyncClient(timeout=15.0, headers={"User-Agent": USER_AGENT}) as client:
            r = await client.get(OFF_SEARCH, params=params)
            r.raise_for_status()
            rohdaten = r.json().get("hits") or []
            rohdaten = _namensfilter(rohdaten, begriff)
    except Exception:
        return []

    ergebnisse: list[dict[str, Any]] = []
    for p in rohdaten:
        name = (p.get("product_name_de") or p.get("product_name") or "").strip()
        if not name:
            continue
        bewertung = bewerte(p)
        if bewertung["datenlage"] < 75:
            continue  # ohne ausreichende Daten kein Urteil abgeben
        ergebnisse.append(
            {
                "name": name,
                "marke": _marke(p),
                "menge": p.get("quantity"),
                "nutriscore": (p.get("nutriscore_grade") or "").upper() or None,
                "nova": p.get("nova_group"),
                "code": p.get("code"),
                "off_url": OFF_PRODUCT.format(code=p.get("code")) if p.get("code") else None,
                "_relevanz": _relevanz(p, begriff),
                "im_markt": _im_markt(p, supermarket),
                **bewertung,
            }
        )

    # Vorauswahl für den Markt-Abgleich: die 8 namensnächsten/besten Kandidaten
    # bekommen ihre `stores_tags` nachgeladen (Search-API liefert sie nicht).
    ergebnisse.sort(key=lambda e: (-e["_relevanz"], -e["punkte"]))
    if supermarket and ergebnisse:
        try:
            async with httpx.AsyncClient(timeout=10.0, headers={"User-Agent": USER_AGENT}) as client:
                marktinfos = await asyncio.gather(
                    *[
                        _marktinfo_nachladen(client, str(e.get("code") or ""), supermarket)
                        for e in ergebnisse[:8]
                    ]
                )
            for e, info in zip(ergebnisse[:8], marktinfos):
                if info is not None:
                    e["im_markt"] = info
        except Exception:
            pass

    # Erst Marktpassung (Eigenmarken der Kette, dann OFF-Bestätigung), dann
    # Namensnähe, dann Punkte. Fremd-Eigenmarken werden aussortiert, solange
    # genug Alternativen bleiben.
    ergebnisse = sortiere_und_filtere(ergebnisse, supermarket, limit)
    for e in ergebnisse:
        e.pop("_relevanz", None)

    _CACHE[key] = (jetzt, ergebnisse)
    return ergebnisse
