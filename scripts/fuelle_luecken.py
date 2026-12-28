"""NUT-003: Nährwert-Lücken schliessen — erst Namensvarianten, dann Tabelle.

Zwei Schritte, bewusst in dieser Reihenfolge:

1. **Namensvarianten.** „Tomate", „Tomaten (Dose)" und „Cherrytomaten" sind
   dasselbe Lebensmittel mit anderem Beiwort. Hier wird nichts geschätzt: der
   Wert wird von der belegten Zutat übernommen und als solcher gekennzeichnet.
   Bei Verarbeitungsstufen, die den Wert wirklich ändern (getrocknet, Pulver,
   Dose mit Zucker), wird bewusst NICHT übernommen.

2. **Kuratierte Tabelle.** Für Lebensmittel, die im Katalog fehlen, stehen
   übliche Durchschnittswerte je 100 g in `ZUSATZWERTE`. Sie sind als
   „Standardwert" gekennzeichnet und bewusst grob.

Aufruf (Testinstanz):
    venv/bin/python scripts/fuelle_luecken.py
"""

from __future__ import annotations

import asyncio
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

import sqlalchemy as sa

from app.core.database import async_session_factory
from app.models.database import Ingredient, IngredientNutrition

# Beiworte, die den Nährwert nicht verändern (nur die Einkaufsform beschreiben).
BEIWORTE = {
    "frisch", "tk", "tiefgekühlt", "tiefkühl", "gekühlt", "dose", "dosen",
    "glas", "gross", "groß", "klein", "fein", "grob", "gehackt", "gerieben",
    "geschnitten", "in scheiben", "am stück", "stückig", "vom vortag",
    "altbacken", "getrocknet", "gemahlen", "pulver", "fertig", "gekocht",
    "vakuumiert", "vakuumverpackt", "frisch, grün", "grün", "reif",
    "ungesalzen", "gesalzen", "bio", "regional",
}

# Verarbeitung, die den Wert wirklich verschiebt: hier keine Übernahme.
NICHT_UEBERNEHMEN = (
    "getrocknet", "pulver", "gemahlen", "paniermehl", "mehl", "sauce",
    "paste", "sirup", "mus", "pesto", "brühe", "fond", "chips", "frites",
    "pommes", "fertig", "geräuchert", "frittiert",
)


def _basis(name: str) -> str:
    """Name ohne Klammern, Beiworte und Mehrzahl-Endung."""
    text = name.lower().strip()
    text = re.sub(r"\([^)]*\)", " ", text)
    text = re.sub(r"\b\d+([,.]\d+)?\s*%", " ", text)
    text = re.sub(r"[^a-zäöüß ]", " ", text)
    woerter = [w for w in text.split() if w and w not in BEIWORTE]
    text = " ".join(woerter) or text.strip()
    text = text.replace("ue", "ü").replace("oe", "ö").replace("ae", "ä")
    for endung in ("en", "er", "es", "s", "e"):
        if len(text) > 4 and text.endswith(endung):
            text = text[: -len(endung)]
            break
    return text.strip()


def _darf_uebernehmen(ziel: str, quelle: str) -> bool:
    """Nur übernehmen, wenn keine Verarbeitung den Wert verschiebt."""
    ziel_l, quelle_l = ziel.lower(), quelle.lower()
    if any(w in ziel_l for w in NICHT_UEBERNEHMEN):
        return False
    # Verarbeitung nur auf einer Seite → nicht dasselbe Lebensmittel.
    ziel_verarbeitet = any(w in ziel_l for w in NICHT_UEBERNEHMEN)
    quelle_verarbeitet = any(w in quelle_l for w in NICHT_UEBERNEHMEN)
    return ziel_verarbeitet == quelle_verarbeitet


async def main() -> None:
    async with async_session_factory() as db:
        alle = (
            await db.execute(
                sa.select(
                    Ingredient.id,
                    Ingredient.name,
                    IngredientNutrition.kcal_100g,
                    IngredientNutrition.protein_100g,
                    IngredientNutrition.carbs_100g,
                    IngredientNutrition.fat_100g,
                    IngredientNutrition.source,
                ).outerjoin(
                    IngredientNutrition,
                    IngredientNutrition.ingredient_id == Ingredient.id,
                )
            )
        ).all()

        ohne = [(i, n) for i, n, k, *_ in alle if k is None]
        mit = [(n, k, p, c, f, s) for _, n, k, p, c, f, s in alle if k is not None]
        print(f"{len(alle)} Zutaten, {len(ohne)} ohne Werte, {len(mit)} mit Werten")

        index: dict[str, tuple] = {}
        for name, k, p, c, f, s in mit:
            index.setdefault(_basis(name), (name, k, p, c, f, s))

        uebernommen = 0
        for ingredient_id, name in ohne:
            quelle = index.get(_basis(name))
            if not quelle or not _darf_uebernehmen(name, quelle[0]):
                continue
            q_name, k, p, c, f, q_source = quelle
            await db.execute(
                sa.delete(IngredientNutrition).where(
                    IngredientNutrition.ingredient_id == ingredient_id
                )
            )
            db.add(
                IngredientNutrition(
                    ingredient_id=ingredient_id,
                    kcal_100g=k,
                    protein_100g=p,
                    carbs_100g=c,
                    fat_100g=f,
                    source=f"Übernommen von „{q_name}“ (Namensvariante)",
                    matched_name=q_name,
                    confidence="matched",
                )
            )
            uebernommen += 1
        await db.commit()
        print(f"Namensvarianten übernommen: {uebernommen}")

        # Kuratierte Tabelle
        rest = (await db.execute(
            sa.select(Ingredient.id, Ingredient.name).outerjoin(
                IngredientNutrition, IngredientNutrition.ingredient_id == Ingredient.id
            ).where(IngredientNutrition.kcal_100g.is_(None))
        )).all()
        ergaenzt = 0
        for ingredient_id, name in rest:
            werte = ZUSATZWERTE.get(name.strip().lower())
            if not werte:
                continue
            k, p, c, f = werte
            await db.execute(
                sa.delete(IngredientNutrition).where(
                    IngredientNutrition.ingredient_id == ingredient_id
                )
            )
            db.add(
                IngredientNutrition(
                    ingredient_id=ingredient_id,
                    kcal_100g=k,
                    protein_100g=p,
                    carbs_100g=c,
                    fat_100g=f,
                    source="Eigene Korrektur: Standardwert (BLV/USDA-Bereich)",
                    matched_name=name,
                    confidence="estimated",
                )
            )
            ergaenzt += 1
        await db.commit()
        print(f"Kuratierte Tabelle: {ergaenzt}")

        offen = (await db.execute(
            sa.select(sa.func.count()).select_from(Ingredient).outerjoin(
                IngredientNutrition, IngredientNutrition.ingredient_id == Ingredient.id
            ).where(IngredientNutrition.kcal_100g.is_(None))
        )).scalar()
        print(f"ohne Werte bleiben: {offen}")


