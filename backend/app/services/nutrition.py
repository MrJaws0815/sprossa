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
FRITTIEREN_AUFNAHME = 0.12
_OEL_RE = re.compile(r"\b(öl|oel|rapsöl|sonnenblumenöl|frittier)", re.IGNORECASE)


def _ist_frittieröl(name: Optional[str], menge: float, einheit: Optional[str]) -> bool:
    """Große Ölmengen sind Frittierbad, nicht Zutat."""
    e = _norm(einheit)
    if e not in ("ml", "l", "liter", "milliliter"):
        return False
    ml = menge * (1000.0 if e in ("l", "liter") else 1.0)
    return ml >= FRITTIEREN_AB_ML and bool(_OEL_RE.search(name or ""))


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
    frittiert = False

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

        if _ist_frittieröl(z.get("name"), float(z.get("quantity") or 0), z.get("unit")):
            gramm_zutat *= FRITTIEREN_AUFNAHME
            frittiert = True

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
        # Unter 70 % der Menge belegt oder Frittieröl geschätzt: die Anzeige
        # nennt es „Schätzung".
        "is_estimate": coverage < 0.7 or frittiert,
        "missing": fehlend[:12],
    }
