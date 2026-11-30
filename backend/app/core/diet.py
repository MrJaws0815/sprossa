"""S-04: Diaetklasse aus den Zutaten ableiten.

Warum: Die Diaet-Tags im Katalog waren von Hand gesetzt und widersprachen
sich. "Bunter Wuerstchen-Eintopf" trug `veggie`, "Pizza Prosciutto" trug
gleichzeitig `fleisch` und `vegetarisch`. Fuer ein Produkt, das Allergien und
Ernaehrungsformen filtert, ist das nicht kosmetisch: Wer vegetarisch waehlt,
bekommt Fleisch auf den Teller.

Regel: Die Diaetklasse wird aus den Zutaten abgeleitet, nicht gepflegt.
Fleisch/Fisch schliessen vegetarisch aus, tierische Zutaten schliessen vegan
aus. Alles andere ist Handarbeit fuer Kueche und Anlass.

Zwei Fallen, die dieser Modul beruecksichtigt:
- Umlaute: "Bratwuerste" und "Bratwürste" muessen gleich treffen.
- Wortstamm: "Bratwürste" enthaelt "würst" - ein reiner Wortvergleich
  scheitert daran. Deshalb wird zusaetzlich auf den Stamm geprueft.
"""

from __future__ import annotations

import re

FLEISCH: set[str] = {
    "fleisch", "hack", "hackfleisch", "rinderhack", "rind", "rinderbrust", "rinderfilet",
    "schwein", "schweinefleisch", "schweinebauch", "schweineschnitzel", "hähnchen",
    "haehnchen", "hähnchenbrust", "haehnchenbrust", "hähnchenschenkel", "huhn", "hühner",
    "huehner", "hühnerbrust", "pute", "putenbrust", "truthahn", "ente", "entenbrust",
    "lamm", "lammfleisch", "kalb", "kalbfleisch", "kaninchen", "wild", "reh", "hirsch",
    "wildschwein", "wurst", "würstchen", "wuerstchen", "wiener", "bratwurst", "bratwürste",
    "bratwuerste", "currywurst", "leberwurst", "bockwurst", "weißwurst", "weisswurst",
    "fleischwurst", "leberkäse", "leberkaese", "salami", "schinken", "kochschinken",
    "sahneschinken", "speck", "bacon", "bauchspeck", "chorizo", "sucuk", "kassler",
    "pinkel", "gulasch", "steak", "carpaccio", "ragout", "schnitzel", "frikadelle",
    "pastete", "mortadella", "prosciutto", "hackbraten", "lyoner", "griebenschmalz",
    "schweineschmalz", "hähnchenflügel", "haehnchenfluegel", "schenkel", "keule",
    "brustfilet", "leber", "niere", "zunge", "herz",
    "guanciale", "pancetta", "blutwurst", "brät", "braet", "bratwurstbrät", "corned",
    "rindfleisch", "fleischbrühe", "fleischbruehe", "frühstücksspeck", "fruehstuecksspeck",
    "schweinefilet", "putenschnitzel", "hähnchenschnitzel", "haehnchenschnitzel",
    "hacksteak", "bulette", "cevapcici", "kebab", "döner", "doener",
    "grillwurst", "nürnberger", "nuernberger", "landjäger", "landjaeger", "schinkenwurst",
    "kabanossi", "chorizowurst", "merguez", "lammhack", "rinderhackfleisch",
    "hähnchenhack", "haehnchenhack", "putenhack",
}
FISCH: set[str] = {
    "fisch", "lachs", "lachsfilet", "thunfisch", "sardine", "sardellen", "sardelle",
    "forelle", "kabeljau", "garnele", "garnelen", "shrimp", "shrimps", "muschel",
    "muscheln", "krabben", "hering", "makrele", "seelachs", "wolfsbarsch", "dorade",
    "scampi", "tintenfisch", "calamari", "surimi", "matjes", "aal", "zander", "hecht",
    "kaviar", "fischfilet", "räucherlachs", "raeucherlachs", "schellfisch", "rotbarsch",
    "pangasius", "tilapia", "sardinenfilet", "brisling", "sprotte", "sprotten",
    "seeteufel", "steinbutt", "scholle", "karpfen", "wels", "barsch", "flunder",
    "fischstaebchen", "fischstäbchen", "krabbenfleisch", "garnelenfilet",
}
TIERISCH: set[str] = {
    "ei", "eier", "eigelb", "eiweiss", "eiweiß", "butter", "milch", "sahne", "sahnejoghurt",
    "käse", "kaese", "reibekäse", "reibekaese", "quark", "joghurt", "naturjoghurt",
    "honig", "gelatine", "schmalz", "mascarpone", "ricotta", "mozzarella", "parmesan",
    "pecorino", "frischkäse", "frischkaese", "buttermilch", "schmand", "fraiche", "fraîche",
    "ghee", "sahnequark", "kondensmilch", "hüttenkäse", "huettenkaese", "halloumi", "feta",
    "gouda", "emmentaler", "bergkäse", "bergkaese", "ziegenkäse", "ziegenkaese",
    "schafskäse", "schafskaese", "bratkäse", "bratkaese", "sauerrahm", "crème",
}


