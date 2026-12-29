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

import re
import uuid
from datetime import UTC, datetime
from typing import Any, Iterable, Optional

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.database import IngredientNutrition, RecipeIngredient, RecipeNutrition

# Frittieröl wird nicht gegessen. 500 ml Sonnenblumenöl in der Zutatenliste
# sind keine 4.100 kcal für vier Personen, sondern das Bad, aus dem die
# Arancini kommen. Aufgenommen werden beim Frittieren je nach Lebensmittel
# etwa 8–15 % — wir rechnen mit 12 % und markieren das Ergebnis als Schätzung.
FRITTIEREN_AB_ML = 150.0
FRITTIEREN_AUFNAHME = 0.1


def frittier_aufnahme(gramm: float) -> float:
    """NUT-023: Anteil des Oels, der im Gericht bleibt — stetig und monoton.

    Bis 100 ml (Anbraten) bleibt der groesste Teil im Essen, danach waechst
    die Aufnahme nur noch langsam (Frittierbad). Wichtig: die Funktion ist
    streng monoton, mehr Oel ergibt nie weniger Kalorien.
    """
    if gramm <= 0:
        return 0.0
    if gramm <= 100.0:
        return gramm * 0.8
    return 80.0 + (gramm - 100.0) * FRITTIEREN_AUFNAHME
# Ohne Wortgrenze: „Pflanzenöl", „Olivenöl" und „Frittieröl" enthalten das
# Wort „öl" mitten im Namen. Mit `\b` davor traf die Regel nur „Öl …" und
# damit praktisch nie — Falafel stand mit 122 g Fett im Katalog.
_OEL_RE = re.compile(r"(öl|oel|frittier)", re.IGNORECASE)


def _ist_frittieröl(name: Optional[str], menge: float, einheit: Optional[str]) -> bool:
    """Öl in der Pfanne oder im Bad — beides wird nicht ganz gegessen."""
    e = _norm(einheit)
    if e not in ("ml", "l", "liter", "milliliter"):
        return False
    return bool(_OEL_RE.search(name or ""))


def _ist_frittierbad(name: Optional[str], menge: float, einheit: Optional[str]) -> bool:
    """Nur grosse Mengen sind ein Bad — fuer den Schaetz-Hinweis."""
    e = _norm(einheit)
    if e not in ("ml", "l", "liter", "milliliter"):
        return False
    ml = menge * (1000.0 if e in ("l", "liter") else 1.0)
    return ml >= FRITTIEREN_AB_ML and bool(_OEL_RE.search(name or ""))


# Konserven: Eine Dose Kichererbsen enthält gekochte, nicht getrocknete
# Kichererbsen. Die Nährwerttabelle führt für „Kichererbsen" die Trockenware
# (338 kcal/100 g) — damit kam eine Falafel-Portion auf 1.377 kcal. Für
# Dosen/Glas gilt deshalb der Wert des verzehrfertigen Lebensmittels.
KONSERVE: list[tuple[str, tuple[float, float, float, float]]] = [
    (r"kichererbse", (139.0, 7.5, 20.0, 2.6)),
    (r"kidneybohne|bohnen", (114.0, 7.2, 20.0, 0.6)),
    (r"\bmais\b|maiskorn", (86.0, 3.3, 19.0, 1.0)),
    (r"linsen", (110.0, 7.0, 18.0, 0.5)),
    (r"erbsen", (81.0, 5.4, 14.0, 0.4)),
    (r"tomate", (24.0, 1.2, 4.2, 0.2)),
    (r"ananas", (50.0, 0.5, 12.0, 0.1)),
    (r"kokosmilch", (197.0, 2.0, 3.0, 21.0)),
    (r"thunfisch", (116.0, 26.0, 0.0, 1.0)),
    (r"pfirsich|aprikose", (50.0, 0.8, 11.0, 0.1)),
]

KONSERVEN_EINHEITEN = {"dose", "dosen", "glas", "bügelglas", "konserve"}

