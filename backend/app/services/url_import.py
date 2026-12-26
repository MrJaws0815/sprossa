"""REZ-015b: Rezept per URL einlesen (schema.org/Recipe, JSON-LD).

Kein LLM, kein Scraping-Ratespiel: Viele Rezeptseiten veroeffentlichen ihre
Daten als `application/ld+json` mit `@type: Recipe`. Wir holen die Seite,
suchen diesen Block (auch verschachtelt in `@graph`) und bauen daraus einen
*Vorschlag*, den der Wizard vorbelegt — gespeichert wird erst, wenn der Nutzer
prüft und klickt.

Getestet am 26.12.:
* chefkoch.de  — vollstaendig (Zutaten, Zeiten, Portionen, verschachtelte HowToSection)
* WordPress-Rezeptblogs (Yoast) — vollstaendig
* lecker.de — **kein** Recipe-JSON-LD; dafuer gibt es kein generisches Vorgehen

Sicherheit (SSRF): Nur http/https, nur oeffentliche Hosts (Loopback, private,
link-local und reservierte Bereiche fliegen raus), maximal drei Redirects,
Zeit- und Groessenlimit.
"""
from __future__ import annotations

import ipaddress
import json
import re
import socket
from typing import Any
from urllib.parse import urlparse

import httpx

MAX_BYTES = 3 * 1024 * 1024
TIMEOUT = 12.0
MAX_REDIRECTS = 3
KOPF = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/120 Safari/537.36 SprossaImport/1.0",
    "Accept-Language": "de-DE,de;q=0.9",
}


class ImportFehler(Exception):
    """Fehler, die dem Nutzer als Meldung angezeigt werden."""


def _host_erlaubt(host: str) -> bool:
    """Nur oeffentliche Adressen — sonst liesse sich der Server ins interne Netz schicken."""
    try:
        adresse = socket.gethostbyname(host)
    except OSError:
        return False
    ip = ipaddress.ip_address(adresse)
    return not (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
    )


def _pruefe_url(url: str) -> str:
    teile = urlparse((url or "").strip())
    if teile.scheme not in ("http", "https"):
        raise ImportFehler("Bitte eine vollständige Adresse mit http:// oder https:// angeben.")
    if not teile.hostname:
        raise ImportFehler("Die Adresse enthält keinen Hostnamen.")
    if not _host_erlaubt(teile.hostname):
        raise ImportFehler("Diese Adresse zeigt nicht auf eine öffentliche Seite.")
    return teile.geturl()


def _lade(url: str) -> tuple[str, str]:
    """Holt die Seite. Gibt (HTML, endgueltige URL) zurueck."""
    aktuell = url
    for _ in range(MAX_REDIRECTS + 1):
        try:
            with httpx.Client(timeout=TIMEOUT, headers=KOPF, follow_redirects=False) as c:
                antwort = c.get(aktuell)
        except httpx.HTTPError as e:
            raise ImportFehler(f"Die Seite ließ sich nicht laden ({type(e).__name__}).")

        if antwort.status_code in (301, 302, 303, 307, 308):
            ziel = antwort.headers.get("location")
            if not ziel:
                raise ImportFehler("Die Seite leitet ins Leere weiter.")
            aktuell = _pruefe_url(ziel if ziel.startswith("http") else f"{aktuell}{ziel}")
            continue
        if antwort.status_code in (401, 403):
            raise ImportFehler("Die Seite blockiert automatisierte Abrufe.")
        if antwort.status_code >= 400:
            raise ImportFehler(f"Die Seite antwortet mit HTTP {antwort.status_code}.")

        html = antwort.text
        if len(html.encode("utf-8", "ignore")) > MAX_BYTES:
            raise ImportFehler("Die Seite ist zu groß.")
        return html, aktuell

    raise ImportFehler("Die Seite leitet zu oft weiter.")


# ── JSON-LD ──────────────────────────────────────────────────────────────

def _bloecke(html: str) -> list[Any]:
    roh = re.findall(
        r'<script[^>]*ld\+json[^>]*>(.*?)</script>', html, re.S | re.I
    )
    daten: list[Any] = []
    for block in roh:
        text = block.strip().lstrip("\ufeff")
        if not text:
            continue
        try:
            daten.append(json.loads(text))
        except json.JSONDecodeError:
            continue
    return daten


def _rezept_objekt(html: str) -> dict | None:
    """Erstes Recipe-Objekt, auch aus @graph oder Listen."""
    stapel = list(_bloecke(html))
    while stapel:
        o = stapel.pop(0)
        if isinstance(o, list):
            stapel.extend(o)
            continue
        if not isinstance(o, dict):
            continue
        if isinstance(o.get("@graph"), list):
            stapel.extend(o["@graph"])
        typ = o.get("@type")
        if typ == "Recipe" or (isinstance(typ, list) and "Recipe" in typ):
            return o
    return None


