"""F-06: Die 14 EU-Hauptallergene (Anhang II LMIV).

Vorher gab es nur fuenf Tags (Gluten, Laktose, Nuesse, Ei, Soja). Erdnuss war
nicht von Schalenfruechten getrennt, Fisch, Krebstiere, Sellerie, Senf, Sesam,
Lupinen, Weichtiere und Sulfite fehlten ganz.

Erkennung erfolgt auf Zutatenebene: Ein Rezept "enthaelt" ein Allergen, wenn
eine seiner Zutaten dem Schluesselwort zugeordnet ist. Reine Tags reichen
nicht - "Tomatensauce" kann Gluten enthalten, muss aber nicht.
"""

from __future__ import annotations

import re
import unicodedata

# Schluessel -> (Anzeigename, Schluesselwoerter)
ALLERGENE: dict[str, tuple[str, tuple[str, ...]]] = {
    "gluten": ("Gluten", (
        "weizen", "mehl", "brot", "broetchen", "brötchen", "semmel", "baguette",
        "nudel", "pasta", "spaghetti", "spagetti", "penne", "fusilli", "rigatoni",
        "tortellini", "gnocchi", "couscous", "bulgur", "gerste", "roggen", "dinkel",
        "hafer", "panko", "paniermehl", "panade", "sojasauce", "sojasoße", "bier",
        "pita", "tortilla", "wraps", "croissant", "kuchen", "keks", "griess", "grieß",
    )),
    "krebstiere": ("Krebstiere", (
        "garnele", "garnelen", "scampi", "krebs", "hummer", "languste",
    )),
    "ei": ("Eier", (
        "ei", "eier", "eigelb", "eiweiss", "eiweiß", "mayonnaise", "mayo",
    )),
    "fisch": ("Fisch", (
        "fisch", "lachs", "thunfisch", "anchovis", "sardine", "kabeljau",
        "forelle", "dorsch", "fischsauce", "matjes", "hering", "seelachs",
    )),
    "erdnuss": ("Erdnüsse", (
        "erdnuss", "erdnüsse", "erdnuesse", "erdnussbutter", "erdnussöl", "erdnussoel",
    )),
    "soja": ("Soja", (
        "soja", "tofu", "edamame", "miso", "tamari", "tempeh",
    )),
    "milch": ("Milch", (
        "milch", "sahne", "butter", "kaese", "käse", "joghurt", "quark", "schmand",
        "creme fraiche", "crème fraîche", "gouda", "mozzarella", "parmesan",
        "feta", "pecorino", "buttermilch", "fraiche",
    )),
    "schalenfruechte": ("Schalenfrüchte", (
        "mandel", "mandeln", "cashew", "walnuss", "walnüsse", "walnuesse",
        "haselnuss", "haselnüsse", "haselnuesse", "pistazie", "pekannuss",
        "macadamia", "pinienkern", "nüsse", "nuesse", "nuss",
    )),
    # SPR-002b: Brueh-/Bouillon-Zutaten. Handelsuebliche Gemuesebruehe (Pulver,
    # Paste, Wuerfel) enthaelt regelmaessig Knollensellerie; LMIV verlangt die
    # Deklaration zusammengesetzter Zutaten. Bewusst NICHT getaggt: gluten
    # (Weizenstaerke ist moeglich, aber kein Standardbestandteil - siehe
    # docs/allergen-datenkorrektur-2026-12-14.md).
    "sellerie": ("Sellerie", (
        "sellerie",
        "gemüsebrühe", "gemuesebruehe",
        "gemüsebrühepulver", "gemuesebruehepulver",
        "brühe", "bruehe",
        "brühwürfel", "bruehwuerfel",
        "bouillon",
    )),
    "senf": ("Senf", ("senf", "mustard")),
    "sesam": ("Sesam", ("sesam", "tahin", "tahini", "sesampaste")),
    "sulfite": ("Sulfite", (
        "wein", "weisswein", "weißwein", "rotwein", "essig", "sherry", "portwein",
        "getrocknete früchte", "getrocknete fruechte", "rosinen", "aperitif",
        # SPR-002b: Essig-Lake-Konserven derselben Produktklasse wie "essig".
        "gewürzgurke", "gewuerzgurke", "gewürzgurken", "gewuerzgurken",
    )),
    "lupinen": ("Lupinen", ("lupine", "lupinenmehl")),
    "weichtiere": ("Weichtiere", (
        "muschel", "muscheln", "tintenfisch", "kalmar", "oktopus", "austern",
        "jakobsmuschel",
    )),
}