# NUT-017: Untergrenze je Gerichtart. Sie ist eine Notbremse gegen kaputte
# Daten (der Testbericht sah 62-kcal-Teller), nicht gegen leichte Gerichte:
# eine Suppe, ein Salat oder ein Rührei ist ein Abendessen. Seit die Nährwerte
# stimmen, liegt das leichteste echte Gericht bei 108 kcal.
MIN_KCAL_HAUPTGERICHT = 150.0
MIN_KCAL_SUPPE = 80.0


def ist_suppe(titel: Optional[str], tags: Optional[list] = None) -> bool:
    """Suppen auch ohne passenden Tag erkennen („Kürbissuppe" hat keinen)."""
    if titel and "suppe" in titel.lower():
        return True
    return any("suppe" in str(t).lower() for t in (tags or []))


def mindest_kcal(titel: Optional[str], tags: Optional[list] = None) -> float:
    """Untergrenze, ab der ein Gericht als Abendessen durchgeht."""
    return MIN_KCAL_SUPPE if ist_suppe(titel, tags) else MIN_KCAL_HAUPTGERICHT


def konservenwerte(name: Optional[str], einheit: Optional[str]) -> Optional[dict]:
    """Werte des verzehrfertigen Inhalts, wenn die Zutat aus der Dose kommt."""
    if _norm(einheit) not in KONSERVEN_EINHEITEN:
        return None
    n = _falte(name or "")
    for muster, (kcal, prot, carbs, fett) in KONSERVE:
        if re.search(muster, n, re.IGNORECASE):
            return {
                "kcal_100g": kcal,
                "protein_100g": prot,
                "carbs_100g": carbs,
                "fat_100g": fett,
            }
    return None


# Einheiten, die ohne Zutatentabelle in Gramm gehen.
MASSE: dict[str, float] = {"g": 1.0, "gr": 1.0, "gramm": 1.0, "kg": 1000.0}
VOLUMEN: dict[str, float] = {"ml": 1.0, "milliliter": 1.0, "l": 1000.0, "liter": 1000.0}
PRISE_GRAMM = 0.5
# Ab dieser Menge zählt eine Zutat für die Abdeckung mit. Darunter (Prise,
# TL Gewürz) fällt sie weder positiv noch negativ ins Gewicht.
RELEVANT_AB_GRAMM = 5.0

# NUT-002: Zutaten, die keine Luecke sein koennen. Sie zaehlen fuer die
# Naehrwerte, aber nicht fuer die Abdeckung.
_NEUTRAL = re.compile(
    r"^wasser|wasser\b|kochwasser|eiswasser|nudelwasser|brühe|bruehe"
    r"|^fond|^dashi|^eiswürfel|^holz|holzspie|^spieß|^spiess|küchenpapier"
    r"|alufolie|backpapier|^zahnstocher|^chili-reste|^backofen",
    re.IGNORECASE,
)