def _schritte_flach(wert: Any) -> list[str]:
    """HowToSection/HowToStep/String -> Liste von Schritt-Texten."""
    if isinstance(wert, str):
        return [wert]
    if isinstance(wert, dict):
        typ = wert.get("@type")
        if typ in ("HowToSection", "ItemList"):
            return [
                s for eintrag in (wert.get("itemListElement") or [])
                for s in _schritte_flach(eintrag)
            ]
        text = wert.get("text") or wert.get("name") or ""
        return [text] if isinstance(text, str) else []
    if isinstance(wert, list):
        return [s for eintrag in wert for s in _schritte_flach(eintrag)]
    return []


def _dauer_minuten(wert: Any) -> int | None:
    """ISO-8601 (PT1H20M) oder „20 min"/„1 Std" -> Minuten."""
    if wert is None:
        return None
    text = str(wert).strip()
    m = re.fullmatch(r"P(?:\d+D)?T?(?:(\d+)H)?(?:(\d+)M)?", text, re.I)
    if m:
        stunden = int(m.group(1) or 0)
        minuten = int(m.group(2) or 0)
        gesamt = stunden * 60 + minuten
        return gesamt or None
    m = re.search(r"(\d+)\s*(std|stunden|h)", text, re.I)
    if m:
        return int(m.group(1)) * 60
    m = re.search(r"(\d+)\s*(min|minuten|m)", text, re.I)
    if m:
        return int(m.group(1))
    return None


def _portionen(wert: Any) -> int | None:
    """„4", „4 Portionen", ["4", "4 Portionen"] -> 4."""
    kandidaten = wert if isinstance(wert, list) else [wert]
    for k in kandidaten:
        m = re.search(r"\d{1,2}", str(k))
        if m:
            zahl = int(m.group(0))
            if 1 <= zahl <= 50:
                return zahl
    return None


def _zutat_text(wert: Any) -> str:
    """Zutateneintrag flach machen (manche Seiten liefern Objekte)."""
    if isinstance(wert, dict):
        wert = wert.get("text") or wert.get("name") or ""
    text = str(wert or "").strip()
    # „Kartoffel(n)" / „Karotte(n)" -> lesbare Form
    text = re.sub(r"\(n\)", "", text)
    return re.sub(r"\s+", " ", text)


def _tags_aus_keywords(wert: Any) -> list[str]:
    """Keywords des Rezepts auf das Sprossa-Vokabular abbilden."""
    from app.core.tags import VOKABULAR, kanonisch

    roh: list[str] = []
    if isinstance(wert, str):
        roh = [t.strip() for t in re.split(r"[,;]", wert)]
    elif isinstance(wert, list):
        roh = [str(t).strip() for t in wert]
    treffer: list[str] = []
    for wort in roh:
        slug = kanonisch(wort)
        if slug in VOKABULAR and slug not in treffer:
            treffer.append(slug)
    return treffer


def _autor(wert: Any) -> str | None:
    if isinstance(wert, dict):
        return wert.get("name")
    if isinstance(wert, str):
        return wert
    return None


def hole_rezept(url: str) -> dict:
    """Rezeptvorschlag von einer Seite holen. Speichert nichts."""
    geprueft = _pruefe_url(url)
    html, end_url = _lade(geprueft)
    objekt = _rezept_objekt(html)
    if objekt is None:
        raise ImportFehler(
            "Auf dieser Seite stehen keine Rezeptdaten (schema.org/Recipe). "
            'Nutze stattdessen den Text-Import (Zutatenliste einfügen).' 
        )

    titel = (objekt.get("name") or "").strip()
    if len(titel) < 3:
        raise ImportFehler("Die Seite nennt keinen Rezepttitel.")

    zutaten = [
        _zutat_text(z) for z in (objekt.get("recipeIngredient") or []) if _zutat_text(z)
    ]
    schritte = [s.strip() for s in _schritte_flach(objekt.get("recipeInstructions")) if s.strip()]

    prep = _dauer_minuten(objekt.get("prepTime"))
    cook = _dauer_minuten(objekt.get("cookTime"))
    gesamt = _dauer_minuten(objekt.get("totalTime"))
    if cook is None and gesamt and prep:
        cook = max(0, gesamt - prep)

    quelle = urlparse(end_url)
    return {
        "title": titel[:200],
        "description": (objekt.get("description") or "").strip()[:500] or None,
        "servings": _portionen(objekt.get("recipeYield")),
        "prep_time_minutes": prep,
        "cook_time_minutes": cook,
        "steps": schritte,
        "ingredients": zutaten,
        "tags": _tags_aus_keywords(objekt.get("keywords")),
        "source_url": end_url,
        "source_host": quelle.hostname,
        "author": _autor(objekt.get("author")),
        "image_url": (
            objekt.get("image")
            if isinstance(objekt.get("image"), str)
            else (objekt.get("image") or {}).get("url")
            if isinstance(objekt.get("image"), dict)
            else None
        ),
    }