# Gegenbelege: Schluesselwort -> Zutaten-Muster, bei denen es NICHT greift.
# "Dashi-Bruehe" ist ein Fischfond (Kombu/Bonito) und keine Gemuesebruehe -
# ein Sellerie-Tag waere dort falsch. Das Fisch-Allergen wird fuer Dashi
# bewusst nicht automatisch gesetzt (kombu-only Dashi ist vegan, Produkt
# nicht belegt) - siehe docs/allergen-datenkorrektur-2026-12-14.md.
AUSNAHMEN: dict[str, tuple[str, ...]] = {
    "brühe": ("dashi",),
    "bruehe": ("dashi",),
    # Pflanzenmilch enthaelt kein Milcheiweiss. Ohne diese Ausnahme bekaeme
    # jedes Kokos-Curry das Allergen "milch" und ein milchfreier Haushalt
    # verloere 15+ Rezepte, obwohl sie fuer ihn voellig unbedenklich sind.
    "milch": ("kokosmilch", "kokosdrink", "kokoscreme", "kokosjoghurt",
              "mandelmilch", "sojamilch", "hafermilch", "reismilch",
              "dinkelmilch", "butternut"),
    # "ei" als kurzes Stichwort traf "Eisbergsalat" und "Eis" - kein Ei enthalten.
    "ei": ("eisbergsalat", "eissalat", "eiswuerfel", "eis "),
    # "Butter" traf "Butternut-Kürbis" (Kürbis, keine Molkerei).
    "butter": ("butternut", "erdnussbutter", "nussbutter", "kokosbutter",
               "mandelbutter", "cashewbutter", "erdnussmus", "nussmus"),
    # Pflanzliche Joghurt-Alternativen.
    "joghurt": ("kokosjoghurt", "sojajoghurt", "mandeljoghurt"),
    # Muskatnuss ist keine Schalenfrucht.
    "nuss": ("muskat", "muskatnuss", "erdnuss", "kokosnuss"),
    "nüsse": ("muskat", "muskatnuss", "erdnuss", "erdnüsse", "kokosnuss"),
    "nuesse": ("muskat", "muskatnuss", "erdnuss", "erdnuesse", "kokosnuss"),
}

# "Salbei" endet auf "ei" und wurde damit als Ei gelesen; "Eis"/"Eisbergsalat"
# stehen schon oben. Botanisch und kulinarisch voellig verschiedene Dinge.
AUSNAHMEN["ei"] = AUSNAHMEN["ei"] + ("salbei", "eisberg", "eis ")

# Tags, die ebenfalls auf ein Allergen hinweisen (Fallback)
TAG_HINWEISE: dict[str, str] = {
    "gluten": "gluten",
    "laktose": "milch",
    "ei": "ei",
    "nuesse": "schalenfruechte",
    "soja": "soja",
    "fisch": "fisch",
    "garnelen": "krebstiere",
    "meeresfruechte": "weichtiere",
    "thunfisch": "fisch",
    "lachs": "fisch",
}


UMSCHRIFT = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})


def _normalisiere(text: str) -> str:
    """Kleinschreibung, deutsche Umschrift, keine Sonderzeichen.

    Wichtig: ß/ä/ö/ü werden ZUERST umgeschrieben. Vorher fielen sie durch die
    Zeichenklasse und wurden zu Leerzeichen — "Weißkohl" wurde zu "wei kohl"
    und traf damit das Stichwort "ei" am Wortende. Solche Phantom-Woerter
    erzeugen Allergene, die im Rezept nicht existieren.
    """
    t = (text or "").lower().translate(UMSCHRIFT)
    t = unicodedata.normalize("NFKD", t)
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9 ]+", " ", t)


def _muster(wort: str) -> re.Pattern:
    """Trifft ein Stichwort als eigenes Wort ODER als Wortende-Kompositum.

    Vorher wurde `\\b<wort>` benutzt. Das faengt keine Komposita, bei denen das
    Allergen am Ende steht — "Naturjoghurt", "Buttermilch", "Frischkaese" wurden
    deshalb nie als Milch erkannt (fehlende Allergene = gefaehrliche Richtung).
    Gleichzeitig darf "wein" nicht in "Schweinefleisch" treffen: Suffix-Treffer
    gilt nur, wenn danach das Wort zu Ende ist.
    """
    e = re.escape(wort)
    # Treffer, wenn das Stichwort einen Wortteil ANFANGT oder BEENDET —
    # "Eiernudeln"/"Weizentortillas" (Praefix) und "Naturjoghurt"/"Kokosmilch"
    # (Suffix) werden damit erkannt; "Wein" in "Schweinefleisch" trifft nicht,
    # weil es dort mitten im Wort steht.
    return re.compile(rf"(^|\s){e}|{e}(\s|$)")