# Haushaltsmaße: was wiegt „1 Stück" in der Küche? Ohne diese Tabelle zählten
# Zutaten in Stück/Dose/Scheibe mit 0 — ein Rührei aus 8 Eiern kam so auf
# 0,1 g Protein. Die Werte sind übliche Küchenmaße (essbarer Anteil), keine
# Messwerte am konkreten Produkt; sie stehen deshalb als „geschätzt" in der
# Anzeige. Reihenfolge zählt: die erste passende Regel gewinnt.
STANDARD_GEWICHTE: list[tuple[str, float]] = [
    # Eier: 60 g mit Schale, 55 g essbar — hier der essbare Anteil.
    (r"\b(ei|eier|hühnerei|huehnerei|freilandei)\b", 55.0),
    (r"eigelb", 17.0),
    (r"\beiwei(ss|ß)\b", 33.0),
    (r"zwiebel", 80.0),
    (r"^(knoblauch)?zehe", 5.0),
    (r"^knoblauch", 5.0),
    (r"kartoffel", 80.0),
    (r"^cherrytomate", 15.0),
    (r"^tomate|^romatomate", 90.0),
    (r"^karotte|^möhre|^moehre", 80.0),
    (r"^salatgurke|^gurke", 400.0),
    (r"^paprika", 150.0),
    (r"^apfel", 180.0),
    (r"^banane", 120.0),
    (r"^zitrone", 100.0),
    (r"^limette", 60.0),
    (r"^avocado", 200.0),
    (r"^lauch|^porree", 250.0),
    (r"^frühlingszwiebel|^fruehlingszwiebel", 20.0),
    (r"^toast", 25.0),
    (r"^brotscheibe|^brot", 40.0),
    (r"^brötchen|^broetchen", 60.0),
    # „Weizen-Tortillas" beginnt nicht mit „tortilla" — mit Anker traf die
    # Regel nie und 8 Stück wurden zu 800 g Teig (Fajita-Pfanne: 1.142 kcal).
    (r"tortilla|\bwrap\b|fladenbrot|pita", 45.0),
    (r"brötchen|broetchen|semmel", 60.0),
    (r"^baguette|^ciabatta", 60.0),
    (r"^scheibe", 25.0),
    (r"^dose", 250.0),
    (r"^bund", 30.0),
    (r"^stange|^staudensellerie", 40.0),
    (r"^maiskolben", 200.0),
    (r"^chili", 15.0),
    # Blatt-/Plattenware: ein Lasagneblatt wiegt rund 10 g, nicht 100. Der
    # generische „1 Stück = 100 g"-Fallback machte aus 12 Blättern 1,2 kg
    # Teig — die Spinat-Lasagne stand mit 1.792 kcal pro Portion im Katalog.
    (r"lasagneblatt|lasagneplatte|nudelplatte", 10.0),
    (r"fischstäbchen", 30.0),
    (r"^blatt\b|^blätter\b", 10.0),
    (r"filoteig|yufka", 60.0),
    (r"reispapier", 12.0),
    (r"maisblatt", 5.0),
    (r"maistortilla", 25.0),
    (r"lorbeerblatt", 0.2),
    # Gewürznelken sind ein Gewürz, keine Frucht: 1 Stück sind Zehntelgramm.
    (r"^nelken\b", 0.1),
    (r"^ingwer", 20.0),
    (r"^granatapfel", 250.0),
    (r"gewürzgurke", 30.0),
    (r"^radieschen", 8.0),
    (r"wiener würstchen|würstchen", 40.0),
    (r"hähnchenkeule|hähnchenschenkel", 200.0),
    (r"^fladenbrot", 250.0),
    (r"^holzspie", 3.0),
]

# Fallback, wenn keine Regel passt: eine übliche Portion je Einheit. Bewusst
# grob — und bewusst als „geschätzt" markiert, damit die Anzeige es sagt.
EINHEIT_FALLBACK: dict[str, float] = {
    "stück": 100.0,
    "stueck": 100.0,
    "dose": 250.0,
    "scheibe": 25.0,
    "bund": 30.0,
    "zehe": 5.0,
    "becher": 150.0,
    "handvoll": 30.0,
    "päckchen": 10.0,
    "paeckchen": 10.0,
    "packung": 250.0,
    "tüte": 100.0,
    "tuete": 100.0,
    "flasche": 500.0,
    "glas": 200.0,
    "kasten": 500.0,
    "schuss": 5.0,
}


_EINHEIT_KURZ: dict[str, str] = {
    "stk": "stück",
    "stck": "stück",
    "st": "stück",
    "stk.": "stück",
    "ds": "dose",
    "dosen": "dose",
    "scheiben": "scheibe",
    "blätter": "blatt",
    "zehen": "zehe",
    "bünde": "bund",
    "bunde": "bund",
    "becher": "becher",
    "päckli": "päckchen",
    "stangen": "stange",
    "kolben": "maiskolben",
}