def _basisform(text: str) -> str:
    """Kleinschreibung, Umlaute aufgeloest, Klammern entfernt, nur Buchstaben."""
    t = (text or "").lower()
    t = re.sub(r"\([^)]*\)", " ", t)
    t = t.replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")
    return t


def _woerter(text: str) -> set[str]:
    return {w for w in re.split(r"[^a-z]+", _basisform(text)) if w}


def _stamm(wort: str, mindestens: int = 5) -> str:
    return wort[:-1] if len(wort) > mindestens else wort


# S-02/S-04-Nachtrag: Tierarten, die als Wortanfang auftreten ("Rinderbraten",
# "Schweinefilet", "Rehruecken"). Der Stamm-Vergleich verfehlt sie, weil der
# Begriff kuerzer als der Wortstamm ist ("rind" vs. "rinderbraten" -> Stamm
# "rind" ist nur vier Zeichen). Deshalb ein gezielter Praefix-Treffer, aber nur
# fuer unverwechselbare Tierarten - "wild" fehlt bewusst, sonst waere
# "Wildreis" Fleisch.
_TIER_PRAEFIXE: tuple[str, ...] = (
    "rind", "schwein", "haehn", "huhn", "huehn", "lamm", "kalb", "pute",
    "truthahn", "kaninchen", "wildschwein", "reh", "hirsch", "gans", "ente",
    "wachtel",
)


def _trifft(text: str, begriffe: set[str]) -> str | None:
    """Prueft Zutaten- oder Titeltext gegen eine Begriffsliste."""
    basis = _basisform(text).replace(" ", "")
    woerter = _woerter(text)
    for b in begriffe:
        bb = _basisform(b)
        if " " in bb:                      # Mehrwortbegriff
            if bb.replace(" ", "") in basis:
                return b
        elif bb in woerter:                # exaktes Wort
            return b
        else:                              # Stammform ("bratwuerste" ~ "wuerst")
            stamm = _stamm(bb)
            if len(stamm) >= 5 and stamm in basis:
                return b
    # Zusammengesetzte Tierarten ("Rinderbraten", "Schweinefilet").
    for praefix in _TIER_PRAEFIXE:
        if praefix in begriffe and any(w.startswith(praefix) for w in woerter):
            return praefix
    return None


def klassifiziere(zutaten: list[str], titel: str = "") -> dict[str, object]:
    """Leitet die Diaetklasse aus Zutaten (und optional dem Titel) ab.

    Der Titel wird nur ergaenzend geprueft: Zutatenlisten sind gelegentlich
    unvollstaendig ("Bratwurst mit Kartoffelsalat" fuehrt die Bratwurst als
    "Bratwuerste (fein)"), und die Hauptkomponente steht fast immer im Titel.
    """
    pruefen = list(zutaten) + ([titel] if titel else [])

    fleisch_treffer = [z for z in pruefen if _trifft(z, FLEISCH)]
    fisch_treffer = [z for z in pruefen if _trifft(z, FISCH)]
    tierisch_treffer = [z for z in pruefen if _trifft(z, TIERISCH)]

    ist_fleisch = bool(fleisch_treffer)
    ist_fisch = bool(fisch_treffer)
    ist_vegetarisch = not (ist_fleisch or ist_fisch)
    ist_vegan = ist_vegetarisch and not tierisch_treffer

    tags: list[str] = []
    if ist_fleisch:
        tags.append("fleisch")
    if ist_fisch:
        tags.append("fisch")
    if ist_vegetarisch:
        tags.append("vegetarisch")
    if ist_vegan:
        tags.append("vegan")

    return {
        "tags": tags,
        "ist_fleisch": ist_fleisch,
        "ist_fisch": ist_fisch,
        "ist_vegetarisch": ist_vegetarisch,
        "ist_vegan": ist_vegan,
        "ausloeser": {
            "fleisch": fleisch_treffer[:4],
            "fisch": fisch_treffer[:4],
            "tierisch": tierisch_treffer[:4],
        },
    }


# Tags, die eine Diaetklasse behaupten und bei der Neuklassifikation ersetzt werden
DIAET_TAGS: set[str] = {"vegetarisch", "vegan", "fleisch", "fisch", "veggie", "pescetarisch"}
