"""AP-10: Amtliche Lebensmittel-/Produktrückrufe (BVL) importieren und mit
Einkaufslisten abgleichen.

Datenquelle: RSS von lebensmittelwarnung.de (amtliches Portal von Bund und
Ländern), frei und ohne Schlüssel abrufbar. Wir zeigen ausschließlich einen
Hinweis mit Link auf die amtliche Meldung — **keine eigene Bewertung** und
keine Aussage, ob ein konkret gekauftes Produkt betroffen ist.
"""
from __future__ import annotations

import html
import re
import unicodedata
from datetime import datetime
from typing import Any, Iterable, Optional

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.database import ProductWarning

RSS_URL = (
    "https://www.lebensmittelwarnung.de/___LMW-Redaktion/RSSNewsfeed/Functions/RssFeeds/"
    "rssnewsfeed_Alle_DE.xml"
)
USER_AGENT = "Sprossa/1.0 (hallo@sprossa.de)"

# Wörter, die als Treffer nichts taugen (Verpackung, Mengen, Floskeln).
STOPPWOERTER = {
    "gramm", "grammpackung", "packung", "packungen", "beutel", "flasche", "glas",
    "dose", "dosen", "becher", "stueck", "stuck", "liter", "milliliter", "kilo",
    "bio", "frisch", "frische", "frischer", "natur", "naturell", "original",
    "classic", "premium", "golden", "extra", "fein", "feine", "feiner", "grob",
    "produkt", "produkte", "ware", "artikel", "verschiedene", "sorten", "sorte",
    "rueckruf", "warnung", "meldung", "grund", "hersteller", "inverkehrbringer",
    "mindesthaltbarkeit", "haltbarkeit", "charge", "chargen", "los", "kennzeichnung",
    # Zubereitungs- und Farbwörter: sie führen zu Fehltreffern wie
    # „Parmesan gerieben" ↔ „Cheddar gerieben".
    "gerieben", "gehackt", "getrocknet", "gerebelt", "gemahlen", "gefroren",
    "tiefgefroren", "gefriergetrocknet", "geschnitten", "geschält", "ganze", "ganzer",
    "weiss", "weisse", "weisser", "schwarz", "schwarze", "schwarzer",
    "rot", "rote", "roter", "gruen", "grune", "gelb", "gelbe", "bunt", "bunte",
    # Produktformen, die nichts über die Zutat aussagen.
    "paste", "pasten", "nudeln", "nudel", "bruehe", "pulver", "sauce", "sosse",
    "suppe", "snack", "snacks", "mischung", "zubereitung", "fertiggericht",
    "gericht", "gerichte", "beilage", "dressing", "brotaufstrich", "aufstrich",
}


def normalisiere(text: str) -> str:
    """Kleinschreibung, Umlaute auf Grundbuchstaben, Sonderzeichen weg.

    Vergleichsform für den Abgleich: „Käse-Spätzle“ → „kase spatzle“.
    """
    t = (text or "").lower().replace("ß", "ss")
    t = unicodedata.normalize("NFKD", t)
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r"[^a-z0-9 ]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def _woerter(text: str) -> list[str]:
    return [w for w in normalisiere(text).split() if len(w) >= 5 and w not in STOPPWOERTER]


def _passt(zutat: str, zutat_woerter: list[str], titel: str, titel_woerter: list[str]) -> bool:
    """Strikter Wortvergleich zwischen Zutat und Meldungstitel.

    Es zählt nur ein **identisches Wort** (≥ 5 Zeichen) auf beiden Seiten.
    Bewusst streng: „Butter" trifft nicht „Butterbiscuits", „Kreuzkümmel" nicht
    „Knackwurst ohne Kümmel". Lieber ein Hinweis zu wenig als ein Fehlalarm,
    der Familien unnötig beunruhigt.
    """
    if not zutat_woerter or not titel_woerter:
        return False
    return bool(set(zutat_woerter) & set(titel_woerter))