_UMLAUT = str.maketrans({"ä": "a", "ö": "o", "ü": "u", "ß": "ss"})


def _falte(text: str) -> str:
    """Umlaute falten, damit „Lasagneblätter" jeden Muster findet, das
    „lasagneblatt" heisst (Lehre aus der 1.792-kcal-Lasagne)."""
    return text.lower().translate(_UMLAUT)


def haushaltsgewicht(name: Optional[str], einheit: Optional[str]) -> Optional[float]:
    """Gramm für „1 <einheit>" dieser Zutat — aus Küchenmaßen, sonst None."""
    e = _EINHEIT_KURZ.get(_norm(einheit), _norm(einheit))
    n = _falte(name or "")
    for muster, gramm in STANDARD_GEWICHTE:
        if re.search(_falte(muster), n, re.IGNORECASE):
            return gramm
    if e in EINHEIT_FALLBACK:
        return EINHEIT_FALLBACK[e]
    # Mehrzahl: „Scheiben" → „Scheibe"
    return EINHEIT_FALLBACK.get(e.rstrip("s")) or EINHEIT_FALLBACK.get(e.rstrip("n"))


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
    name: Optional[str] = None,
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

    # Haushaltsmaß je Zutat („1 Ei") und, wenn auch das fehlt, je Einheit
    # („1 Stück"). Beides ist eine Schätzung — aber eine Schätzung ist besser
    # als 0, denn 0 ist nachweislich falsch.
    haushalt = haushaltsgewicht(name, einheit)
    if haushalt:
        return q * haushalt
    return None


def gramm_mit_quelle(
    menge: float,
    einheit: Optional[str],
    grams_per_unit: Optional[dict] = None,
    dichte: Optional[float] = None,
    name: Optional[str] = None,
) -> tuple[Optional[float], bool]:
    """Gramm und ob der Wert geschätzt ist (Haushaltsmaß statt Beleg)."""
    wert = gramm(menge, einheit, grams_per_unit, dichte, name)
    if wert is None:
        return None, False
    e = _norm(einheit)
    sicher = e in MASSE or e in VOLUMEN
    if not sicher:
        for schluessel, gramm_wert in (grams_per_unit or {}).items():
            if gramm_wert and _norm(schluessel).rstrip("s") == e.rstrip("s"):
                sicher = True
                break
    return wert, not sicher


# ── Datenbank ────────────────────────────────────────────────────────────


async def werte_fuer(db: AsyncSession, ingredient_ids: Iterable[Any]) -> dict[str, dict]:
    """Naehrwerte der genannten Zutaten als {ingredient_id: {...}}."""
    kennungen = [k for k in ingredient_ids if k]
    if not kennungen:
        return {}
    zeilen = (
        await db.execute(
            sa.select(IngredientNutrition).where(
                IngredientNutrition.ingredient_id.in_(kennungen)
            )
        )
    ).scalars().all()
    return {
        str(z.ingredient_id): {
            "kcal_100g": z.kcal_100g,
            "protein_100g": z.protein_100g,
            "carbs_100g": z.carbs_100g,
            "fat_100g": z.fat_100g,
            "grams_per_unit": z.grams_per_unit or {},
            "specific_gravity": z.specific_gravity,
        }
        for z in zeilen
    }


