"""AP-21: Produktvorschläge an der Supermarkt-Wahl aus dem Profil ausrichten.

Zwei Signale, beide ohne Lizenzkosten und ohne Scraping:

1. **Eigenmarken** – die stärkste, deterministische Zuordnung. „ja!" gehört zur
   Rewe-Gruppe (Rewe, Penny), „Gut & Günstig" zur Edeka-Gruppe (Edeka, Netto),
   „K-Classic" zu Kaufland. Wer bei Edeka einkauft, will keine ja!-Produkte
   vorgeschlagen bekommen.
2. **`stores_tags` aus Open Food Facts** – amtlich nicht vorhanden, sehr
   lückenhaft gepflegt. Wird nur als Bestätigung genutzt, nie als Beweis.

Bewertung in Stufen (3 = passt, 1 = unbekannt, 0 = passt nicht), damit die
Liste nicht leer wird, wenn die Datenlage dünn ist.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any, Optional

MARKT_NAMEN = {
    "rewe": "Rewe",
    "edeka": "Edeka",
    "aldi": "Aldi",
    "lidl": "Lidl",
    "kaufland": "Kaufland",
    "penny": "Penny",
    "netto": "Netto",
    "norma": "NORMA",
    "dm": "dm",
    "rossmann": "Rossmann",
}

# Marke → Ketten, die sie führen. Mehrfachnennungen sind Absicht: ja! gibt es
# bei Rewe (historisch auch Penny), Gut & Günstig bei Edeka und Netto.
# Stand 20.12.2026, Zuordnungen gegen Hersteller-/Handelsseiten geprüft; als
# nicht belegbar entfernt: „sanugo" (Penny) und „vorteil" (Rewe), außerdem
# „Edeka Bestes" (existiert nicht – Premiumlinien heißen EDEKA Selection,
# Genussmomente, Herzstücke).
EIGENMARKEN: dict[str, set[str]] = {
    # Rewe-Gruppe
    "ja": {"rewe", "penny"},
    "rewe": {"rewe"},
    "rewe beste wahl": {"rewe"},
    "rewe bio": {"rewe"},
    "wilhelm brandenburg": {"rewe", "penny"},
    "penny": {"penny"},
    # Penny stellt die Dachmarke bis 2026 auf Fachmarken um:
    "milprima": {"penny"},
    "san fabio": {"penny"},
    "lindenhof": {"penny"},
    "baeckerkroenung": {"penny"},
    "naturgut": {"penny"},
    "food for future": {"penny"},
    "butcher s": {"penny"},
    # Edeka-Gruppe
    "edeka": {"edeka"},
    "edeka bio": {"edeka"},
    "edeka selection": {"edeka"},
    "edeka genussmomente": {"edeka"},
    "edeka herzstuecke": {"edeka"},
    "gut und gunstig": {"edeka", "netto"},
    "gut & gunstig": {"edeka", "netto"},
    "netto": {"netto"},
    "beste ernte": {"netto"},
    "hofgut": {"netto"},
    "biobio": {"netto"},
    # NORMA
    "bio sonne": {"norma"},
    # Schwarz-Gruppe
    "lidl": {"lidl"},
    "pilos": {"lidl"},
    "milbona": {"lidl"},
    "bellarom": {"lidl"},
    "combino": {"lidl"},
    "freeway": {"lidl"},
    "cien": {"lidl"},
    "sondey": {"lidl"},
    "maribel": {"lidl"},
    "saskia": {"lidl"},
    "deluxe": {"lidl"},
    "vitakrone": {"lidl"},
    "kaufland": {"kaufland"},
    "k classic": {"kaufland"},
    "k bio": {"kaufland"},
    "k bio organic": {"kaufland"},
    "bevola": {"kaufland"},
    # Aldi (Nord + Süd)
    "aldi": {"aldi"},
    "gut bio": {"aldi"},
    "aldi gut bio": {"aldi"},
    "choceur": {"aldi"},
    "mamia": {"aldi"},
    "moser roth": {"aldi"},
    # Drogerien
    "dm": {"dm"},
    "dm bio": {"dm"},
    "dmbio": {"dm"},
    "alverde": {"dm"},
    "balea": {"dm"},
    "denkmit": {"dm"},
    "dontodent": {"dm"},
    "profissimo": {"dm"},
    "ebelin": {"dm"},
    "rossmann": {"rossmann"},
    "babydream": {"rossmann"},
    "alterra": {"rossmann"},
    "domol": {"rossmann"},
    "isana": {"rossmann"},
    "enerbio": {"rossmann"},
}

STUFE_PASST = 3
STUFE_UNBEKANNT = 1
STUFE_FREMD = 0


def _norm(wert: str) -> str:
    t = (wert or "").lower().replace("ß", "ss")
    t = unicodedata.normalize("NFKD", t)
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = t.replace("&", " und ")
    t = re.sub(r"[^a-z0-9 ]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def _varianten(name: str) -> set[str]:
    """Schreibvarianten einer Eigenmarke (OFF pflegt „gut-gunstig", „Gut & Günstig",
    „Gut und Günstig" …)."""
    v = {name, name.replace(" und ", " "), name.replace(" und ", " & ")}
    return {x.strip() for x in v if x.strip()}


def _eigenmarke_ketten(marke: Optional[str]) -> Optional[set[str]]:
    """Ketten, zu deren Eigenmarke die Marke gehört (None = keine Eigenmarke)."""
    name = _norm(marke or "")
    if not name:
        return None
    for eigenmarke, ketten in EIGENMARKEN.items():
        for variante in _varianten(_norm(eigenmarke)):
            if name == variante:
                return ketten
            # Teilmarken wie „ja! Bio" oder „Gut & Günstig Weidebutter": nur am
            # Wortanfang, damit „Jalapeño" nicht als ja!-Produkt gilt.
            if name.startswith(variante + " "):
                return ketten
    return None


def markt_passung(
    marke: Optional[str],
    im_markt: Optional[bool],
    supermarket: Optional[str],
) -> tuple[int, Optional[str]]:
    """Bewertet ein Produkt für die gewählte Kette.

    Rückgabe: (Stufe, Klartext-Hinweis). Ohne Marktwahl immer (1, None).
    """
    markt = (supermarket or "").strip().lower()
    if not markt:
        return STUFE_UNBEKANNT, None
    name = MARKT_NAMEN.get(markt, markt.title())

    ketten = _eigenmarke_ketten(marke)
    if ketten:
        if markt in ketten:
            return STUFE_PASST, f"Eigenmarke {name}"
        return STUFE_FREMD, f"Eigenmarke {MARKT_NAMEN.get(sorted(ketten)[0], 'andere Kette')}"

    if im_markt is True:
        return STUFE_PASST, f"bei {name} laut Open Food Facts"
    return STUFE_UNBEKANNT, None


def sortiere_und_filtere(
    produkte: list[dict[str, Any]], supermarket: Optional[str], limit: int
) -> list[dict[str, Any]]:
    """Sortiert nach Qualitätspunkten, dann Marktpassung, dann Namensnähe.

    **Qualität zuerst** – die Punktzahl aus den eigenen Kriterien (Nutri-Score,
    Verarbeitungsgrad, Bio-Siegel, Zutatenliste) entscheidet über die vorderen
    Plätze. Marktpassung und Namensnähe brechen Gleichstände, weil die
    Punktzahl bewusst in Stufen (z. B. 75/60/45) vergeben wird.

    Fremd-Eigenmarken fliegen raus — aber nur, solange mindestens zwei
    Alternativen übrig bleiben. Sonst bleibt die Liste vollständig und die
    Einträge werden im UI als Fremd-Eigenmarke gekennzeichnet.
    """
    if not supermarket:
        for p in produkte:
            p["markt_stufe"] = STUFE_UNBEKANNT
            p["markt_hinweis"] = None
        produkte.sort(key=_qualitaets_schluessel)
        return produkte[:limit]

    for p in produkte:
        stufe, hinweis = markt_passung(p.get("marke"), p.get("im_markt"), supermarket)
        p["markt_stufe"] = stufe
        p["markt_hinweis"] = hinweis

    passend = [p for p in produkte if p["markt_stufe"] != STUFE_FREMD]
    auswahl = passend if len(passend) >= 2 else produkte
    auswahl.sort(key=_qualitaets_schluessel)
    return auswahl[:limit]


def _qualitaets_schluessel(p: dict[str, Any]) -> tuple:
    """Sortierschlüssel: Qualität vor Markt vor Namensnähe."""
    return (
        -(p.get("punkte") or 0),
        -int(p.get("markt_stufe") or STUFE_UNBEKANNT),
        -int(p.get("_relevanz") or 0),
        len(p.get("warnungen") or []),
        str(p.get("name") or ""),
    )