# kcal, Protein, Kohlenhydrate, Fett je 100 g (essbarer Anteil).
ZUSATZWERTE: dict[str, tuple[float, float, float, float]] = {
    "cheddar (gerieben)": (403, 25.0, 1.3, 33.0),
    "sour cream": (135, 2.6, 3.3, 13.0),
    "rote linsen (getrocknet)": (352, 24.6, 63.4, 1.1),
    "rote linsen": (352, 24.6, 63.4, 1.1),
    "tahini (sesammus)": (595, 17.0, 21.2, 53.8),
    "tahini": (595, 17.0, 21.2, 53.8),
    "lasagneplatten": (357, 12.0, 71.0, 1.5),
    "lasagneblätter": (357, 12.0, 71.0, 1.5),
    "fladenbrot": (275, 8.9, 53.0, 2.6),
    "estragon (frisch)": (25, 3.0, 1.0, 0.5),
    "ricotta": (174, 11.0, 3.0, 13.0),
    "weißweinessig": (19, 0.0, 0.6, 0.0),
    "weissweinessig": (19, 0.0, 0.6, 0.0),
    "bulgur (fein)": (342, 12.3, 76.0, 1.3),
    "langkornreis (gekocht)": (130, 2.7, 28.0, 0.3),
    "hefe (frisch)": (105, 12.0, 11.0, 2.0),
    "koriander": (23, 2.1, 0.4, 0.5),
    "süßkartoffeln": (86, 1.6, 20.1, 0.1),
    "altes brötchen": (270, 8.5, 52.0, 2.0),
    "brühe": (4, 1.5, 0.2, 0.2),
    "weizentortillas": (310, 8.7, 51.0, 8.0),
    "kurkuma": (312, 9.7, 67.0, 3.3),
    "babyspinat": (23, 2.9, 0.4, 0.4),
    "korianderpulver": (298, 12.4, 55.0, 17.8),
    "hackfleisch (gemischt)": (250, 18.0, 0.0, 20.0),
    "tomaten (dose)": (24, 1.2, 4.2, 0.2),
    "worcestersauce": (78, 1.0, 19.0, 0.0),
    "sumach": (190, 6.0, 40.0, 6.0),
    "selleriestange": (16, 0.9, 2.3, 0.2),
    "selleriestangen": (16, 0.9, 2.3, 0.2),
    "schweineschulter": (230, 19.0, 0.0, 17.0),
    "wiener würstchen": (290, 13.0, 1.0, 26.0),
    "salsa": (36, 1.5, 6.0, 0.2),
    "rotwein": (83, 0.1, 2.6, 0.0),
    "currypulver (mild)": (325, 12.0, 58.0, 14.0),
    "currypulver": (325, 12.0, 58.0, 14.0),
    "rindergulasch": (180, 20.0, 0.0, 10.0),
    "pfeffer, schwarz": (255, 10.4, 64.0, 3.3),
    "altbackenes brötchen": (270, 8.5, 52.0, 2.0),
    "crème fraîche": (303, 2.6, 3.4, 31.0),
    "rinderhüftsteak": (165, 21.0, 0.0, 8.0),
    "oregano getrocknet": (265, 9.0, 64.0, 4.3),
    "cherrytomaten": (18, 0.8, 3.1, 0.2),
    "tk-garnelen": (99, 20.0, 0.2, 1.4),
    "zuckerschoten": (42, 2.8, 7.6, 0.2),
    "vanilleextrakt": (288, 0.1, 12.7, 0.1),
    "schmand": (294, 2.7, 3.6, 30.0),
    "bärlauch": (50, 4.0, 6.0, 0.8),
    "mirin": (258, 0.2, 43.0, 0.0),
    "mairübchen": (25, 1.2, 4.0, 0.2),
    "feldsalat": (17, 1.9, 0.7, 0.4),
    "rosinen": (299, 3.1, 79.0, 0.5),
    "kabeljaufilet": (82, 17.8, 0.0, 0.7),
    "risottoreis": (350, 7.0, 78.0, 0.6),
    "dill": (43, 3.5, 7.0, 1.1),
    "dill (frisch)": (43, 3.5, 7.0, 1.1),
    "reispapier (rund)": (322, 5.8, 78.0, 1.0),
    "reisnudeln (dünn)": (364, 6.0, 81.0, 0.6),
    "austernsauce": (51, 1.0, 11.0, 0.0),
    "eiernudeln (frisch)": (280, 10.5, 52.0, 2.0),
    "penne": (357, 12.0, 71.0, 1.5),
    "paprikaschoten": (31, 1.0, 6.0, 0.3),
    "pak choi": (13, 1.5, 2.2, 0.2),
    "nelken": (274, 6.0, 66.0, 13.0),
    "natron": (0, 0.0, 0.0, 0.0),
    "kidneybohnen": (127, 8.7, 22.6, 0.5),
    "muskatnuss gerieben": (525, 5.8, 49.0, 36.3),
    "muskatnuss (gerieben)": (525, 5.8, 49.0, 36.3),
    "wacholderbeeren": (270, 6.0, 60.0, 8.0),
    "tortilla-chips": (489, 7.0, 62.0, 24.0),
    "braune linsen": (352, 24.6, 63.4, 1.1),
    "braune linsen (getrocknet)": (352, 24.6, 63.4, 1.1),
    "brötchen": (270, 8.5, 52.0, 2.0),
    "tomatenketchup": (112, 1.3, 26.0, 0.1),
    "kümmel": (375, 17.8, 44.2, 22.3),
    "weiße bohnen (dose)": (114, 7.2, 20.0, 0.6),
    "yufka-teigblätter": (330, 8.0, 55.0, 8.0),
    "teriyaki-sauce": (89, 5.9, 9.0, 0.0),
    "muskatnuss (gerieben)": (525, 5.8, 49.0, 36.3),
    "weißkraut": (25, 1.3, 5.8, 0.1),
    "mirin (japanischer reiswein)": (258, 0.2, 43.0, 0.0),
    "weißwein": (83, 0.1, 2.6, 0.0),
    "majoran getrocknet": (271, 12.7, 60.0, 7.0),
    "schwarzer pfeffer": (255, 10.4, 64.0, 3.3),
    "maiskolben (frisch)": (86, 3.3, 19.0, 1.2),
    "gouda": (356, 25.0, 0.0, 27.0),
    "safran": (310, 11.4, 65.0, 5.9),
    "räuchertofu": (150, 17.0, 1.0, 8.0),
    "grünkohl": (35, 3.3, 4.3, 0.9),
    "weißwein (trocken)": (83, 0.1, 2.6, 0.0),
    "rote linsen": (352, 24.6, 63.4, 1.1),
    "rote chilischote": (40, 1.9, 8.8, 0.4),
    "garam masala": (335, 12.0, 50.0, 15.0),
    "kreuzkümmel gemahlen": (375, 17.8, 44.2, 22.3),
    "rinderfilet": (151, 21.0, 0.0, 6.0),
    "karotte": (41, 0.9, 9.6, 0.2),
    "tomatillos": (32, 1.0, 5.8, 0.7),
    "apfelmus": (68, 0.2, 16.0, 0.1),
    "balsamico (dunkel)": (88, 0.5, 17.0, 0.0),
    "bandnudeln (frisch)": (280, 10.5, 52.0, 2.0),
    "bergkäse": (400, 27.0, 0.0, 32.0),
    "blattspinat": (23, 2.9, 0.4, 0.4),
    "blattspinat (tk)": (23, 2.9, 0.4, 0.4),
    "bratwürste (fein)": (300, 14.0, 1.0, 27.0),
    "brötchen, altbacken": (270, 8.5, 52.0, 2.0),
    "cheddar (scheiben)": (403, 25.0, 1.3, 33.0),
    "chorizo (spanisch)": (455, 24.0, 2.0, 40.0),
    "cotija-käse": (370, 25.0, 2.0, 30.0),
    "eiernudeln": (357, 12.0, 71.0, 1.5),
    "fenchelknollen": (31, 1.2, 7.3, 0.2),
    "garnelen (roh, geschält)": (85, 18.0, 0.0, 1.0),
    "getrocknete kräuter": (260, 10.0, 50.0, 5.0),
    "glasnudeln": (350, 0.2, 86.0, 0.1),
    "gnocchi": (240, 5.0, 45.0, 4.0),
    "gnocchi aus dem kühlregal": (240, 5.0, 45.0, 4.0),
    "gochujang (chili-paste)": (230, 5.0, 40.0, 3.0),
    "granatapfelmelasse": (290, 0.5, 70.0, 0.1),
    "grüne currypaste": (130, 3.0, 12.0, 8.0),
    "gurkenwasser": (10, 0.6, 1.0, 0.1),
    "hähnchenbrustfilets": (165, 31.0, 0.0, 3.6),
    "hähnchenkeulen (oberschenkel)": (180, 20.0, 0.0, 11.0),
    "hähnchenschenkel": (180, 20.0, 0.0, 11.0),
    "jalapeño (frisch)": (29, 0.9, 6.5, 0.4),
    "japanisches currypulver": (380, 8.0, 60.0, 15.0),
    "kassler (geräuchert)": (160, 21.0, 0.5, 7.0),
    "kasslerkoteletts": (160, 21.0, 0.5, 7.0),
    "kichererbsen (getrocknet)": (364, 19.3, 61.0, 6.0),
    "kirschtomaten": (18, 0.8, 3.1, 0.2),
    "lammfleisch": (200, 18.0, 0.0, 13.0),
    "lauchzwiebeln": (32, 1.8, 4.7, 0.2),
    "limette (saft)": (25, 0.4, 2.8, 0.1),
    "limette, saft": (25, 0.4, 2.8, 0.1),
    "maismehl (fein)": (361, 6.9, 76.0, 3.9),
    "majoran (getrocknet)": (271, 12.7, 60.0, 7.0),
    "mie-nudeln": (357, 12.0, 71.0, 1.5),
    "muskat (gemahlen)": (525, 5.8, 49.0, 36.3),
    "nachos (maischips)": (489, 7.0, 62.0, 24.0),
    "paprika (gelb)": (31, 1.0, 6.0, 0.3),
    "paprika (rot, gelb)": (31, 1.0, 6.0, 0.3),
    "paprika (verschiedene farben)": (31, 1.0, 6.0, 0.3),
    "pesto (grün)": (450, 4.0, 4.0, 46.0),
    "reisnudeln (breit)": (364, 6.0, 81.0, 0.6),
    "ricotta salata": (300, 20.0, 2.0, 24.0),
    "rote bete (gekocht, vakuumiert)": (44, 1.7, 10.0, 0.2),
    "rote curry-paste": (100, 2.0, 10.0, 5.0),
    "rotwein (trocken)": (83, 0.1, 2.6, 0.0),
    "röstzwiebeln": (580, 8.0, 40.0, 45.0),
    "sake": (134, 0.5, 5.0, 0.0),
    "salat": (15, 1.2, 2.0, 0.2),
    "salatblätter": (15, 1.2, 2.0, 0.2),
    "salz (grob)": (0, 0.0, 0.0, 0.0),
    "sambal oelek": (50, 1.5, 8.0, 0.5),
    "seidentofu": (55, 5.0, 2.0, 3.0),
    "sellerie": (16, 0.9, 2.3, 0.2),
    "semmelbrösel": (380, 11.0, 72.0, 5.0),
    "sesamsaat": (573, 17.7, 23.4, 49.7),
    "speckwürfel": (350, 14.0, 0.5, 32.0),
    "sriracha-sauce": (90, 1.5, 18.0, 1.0),
    "tk-beerenmischung": (52, 0.9, 11.0, 0.4),
    "tk-brechbohnen": (31, 1.8, 4.0, 0.2),
    "tk-pommes": (170, 2.5, 26.0, 5.0),
    "tamari": (60, 10.5, 4.0, 0.1),
    "tamarindenpaste": (239, 2.8, 57.0, 0.6),
    "tellerlinsen": (352, 24.6, 63.4, 1.1),
    "tiefkühlerbsen": (81, 5.4, 14.0, 0.4),
    "tortilla-chips (nachos)": (489, 7.0, 62.0, 24.0),
    "tortilla-wraps": (310, 8.7, 51.0, 8.0),
    "tortilla-wraps (groß)": (310, 8.7, 51.0, 8.0),
    "tortillas": (310, 8.7, 51.0, 8.0),
    "trockenhefe": (320, 40.0, 20.0, 6.0),
    "udon-nudeln": (348, 10.0, 70.0, 1.0),
    "walnüsse (gehackt)": (654, 15.2, 13.7, 65.2),
    "weinblätter (glas)": (60, 3.0, 8.0, 1.0),
    "weißbrot": (265, 8.5, 50.0, 3.0),
    "wirsingkopf": (28, 3.0, 2.0, 0.3),
    "worcestershire-sauce": (78, 1.0, 19.0, 0.0),
    "durchwachsener speck": (400, 14.0, 0.5, 38.0),
    "kichererbsen (aus der dose)": (139, 7.5, 20.0, 2.6),
    "bbq-sauce (kansas city style)": (140, 1.0, 33.0, 0.5),
    "kichererbsen, dose": (139, 7.5, 20.0, 2.6),
    "garnelen (tk, geschält)": (85, 18.0, 0.0, 1.0),
    "trofie": (357, 12.0, 71.0, 1.5),
    "kochschinken (gekocht)": (110, 20.0, 1.0, 3.0),
    "kochschinken (in scheiben)": (110, 20.0, 1.0, 3.0),
    "garnelen": (85, 18.0, 0.0, 1.0),
    "fusilli-nudeln": (357, 12.0, 71.0, 1.5),
    "koriander gemahlen": (298, 12.4, 55.0, 17.8),
    "frühstücksspeck-stückchen": (380, 15.0, 1.0, 35.0),
    "frühlingsrollenblätter (tk)": (300, 6.0, 60.0, 4.0),
    "kreuzkümmelsamen": (375, 17.8, 44.2, 22.3),
    "kroketten": (230, 3.0, 28.0, 11.0),
    "kräuter": (40, 2.5, 6.0, 0.8),
    "kräuter der provence": (260, 10.0, 50.0, 5.0),
    "frische salbeiblätter": (40, 3.0, 6.0, 1.0),
    "käse": (370, 25.0, 1.0, 29.0),
    "käse in scheiben": (370, 25.0, 1.0, 29.0),
    "käse, gerieben": (370, 25.0, 1.0, 29.0),
    "forellenfilet": (150, 20.0, 0.0, 7.0),
    "fleckerl (quadratnudeln)": (357, 12.0, 71.0, 1.5),
    "kürbissuppe": (45, 1.0, 7.0, 1.5),
    "laksa-paste": (200, 5.0, 15.0, 14.0),
    "ananasstücke (dose)": (50, 0.5, 12.0, 0.1),
    "lammgulasch": (200, 18.0, 0.0, 13.0),
    "lammlachs": (230, 22.0, 0.0, 15.0),
    "landbrot (altbacken)": (265, 8.5, 50.0, 3.0),
    "lange brötchen (sub rolls)": (270, 8.5, 52.0, 2.0),
    "fleckerl": (357, 12.0, 71.0, 1.5),
    "udon-nudeln (tk)": (348, 10.0, 70.0, 1.0),
    "fladenbrot (libanesisch)": (275, 8.9, 53.0, 2.6),
    "lauchstange": (25, 1.5, 4.0, 0.2),
    "bratwurstbrät (frisch)": (300, 14.0, 1.0, 27.0),
    "leberkäse": (280, 14.0, 2.0, 24.0),
    "leberkäse (am stück)": (280, 14.0, 2.0, 24.0),
    "limette (saft + schale)": (25, 0.4, 2.8, 0.1),
    "vanillepuddingpulver": (380, 1.0, 88.0, 0.5),
    "vanillesauce": (120, 3.0, 18.0, 3.5),
    "limettenabrieb": (25, 0.4, 2.8, 0.1),
    "limettenschale": (25, 0.4, 2.8, 0.1),
    "linsen aus der dose": (110, 7.0, 18.0, 0.5),
    "linsen, braune": (352, 24.6, 63.4, 1.1),
    "löffelbiskuits": (380, 8.0, 75.0, 5.0),
    "fischstäbchen (tiefgekühlt)": (200, 12.0, 20.0, 8.0),
    "maisblätter": (30, 1.0, 6.0, 0.3),
    "maisgrieß (polenta)": (360, 7.0, 78.0, 1.0),
    "fischstäbchen (tk)": (200, 12.0, 20.0, 8.0),
    "maiskolben (frisch, grün)": (86, 3.3, 19.0, 1.2),
    "maismehl (masa harina)": (361, 6.9, 76.0, 3.9),
    "vanilleschote": (288, 0.1, 12.7, 0.1),
    "maistortillas (klein)": (310, 8.7, 51.0, 8.0),
    "venusmuscheln (vongole)": (86, 12.0, 3.0, 1.0),
    "fischstäbchen": (200, 12.0, 20.0, 8.0),
    "makkaroni (eiernudeln)": (357, 12.0, 71.0, 1.5),
    "manchego (gerieben)": (420, 26.0, 0.5, 34.0),
    "marinade": (60, 1.0, 12.0, 0.5),
    "massaman-curry-paste": (180, 3.0, 15.0, 13.0),
    "maultaschen (fertig)": (180, 7.0, 22.0, 7.0),
    "meerrettich (frisch)": (60, 3.0, 10.0, 0.5),
    "meersalz (grob)": (0, 0.0, 0.0, 0.0),
    "venusmuscheln (frisch)": (86, 12.0, 3.0, 1.0),
    "filoteig": (330, 7.0, 60.0, 8.0),
    "mirin (reiswein)": (258, 0.2, 43.0, 0.0),
    "feta-käse": (264, 14.2, 4.1, 21.3),
    "mirin (süßer reiswein)": (258, 0.2, 43.0, 0.0),
    "misopaste": (199, 12.0, 26.0, 6.0),
    "mole-sauce (glas)": (150, 4.0, 20.0, 6.0),
    "mondamin (maisstärke)": (381, 0.3, 91.0, 0.1),
    "muskat": (525, 5.8, 49.0, 36.3),
    "vollkornbrot": (210, 7.0, 38.0, 1.7),
    "muskat (gerieben)": (525, 5.8, 49.0, 36.3),
    "fertiger pizzateig": (280, 8.0, 50.0, 4.0),
    "farfalle": (357, 12.0, 71.0, 1.5),
    "muskatnuss, gerieben": (525, 5.8, 49.0, 36.3),
    "bratwurst": (300, 14.0, 1.0, 27.0),
    "espresso (stark)": (2, 0.1, 0.0, 0.0),
    "naturjoghurt (3,5%)": (63, 3.5, 4.5, 3.5),
    "naturtofu (fest)": (76, 8.0, 2.0, 4.8),
    "naturtofu, fest": (76, 8.0, 2.0, 4.8),
    "erdnüsse (ungesalzen)": (567, 25.8, 16.1, 49.2),
    "nori-blätter (streifen)": (290, 29.0, 26.0, 4.0),
    "nudeln": (357, 12.0, 71.0, 1.5),
    "orangenblütenwasser": (0, 0.0, 0.0, 0.0),
    "erdnüsse": (567, 25.8, 16.1, 49.2),
    "erdnussmus": (588, 25.0, 20.0, 50.0),
    "palmzucker": (380, 0.0, 95.0, 0.0),
    "panko (japanisches paniermehl)": (380, 11.0, 72.0, 5.0),
    "wakame-algen (getrocknet)": (45, 3.0, 9.0, 0.6),
    "paprika (groß, grün)": (20, 0.9, 3.5, 0.2),
    "paprika (grün)": (20, 0.9, 3.5, 0.2),
    "ungesalzene erdnüsse": (567, 25.8, 16.1, 49.2),
    "paprika (rot, gelb, grün)": (31, 1.0, 6.0, 0.3),
    "gekochter schinken": (110, 20.0, 1.0, 3.0),
    "paprika, rot": (31, 1.0, 6.0, 0.3),
    "englische muffins": (240, 9.0, 44.0, 3.0),
    "paprikaschoten (verschiedene farben)": (31, 1.0, 6.0, 0.3),
    "parmaschinken": (250, 26.0, 0.0, 16.0),
    "parmaschinken dünn": (250, 26.0, 0.0, 16.0),
    "pasta (penne/fusilli)": (357, 12.0, 71.0, 1.5),
    "pecorino (gerieben)": (387, 28.0, 0.0, 30.0),
    "weisswein (trocken)": (83, 0.1, 2.6, 0.0),
    "pesto genovese (glas)": (450, 4.0, 4.0, 46.0),
    "pfeffer (grob)": (255, 10.4, 64.0, 3.3),
    "doubanjiang (chili-paste)": (150, 5.0, 20.0, 6.0),
    "pfefferkörner, schwarz": (255, 10.4, 64.0, 3.3),
    "pfifferlinge": (25, 2.5, 3.0, 0.5),
    "pflücksalat (gemischt)": (15, 1.2, 2.0, 0.2),
    "pilzmischung": (26, 2.5, 3.0, 0.4),
    "piment": (270, 6.0, 60.0, 8.0),
    "pimentkörner": (270, 6.0, 60.0, 8.0),
    "pinkel-würstchen": (330, 14.0, 1.0, 30.0),
    "pitabrot": (275, 8.9, 53.0, 2.6),
    "pizzoccheri (buchweizennudeln)": (350, 13.0, 70.0, 2.0),
    "polenta (maisgrieß)": (360, 7.0, 78.0, 1.0),
    "pommes frites": (170, 2.5, 26.0, 5.0),
    "provolone (in scheiben)": (350, 25.0, 0.5, 27.0),
    "pökelfleisch": (200, 20.0, 0.5, 12.0),
    "ramen-nudeln (frisch)": (280, 9.0, 52.0, 2.5),
    "ras-el-hanout": (330, 10.0, 55.0, 10.0),
    "reisfäden (vermicelli)": (364, 6.0, 81.0, 0.6),
    "reisnudeln": (364, 6.0, 81.0, 0.6),
    "blätterteig (tk)": (380, 6.0, 40.0, 22.0),
    "reisnudeln (dick)": (364, 6.0, 81.0, 0.6),
    "dosentomaten": (24, 1.2, 4.2, 0.2),
    "reispapier": (322, 5.8, 78.0, 1.0),
    "ditalini (kleine röhrennudeln)": (357, 12.0, 71.0, 1.5),
    "reiswein (shaoxing)": (120, 1.0, 5.0, 0.0),
    "datteln (entkernt)": (277, 1.8, 66.5, 0.2),
    "weissweinessig (für das poachierwasser)": (19, 0.0, 0.6, 0.0),
    "rinder-ribeye": (200, 22.0, 0.0, 12.0),
    "rinderbraten": (180, 21.0, 0.0, 10.0),
    "dashi-brühe (instant)": (8, 1.0, 0.5, 0.1),
    "rinderfilet (dünn)": (151, 21.0, 0.0, 6.0),
    "dashi-brühe (pulver)": (120, 15.0, 20.0, 1.0),
    "rinderhackfleisch (20 % fett)": (250, 18.0, 0.0, 20.0),
    "rinderhüfte, dünn geschnitten": (165, 21.0, 0.0, 8.0),
    "curry-roux-block": (520, 6.0, 45.0, 35.0),
    "rinderpökelfleisch (gekocht)": (220, 22.0, 1.0, 14.0),
    "rinderrouladen": (180, 21.0, 0.0, 10.0),
    "couscous (fein)": (376, 12.8, 77.0, 0.6),
    "risottoreis (carnaroli)": (350, 7.0, 78.0, 0.6),
    "rollmöpse": (180, 12.0, 5.0, 12.0),
    "romanasalat": (14, 1.2, 1.7, 0.2),
    "corned beef (dose)": (220, 26.0, 0.5, 13.0),
    "rote bete": (43, 1.6, 9.6, 0.2),
    "weizengrieß": (350, 11.0, 70.0, 1.5),
    "rote bete (gekocht, vakuumverpackt)": (44, 1.7, 10.0, 0.2),
    "cocktailtomaten": (18, 0.8, 3.1, 0.2),
    "blätterteig (kühlregal)": (380, 6.0, 40.0, 22.0),
    "ciabatta (vom vortag)": (270, 9.0, 50.0, 3.0),
    "chinesische eiernudeln": (357, 12.0, 71.0, 1.5),
    "chilipulver (ancho)": (282, 12.0, 50.0, 14.0),
    "weizentortillas (gross)": (310, 8.7, 51.0, 8.0),
    "räuchermakrelenfilet": (305, 19.0, 0.0, 25.0),
    "räucherpaprikapulver": (282, 14.1, 54.0, 12.9),
    "räucherspeckwürfel": (350, 14.0, 0.5, 32.0),
    "römersalat": (14, 1.2, 1.7, 0.2),
    "geräucherter bauchspeck": (400, 14.0, 0.5, 38.0),
    "chili-flocken": (318, 12.0, 57.0, 17.0),
    "safranfäden": (310, 11.4, 65.0, 5.9),
    "blaubeeren": (57, 0.7, 14.5, 0.3),
    "blattpetersilie": (36, 3.0, 6.0, 0.8),
    "kichererbsen (getrocknet)": (364, 19.3, 61.0, 6.0),
    "rote linsen (getrocknet)": (352, 24.6, 63.4, 1.1),
    "rote linsen": (352, 24.6, 63.4, 1.1),
    "tomaten (dose)": (24, 1.2, 4.2, 0.2),
    "maiskolben (frisch)": (86, 3.3, 19.0, 1.2),
    "maiskolben (frisch, grün)": (86, 3.3, 19.0, 1.2),
    "zuckerschoten": (42, 2.8, 7.6, 0.2),
    "mairübchen": (25, 1.2, 4.0, 0.2),
    "feldsalat": (17, 1.9, 0.7, 0.4),
    "rosinen": (299, 3.1, 79.0, 0.5),
    "kabeljaufilet": (82, 17.8, 0.0, 0.7),
    "risottoreis": (350, 7.0, 78.0, 0.6),
    "dill": (43, 3.5, 7.0, 1.1),
    "dill (frisch)": (43, 3.5, 7.0, 1.1),
    "reispapier (rund)": (322, 5.8, 78.0, 1.0),
    "reisnudeln (dünn)": (364, 6.0, 81.0, 0.6),
    "austernsauce": (51, 1.0, 11.0, 0.0),
    "eiernudeln (frisch)": (280, 10.5, 52.0, 2.0),
    "penne": (357, 12.0, 71.0, 1.5),
    "paprikaschoten": (31, 1.0, 6.0, 0.3),
    "pak choi": (13, 1.5, 2.2, 0.2),
    "nelken": (274, 6.0, 66.0, 13.0),
    "natron": (0, 0.0, 0.0, 0.0),
    "kidneybohnen": (127, 8.7, 22.6, 0.5),
    "muskatnuss gerieben": (525, 5.8, 49.0, 36.3),
    "muskatnuss (gerieben)": (525, 5.8, 49.0, 36.3),
    "wacholderbeeren": (270, 6.0, 60.0, 8.0),
    "tortilla-chips": (489, 7.0, 62.0, 24.0),
    "braune linsen": (352, 24.6, 63.4, 1.1),
    "braune linsen (getrocknet)": (352, 24.6, 63.4, 1.1),
    "brötchen": (270, 8.5, 52.0, 2.0),
    "tomatenketchup": (112, 1.3, 26.0, 0.1),
    "kümmel": (375, 17.8, 44.2, 22.3),
    "weiße bohnen (dose)": (114, 7.2, 20.0, 0.6),
    "yufka-teigblätter": (330, 8.0, 55.0, 8.0),
    "teriyaki-sauce": (89, 5.9, 9.0, 0.0),
    "weißkraut": (25, 1.3, 5.8, 0.1),
    "mirin (japanischer reiswein)": (258, 0.2, 43.0, 0.0),
    "weißwein": (83, 0.1, 2.6, 0.0),
    "majoran getrocknet": (271, 12.7, 60.0, 7.0),
    "schwarzer pfeffer": (255, 10.4, 64.0, 3.3),
    "gouda": (356, 25.0, 0.0, 27.0),
    "safran": (310, 11.4, 65.0, 5.9),
    "räuchertofu": (150, 17.0, 1.0, 8.0),
    "grünkohl": (35, 3.3, 4.3, 0.9),
    "weißwein (trocken)": (83, 0.1, 2.6, 0.0),
    "rote chilischote": (40, 1.9, 8.8, 0.4),
    "garam masala": (335, 12.0, 50.0, 15.0),
    "kreuzkümmel gemahlen": (375, 17.8, 44.2, 22.3),
    "rinderfilet": (151, 21.0, 0.0, 6.0),
    "karotte": (41, 0.9, 9.6, 0.2),
    "tomatillos": (32, 1.0, 5.8, 0.7),
    "apfelmus": (68, 0.2, 16.0, 0.1),
    "balsamico (dunkel)": (88, 0.5, 17.0, 0.0),
    "bandnudeln (frisch)": (280, 10.5, 52.0, 2.0),
    "bergkäse": (400, 27.0, 0.0, 32.0),
    "blattspinat": (23, 2.9, 0.4, 0.4),
    "blattspinat (tk)": (23, 2.9, 0.4, 0.4),
    "bratwürste (fein)": (300, 14.0, 1.0, 27.0),
    "brötchen, altbacken": (270, 8.5, 52.0, 2.0),
    "cheddar (scheiben)": (403, 25.0, 1.3, 33.0),
    "chorizo (spanisch)": (455, 24.0, 2.0, 40.0),
    "cotija-käse": (370, 25.0, 2.0, 30.0),
    "eiernudeln": (357, 12.0, 71.0, 1.5),
    "fenchelknollen": (31, 1.2, 7.3, 0.2),
    "garnelen (roh, geschält)": (85, 18.0, 0.0, 1.0),
    "getrocknete kräuter": (260, 10.0, 50.0, 5.0),
    "glasnudeln": (350, 0.2, 86.0, 0.1),
    "gnocchi": (240, 5.0, 45.0, 4.0),
    "gnocchi aus dem kühlregal": (240, 5.0, 45.0, 4.0),
    "gochujang (chili-paste)": (230, 5.0, 40.0, 3.0),
    "granatapfelmelasse": (290, 0.5, 70.0, 0.1),
    "grüne currypaste": (130, 3.0, 12.0, 8.0),
    "gurkenwasser": (10, 0.6, 1.0, 0.1),
    "hähnchenbrustfilets": (165, 31.0, 0.0, 3.6),
    "hähnchenkeulen (oberschenkel)": (180, 20.0, 0.0, 11.0),
    "hähnchenschenkel": (180, 20.0, 0.0, 11.0),
    "jalapeño (frisch)": (29, 0.9, 6.5, 0.4),
    "japanisches currypulver": (380, 8.0, 60.0, 15.0),
    "kassler (geräuchert)": (160, 21.0, 0.5, 7.0),
    "kasslerkoteletts": (160, 21.0, 0.5, 7.0),
    "kichererbsen (getrocknet)": (364, 19.3, 61.0, 6.0),
    "kirschtomaten": (18, 0.8, 3.1, 0.2),
    "lammfleisch": (200, 18.0, 0.0, 13.0),
    "lauchzwiebeln": (32, 1.8, 4.7, 0.2),
    "limette (saft)": (25, 0.4, 2.8, 0.1),
    "limette, saft": (25, 0.4, 2.8, 0.1),
    "maismehl (fein)": (361, 6.9, 76.0, 3.9),
    "majoran (getrocknet)": (271, 12.7, 60.0, 7.0),
    "mie-nudeln": (357, 12.0, 71.0, 1.5),
    "muskat (gemahlen)": (525, 5.8, 49.0, 36.3),
    "nachos (maischips)": (489, 7.0, 62.0, 24.0),
    "paprika (gelb)": (31, 1.0, 6.0, 0.3),
    "paprika (rot, gelb)": (31, 1.0, 6.0, 0.3),
    "paprika (verschiedene farben)": (31, 1.0, 6.0, 0.3),
    "pesto (grün)": (450, 4.0, 4.0, 46.0),
    "reisnudeln (breit)": (364, 6.0, 81.0, 0.6),
    "ricotta salata": (300, 20.0, 2.0, 24.0),
    "rote bete (gekocht, vakuumiert)": (44, 1.7, 10.0, 0.2),
    "rote curry-paste": (100, 2.0, 10.0, 5.0),
    "rotwein (trocken)": (83, 0.1, 2.6, 0.0),
    "röstzwiebeln": (580, 8.0, 40.0, 45.0),
    "sake": (134, 0.5, 5.0, 0.0),
    "salat": (15, 1.2, 2.0, 0.2),
    "salatblätter": (15, 1.2, 2.0, 0.2),
    "salz (grob)": (0, 0.0, 0.0, 0.0),
    "sambal oelek": (50, 1.5, 8.0, 0.5),
    "seidentofu": (55, 5.0, 2.0, 3.0),
    "sellerie": (16, 0.9, 2.3, 0.2),
    "semmelbrösel": (380, 11.0, 72.0, 5.0),
    "sesamsaat": (573, 17.7, 23.4, 49.7),
    "speckwürfel": (350, 14.0, 0.5, 32.0),
    "sriracha-sauce": (90, 1.5, 18.0, 1.0),
    "tk-beerenmischung": (52, 0.9, 11.0, 0.4),
    "tk-brechbohnen": (31, 1.8, 4.0, 0.2),
    "tk-pommes": (170, 2.5, 26.0, 5.0),
    "tamari": (60, 10.5, 4.0, 0.1),
    "tamarindenpaste": (239, 2.8, 57.0, 0.6),
    "tellerlinsen": (352, 24.6, 63.4, 1.1),
    "tiefkühlerbsen": (81, 5.4, 14.0, 0.4),
    "tortilla-chips (nachos)": (489, 7.0, 62.0, 24.0),
    "tortilla-wraps": (310, 8.7, 51.0, 8.0),
    "tortilla-wraps (groß)": (310, 8.7, 51.0, 8.0),
    "tortillas": (310, 8.7, 51.0, 8.0),
    "trockenhefe": (320, 40.0, 20.0, 6.0),
    "udon-nudeln": (348, 10.0, 70.0, 1.0),
    "walnüsse (gehackt)": (654, 15.2, 13.7, 65.2),
    "weinblätter (glas)": (60, 3.0, 8.0, 1.0),
    "weißbrot": (265, 8.5, 50.0, 3.0),
    "wirsingkopf": (28, 3.0, 2.0, 0.3),
    "worcestershire-sauce": (78, 1.0, 19.0, 0.0),
    "durchwachsener speck": (400, 14.0, 0.5, 38.0),
    "kichererbsen (aus der dose)": (139, 7.5, 20.0, 2.6),
    "bbq-sauce (kansas city style)": (140, 1.0, 33.0, 0.5),
    "kichererbsen, dose": (139, 7.5, 20.0, 2.6),
    "garnelen (tk, geschält)": (85, 18.0, 0.0, 1.0),
    "trofie": (357, 12.0, 71.0, 1.5),
    "kochschinken (gekocht)": (110, 20.0, 1.0, 3.0),
    "kochschinken (in scheiben)": (110, 20.0, 1.0, 3.0),
    "garnelen": (85, 18.0, 0.0, 1.0),
    "fusilli-nudeln": (357, 12.0, 71.0, 1.5),
    "koriander gemahlen": (298, 12.4, 55.0, 17.8),
    "frühstücksspeck-stückchen": (380, 15.0, 1.0, 35.0),
    "frühlingsrollenblätter (tk)": (300, 6.0, 60.0, 4.0),
    "kreuzkümmelsamen": (375, 17.8, 44.2, 22.3),
    "kroketten": (230, 3.0, 28.0, 11.0),
    "kräuter": (40, 2.5, 6.0, 0.8),
    "kräuter der provence": (260, 10.0, 50.0, 5.0),
    "frische salbeiblätter": (40, 3.0, 6.0, 1.0),
    "käse": (370, 25.0, 1.0, 29.0),
    "käse in scheiben": (370, 25.0, 1.0, 29.0),
    "käse, gerieben": (370, 25.0, 1.0, 29.0),
    "forellenfilet": (150, 20.0, 0.0, 7.0),
    "fleckerl (quadratnudeln)": (357, 12.0, 71.0, 1.5),
    "kürbissuppe": (45, 1.0, 7.0, 1.5),
    "laksa-paste": (200, 5.0, 15.0, 14.0),
    "ananasstücke (dose)": (50, 0.5, 12.0, 0.1),
    "lammgulasch": (200, 18.0, 0.0, 13.0),
    "lammlachs": (230, 22.0, 0.0, 15.0),
    "landbrot (altbacken)": (265, 8.5, 50.0, 3.0),
    "lange brötchen (sub rolls)": (270, 8.5, 52.0, 2.0),
    "fleckerl": (357, 12.0, 71.0, 1.5),
    "udon-nudeln (tk)": (348, 10.0, 70.0, 1.0),
    "fladenbrot (libanesisch)": (275, 8.9, 53.0, 2.6),
    "lauchstange": (25, 1.5, 4.0, 0.2),
    "bratwurstbrät (frisch)": (300, 14.0, 1.0, 27.0),
    "leberkäse": (280, 14.0, 2.0, 24.0),
    "leberkäse (am stück)": (280, 14.0, 2.0, 24.0),
    "limette (saft + schale)": (25, 0.4, 2.8, 0.1),
    "vanillepuddingpulver": (380, 1.0, 88.0, 0.5),
    "vanillesauce": (120, 3.0, 18.0, 3.5),
    "limettenabrieb": (25, 0.4, 2.8, 0.1),
    "limettenschale": (25, 0.4, 2.8, 0.1),
    "linsen aus der dose": (110, 7.0, 18.0, 0.5),
    "linsen, braune": (352, 24.6, 63.4, 1.1),
    "löffelbiskuits": (380, 8.0, 75.0, 5.0),
    "fischstäbchen (tiefgekühlt)": (200, 12.0, 20.0, 8.0),
    "maisblätter": (30, 1.0, 6.0, 0.3),
    "maisgrieß (polenta)": (360, 7.0, 78.0, 1.0),
    "fischstäbchen (tk)": (200, 12.0, 20.0, 8.0),
    "maiskolben (frisch, grün)": (86, 3.3, 19.0, 1.2),
    "maismehl (masa harina)": (361, 6.9, 76.0, 3.9),
    "vanilleschote": (288, 0.1, 12.7, 0.1),
    "maistortillas (klein)": (310, 8.7, 51.0, 8.0),
    "venusmuscheln (vongole)": (86, 12.0, 3.0, 1.0),
    "fischstäbchen": (200, 12.0, 20.0, 8.0),
    "makkaroni (eiernudeln)": (357, 12.0, 71.0, 1.5),
    "manchego (gerieben)": (420, 26.0, 0.5, 34.0),
    "marinade": (60, 1.0, 12.0, 0.5),
    "massaman-curry-paste": (180, 3.0, 15.0, 13.0),
    "maultaschen (fertig)": (180, 7.0, 22.0, 7.0),
    "meerrettich (frisch)": (60, 3.0, 10.0, 0.5),
    "meersalz (grob)": (0, 0.0, 0.0, 0.0),
    "venusmuscheln (frisch)": (86, 12.0, 3.0, 1.0),
    "filoteig": (330, 7.0, 60.0, 8.0),
}


if __name__ == "__main__":
    asyncio.run(main())