async def rezept_naehrwerte_berechnen(db: AsyncSession, recipe) -> dict:
    """Naehrwerte eines Rezepts rechnen und im Cache ablegen.

    Die Zutaten werden **aus der Datenbank** gelesen, nicht aus der
    Relationship: nach dem Anlegen eines Rezepts ist `recipe.ingredients` leer,
    obwohl die Zeilen schon stehen. Genau daran waeren frische Rezepte sonst
    mit 0 kcal und Abdeckung 0 durchgelaufen.
    """
    from app.models.database import Ingredient

    rows = (
        await db.execute(
            sa.select(RecipeIngredient, Ingredient.name)
            .join(Ingredient, Ingredient.id == RecipeIngredient.ingredient_id)
            .where(RecipeIngredient.recipe_id == recipe.id)
        )
    ).all()
    zutaten = [
        {
            "ingredient_id": str(ri.ingredient_id),
            "name": name,
            "quantity": ri.quantity,
            "unit": ri.unit,
        }
        for ri, name in rows
    ]
    werte = await werte_fuer(db, [z["ingredient_id"] for z in zutaten])
    ergebnis = rezept_naehrwerte(zutaten, werte, int(recipe.servings or 4))

    werte_insert = {
        "id": uuid.uuid4(),
        "recipe_id": recipe.id,
        "kcal_per_serving": ergebnis["kcal_per_serving"],
        "protein_per_serving": ergebnis["protein_per_serving"],
        "carbs_per_serving": ergebnis["carbs_per_serving"],
        "fat_per_serving": ergebnis["fat_per_serving"],
        "coverage": ergebnis["coverage"],
        "is_estimate": ergebnis["is_estimate"],
        "computed_at": datetime.now(UTC),
    }
    await db.execute(
        pg_insert(RecipeNutrition)
        .values(**werte_insert)
        .on_conflict_do_update(
            index_elements=[RecipeNutrition.recipe_id],
            set_={k: v for k, v in werte_insert.items() if k not in ("id", "recipe_id")},
        )
    )
    await db.commit()
    return ergebnis