def finde_treffer(
    zutaten: Iterable[tuple[str, str]], warnungen: Iterable[Any]
) -> list[dict[str, Any]]:
    """Verknüpft Listenzutaten mit Rückrufen.

    `zutaten` = (item_id, ingredient_name).
    Treffer nur, wenn ein aussagekräftiges Wort (≥ 5 Zeichen) des Warn-Titels
    in der Zutat vorkommt oder umgekehrt. Bewusst konservativ: lieber ein
    Hinweis zu wenig als ein Fehlalarm bei „passierten Tomaten".
    """
    treffer: list[dict[str, Any]] = []
    for item_id, name in zutaten:
        zutat = normalisiere(name)
        if not zutat:
            continue
        zutat_woerter = [w for w in zutat.split() if len(w) >= 4]
        for w in warnungen:
            titel = normalisiere(getattr(w, "title", "") or "")
            if not titel:
                continue
            titel_woerter = _woerter(titel)
            passung = _passt(zutat, zutat_woerter, titel, titel_woerter)
            if passung:
                treffer.append(
                    {
                        "item_id": item_id,
                        "ingredient_name": name,
                        "warning": {
                            "id": str(getattr(w, "id", "")),
                            "title": getattr(w, "title", ""),
                            "reason": getattr(w, "reason", None),
                            "company": getattr(w, "company", None),
                    "published_at": (
                        pub.isoformat() if (pub := getattr(w, "published_at", None)) else None
                    ),
                            "url": getattr(w, "url", None),
                        },
                    }
                )
                break
    return treffer


def _text_zwischen(rohtext: str, label: str, laenge: int = 160) -> Optional[str]:
    """Schneidet ein Feld wie 'Grund der Meldung: …' aus der Beschreibung."""
    m = re.search(rf"{label}\s*:?\s*(.{{0,{laenge}}}?)(?:\s{{2,}}|[A-ZÄÖÜ][a-zäöü]+:|$)", rohtext)
    return m.group(1).strip() if m else None


def parse_rss(xml_text: str) -> list[dict[str, Any]]:
    """Wandelt den BVL-RSS in Warnungs-Datensätze."""
    import xml.etree.ElementTree as ET

    root = ET.fromstring(xml_text)
    ergebnisse: list[dict[str, Any]] = []
    for item in root.findall(".//item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or item.findtext("guid") or "").strip()
        pub = (item.findtext("pubDate") or "").strip()
        beschreibung = html.unescape(re.sub(r"<[^>]+>", " ", item.findtext("description") or ""))
        beschreibung = re.sub(r"\s+", " ", beschreibung).strip()
        if not title or not link:
            continue
        try:
            veroeffentlicht = datetime.strptime(pub, "%a, %d %b %Y %H:%M:%S %z")
        except ValueError:
            veroeffentlicht = None
        ergebnisse.append(
            {
                "guid": link,
                "title": title,
                "reason": _text_zwischen(beschreibung, "Grund der Meldung")
                or _text_zwischen(beschreibung, "Grund der Warnung"),
                "company": _text_zwischen(beschreibung, "Hersteller / Inverkehrbringer", 120)
                or _text_zwischen(beschreibung, "Inverkehrbringer", 120),
                "published_at": veroeffentlicht,
                "url": link,
            }
        )
    return ergebnisse


async def lade_und_speichere(db: AsyncSession) -> dict[str, int]:
    """Holt den RSS-Feed und legt neue Meldungen an (idempotent über `guid`)."""
    async with httpx.AsyncClient(timeout=30.0, headers={"User-Agent": USER_AGENT}) as client:
        r = await client.get(RSS_URL)
        r.raise_for_status()
        datensaetze = parse_rss(r.text)

    vorhanden = {
        guid
        for (guid,) in (
            await db.execute(select(ProductWarning.guid))
        ).all()
    }
    neu = 0
    for d in datensaetze:
        if d["guid"] in vorhanden:
            continue
        db.add(ProductWarning(**d))
        neu += 1
    await db.commit()
    return {"gesamt": len(datensaetze), "neu": neu}


async def lade_warnungen(db: AsyncSession, limit: int = 400) -> list[ProductWarning]:
    rows = await db.execute(
        select(ProductWarning).order_by(ProductWarning.published_at.desc().nullslast()).limit(limit)
    )
    return list(rows.scalars().all())