def _trifft(zutat: str, wort: str, key: str) -> bool:
    """Trifft ein Stichwort die Zutat — treffer-genau, nicht zutat-weit.

    Eine Ausnahme darf nur den TREFFER aufheben, in dem sie steckt: vorher
    kippte "kokosmilch" die ganze Zutat, sodass "Kokosmilch und Milch" als
    milchfrei galt.
    """
    muster = _muster(wort)
    vetoes = [v for v in (_normalisiere(a) for a in AUSNAHMEN.get(wort, ())) if v]

    def in_ausnahme(start: int, ende: int) -> bool:
        """Ausnahme greift, wenn sie den Treffer umschließt oder direkt davor/danach steht.

        "Kokosmilch" → umschlossen: Ausnahme. "Dashi-Brühe" → "dashi" steht
        direkt davor (nur Trenner dazwischen): Ausnahme. "Kokosmilch und Milch"
        → "kokosmilch" steht NICHT direkt an der zweiten Milch: kein Ausnehmen.
        """
        for veto in vetoes:
            pos = zutat.find(veto)
            while pos != -1:
                v_ende = pos + len(veto)
                umschlossen = pos <= start and ende <= v_ende
                trenner_davor = zutat[v_ende:start].strip(" -") == "" if v_ende <= start else False
                trenner_danach = zutat[ende:pos].strip(" -") == "" if ende <= pos else False
                direkt = (v_ende <= start and trenner_davor) or (ende <= pos and trenner_danach)
                if umschlossen or direkt:
                    return True
                pos = zutat.find(veto, pos + 1)
        return False

    for m in muster.finditer(zutat):
        treffer_text = m.group(0)
        versatz = treffer_text.find(wort)
        start = m.start() + (versatz if versatz >= 0 else 0)
        if in_ausnahme(start, start + len(wort)):
            continue
        return True
    return False


def erkenne_allergene(zutaten: list[str], tags: list[str] | None = None) -> list[str]:
    """Gibt die kanonischen Allergen-Schluessel eines Rezepts zurueck."""
    treffer: set[str] = set()
    norm_zutaten = [_normalisiere(z) for z in zutaten]
    for key, (_label, woerter) in ALLERGENE.items():
        for wort in woerter:
            wn = _normalisiere(wort)
            if not wn:
                continue
            for z in norm_zutaten:
                if not _trifft(z, wn, wort):
                    continue
                treffer.add(key)
                break
            if key in treffer:
                break
    for tag in tags or []:
        hinweis = TAG_HINWEISE.get(_normalisiere(tag).replace(" ", "_"))
        if hinweis:
            treffer.add(hinweis)
    return sorted(treffer)


# Alte Schluessel aus Bestandsdaten (vor F-06) auf die 14 EU-Allergene
ALIASE: dict[str, str] = {
    "laktose": "milch",
    "nuesse": "schalenfruechte",
    "nüsse": "schalenfruechte",
    "eier": "ei",
    "garnelen": "krebstiere",
    "meeresfruechte": "weichtiere",
    "meeresfrüchte": "weichtiere",
    "thunfisch": "fisch",
    "lachs": "fisch",
    "erdnuesse": "erdnuss",
    "erdnüsse": "erdnuss",
}


def kanonisch(key: str) -> str:
    """Bildet alte oder abweichende Schluessel auf die 14 EU-Allergene ab."""
    k = (key or "").strip().lower()
    return ALIASE.get(k, k)


def schluesselwoerter(key: str) -> tuple[str, ...]:
    """Zutaten-Schluesselwoerter eines Allergens (leer bei unbekanntem Schluessel)."""
    eintrag = ALLERGENE.get(kanonisch(key))
    return eintrag[1] if eintrag else ()


def ist_bekannt(key: str) -> bool:
    return kanonisch(key) in ALLERGENE


def anzeige(key: str) -> str:
    return ALLERGENE.get(kanonisch(key), (key, ()))[0]