async def rezept_naehrwerte_laden(db: AsyncSession, recipe_id: Any) -> Optional[dict]:
    """Gespeicherte Naehrwerte eines Rezepts (oder None)."""
    zeile = (
        await db.execute(
            sa.select(RecipeNutrition).where(RecipeNutrition.recipe_id == recipe_id)
        )
    ).scalar_one_or_none()
    if zeile is None:
        return None
    return {
        "kcal_per_serving": zeile.kcal_per_serving,
        "protein_per_serving": zeile.protein_per_serving,
        "carbs_per_serving": zeile.carbs_per_serving,
        "fat_per_serving": zeile.fat_per_serving,
        "coverage": zeile.coverage,
        "is_estimate": zeile.is_estimate,
    }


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
    zaehler_relevant = 0
    zaehler_belegt = 0
    frittiert = False
    geschaetzt = False

    for z in zutaten:
        kennung = str(z.get("ingredient_id") or "")
        daten = werte.get(kennung)
        # NUT-002: Wasser und Bruehe sind keine Zutat, die „fehlen" kann. Sie
        # zaehlen fuer die Naehrwerte mit (Bruehe bringt Protein), aber nicht
        # fuer die Abdeckung — vorher meldete eine Tortellini-Suppe 81 %,
        # obwohl 300 g Tortellini unbekannt waren (ohne Wasser: 46 %).
        neutral = bool(_NEUTRAL.match(str(z.get("name") or "")))
        if neutral:
            gramm_neutral = gramm_mit_quelle(
                z.get("quantity"),
                z.get("unit"),
                (daten or {}).get("grams_per_unit"),
                (daten or {}).get("specific_gravity"),
                z.get("name"),
            )[0]
            _ = gramm_neutral  # nur zur Dokumentation, nicht in der Bilanz
        gramm_zutat, aus_haushaltsmass = gramm_mit_quelle(
            z.get("quantity"),
            z.get("unit"),
            (daten or {}).get("grams_per_unit"),
            (daten or {}).get("specific_gravity"),
            z.get("name"),
        )
        if gramm_zutat is None:
            # Keine Umrechnung: Die Zutat ist NICHT abgedeckt. Früher fiel sie
            # aus Zähler UND Nenner — dadurch meldeten 40 Rezepte mit Eiern in
            # Stück „100 % belegt", obwohl ein Drittel der Menge fehlte.
            fehlend.append(str(z.get("name") or kennung))
            zaehler_relevant += 1
            continue

        # Konserve: Werte des verzehrfertigen Inhalts statt der Trockenware.
        konserve = konservenwerte(z.get("name"), z.get("unit"))
        if konserve:
            daten = {**(daten or {}), **konserve}

        if _ist_frittieröl(z.get("name"), float(z.get("quantity") or 0), z.get("unit")):
            # NUT-023: Vorher galt unter 150 ml das volle Oel, ab 150 ml nur
            # 10 % — 100 ml ergaben so 414 kcal je Portion, 500 ml nur 207.
            # Mehr Oel fuehrte zu weniger Kalorien. Jetzt eine stetige,
            # monotone Aufnahme: beim Anbraten bleibt viel im Essen, beim
            # Frittieren nur ein Bruchteil.
            gramm_zutat = frittier_aufnahme(gramm_zutat)
            # Der Hinweis „Frittieröl" gilt nur fuer echte Bäder (NUT-022);
            # die Aufnahme wird fuer jedes Öl anteilig gerechnet (NUT-023).
            frittiert = _ist_frittierbad(
                z.get("name"), float(z.get("quantity") or 0), z.get("unit")
            )

        geschaetzt = geschaetzt or aus_haushaltsmass

        # Kleine Mengen sind keine Lücke in der Bilanz: eine Prise Salz oder
        # ein Teelöffel Oregano (2–3 g) entscheiden kein Gericht. Ab 5 g zählt
        # eine Zutat mit.
        if gramm_zutat >= RELEVANT_AB_GRAMM and not neutral:
            zaehler_relevant += 1

        if not neutral:
            gewicht_gesamt += gramm_zutat
        if not daten or daten.get("kcal_100g") is None:
            continue
        if not neutral:
            gewicht_belegt += gramm_zutat
            if gramm_zutat >= RELEVANT_AB_GRAMM:
                zaehler_belegt += 1
        anteil = gramm_zutat / 100.0
        gesamt["kcal"] += (daten.get("kcal_100g") or 0) * anteil
        gesamt["protein"] += (daten.get("protein_100g") or 0) * anteil
        gesamt["carbs"] += (daten.get("carbs_100g") or 0) * anteil
        gesamt["fat"] += (daten.get("fat_100g") or 0) * anteil

    # Zwei Abdeckungen, die kleinere gewinnt:
    # * massebasiert — eine Zutat mit 500 g wiegt mehr als eine mit einer Prise
    # * zutatenbasiert — erkennt auch eine kleine, aber völlig unbekannte Zutat
    deckung_masse = (gewicht_belegt / gewicht_gesamt) if gewicht_gesamt else 0.0
    deckung_zutaten = (zaehler_belegt / zaehler_relevant) if zaehler_relevant else 0.0
    coverage = min(deckung_masse, deckung_zutaten) if zaehler_relevant else 0.0

    portionen = max(1, int(portionen or 1))
    return {
        "kcal_per_serving": round(gesamt["kcal"] / portionen, 1),
        "protein_per_serving": round(gesamt["protein"] / portionen, 1),
        "carbs_per_serving": round(gesamt["carbs"] / portionen, 1),
        "fat_per_serving": round(gesamt["fat"] / portionen, 1),
        "coverage": round(coverage, 2),
        # NUT-022: Der Hinweis nennt jetzt den GRUND. Vorher stand bei 535 von
        # 541 Rezepten „Frittieröl ist anteilig gerechnet", auch bei 2 EL Oel
        # in der Pfanne — weil jeder geschätzte Stückwert denselben Text bekam.
        "estimate_reasons": list(
            dict.fromkeys(
                ([ "frittiert"] if frittiert else [])
                + (["stueckgewicht"] if geschaetzt else [])
                + (["luecke"] if coverage < 0.7 else [])
            )
        ),
        "is_estimate": coverage < 0.7 or frittiert or geschaetzt,
        "missing": fehlend[:12],
    }
