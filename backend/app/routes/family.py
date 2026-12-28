"""Recipe + Ingredient + Plan + Grocery API-Routen (Postgres-persistent)."""
import io
import os
import secrets
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from uuid import UUID
from typing import Optional

from fastapi import APIRouter, Body, Depends, File, HTTPException, Query, Response, UploadFile
from fastapi.responses import StreamingResponse
from PIL import Image, ImageOps
from pydantic import BaseModel, ConfigDict
from sqlalchemy import delete as sa_delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.database import (
    GroceryItem,
    GroceryList,
    Ingredient,
    MealSlot,
    MonthlyPlan,
    PantryItem,
    PlanSnapshot,
    Recipe,
    RecipeFavorite,
    RecipeIngredient,
    RecipeRating,
    WeeklyPlan,
)

from app.core.database import get_db
from app.core.dependencies import get_current_user_id
from app.jobs.plan_lifecycle import plan_lifecycle_status
from app.services.pack_sizes import kaufmenge
from app.services.enrich import allergene_anzeigen, tags_anzeigen
from app.core.allergens import erkenne_allergene
from app.services.recipe_input import (
    fasse_zutaten_zusammen,
    normalisiere_schritte,
    normalisiere_tags,
)
from app.schemas.api import (
    RecipeCreate, RecipeUpdate, RecipeOut, IngredientCreate, IngredientOut,
    MonthlyPlanCreate, MonthlyPlanOut,
    GroceryListOut, GroceryItemOut,
    WeeklyPlanOut, MealSlotOut,
    WeekNutritionOut, NutritionBandOut,
)
from app.repositories.ingredient import IngredientRepository
from app.repositories.recipe import RecipeRepository
from app.repositories.plan import MonthlyPlanRepository, WeeklyPlanRepository
from app.repositories.grocery import GroceryListRepository, GroceryItemRepository
from app.services.plan_generator import (
    GeneratorConfig, generate_and_persist_monthly_plan, weeks_in_month,
    calculate_total_portions,
)
from app.services.grocery_engine import (
    _clean_item_notes,
    bundesland_from_profile,
    build_export_csv,
    build_export_rows,
    build_export_txt,
    generate_and_persist_grocery_list,
    grocery_item_display_name,
    iso_year_by_week,
    iso_year_week,
    is_pantry_staple,
    schedule_for_grocery_list,
    shopping_days_from_profile,
    sort_by_gang,
    sync_grocery_list_for_week,
)
from app.repositories.household import HouseholdRepository
from app.repositories.member import MemberRepository
from app.core.ownership import (
    get_user_households, require_household, require_household_id,
    require_plan_owner, require_weekly_plan_owner, require_grocery_owner,
)

# Kein router-level dependency: sync-Dep vor async DB-Writes verursacht MissingGreenlet.
# Jede Route deklariert get_current_user_id selbst.
router = APIRouter(tags=["family"])

_MONTH_NAMES_DE = {
    1: "Januar", 2: "Februar", 3: "März", 4: "April",
    5: "Mai", 6: "Juni", 7: "Juli", 8: "August",
    9: "September", 10: "Oktober", 11: "November", 12: "Dezember",
}


def _plan_stats(plan) -> tuple[str, int, int]:
    """Liefert (deutscher Monatsname, Wochenanzahl, distinct Rezeptanzahl)."""
    weeks = plan.weekly_plans or []
    recipe_ids = {
        slot.recipe_id
        for week in weeks
        for slot in (week.meal_slots or [])
    }
    return _MONTH_NAMES_DE.get(plan.month, ""), len(weeks), len(recipe_ids)


# ─── Ingredients ──────────────────────────────────────────────────────────

@router.post("/ingredients", response_model=IngredientOut, status_code=201)
async def create_ingredient(
    body: IngredientCreate,
    response: Response,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """REZ-001: Zutat anlegen — haushaltsbezogen, mit Kategorie-Fallback.

    Vorher war `category` Pflicht (422, wenn das Frontend nur den Namen schickt)
    und die Zutat landete im globalen Katalog — also bei allen Haushalten.
    """
    name = (body.name or "").strip()
    if len(name) < 2:
        raise HTTPException(status_code=422, detail="Zutatenname muss mindestens 2 Zeichen haben.")

    households = await get_user_households(db, user_id)
    if not households:
        raise HTTPException(status_code=404, detail="Kein Haushalt gefunden.")
    hid = households[0].id

    # Schon vorhanden? Katalog zuerst, dann eigene Zutat.
    vorhanden = await db.scalar(
        select(Ingredient).where(
            func.lower(Ingredient.name) == name.lower(),
            or_(Ingredient.household_id.is_(None), Ingredient.household_id == hid),
        )
    )
    if vorhanden is not None:
        response.status_code = 200
        return IngredientOut(
            id=vorhanden.id, name=vorhanden.name, category=vorhanden.category,
            unit_default=vorhanden.unit_default, storage=vorhanden.storage,
            allergens=list(vorhanden.allergens or []),
            allergens_checked=bool(vorhanden.allergens_checked),
            note=vorhanden.note,
        )

    # REZ-021: Eigene Zutaten gelten erst als geprueft, wenn der Haushalt die
    # Allergene bestaetigt. Ohne Bestaetigung bleibt `allergens_checked` false —
    # dann leitet das Rezept keine Ernaehrungsform ab.
    gewaehlt = [a for a in (body.allergens or []) if a]
    ingredient = Ingredient(
        name=name[:200],
        category=(body.category or "Sonstiges").strip() or "Sonstiges",
        unit_default=body.unit_default or "Stück",
        storage=body.storage,
        household_id=hid,
        allergens=gewaehlt,
        allergens_checked=bool(body.allergens_checked or gewaehlt),
        note=body.note,
    )
    db.add(ingredient)
    await db.commit()
    await db.refresh(ingredient)
    return IngredientOut(
        id=ingredient.id,
        name=ingredient.name,
        category=ingredient.category,
        unit_default=ingredient.unit_default,
        storage=ingredient.storage,
        allergens=list(ingredient.allergens or []),
        allergens_checked=bool(ingredient.allergens_checked),
        note=ingredient.note,
    )


@router.delete("/ingredients/{ingredient_id}", status_code=204)
async def delete_ingredient(
    ingredient_id: UUID,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """REZ-025: eigene Zutat wieder loeschen.

    Es gab keine Moeglichkeit, eine versehentlich angelegte Zutat zu entfernen —
    sie blieb fuer den Haushalt im Autocomplete stehen. Katalogzutaten bleiben
    unberuehrbar (403), benutzte Zutaten muessen erst aus den Rezepten (409).
    """
    households = await get_user_households(db, user_id)
    if not households:
        raise HTTPException(status_code=404, detail="Kein Haushalt gefunden.")
    hid = households[0].id

    zutat = await db.get(Ingredient, ingredient_id)
    if zutat is None:
        raise HTTPException(status_code=404, detail="Zutat nicht gefunden.")
    if zutat.household_id is None:
        raise HTTPException(status_code=403, detail="Katalogzutaten lassen sich nicht löschen.")
    if zutat.household_id != hid:
        raise HTTPException(status_code=404, detail="Zutat nicht gefunden.")

    benutzt = await db.scalar(
        select(func.count())
        .select_from(RecipeIngredient)
        .where(RecipeIngredient.ingredient_id == ingredient_id)
    )
    if benutzt:
        raise HTTPException(
            status_code=409,
            detail="Die Zutat steckt noch in einem Rezept. Erst dort entfernen.",
        )

    await db.delete(zutat)
    await db.commit()
    return None


@router.get("/ingredients", response_model=list[IngredientOut])
async def list_ingredients(
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Katalog (household_id NULL) + eigene Zutaten des Haushalts."""
    households = await get_user_households(db, user_id)
    hid = households[0].id if households else None

    stmt = select(Ingredient).where(Ingredient.household_id.is_(None))
    if hid is not None:
        stmt = select(Ingredient).where(
            or_(Ingredient.household_id.is_(None), Ingredient.household_id == hid)
        )
    rows = (await db.execute(stmt.order_by(Ingredient.name))).scalars().all()
    return [
        IngredientOut(
            id=i.id, name=i.name, category=i.category,
            unit_default=i.unit_default, storage=i.storage,
            allergens=list(i.allergens or []),
            allergens_checked=bool(i.allergens_checked),
            note=i.note,
        )
        for i in rows
    ]


# ─── Recipes ──────────────────────────────────────────────────────────────

MAX_EIGENE_REZEPTE = 50


def _rezept_out(recipe) -> RecipeOut:
    """Listen-Darstellung eines Rezepts (ohne Zutaten) — lokal, weil
    `routes/recipes.py` sein eigenes `_recipe_out` hat und ein Import dort
    einen Zyklus erzeugen würde."""
    return RecipeOut(
        id=recipe.id,
        title=recipe.title,
        description=recipe.description,
        image_url=recipe.image_url,
        servings=recipe.servings,
        prep_time_minutes=recipe.prep_time_minutes,
        cook_time_minutes=recipe.cook_time_minutes,
        difficulty=recipe.difficulty,
        instructions=recipe.instructions,
        kid_friendly_tip=recipe.kid_friendly_tip,
        cook_once_eat_twice=recipe.cook_once_eat_twice,
        tags=list(recipe.tags or []),
        tag_labels=tags_anzeigen(list(recipe.tags or [])),
        allergens=list(recipe.allergens or []),
        allergen_labels=allergene_anzeigen(list(recipe.allergens or [])),
        created_at=recipe.created_at,
        is_own=bool(recipe.is_user_created),
        source="household" if recipe.is_user_created else "catalog",
        role=recipe.recipe_role or "main",
        image_source=recipe.image_source,
        allergens_complete=bool(getattr(recipe, "allergens_complete", True)),
        steps=list(recipe.steps or []),
    )


def _schritte_bauen(body) -> tuple[str | None, list[dict]]:
    """REZ-018: aus `steps` oder aus dem Rohtext `instructions` beides bauen."""
    from app.services.schritte import schritte_als_text, zerlege_schritte

    if getattr(body, "steps", None):
        roh = [s.model_dump() if hasattr(s, "model_dump") else s for s in body.steps]
        text = schritte_als_text(roh)
        return text, zerlege_schritte(text)
    text = normalisiere_schritte(body.instructions)
    return text, zerlege_schritte(text)


async def _zutaten_auswerten(
    db: AsyncSession, hid: UUID, zeilen: list
) -> tuple[dict, list[str], list[str], bool]:
    """Namen, Kategorien, Allergene und Allergen-Vollstaendigkeit einer Zutatenliste.

    REZ-021: Allergene kommen jetzt aus der Zutat selbst. Ist eine Zutat nicht
    geprueft (`allergens_checked` false), gilt das Rezept als „nicht
    vollstaendig geprueft" — dann werden keine Ernaehrungsformen abgeleitet.
    """
    ids = [z.ingredient_id for z in zeilen]
    if not ids:
        return {}, [], [], True

    rows = await db.execute(
        select(Ingredient.id, Ingredient.name, Ingredient.category,
               Ingredient.allergens, Ingredient.allergens_checked).where(
            Ingredient.id.in_(ids),
            or_(Ingredient.household_id.is_(None), Ingredient.household_id == hid),
        )
    )
    daten = {r[0]: (r[1], r[2], list(r[3] or []), bool(r[4])) for r in rows.all()}
    fehlend = [str(i) for i in ids if i not in daten]
    if fehlend:
        raise HTTPException(
            status_code=422, detail=f"Unbekannte Zutat: {', '.join(fehlend[:3])}"
        )

    namen = {k: v[0] for k, v in daten.items()}
    kategorien = [v[1] for v in daten.values() if v[1]]
    allergene = sorted({a for v in daten.values() for a in v[2]})
    vollstaendig = all(v[3] for v in daten.values())
    return namen, kategorien, allergene, vollstaendig


def _pruefe_vollstaendig(zeilen: list, schritte: str | None) -> None:
    """REZ-020: ein Rezept ohne Zutaten oder ohne Schritte ist kein Rezept.

    Vorher liess sich „E2E Entwurf Test" mit leerer Zutatenliste und
    „Zubereitung folgt." speichern — und war damit fuer den Monatsplan waehlbar.
    """
    if not zeilen:
        raise HTTPException(
            status_code=422, detail="Ein Rezept braucht mindestens eine Zutat."
        )
    if not (schritte or "").strip():
        raise HTTPException(
            status_code=422, detail="Ein Rezept braucht mindestens einen Zubereitungsschritt."
        )


@router.post("/recipes", response_model=RecipeOut, status_code=201)
async def create_recipe(
    body: RecipeCreate,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """F2: eigenes Rezept anlegen — mit Zutaten, in einem Haushalt, in einer Transaktion.

    Vorher wurde `household_id=UUID(user_id)` gesetzt (Nutzer-ID als Haushalt),
    und `body.ingredients` wurde ignoriert: das Rezept landete im falschen
    Haushalt und hatte keine Zutaten — damit war es weder einkaufbar noch
    naehrwertfaehig.
    """
    households = await get_user_households(db, user_id)
    if not households:
        raise HTTPException(status_code=404, detail="Kein Haushalt gefunden.")
    hid = households[0].id

    vorhanden = await db.scalar(
        select(func.count())
        .select_from(Recipe)
        .where(Recipe.household_id == hid, Recipe.is_user_created.is_(True))
    )
    if (vorhanden or 0) >= MAX_EIGENE_REZEPTE:
        raise HTTPException(
            status_code=409,
            detail=f"Limit erreicht: maximal {MAX_EIGENE_REZEPTE} eigene Rezepte pro Haushalt.",
        )

    titel = (body.title or "").strip()
    if len(titel) < 3:
        raise HTTPException(status_code=422, detail="Titel muss mindestens 3 Zeichen haben.")
    if body.servings < 1 or body.servings > 20:
        raise HTTPException(status_code=422, detail="Portionen müssen zwischen 1 und 20 liegen.")

    # REZ-010: gleiche Zutat + gleiche Einheit zusammenfassen
    zeilen = fasse_zutaten_zusammen(list(body.ingredients))

    schritte_text, schritte_liste = _schritte_bauen(body)
    _pruefe_vollstaendig(zeilen, schritte_text)

    namen, kategorien, allergene, allergen_status_komplett = await _zutaten_auswerten(
        db, hid, zeilen
    )

    gesamtzeit = (body.prep_time_minutes or 0) + (body.cook_time_minutes or 0)
    recipe = Recipe(
        household_id=hid,
        created_by=UUID(user_id),
        is_user_created=True,
        title=titel[:200],
        description=(body.description or None),
        servings=body.servings,
        prep_time_minutes=body.prep_time_minutes,
        cook_time_minutes=body.cook_time_minutes,
        difficulty=body.difficulty or "easy",
        instructions=schritte_text,
        steps=schritte_liste,
        kid_friendly_tip=(body.kid_friendly_tip or None),
        cook_once_eat_twice=bool(body.cook_once_eat_twice),
        recipe_role=(body.role if body.role in ("main", "side") else "main"),
        tags=normalisiere_tags(
            body.tags, kategorien, gesamtzeit,
            allergen_status_unbekannt=not allergen_status_komplett,
        ),
        # Allergene aus den gepflegten Zutaten, ergaenzt um die Namenserkennung
        # (Sicherheitsnetz fuer Zutaten ohne gepflegte Liste).
        allergens=sorted(
            set(allergene) | set(erkenne_allergene([namen[i] for i in namen], body.tags))
        ),
        allergens_complete=allergen_status_komplett,
    )
    db.add(recipe)
    await db.flush()

    for z in zeilen:
        db.add(
            RecipeIngredient(
                recipe_id=recipe.id,
                ingredient_id=z.ingredient_id,
                quantity=z.quantity,
                unit=z.unit,
                is_optional=bool(z.is_optional),
                substitution_ingredient_id=z.substitution_ingredient_id,
                substitution_note=z.substitution_note,
            )
        )

    await db.commit()
    await db.refresh(recipe)

    # F3: Naehrwerte gleich mitschreiben, damit die Detailseite sie ohne
    # zweite Rechnung zeigt. Fehlt eine Zutat in der Naehrwerttabelle, sinkt
    # nur die Abdeckung — das Rezept wird trotzdem angelegt.
    from app.services.nutrition import rezept_naehrwerte_berechnen

    await rezept_naehrwerte_berechnen(db, recipe)
    return _rezept_out(recipe)


async def _rezept_detail_out(db: AsyncSession, recipe) -> RecipeOut:
    """Rezept inklusive Zutaten — REZ-026: PATCH antwortete mit leerer Liste.

    `_rezept_out` laesst `ingredients` absichtlich weg (Listendarstellung).
    Nach dem Speichern soll die Antwort aber dasselbe zeigen wie ein GET.
    """
    from app.schemas.api import RecipeIngredientOut

    rows = await db.execute(
        select(RecipeIngredient, Ingredient.name, Ingredient.category)
        .join(Ingredient, Ingredient.id == RecipeIngredient.ingredient_id)
        .where(RecipeIngredient.recipe_id == recipe.id)
        .order_by(RecipeIngredient.id)
    )
    zutaten = [
        RecipeIngredientOut(
            id=ri.id,
            ingredient_id=ri.ingredient_id,
            ingredient_name=name,
            name=name,
            category=kategorie,
            quantity=ri.quantity,
            unit=ri.unit,
            is_optional=bool(ri.is_optional),
            substitution_note=ri.substitution_note,
        )
        for ri, name, kategorie in rows.all()
    ]
    basis = _rezept_out(recipe)
    return basis.model_copy(update={"ingredients": zutaten})


@router.patch("/recipes/{recipe_id}", response_model=RecipeOut)
async def update_recipe(
    recipe_id: UUID,
    body: RecipeUpdate,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """REZ-003: eigenes Rezept bearbeiten (nur der eigene Haushalt)."""
    households = await get_user_households(db, user_id)
    if not households:
        raise HTTPException(status_code=404, detail="Kein Haushalt gefunden.")
    hid = households[0].id

    recipe = await db.get(Recipe, recipe_id)
    if recipe is None or recipe.household_id != hid:
        raise HTTPException(status_code=404, detail="Rezept nicht gefunden.")
    if not recipe.is_user_created:
        raise HTTPException(status_code=403, detail="Katalogrezepte lassen sich nicht ändern.")

    if body.title is not None:
        titel = body.title.strip()
        if len(titel) < 3:
            raise HTTPException(status_code=422, detail="Titel muss mindestens 3 Zeichen haben.")
        recipe.title = titel[:200]
    if body.description is not None:
        recipe.description = body.description or None
    if body.servings is not None:
        recipe.servings = body.servings
    if body.prep_time_minutes is not None:
        recipe.prep_time_minutes = body.prep_time_minutes
    if body.cook_time_minutes is not None:
        recipe.cook_time_minutes = body.cook_time_minutes
    if body.difficulty is not None:
        recipe.difficulty = body.difficulty
    if body.instructions is not None or body.steps is not None:
        schritte_text, schritte_liste = _schritte_bauen(body)
        recipe.instructions = schritte_text
        recipe.steps = schritte_liste
    if body.kid_friendly_tip is not None:
        recipe.kid_friendly_tip = body.kid_friendly_tip or None
    if body.cook_once_eat_twice is not None:
        recipe.cook_once_eat_twice = bool(body.cook_once_eat_twice)
    if body.role is not None and body.role in ("main", "side"):
        recipe.recipe_role = body.role

    # REZ-020: Ein Rezept darf nicht auf „leer" zurueckbearbeitet werden.
    if body.ingredients is not None:
        zeilen = fasse_zutaten_zusammen(list(body.ingredients))
        _pruefe_vollstaendig(zeilen, body.instructions or recipe.instructions)
    if (body.instructions is not None or body.steps is not None) and not (
        _schritte_bauen(body)[0] or ""
    ).strip():
        raise HTTPException(
            status_code=422, detail="Ein Rezept braucht mindestens einen Zubereitungsschritt."
        )

    kategorien: list[str] = []
    if body.ingredients is not None:
        zeilen = fasse_zutaten_zusammen(list(body.ingredients))
        namen, kategorien, allergene, allergen_status_komplett = await _zutaten_auswerten(
            db, hid, zeilen
        )
        await db.execute(sa_delete(RecipeIngredient).where(RecipeIngredient.recipe_id == recipe.id))
        for z in zeilen:
            db.add(
                RecipeIngredient(
                    recipe_id=recipe.id,
                    ingredient_id=z.ingredient_id,
                    quantity=z.quantity,
                    unit=z.unit,
                    is_optional=bool(z.is_optional),
                    substitution_ingredient_id=z.substitution_ingredient_id,
                    substitution_note=z.substitution_note,
                )
            )
        recipe.allergens = sorted(
            set(allergene)
            | set(erkenne_allergene(list(namen.values()), body.tags if body.tags is not None else recipe.tags))
        )
        recipe.allergens_complete = allergen_status_komplett
    else:
        rows = (
            await db.execute(
                select(Ingredient.category, Ingredient.name, Ingredient.allergens,
                       Ingredient.allergens_checked)
                .join(RecipeIngredient, RecipeIngredient.ingredient_id == Ingredient.id)
                .where(RecipeIngredient.recipe_id == recipe.id)
            )
        ).all()
        kategorien = [r[0] for r in rows if r[0]]
        if rows:
            recipe.allergens = sorted({a for r in rows for a in (r[2] or [])})
            recipe.allergens_complete = all(bool(r[3]) for r in rows)

    if body.tags is not None:
        gesamtzeit = (recipe.prep_time_minutes or 0) + (recipe.cook_time_minutes or 0)
        recipe.tags = normalisiere_tags(
            body.tags, kategorien, gesamtzeit,
            allergen_status_unbekannt=not bool(recipe.allergens_complete),
        )

    await db.commit()
    await db.refresh(recipe)

    # F3: geaenderte Mengen aendern die Naehrwerte — Cache neu rechnen.
    from app.services.nutrition import rezept_naehrwerte_berechnen

    await rezept_naehrwerte_berechnen(db, recipe)
    # REZ-026: Antwort und anschliessendes GET sollen identisch sein
    return await _rezept_detail_out(db, recipe)


# F3: Vergleichsband je Kalorienstufe. Grobe Orientierung, kein Zielwert —
# bewusst haushaltsweit und ohne Personenbezug (keine Gesundheitsdaten).
NUTRITION_BAND: dict[str, tuple[float, float]] = {
    "wenig": (1600.0, 2000.0),
    "mittel": (2000.0, 2400.0),
    "viel": (2400.0, 2900.0),
}


@router.get("/nutrition/week", response_model=WeekNutritionOut)
async def week_nutrition(
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """F3: Naehrwerte der laufenden Woche je Person und Tag.

    Rechnet aus dem gespeicherten Rezept-Cache; fehlt ein Eintrag, bleibt die
    Zutat unberuecksichtigt und die Abdeckung sinkt (die Anzeige sagt dann
    „Schätzung"). Kein harter Filter, keine Zielwerte.
    """
    from datetime import date, timedelta

    from app.models.database import MealSlot, Member, Recipe, RecipeNutrition, WeeklyPlan

    households = await get_user_households(db, user_id)
    if not households:
        return WeekNutritionOut()

    # Nicht blind den ersten Haushalt nehmen: die Liste kommt in DB-Reihenfolge,
    # und wer zwei Haushalte hat, saehe sonst die Woche des falschen. Genommen
    # wird der Haushalt, der diese Woche tatsaechlich Slots hat.
    heute = date.today()
    montag = heute - timedelta(days=heute.weekday())
    hh = households[0]
    hh_slots = 0
    for kandidat in households:
        anzahl = (
            await db.execute(
                select(func.count(MealSlot.id))
                .where(
                    MealSlot.date >= montag,
                    MealSlot.date <= montag + timedelta(days=6),
                )
                .where(MealSlot.weekly_plan_id.in_(
                    select(WeeklyPlan.id).where(WeeklyPlan.household_id == kandidat.id)
                ))
            )
        ).scalar() or 0
        if anzahl > hh_slots:
            hh, hh_slots = kandidat, anzahl

    # Personen im Haushalt: die Mitgliederliste (nicht die Zahl der Konten —
    # ein Haushalt hat einen Eigentuemer, aber mehrere Esser).
    personen = (
        await db.execute(
            select(func.count(Member.id)).where(Member.household_id == hh.id)
        )
    ).scalar() or 1
    personen = max(1, int(personen))

    zeilen = (
        await db.execute(
            select(MealSlot.date, MealSlot.servings_multiplier, Recipe.servings,
                   MealSlot.is_repeat, MealSlot.recipe_id,
                   RecipeNutrition.kcal_per_serving, RecipeNutrition.protein_per_serving,
                   RecipeNutrition.carbs_per_serving, RecipeNutrition.fat_per_serving,
                   RecipeNutrition.coverage, RecipeNutrition.is_estimate)
            .join(Recipe, Recipe.id == MealSlot.recipe_id)
            .join(RecipeNutrition, RecipeNutrition.recipe_id == MealSlot.recipe_id, isouter=True)
            .where(
                MealSlot.date.is_not(None),
                MealSlot.date >= montag,
                MealSlot.date <= montag + timedelta(days=6),
            )
            .where(MealSlot.weekly_plan_id.in_(
                select(WeeklyPlan.id).where(WeeklyPlan.household_id == hh.id)
            ))
        )
    ).all()

    pro_tag: dict[str, dict[str, float]] = {}
    abdeckungen: list[float] = []
    schaetzung = False
    ausgewertet = 0

    # NUT-004: Ein Kochtag mit Reste-Tag kocht EINMAL fuer zwei Tage. Die
    # Portionen stehen aber an beiden Slots — vorher zaehlte Montag und
    # Dienstag je die volle Menge (497 statt 249 kcal bei 7,4 Portionen).
    # Gekocht wird einmal, also tragen beide Tage die halbe Menge.
    wiederholt = {rid for (_, _, _, ist_reste, rid, *_rest) in zeilen if ist_reste}

    for (tag, faktor, portionen, ist_reste, rid, kcal, prot, carbs, fett, cov, est) in zeilen:
        if tag is None or kcal is None:
            continue
        schluessel = tag.isoformat()
        eintrag = pro_tag.setdefault(
            schluessel, {"kcal": 0.0, "protein": 0.0, "carbs": 0.0, "fat": 0.0}
        )
        # `servings_multiplier = total_portions / recipe.servings` (siehe
        # plan_generator). Gekocht wird also
        #   kcal_per_serving × Rezeptportionen × Multiplikator
        # — den Faktor `servings` hatte ich zuerst vergessen, dadurch standen
        # dort 77 statt 600 kcal. Geteilt wird erst am Ende durch die Esser.
        menge = float(faktor or 1.0) * float(portionen or 1.0)
        if rid in wiederholt:
            menge /= 2.0
        eintrag["kcal"] += float(kcal) * menge
        eintrag["protein"] += float(prot or 0) * menge
        eintrag["carbs"] += float(carbs or 0) * menge
        eintrag["fat"] += float(fett or 0) * menge
        # NUT-003: Rezepte unter der Schwelle verfaelschen den Wochenschnitt —
        # sie fliessen nicht ein, ihre Zahl wird aber genannt.
        if float(cov or 0) < 0.8:
            schaetzung = True
            continue
        ausgewertet += 1
        abdeckungen.append(float(cov or 0))
        schaetzung = schaetzung or bool(est)

    tage = [
        {
            "date": k,
            **{feld: round(wert / personen, 1) for feld, wert in v.items()},
        }
        for k, v in sorted(pro_tag.items())
    ]
    anzahl = len(tage)
    summe = {feld: sum(t[feld] for t in tage) for feld in ("kcal", "protein", "carbs", "fat")}
    avg = {feld: round(summe[feld] / anzahl, 1) if anzahl else None for feld in summe}

    niveau = str((hh.dietary_profile or {}).get("nutrition_prefs", {}).get("calorie_level") or "mittel")
    band = NUTRITION_BAND.get(niveau, NUTRITION_BAND["mittel"])

    return WeekNutritionOut(
        persons=personen,
        days=tage,
        avg_kcal=avg["kcal"],
        avg_protein=avg["protein"],
        avg_carbs=avg["carbs"],
        avg_fat=avg["fat"],
        coverage=round(sum(abdeckungen) / len(abdeckungen), 2) if abdeckungen else 0.0,
        is_estimate=schaetzung or (bool(abdeckungen) and min(abdeckungen) < 0.7),
        band=NutritionBandOut(kcal_min=band[0], kcal_max=band[1], label=niveau),
        planned_meals=len([z for z in zeilen if z[0] is not None]),
        evaluated_meals=ausgewertet,
    )


class ImportUrlRequest(BaseModel):
    """REZ-015b: Rezept von einer Seite einlesen."""

    model_config = ConfigDict(extra="forbid")

    url: str


@router.post("/recipes/import-url")
async def import_recipe_from_url(
    body: ImportUrlRequest,
    user_id: str = Depends(get_current_user_id),
):
    """REZ-015b: Rezeptdaten einer Seite als Vorschlag liefern.

    Speichert nichts — der Wizard zeigt den Vorschlag, der Nutzer prüft und
    speichert selbst. Nur Seiten mit schema.org/Recipe (JSON-LD); alles andere
    bekommt eine klare Meldung statt eines halb gefuellten Formulars.
    """
    from app.services.url_import import ImportFehler, hole_rezept

    try:
        vorschlag = hole_rezept(body.url)
    except ImportFehler as e:
        raise HTTPException(status_code=422, detail=str(e))

    return vorschlag


def _medien_pfad() -> Path:
    """Ablage fuer hochgeladene Rezeptbilder (Volume, per Env ueberschreibbar)."""
    basis = Path(os.getenv("MM_MEDIA_DIR", "/srv/sprossa/media"))
    pfad = basis / "recipes"
    pfad.mkdir(parents=True, exist_ok=True)
    return pfad


@router.post("/recipes/{recipe_id}/image", response_model=dict)
async def upload_recipe_image(
    recipe_id: UUID,
    file: UploadFile = File(...),
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """F2: Foto zu einem eigenen Rezept hochladen (multipart).

    Serverseitig auf 1200x800 beschnitten, als WebP q82 gespeichert, unter
    `/media/recipes/<id>.webp` ausgeliefert. Nur eigene Rezepte, max. 8 MB.
    """
    households = await get_user_households(db, user_id)
    if not households:
        raise HTTPException(status_code=404, detail="Kein Haushalt gefunden.")
    hid = households[0].id

    recipe = await db.get(Recipe, recipe_id)
    if recipe is None or recipe.household_id != hid:
        raise HTTPException(status_code=404, detail="Rezept nicht gefunden.")
    if not recipe.is_user_created:
        raise HTTPException(
            status_code=403, detail="Nur eigene Rezepte können ein eigenes Foto bekommen."
        )

    rohdaten = await file.read(8 * 1024 * 1024 + 1)
    if len(rohdaten) > 8 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Bild ist größer als 8 MB.")
    if not rohdaten:
        raise HTTPException(status_code=422, detail="Keine Bilddatei erhalten.")

    try:
        bild = Image.open(io.BytesIO(rohdaten))
        bild = ImageOps.exif_transpose(bild).convert("RGB")
    except Exception:
        raise HTTPException(
            status_code=415, detail="Bildformat nicht lesbar (erlaubt: JPEG, PNG, WebP, HEIC)."
        )

    # Auf 1200x800 zuschneiden (mittig), dann als WebP speichern
    ziel = (1200, 800)
    bild = ImageOps.fit(bild, ziel, method=Image.LANCZOS, centering=(0.5, 0.5))
    name = f"{recipe.id}.webp"
    ziel_pfad = _medien_pfad() / name
    bild.save(ziel_pfad, "WEBP", quality=82, method=6)

    recipe.image_url = f"/media/recipes/{name}"
    recipe.image_source = "household"
    await db.commit()

    return {
        "image_url": recipe.image_url,
        "image_source": recipe.image_source,
        "bytes": ziel_pfad.stat().st_size,
    }


@router.delete("/recipes/{recipe_id}", status_code=204)
async def delete_recipe(
    recipe_id: UUID,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """F2: eigenes Rezept löschen — nur solange es nicht im Plan steht."""
    households = await get_user_households(db, user_id)
    if not households:
        raise HTTPException(status_code=404, detail="Kein Haushalt gefunden.")
    hid = households[0].id

    recipe = await db.get(Recipe, recipe_id)
    if recipe is None or recipe.household_id != hid:
        raise HTTPException(status_code=404, detail="Rezept nicht gefunden.")
    if not recipe.is_user_created:
        raise HTTPException(status_code=403, detail="Katalogrezepte lassen sich nicht löschen.")

    im_plan = await db.scalar(
        select(func.count()).select_from(MealSlot).where(MealSlot.recipe_id == recipe_id)
    )
    if im_plan:
        raise HTTPException(
            status_code=409,
            detail="Das Rezept steht noch im Plan. Erst dort tauschen oder überspringen.",
        )

    if recipe.image_source == "household":
        bild = _medien_pfad() / f"{recipe.id}.webp"
        try:
            bild.unlink(missing_ok=True)
        except OSError:
            pass

    await db.execute(sa_delete(RecipeFavorite).where(RecipeFavorite.recipe_id == recipe_id))
    await db.execute(sa_delete(RecipeRating).where(RecipeRating.recipe_id == recipe_id))
    await db.delete(recipe)
    await db.commit()
    return None



@router.post("/recipes/{recipe_id}/rating", status_code=204)
async def set_rating(
    recipe_id: UUID,
    body: dict,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """L-05: Bewertung setzen (+1 / -1 / 0 = zuruecknehmen)."""
    wert = int(body.get("rating", 0))
    if wert not in (-1, 0, 1):
        raise HTTPException(status_code=422, detail="rating muss -1, 0 oder 1 sein.")
    households = await get_user_households(db, user_id)
    if not households:
        raise HTTPException(status_code=404, detail="Kein Haushalt gefunden.")
    hid = households[0].id
    if wert == 0:
        await db.execute(
            sa_delete(RecipeRating).where(
                RecipeRating.household_id == hid, RecipeRating.recipe_id == recipe_id
            )
        )
    else:
        await db.execute(
            pg_insert(RecipeRating)
            .values(household_id=hid, recipe_id=recipe_id, rating=wert)
            .on_conflict_do_update(
                constraint="uq_rating_household_recipe", set_={"rating": wert}
            )
        )
    await db.commit()
    return None


@router.get("/recipes/{recipe_id}/rating")
async def get_rating(
    recipe_id: UUID,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    households = await get_user_households(db, user_id)
    if not households:
        return {"rating": 0}
    row = (
        await db.execute(
            select(RecipeRating.rating).where(
                RecipeRating.household_id == households[0].id,
                RecipeRating.recipe_id == recipe_id,
            )
        )
    ).scalar_one_or_none()
    return {"rating": row or 0}


@router.post("/recipes/{recipe_id}/favorite", status_code=204)
async def set_favorite(
    recipe_id: UUID,
    body: dict,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """F4: Favorit setzen oder entfernen (haushaltsweit, unabhaengig von der Bewertung)."""
    from app.models.database import RecipeFavorite

    wunsch = bool(body.get("favorite", True))
    households = await get_user_households(db, user_id)
    if not households:
        raise HTTPException(status_code=404, detail="Kein Haushalt gefunden.")
    # BUG-6: unbekannte Rezept-ID sauber mit 404 beantworten - vorher lief der
    # Fremdschluessel ins Leere und der Client bekam einen 500er.
    from app.models.database import Recipe

    existiert = (
        await db.execute(select(Recipe.id).where(Recipe.id == recipe_id))
    ).scalar_one_or_none()
    if existiert is None:
        raise HTTPException(status_code=404, detail="Rezept nicht gefunden.")
    hid = households[0].id
    if wunsch:
        await db.execute(
            pg_insert(RecipeFavorite)
            .values(household_id=hid, recipe_id=recipe_id)
            .on_conflict_do_nothing(constraint="uq_favorite_household_recipe")
        )
    else:
        await db.execute(
            sa_delete(RecipeFavorite).where(
                RecipeFavorite.household_id == hid, RecipeFavorite.recipe_id == recipe_id
            )
        )
    await db.commit()
    return None


@router.get("/recipes/{recipe_id}/favorite")
async def get_favorite(
    recipe_id: UUID,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    from app.models.database import RecipeFavorite

    households = await get_user_households(db, user_id)
    if not households:
        return {"favorite": False}
    row = (
        await db.execute(
            select(RecipeFavorite.id).where(
                RecipeFavorite.household_id == households[0].id,
                RecipeFavorite.recipe_id == recipe_id,
            )
        )
    ).scalar_one_or_none()
    return {"favorite": row is not None}


@router.get("/pantry")
async def list_pantry(
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """L-03: Vorrat des Haushalts."""
    households = await get_user_households(db, user_id)
    if not households:
        return []
    rows = (
        await db.execute(
            select(PantryItem)
            .where(PantryItem.household_id == households[0].id)
            .order_by(PantryItem.name)
        )
    ).scalars().all()
    return [
        {"id": str(r.id), "name": r.name, "quantity": r.quantity, "unit": r.unit}
        for r in rows
    ]


@router.post("/pantry", status_code=201)
async def add_pantry(
    body: dict,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """L-03: Zutat in den Vorrat aufnehmen (oder Menge aktualisieren)."""
    name = str(body.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=422, detail="Bitte eine Zutat angeben.")
    households = await get_user_households(db, user_id)
    if not households:
        raise HTTPException(status_code=404, detail="Kein Haushalt gefunden.")
    hid = households[0].id

    menge = body.get("quantity")
    try:
        menge = float(menge) if menge not in (None, "") else None
    except (TypeError, ValueError):
        menge = None
    einheit = (str(body.get("unit")).strip() or None) if body.get("unit") else None

    vorhanden = (
        await db.execute(
            select(PantryItem).where(
                PantryItem.household_id == hid,
                func.lower(PantryItem.name) == name.lower(),
            )
        )
    ).scalar_one_or_none()
    if vorhanden:
        vorhanden.quantity = menge if menge is not None else vorhanden.quantity
        vorhanden.unit = einheit or vorhanden.unit
        item = vorhanden
    else:
        item = PantryItem(household_id=hid, name=name, quantity=menge, unit=einheit)
        db.add(item)
    await db.commit()
    await db.refresh(item)
    return {"id": str(item.id), "name": item.name, "quantity": item.quantity, "unit": item.unit}


@router.delete("/pantry/{item_id}", status_code=204)
async def delete_pantry(
    item_id: UUID,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    households = await get_user_households(db, user_id)
    if not households:
        raise HTTPException(status_code=404, detail="Kein Haushalt gefunden.")
    await db.execute(
        sa_delete(PantryItem).where(
            PantryItem.id == item_id,
            PantryItem.household_id == households[0].id,
        )
    )
    await db.commit()
    return None


@router.get("/meta/vocabulary")
async def vocabulary():
    """F-05/F-06: Kontrolliertes Vokabular fuer Filter und Anzeige."""
    from app.core.allergens import ALLERGENE
    from app.core.tags import VOKABULAR

    return {
        "tags": [
            {"slug": slug, "label": label, "gruppe": gruppe}
            for slug, (label, gruppe) in sorted(VOKABULAR.items())
        ],
        "allergens": [
            {"slug": slug, "label": label}
            for slug, (label, _) in sorted(ALLERGENE.items())
        ],
    }


# ─── Rezepte ────────────────────────────────────────────────────────────
# SPR-049/046: GET /recipes und GET /recipes/{rid} liegen in
# routes/recipes.py (Detail-Schema mit allergens, Server-Filter).
# Die alten Handler hier waren nach der Router-Umstellung toter Code.

# ─── Plan-Generierung ────────────────────────────────────────────────────

# ─── SPR-045: Undo-Fenster + teilweise Neuplanung ────────────────────────
# Die Plan-Generierung ersetzt Wochen, Slots und Einkaufslisten eines Plans
# in-place. Vorher wird der alte Stand als JSON gesichert (24 h gültig).
# Danach können vergangene Tage/laufende Woche und manuell getauschte Slots
# aus der Sicherung zurückgeschrieben werden.

_UNDO_FENSTER = timedelta(hours=24)


def _iso(d) -> Optional[str]:
    return d.isoformat() if d is not None else None


def _datum(value) -> Optional[date]:
    return date.fromisoformat(value) if value else None


async def _plan_state(db: AsyncSession, plan_id: UUID) -> dict:
    """Serialisiert Wochen, Slots, Einkaufslisten eines Monatsplans."""
    from sqlalchemy.orm import selectinload

    weeks = (
        await db.execute(
            select(WeeklyPlan)
            .where(WeeklyPlan.monthly_plan_id == plan_id)
            .options(selectinload(WeeklyPlan.meal_slots))
            .order_by(WeeklyPlan.week_number)
        )
    ).scalars().all()
    lists = (
        await db.execute(
            select(GroceryList)
            .where(GroceryList.monthly_plan_id == plan_id)
            .options(selectinload(GroceryList.items))
            .order_by(GroceryList.week_number.nullslast(), GroceryList.generated_at)
        )
    ).scalars().all()

    return {
        "weeks": [
            {
                "id": str(w.id),
                "week_number": w.week_number,
                "start_date": _iso(w.start_date),
                "notes": w.notes,
                "slots": [
                    {
                        "id": str(s.id),
                        "day_of_week": s.day_of_week,
                        "date": _iso(s.date),
                        "meal_type": s.meal_type,
                        "recipe_id": str(s.recipe_id),
                        "servings_multiplier": s.servings_multiplier,
                        "is_repeat": s.is_repeat,
                        "original_meal_slot_id": (
                            str(s.original_meal_slot_id) if s.original_meal_slot_id else None
                        ),
                        "manually_swapped_at": (
                            s.manually_swapped_at.isoformat()
                            if s.manually_swapped_at else None
                        ),
                        # F1: uebersprungene Slots bleiben sichtbar
                        "status": getattr(s, "status", "planned"),
                        "skipped_at": (
                            s.skipped_at.isoformat() if getattr(s, "skipped_at", None) else None
                        ),
                    }
                    for s in sorted(
                        (w.meal_slots or []),
                        key=lambda s: (s.date or date.max, s.day_of_week, s.meal_type),
                    )
                ],
            }
            for w in weeks
        ],
        "grocery_lists": [
            {
                "id": str(g.id),
                "week_number": g.week_number,
                "is_master_list": g.is_master_list,
                "generated_at": g.generated_at.isoformat() if g.generated_at else None,
                "items": [
                    {
                        "id": str(i.id),
                        "ingredient_id": str(i.ingredient_id),
                        "quantity_total": i.quantity_total,
                        "unit": i.unit,
                        "quantity_purchased": i.quantity_purchased,
                        "is_checked": i.is_checked,
                        "category_override": i.category_override,
                        "notes": i.notes,
                    }
                    for i in (g.items or [])
                ],
            }
            for g in lists
        ],
    }


async def _snapshot_plan(
    db: AsyncSession, plan: MonthlyPlan, reason: str
) -> PlanSnapshot:
    """Legt eine 24-h-Sicherung des aktuellen Planstands an."""
    jetzt = datetime.now(UTC)
    # Abgelaufene Sicherungen der Vorgängerläufe aufräumen.
    await db.execute(sa_delete(PlanSnapshot).where(PlanSnapshot.expires_at < jetzt))
    snapshot = PlanSnapshot(
        household_id=plan.household_id,
        monthly_plan_id=plan.id,
        created_at=jetzt,
        expires_at=jetzt + _UNDO_FENSTER,
        reason=reason,
        payload={
            "plan": {
                "status": plan.status,
                "focus_tags": list(plan.focus_tags or []),
                "generated_at": plan.generated_at.isoformat() if plan.generated_at else None,
                "notes": plan.notes,
                "total_portions": plan.total_portions,
            },
            **(await _plan_state(db, plan.id)),
        },
    )
    db.add(snapshot)
    await db.flush()
    return snapshot


async def _wochen_und_slots(
    db: AsyncSession, plan_id: UUID
) -> list[tuple[WeeklyPlan, list[MealSlot]]]:
    """Wochen + Slots frisch aus der DB (keine gecachte Relationship).

    Nach der Plan-Generierung sind die Relationships im Identity-Map nicht
    verlässlich gefüllt - die Slots wurden über Repositories angelegt.
    """
    weeks = list(
        (
            await db.execute(
                select(WeeklyPlan)
                .where(WeeklyPlan.monthly_plan_id == plan_id)
                .order_by(WeeklyPlan.week_number)
            )
        ).scalars().all()
    )
    ergebnis: list[tuple[WeeklyPlan, list[MealSlot]]] = []
    for week in weeks:
        slots = list(
            (
                await db.execute(
                    select(MealSlot)
                    .where(MealSlot.weekly_plan_id == week.id)
                    .order_by(MealSlot.date, MealSlot.meal_type)
                )
            ).scalars().all()
        )
        ergebnis.append((week, slots))
    return ergebnis


async def _merge_alter_stand(
    db: AsyncSession,
    plan_id: UUID,
    payload: dict,
    *,
    keep_until: Optional[date],
    keep_swaps: bool,
) -> dict:
    """Schreibt alte Slots in den neuen Plan zurück (SPR-045).

    `keep_until`: alle Slots mit Datum <= diesem Tag bleiben unverändert.
    `keep_swaps`: zusätzlich alle Slots, die manuell getauscht wurden.
    Zuordnung über das Kalenderdatum (Fallback: Woche + Wochentag + Mahlzeit).
    """
    wochen = await _wochen_und_slots(db, plan_id)
    if not wochen:
        return {"kept_days": 0, "kept_swaps": 0}

    new_by_date: dict[date, MealSlot] = {}
    new_by_key: dict[tuple, MealSlot] = {}
    week_fenster = []
    for w, slots in wochen:
        for s in slots:
            if s.date is not None:
                new_by_date[s.date] = s
            new_by_key[(w.week_number, s.day_of_week, s.meal_type)] = s
        if w.start_date is not None:
            week_fenster.append((w, w.start_date, w.start_date + timedelta(days=6)))

    alt_slots = [s for w in payload.get("weeks", []) for s in w.get("slots", [])]
    ziel_slots: list[dict] = []
    for s in alt_slots:
        d = _datum(s.get("date"))
        ist_alt = d is not None and keep_until is not None and d <= keep_until
        ist_getauscht = bool(s.get("manually_swapped_at"))
        if not ist_alt and not (keep_swaps and ist_getauscht):
            continue
        ziel_slots.append(s)

    behalten_tage = 0
    behalten_swaps = 0
    geschuetzte_daten: set[date] = set()
    for s in ziel_slots:
        d = _datum(s.get("date"))
        ziel = new_by_date.get(d) if d is not None else None
        if ziel is None and d is None:
            ziel = new_by_key.get(
                (s.get("week_number"), s.get("day_of_week"), s.get("meal_type"))
            )
        if ziel is None and d is not None:
            # Kein neuer Slot an diesem Tag → in der passenden neuen Woche anlegen.
            for w, start, ende in week_fenster:
                if start <= d <= ende:
                    ziel = MealSlot(
                        weekly_plan_id=w.id,
                        day_of_week=s["day_of_week"],
                        date=d,
                        meal_type=s["meal_type"],
                        recipe_id=UUID(s["recipe_id"]),
                        servings_multiplier=s.get("servings_multiplier") or 1.0,
                        is_repeat=bool(s.get("is_repeat")),
                    )
                    db.add(ziel)
                    new_by_date[d] = ziel
                    break
        if ziel is None:
            continue

        ziel.day_of_week = s["day_of_week"]
        ziel.meal_type = s["meal_type"]
        ziel.recipe_id = UUID(s["recipe_id"])
        ziel.servings_multiplier = s.get("servings_multiplier") or 1.0
        ziel.is_repeat = bool(s.get("is_repeat"))
        # Event-Listener setzt beim recipe_id-Wechsel manually_swapped_at neu;
        # hier den echten Tausch-Zeitpunkt erhalten (bzw. dauerhaft None).
        swapped = s.get("manually_swapped_at")
        ziel.manually_swapped_at = (
            datetime.fromisoformat(swapped) if swapped else None
        )
        if d is not None:
            geschuetzte_daten.add(d)
        if swapped:
            behalten_swaps += 1
        else:
            behalten_tage += 1

    # Neue Slots, die im geschützten Zeitraum liegen, aber im alten Stand
    # fehlten, entfernen - sonst stehen dort Gerichte ohne Einkaufstag.
    for d, slot in list(new_by_date.items()):
        if keep_until is not None and d <= keep_until and d not in geschuetzte_daten:
            await db.delete(slot)
            new_by_date.pop(d, None)

    await db.flush()
    return {"kept_days": behalten_tage, "kept_swaps": behalten_swaps}


async def _einkauf_nach_merge(
    db: AsyncSession,
    plan: MonthlyPlan,
    supermarket: Optional[str],
) -> None:
    """Baut die Einkaufslisten des Plans nach dem Slot-Merge neu auf.

    Die Listen des neuen Plans passen sonst nicht mehr zu den zurückgeholten
    Gerichten. Bei einer Wochenliste werden vorhandene Häkchen per Diff
    erhalten (sync_grocery_list_for_week), bei Monatslisten neu aufgebaut.
    """
    from types import SimpleNamespace
    from typing import cast

    wochen = await _wochen_und_slots(db, plan.id)
    if not wochen:
        return
    # Master-Listen erkennen: alle vorhandenen Listen sind Monatslisten.
    vorhandene = (
        await db.execute(
            select(GroceryList).where(GroceryList.monthly_plan_id == plan.id)
        )
    ).scalars().all()
    is_master = bool(vorhandene) and all(g.is_master_list for g in vorhandene)
    if not vorhandene:
        return

    if is_master:
        await db.execute(
            sa_delete(GroceryItem).where(
                GroceryItem.grocery_list_id.in_(
                    select(GroceryList.id).where(GroceryList.monthly_plan_id == plan.id)
                )
            )
        )
        await db.execute(
            sa_delete(GroceryList).where(GroceryList.monthly_plan_id == plan.id)
        )
        all_slots = [s for _, slots in wochen for s in slots]
        if all_slots:
            dummy = cast(WeeklyPlan, SimpleNamespace(meal_slots=all_slots))
            await generate_and_persist_grocery_list(
                dummy, db,
                household_id=plan.household_id,
                monthly_plan_id=plan.id,
                week_number=None,
                supermarket=supermarket,
            )
        return

    for w, slots in wochen:
        if w.start_date is None or not slots:
            continue
        iso_jahr, kw = iso_year_week(w.start_date)
        del iso_jahr
        dummy = cast(WeeklyPlan, SimpleNamespace(meal_slots=slots))
        await sync_grocery_list_for_week(
            dummy, db,
            household_id=plan.household_id,
            monthly_plan_id=plan.id,
            week_number=kw,
            supermarket=supermarket,
        )


async def _apply_plan_state(db: AsyncSession, plan: MonthlyPlan, payload: dict) -> int:
    """Setzt einen gesicherten Planstand wieder ein (Restore).

    Vorhandene Wochen/Slots/Einkaufslisten des Plans werden entfernt und aus
    dem Snapshot neu angelegt; IDs bleiben erhalten.
    """
    await db.execute(
        sa_delete(GroceryItem).where(
            GroceryItem.grocery_list_id.in_(
                select(GroceryList.id).where(GroceryList.monthly_plan_id == plan.id)
            )
        )
    )
    await db.execute(
        sa_delete(GroceryList).where(GroceryList.monthly_plan_id == plan.id)
    )
    await db.execute(
        sa_delete(MealSlot).where(
            MealSlot.weekly_plan_id.in_(
                select(WeeklyPlan.id).where(WeeklyPlan.monthly_plan_id == plan.id)
            )
        )
    )
    await db.execute(
        sa_delete(WeeklyPlan).where(WeeklyPlan.monthly_plan_id == plan.id)
    )
    await db.flush()

    meta = payload.get("plan") or {}
    plan.status = meta.get("status") or plan.status
    plan.focus_tags = meta.get("focus_tags") or []
    plan.notes = meta.get("notes")
    plan.total_portions = meta.get("total_portions")
    if meta.get("generated_at"):
        plan.generated_at = datetime.fromisoformat(meta["generated_at"])

    wiederhergestellte_slots = 0
    self_refs: list[tuple[MealSlot, str]] = []
    for w in payload.get("weeks", []):
        weekly = WeeklyPlan(
            id=UUID(w["id"]),
            household_id=plan.household_id,
            monthly_plan_id=plan.id,
            week_number=w["week_number"],
            start_date=_datum(w.get("start_date")),
            notes=w.get("notes"),
        )
        db.add(weekly)
        await db.flush()
        for s in w.get("slots", []):
            slot = MealSlot(
                id=UUID(s["id"]),
                weekly_plan_id=weekly.id,
                day_of_week=s["day_of_week"],
                date=_datum(s.get("date")),
                meal_type=s["meal_type"],
                recipe_id=UUID(s["recipe_id"]),
                servings_multiplier=s.get("servings_multiplier") or 1.0,
                is_repeat=bool(s.get("is_repeat")),
            )
            db.add(slot)
            wiederhergestellte_slots += 1
            if s.get("original_meal_slot_id"):
                self_refs.append((slot, s["original_meal_slot_id"]))
            if s.get("manually_swapped_at"):
                slot.manually_swapped_at = datetime.fromisoformat(
                    s["manually_swapped_at"]
                )
        await db.flush()

    for slot, ref in self_refs:
        slot.original_meal_slot_id = UUID(ref)

    for g in payload.get("grocery_lists", []):
        gl = GroceryList(
            id=UUID(g["id"]),
            household_id=plan.household_id,
            monthly_plan_id=plan.id,
            week_number=g.get("week_number"),
            is_master_list=bool(g.get("is_master_list")),
            generated_at=(
                datetime.fromisoformat(g["generated_at"])
                if g.get("generated_at") else datetime.now(UTC)
            ),
        )
        db.add(gl)
        await db.flush()
        for i in g.get("items", []):
            db.add(
                GroceryItem(
                    id=UUID(i["id"]),
                    grocery_list_id=gl.id,
                    ingredient_id=UUID(i["ingredient_id"]),
                    quantity_total=i["quantity_total"],
                    unit=i["unit"],
                    quantity_purchased=i.get("quantity_purchased"),
                    is_checked=bool(i.get("is_checked")),
                    category_override=i.get("category_override"),
                    notes=i.get("notes"),
                )
            )
    await db.flush()
    return wiederhergestellte_slots


@router.post("/plans/generate", status_code=201)
async def generate_plan(
    body: MonthlyPlanCreate,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Generiert einen Monatsplan basierend auf vorhandenen Rezepten und persistiert ihn.

    Sprint D – Tasks 16–21:
    - Lädt dietary_profile aus Household (Task 16)
    - Lädt Members + deren Allergien + Alter (Tasks 17, 21)
    - Filtert Rezepte nach Ess-Typ, Allergenen, Abwechslung (Tasks 16, 17, 19)
    - Wendet Balanceregel pro Woche an (Task 20)
    - Speichert total_portions im MonthlyPlan (Task 21)
    """
    # ── Household des Users ermitteln (NICHT user_id als household_id annehmen) ──
    household_repo = HouseholdRepository(db)
    households = await household_repo.get_by_owner(user_id)
    if not households:
        raise HTTPException(
            status_code=404,
            detail="Kein Haushalt für diesen User gefunden – bitte zuerst einen Haushalt anlegen.",
        )
    household = households[0]
    household_id = household.id

    member_repo = MemberRepository(db)
    members = await member_repo.get_by_household(household_id)

    # ── Art. 9 DSGVO: Einwilligung vor Verarbeitung von Gesundheitsdaten pruefen ──
    # Allergien (Haushalt oder Mitglieder) sind Gesundheitsdaten. Ohne dokumentierte
    # Einwilligung darf kein Plan generiert werden, der sie verarbeitet.
    profile_allergies = (household.dietary_profile or {}).get("allergies") or []
    member_allergies = [a for m in members if m.is_active for a in (m.allergies or [])]
    has_health_data = bool(profile_allergies or member_allergies)
    if has_health_data and household.health_data_consent_at is None:
        raise HTTPException(
            status_code=422,
            detail=(
                "Fuer die Verarbeitung von Allergie-Angaben (Gesundheitsdaten nach "
                "Art. 9 DSGVO) fehlt die ausdrueckliche Einwilligung. Bitte im Profil "
                "erteilen, dann Plan erneut generieren."
            ),
        )

    # ── Task 21: Portions-Faktor berechnen ──
    member_dicts = [
        {
            "age": m.age,
            "allergies": m.allergies or [],
            # F-07: weiche Praeferenzen, getrennt von Allergien
            "dislikes": m.dislikes or [],
            "dietary_goals": m.dietary_goals or {},
        }
        for m in members if m.is_active
    ]
    total_portions = calculate_total_portions(member_dicts)

    # ── Alle Rezept-IDs laden ──
    recipe_repo = RecipeRepository(db)
    all_recipes = await recipe_repo.get_all()
    # REZ-020: Rezepte ohne Zutaten oder ohne Zubereitungsschritte sind keine
    # Gerichte. Der API-Schreibpfad verhindert sie jetzt; hier bleibt der
    # Schutz fuer Altdaten.
    leer = (
        await db.execute(
            select(Recipe.id).where(
                or_(
                    Recipe.instructions.is_(None),
                    func.trim(Recipe.instructions) == "",
                )
            )
        )
    ).scalars().all()
    ohne_zutaten = (
        await db.execute(
            select(Recipe.id).where(
                ~select(RecipeIngredient.recipe_id)
                .where(RecipeIngredient.recipe_id == Recipe.id)
                .exists()
            )
        )
    ).scalars().all()
    unbrauchbar = set(leer) | set(ohne_zutaten)

    # REZ-021: Haushalte mit Allergien bekommen keine Rezepte mit ungeprueften
    # Zutaten automatisch eingeplant — sonst waere „Omas Nussmischung" ein
    # Blindflug durch den Allergiefilter.
    if profile_allergies or member_allergies:
        ungeprueft = (
            await db.execute(
                select(Recipe.id).where(Recipe.allergens_complete.is_(False))
            )
        ).scalars().all()
        unbrauchbar |= set(ungeprueft)

    recipe_ids = [r.id for r in all_recipes if r.id not in unbrauchbar]
    if not recipe_ids:
        # REZ-020: Der Filter darf den Plan nicht leer laufen lassen (Haushalte
        # mit ausschliesslich unvollstaendigen Rezepten) — dann bleibt es beim
        # alten Katalog, statt mit 400 abzubrechen.
        recipe_ids = [r.id for r in all_recipes]
    if not recipe_ids:
        raise HTTPException(status_code=400, detail="No recipes found – create recipes first")

    # L-05: Bewertungen des Haushalts einbeziehen
    rating_rows = (
        await db.execute(
            select(RecipeRating.recipe_id, RecipeRating.rating).where(
                RecipeRating.household_id == household_id
            )
        )
    ).all()
    avoid = [rid for rid, wert in rating_rows if wert < 0]
    prefer = [rid for rid, wert in rating_rows if wert > 0]
    # F4: Favoriten zusaetzlich bevorzugen (der Generator deckelt sie pro Woche)
    favoriten = [
        rid
        for (rid,) in (
            await db.execute(
                select(RecipeFavorite.recipe_id).where(
                    RecipeFavorite.household_id == household_id
                )
            )
        ).all()
    ]

    config = GeneratorConfig(
        household_id=household_id,
        month=body.month,
        year=body.year,
        member_ids=[m.id for m in members],
        recipe_ids=recipe_ids,
        cook_once_eat_twice_count=2,
        meals_per_week=5,
        focus_tags=body.focus_tags,
        # Sprint D
        dietary_profile=household.dietary_profile if household else {},
        members=member_dicts,
        total_portions=total_portions,
        avoid_recipe_ids=avoid,
        preferred_recipe_ids=prefer,
        favorite_recipe_ids=favoriten,
        # Manuelles "Neu generieren" soll einen anderen Plan liefern; ohne
        # Flag bleibt die Generierung reproduzierbar.
        variant_seed=secrets.randbelow(1_000_000) + 1 if body.reshuffle else 0,
    )

    # SPR-045: Vor der Neuplanung den alten Stand sichern (24 h Undo-Fenster).
    vorheriger_plan = (
        await db.execute(
            select(MonthlyPlan)
            .where(
                MonthlyPlan.household_id == household_id,
                MonthlyPlan.month == body.month,
                MonthlyPlan.year == body.year,
            )
            .order_by(MonthlyPlan.generated_at.asc().nulls_first(), MonthlyPlan.id.asc())
        )
    ).scalars().first()
    undo_snapshot = None
    if vorheriger_plan is not None:
        undo_snapshot = await _snapshot_plan(db, vorheriger_plan, "regenerate")

    monthly = await generate_and_persist_monthly_plan(config, db)
    # Flag vor commit lesen: expire_on_commit entfernt Custom-Attribute.
    was_created = bool(getattr(monthly, "was_created", True))

    # SPR-045: Vergangene Tage/laufende Woche und getauschte Slots zurückholen.
    merge_info = {"kept_days": 0, "kept_swaps": 0}
    if undo_snapshot is not None and (body.only_from_tomorrow or body.keep_swaps):
        heute = date.today()
        wochen_ende = heute + timedelta(days=7 - heute.isoweekday())
        merge_info = await _merge_alter_stand(
            db,
            monthly.id,
            undo_snapshot.payload,
            keep_until=wochen_ende if body.only_from_tomorrow else None,
            keep_swaps=body.keep_swaps,
        )
        if merge_info["kept_days"] or merge_info["kept_swaps"] or body.only_from_tomorrow:
            profil = household.dietary_profile or {}
            await _einkauf_nach_merge(
                db,
                monthly,
                profil.get("preferred_supermarket"),
            )

    # Einkaufslisten werden vom Generator bereits fuer ALLE Wochen angelegt
    # (mit ISO-Kalenderwoche). Hier nur noch die erste Liste referenzieren,
    # keine zweite Liste erzeugen.
    grocery_list_id = None
    grocery_items_count = 0
    plan_repo = MonthlyPlanRepository(db)
    monthly_full = await plan_repo.get_with_weekly(monthly.id)
    gl_repo = GroceryListRepository(db)
    grocery_lists = await gl_repo.get_by_plan(monthly.id)
    if grocery_lists:
        first_grocery = sorted(
            grocery_lists,
            key=lambda g: (g.week_number is None, g.week_number or 0),
        )[0]
        grocery_list_id = str(first_grocery.id)
        # Explizit laden statt Lazy-Load auf grocery.items (MissingGreenlet vermeiden)
        gi_repo_count = GroceryItemRepository(db)
        grocery_items_count = len(await gi_repo_count.get_by_list(first_grocery.id))

    await db.commit()

    # Weekly-Pläne mit Slots laden für die Response
    monthly_full = await plan_repo.get_with_weekly(monthly.id)

    weeks_data = []
    total_slots = 0
    if monthly_full:
        for wp in monthly_full.weekly_plans:
            slot_count = len(wp.meal_slots) if wp.meal_slots else 0
            total_slots += slot_count
            weeks_data.append({
                "week_number": wp.week_number,
                "start_date": str(wp.start_date) if wp.start_date else None,
                "slots": slot_count,
            })

    return {
        "plan_id": str(monthly.id),
        "month": body.month,
        "year": body.year,
        "created": was_created,
        "updated": not was_created,
        "weeks": len(weeks_data),
        "meal_slots_total": total_slots,
        "total_portions": monthly.total_portions,
        "grocery_list": grocery_list_id,
        "grocery_items": grocery_items_count,
        "weekly_plans": weeks_data,
        # SPR-045: Flags, Merge-Ergebnis und Undo-Fenster.
        "only_from_tomorrow": body.only_from_tomorrow,
        "keep_swaps": body.keep_swaps,
        "kept_days": merge_info["kept_days"],
        "kept_swaps": merge_info["kept_swaps"],
        "undo": {
            "available": undo_snapshot is not None,
            "expires_in_hours": 24,
            "restore_url": f"/api/v1/plans/{monthly.id}/restore",
        },
    }


@router.get("/plans", response_model=list[MonthlyPlanOut])
async def list_plans(
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Listet alle Monatspläne des Users."""
    households = await get_user_households(db, user_id)
    hh_ids = [h.id for h in households]
    if not hh_ids:
        return []
    repo = MonthlyPlanRepository(db)
    plans = await repo.get_all(
        repo.model_class.household_id.in_(hh_ids),
        order_by=repo.model_class.year.desc(),
    )
    result = []
    for p in plans:
        # Relationships explizit laden – Lazy-Load wäre nach commit/async problematisch.
        full = await repo.get_with_weekly(p.id)
        if full is not None:
            month_name, weeks_count, recipe_count = _plan_stats(full)
        else:
            month_name = _MONTH_NAMES_DE.get(p.month, "")
            weeks_count = recipe_count = 0
        result.append(MonthlyPlanOut(
            id=p.id,
            household_id=p.household_id,
            month=p.month,
            year=p.year,
            month_name=month_name,
            weeks_count=weeks_count,
            recipe_count=recipe_count,
            # SPR-040: Zustand aus Monat/Jahr ableiten – der gespeicherte Wert
            # stand seit dem Anlegen unverändert auf "draft".
            status=plan_lifecycle_status(p.month, p.year),
            focus_tags=p.focus_tags or [],
            generated_at=p.generated_at,
            notes=p.notes,
            total_portions=p.total_portions,
        ))
    return result


@router.get("/plans/{plan_id}", response_model=MonthlyPlanOut)
async def get_plan(
    plan_id: UUID,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Gibt einen Monatsplan zurück."""
    repo = MonthlyPlanRepository(db)
    plan = await repo.get_with_weekly(plan_id)
    plan = await require_plan_owner(db, user_id, plan)  # IDOR-Schutz
    month_name, weeks_count, recipe_count = _plan_stats(plan)
    return MonthlyPlanOut(
        id=plan.id,
        household_id=plan.household_id,
        month=plan.month,
        year=plan.year,
        month_name=month_name,
        weeks_count=weeks_count,
        recipe_count=recipe_count,
        status=plan_lifecycle_status(plan.month, plan.year),
        focus_tags=plan.focus_tags or [],
        generated_at=plan.generated_at,
        notes=plan.notes,
        total_portions=plan.total_portions,
    )


@router.post("/plans/{plan_id}/restore")
async def restore_plan(
    plan_id: UUID,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """SPR-045: Stellt den Planstand vor der letzten Neuplanung wieder her.

    Das Undo-Fenster beträgt 24 h. Nach dem Restore ist der Snapshot
    verbraucht (einmal wiederherstellbar). Ohne gültigen Snapshot → 404.
    """
    repo = MonthlyPlanRepository(db)
    plan = await repo.get(plan_id)
    plan = await require_plan_owner(db, user_id, plan)  # IDOR-Schutz

    jetzt = datetime.now(UTC)
    await db.execute(sa_delete(PlanSnapshot).where(PlanSnapshot.expires_at < jetzt))
    snapshot = (
        await db.execute(
            select(PlanSnapshot)
            .where(
                PlanSnapshot.monthly_plan_id == plan_id,
                PlanSnapshot.expires_at >= jetzt,
            )
            .order_by(PlanSnapshot.created_at.desc())
        )
    ).scalars().first()
    if snapshot is None:
        raise HTTPException(
            status_code=404,
            detail="Kein Undo-Stand vorhanden (Fenster 24 h abgelaufen).",
        )

    snapshot_created = snapshot.created_at.isoformat()
    slots = await _apply_plan_state(db, plan, snapshot.payload)
    await db.delete(snapshot)
    await db.commit()

    return {
        "restored": True,
        "plan_id": str(plan_id),
        "restored_at": jetzt.isoformat(),
        "snapshot_created_at": snapshot_created,
        "meal_slots_total": slots,
    }


# ─── Weekly Plan Detail ───────────────────────────────────────────────────

async def _favoriten_ids(db: AsyncSession, user_id: str) -> set:
    """F4: Rezept-IDs, die der Haushalt als Favorit markiert hat."""
    households = await get_user_households(db, user_id)
    if not households:
        return set()
    rows = await db.execute(
        select(RecipeFavorite.recipe_id).where(
            RecipeFavorite.household_id.in_([h.id for h in households])
        )
    )
    return {rid for (rid,) in rows.all()}


@router.get("/weekly-plans/{wp_id}", response_model=WeeklyPlanOut)
async def get_weekly_plan(
    wp_id: UUID,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Gibt einen Wochenplan mit allen MealSlots zurück."""
    repo = WeeklyPlanRepository(db)
    weekly = await repo.get_with_slots(wp_id)
    weekly = await require_weekly_plan_owner(db, user_id, weekly)  # IDOR-Schutz
    favoriten = await _favoriten_ids(db, user_id)
    return WeeklyPlanOut(
        id=weekly.id,
        week_number=weekly.week_number,
        start_date=weekly.start_date,
        cw=weekly.start_date.isocalendar()[1] if weekly.start_date else None,
        notes=weekly.notes,
        meal_slots=[
            MealSlotOut(
                id=slot.id,
                day_of_week=slot.day_of_week,
                date=slot.date,
                meal_type=slot.meal_type,
                recipe_id=slot.recipe_id,
                recipe_title=slot.recipe.title if slot.recipe else None,
                recipe_servings=slot.recipe.servings if slot.recipe else None,
                servings_multiplier=slot.servings_multiplier,
                is_repeat=slot.is_repeat,
                # F1: ohne diese zwei Felder sah ein uebersprungener Slot nach
                # dem Neuladen wieder geplant aus (Frontend-Default "planned").
                status=getattr(slot, "status", "planned"),
                skipped_at=getattr(slot, "skipped_at", None),
                # F4: Stern direkt im Plan, ohne die Seite zu verlassen
                is_favorite=slot.recipe_id in favoriten,
            )
            for slot in (weekly.meal_slots or [])
        ],
    )


# ─── Weekly Plans by Month ────────────────────────────────────────────────

async def _slot_naehrwerte(db: AsyncSession) -> dict:
    """NUT-016: Naehrwerte je Rezept fuer die Plananzeige.

    Nur Rezepte mit belastbarer Abdeckung; alles andere bleibt None, damit die
    Oberflaeche nichts anzeigt, statt zu raten.
    """
    from app.models.database import RecipeNutrition

    rows = (
        await db.execute(
            select(
                RecipeNutrition.recipe_id,
                RecipeNutrition.kcal_per_serving,
                RecipeNutrition.protein_per_serving,
                RecipeNutrition.coverage,
            )
        )
    ).all()
    return {
        rid: (kcal, prot)
        for rid, kcal, prot, cov in rows
        if cov is not None and float(cov) >= 0.8
    }


@router.get("/plans/{plan_id}/weeks", response_model=list[WeeklyPlanOut])
async def list_weekly_plans(
    plan_id: UUID,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Listet alle Wochenpläne eines Monatsplans."""
    plan_repo = MonthlyPlanRepository(db)
    plan = await plan_repo.get(plan_id)
    await require_plan_owner(db, user_id, plan)  # IDOR-Schutz
    repo = WeeklyPlanRepository(db)
    weekly_plans = await repo.get_all(
        repo.model_class.monthly_plan_id == plan_id,
        order_by=repo.model_class.week_number,
    )
    result = []
    favoriten = await _favoriten_ids(db, user_id)
    namen = await _slot_naehrwerte(db)
    for wp in weekly_plans:
        # Lade Slots
        wp_full = await repo.get_with_slots(wp.id)
        result.append(WeeklyPlanOut(
            id=wp.id,
            week_number=wp.week_number,
            start_date=wp.start_date,
            cw=wp.start_date.isocalendar()[1] if wp.start_date else None,
            notes=wp.notes,
            meal_slots=[
                MealSlotOut(
                    id=s.id, day_of_week=s.day_of_week,
                    date=s.date,
                    meal_type=s.meal_type, recipe_id=s.recipe_id,
                    recipe_title=s.recipe.title if s.recipe else None,
                    recipe_servings=s.recipe.servings if s.recipe else None,
                    servings_multiplier=s.servings_multiplier,
                    is_repeat=s.is_repeat,
                    # F1: siehe get_weekly_plan()
                    status=getattr(s, "status", "planned"),
                    skipped_at=getattr(s, "skipped_at", None),
                    is_favorite=s.recipe_id in favoriten,
                    kcal_per_serving=namen.get(s.recipe_id, (None, None))[0],
                    protein_per_serving=namen.get(s.recipe_id, (None, None))[1],
                )
                for s in (wp_full.meal_slots if wp_full else [])
            ],
        ))
    return result


# ─── S-01: Tagesgericht ───────────────────────────────────────────────────

@router.get("/today")
async def get_today(
    for_date: Optional[date] = Query(None, alias="date"),
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """S-01: Das Gericht fuer ein konkretes Datum (Standard: heute).

    Die Zuordnung laeuft ueber `meal_slots.date` - nicht mehr ueber den
    Wochentagsnamen. Ueberschneiden sich zwei Monatsplaene (z.B. der Dezember-
    plan beginnt am 30.11.), gewinnt der neuere Plan: aufsteigend nach
    (Jahr, Monat), dann Wochennummer. So liefert jeder Tag genau ein Gericht,
    identisch in Dashboard, Plan und Einkaufsliste.
    """
    households = await get_user_households(db, user_id)
    hh_ids = [h.id for h in households]
    if not hh_ids:
        return {"date": None, "slot": None}

    ziel = for_date or date.today()
    from app.services.today import find_slot_for_date

    slot = await find_slot_for_date(db, hh_ids, ziel)
    if slot is None:
        return {"date": ziel.isoformat(), "slot": None}

    recipe = slot.recipe
    # Die Tageskarte bietet "Selbst kochen"/"Doch kochen" an - dafuer braucht
    # sie den Plan, zu dem der Slot gehoert.
    weekly = (
        await db.execute(select(WeeklyPlan).where(WeeklyPlan.id == slot.weekly_plan_id))
    ).scalar_one_or_none()
    return {
        "date": ziel.isoformat(),
        "slot": {
            "id": str(slot.id),
            "plan_id": str(weekly.monthly_plan_id) if weekly is not None else None,
            "day_of_week": slot.day_of_week,
            "meal_type": slot.meal_type,
            "recipe_id": str(slot.recipe_id),
            "recipe_title": recipe.title if recipe else None,
            "recipe_servings": recipe.servings if recipe else None,
            "servings_multiplier": slot.servings_multiplier,
            "is_repeat": slot.is_repeat,
            "status": getattr(slot, "status", "planned"),
            "image_url": recipe.image_url if recipe else None,
            "prep_time_minutes": recipe.prep_time_minutes if recipe else None,
            "cook_time_minutes": recipe.cook_time_minutes if recipe else None,
            "kid_friendly_tip": recipe.kid_friendly_tip if recipe else None,
        },
    }


# ─── Grocery-Liste generieren ─────────────────────────────────────────────

def _schedule_gl(schedule: dict) -> dict:
    """SPR-006/SPR-007: Einkaufstag, Verschiebungsgrund und Zeitraum der Liste."""
    return {
        "shopping_date": schedule.get("shopping_date"),
        "shopping_date_unshifted": schedule.get("shopping_date_unshifted"),
        "shopping_date_shifted_reason": schedule.get("shopping_date_shifted_reason"),
        "shopping_date_holiday": schedule.get("shopping_date_holiday"),
        "covers_from": schedule.get("covers_from"),
        "covers_until": schedule.get("covers_until"),
    }


class GroceryGenerateRequest(BaseModel):
    """Optionaler Body für POST /grocery/generate.

    Ohne Body wird wie bisher der neueste Monatsplan des Haushalts genommen.
    Mit `plan_id` (oder Alias `monthly_plan_id`) wird gezielt dieser Plan
    befüllt. Unbekannte Felder werden mit 422 abgelehnt, damit ein falsch
    benannter Parameter nicht wieder still ins Leere läuft.
    """

    model_config = ConfigDict(extra="forbid")

    plan_id: Optional[UUID] = None
    monthly_plan_id: Optional[UUID] = None


@router.post("/grocery-lists/generate", status_code=201)
@router.post("/grocery/generate", status_code=201, include_in_schema=False)
async def generate_grocery(
    body: Optional[GroceryGenerateRequest] = Body(default=None),
    weekly_plan_id: Optional[UUID] = Query(None),
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Generiert eine Einkaufsliste aus einem WeeklyPlan.

    Quellen in dieser Reihenfolge:
    1. `weekly_plan_id` (Query) — gezielte Woche
    2. `plan_id` / `monthly_plan_id` (Body) — gezielter Monatsplan
    3. keiner von beiden — neuester Monatsplan des Haushalts
    """
    week_repo = WeeklyPlanRepository(db)
    plan_repo = MonthlyPlanRepository(db)
    recipe_repo = RecipeRepository(db)
    household_id = await require_household_id(db, user_id)  # echter Haushalt, nicht user_id

    if weekly_plan_id:
        weekly = await week_repo.get_with_slots(weekly_plan_id)
        weekly = await require_weekly_plan_owner(db, user_id, weekly)  # IDOR-Schutz
        grocery = await generate_and_persist_grocery_list(
            weekly, db,
            household_id=household_id,
            monthly_plan_id=weekly.monthly_plan_id,
            week_number=(
                weekly.start_date.isocalendar()[1]
                if weekly.start_date else None
            ),
        )
    else:
        requested_plan_id = None
        if body is not None:
            requested_plan_id = body.plan_id or body.monthly_plan_id

        if requested_plan_id:
            # Gezielt angeforderter Plan — nie still auf einen anderen ausweichen.
            latest = await plan_repo.get(requested_plan_id)
            latest = await require_plan_owner(db, user_id, latest)
        else:
            # Letzten Monatsplan des Haushalts verwenden
            latest = await plan_repo.get_latest_for_household(household_id)
        if not latest:
            raise HTTPException(status_code=400, detail="No plans found – generate a plan first")

        weekly_plans = await week_repo.get_all(
            week_repo.model_class.monthly_plan_id == latest.id,
            order_by=week_repo.model_class.week_number,
        )
        if not weekly_plans:
            raise HTTPException(status_code=400, detail="No weekly plans found")

        # Einkaufsfrequenz aus dem Haushaltsprofil lesen.
        household_repo = HouseholdRepository(db)
        household = await household_repo.get(household_id)
        shopping_frequency = (
            (household.dietary_profile or {}).get("shopping_frequency")
            if household else None
        )
        is_master = shopping_frequency in (None, "", "nach_bedarf")

        if is_master:
            # Master-Liste: alle Slots des Monats in einer Einkaufsliste zusammenfassen.
            from types import SimpleNamespace
            from typing import cast
            from app.models.database import WeeklyPlan as _WeeklyPlan

            all_slots = []
            for wp in weekly_plans:
                wp_full = await week_repo.get_with_slots(wp.id)
                if wp_full and wp_full.meal_slots:
                    all_slots.extend(wp_full.meal_slots)

            dummy_plan = cast(_WeeklyPlan, SimpleNamespace(meal_slots=all_slots))
            grocery = await generate_and_persist_grocery_list(
                dummy_plan, db,
                household_id=household_id,
                monthly_plan_id=latest.id,
                week_number=None,
            )
        else:
            weekly = await week_repo.get_with_slots(weekly_plans[0].id)
            if weekly is None:
                raise HTTPException(status_code=404, detail="Weekly plan not found")
            grocery = await generate_and_persist_grocery_list(
                weekly, db,
                household_id=household_id,
                monthly_plan_id=latest.id,
                week_number=(
                    weekly.start_date.isocalendar()[1]
                    if weekly.start_date else None
                ),
            )

    await db.commit()

    gi_repo = GroceryItemRepository(db)
    items = await gi_repo.get_by_list(grocery.id)

    # Supermarkt aus dem Haushaltsprofil für die Gang-Sortierung lesen.
    household_repo = HouseholdRepository(db)
    household = await household_repo.get(household_id)
    supermarket = (
        (household.dietary_profile or {}).get("preferred_supermarket", "Rewe")
        if household else "Rewe"
    )

    rows = [
        {
            "id": str(item.id),
            "ingredient_id": str(item.ingredient_id),
            "quantity_total": item.quantity_total,
            "unit": item.unit,
            "category": item.category_override or "other",
            "is_checked": item.is_checked,
            "notes": _clean_item_notes(item.notes),
            "purchase_hint": (
                (kaufmenge(
                    item.quantity_total,
                    item.unit,
                    item.ingredient.name if item.ingredient else "",
                    item.ingredient.category if item.ingredient else None,
                ) or {}).get("hint")
            ),
            "name": grocery_item_display_name(
                item.ingredient.name if item.ingredient else "Zutat",
                item.notes,
                item.category_override or "other",
            ),
        }
        for item in items
    ]
    schedule = await schedule_for_grocery_list(
        db, grocery,
        shopping_days_from_profile(household.dietary_profile if household else None),
        bundesland_from_profile(household.dietary_profile if household else None),
    )
    return {
        "grocery_list_id": str(grocery.id),
        "monthly_plan_id": str(grocery.monthly_plan_id) if grocery.monthly_plan_id else None,
        "week_number": grocery.week_number,
        "is_master_list": grocery.is_master_list,
        "segment_label": getattr(grocery, "segment_label", None),
        **_schedule_gl(schedule),
        "items": sort_by_gang(rows, supermarket=supermarket),
    }


@router.patch("/grocery-items/{item_id}", status_code=204)
async def check_grocery_item(
    item_id: UUID,
    body: dict,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """L-02: Artikel abhaken - serverseitig, damit alle Haushaltsmitglieder
    denselben Stand sehen (vorher lag der Haken nur im localStorage des Geraets)."""
    from app.services.grocery_sync import melden

    households = await get_user_households(db, user_id)
    if not households:
        raise HTTPException(status_code=404, detail="Kein Haushalt gefunden.")
    hid = households[0].id

    item = (
        await db.execute(
            select(GroceryItem)
            .join(GroceryList, GroceryList.id == GroceryItem.grocery_list_id)
            .where(GroceryItem.id == item_id, GroceryList.household_id == hid)
        )
    ).scalar_one_or_none()
    if item is None:
        raise HTTPException(status_code=404, detail="Artikel nicht gefunden.")

    item.is_checked = bool(body.get("is_checked"))
    await db.commit()
    melden(item.grocery_list_id, {
        "art": "artikel",
        "id": str(item.id),
        "is_checked": item.is_checked,
    })
    return None


@router.post("/grocery-lists/{gl_id}/share", status_code=201)
async def share_grocery_list(
    gl_id: UUID,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """AP-08: Einkaufsliste für den Bring!-Import freigeben.

    Setzt einmalig einen opaken Slug. Nur dieser Slug öffnet den öffentlichen
    Endpunkt `/public/grocery-lists/<slug>`; er enthält keine Nutzer- oder
    Haushaltsdaten und ist nicht erratbar. Die Freigabe ist damit eine bewusste
    Handlung des Haushalts, keine stille Öffentlichkeit.
    """
    households = await get_user_households(db, user_id)
    if not households:
        raise HTTPException(status_code=404, detail="Kein Haushalt gefunden.")
    hid = households[0].id

    liste = (
        await db.execute(
            select(GroceryList).where(
                GroceryList.id == gl_id, GroceryList.household_id == hid
            )
        )
    ).scalar_one_or_none()
    if liste is None:
        raise HTTPException(status_code=404, detail="Einkaufsliste nicht gefunden.")

    if not liste.share_slug:
        liste.share_slug = secrets.token_urlsafe(16)
        await db.commit()

    return {"slug": liste.share_slug, "path": f"/share/liste/{liste.share_slug}"}


@router.get("/grocery-lists/{gl_id}/stream")
async def stream_grocery_list(
    gl_id: UUID,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """L-02: Server-Sent-Events-Kanal fuer eine Einkaufsliste."""
    from sqlalchemy import select as _select

    from app.services.grocery_sync import ereignisse

    households = await get_user_households(db, user_id)
    if not households:
        raise HTTPException(status_code=404, detail="Kein Haushalt gefunden.")
    vorhanden = (
        await db.execute(
            _select(GroceryList.id).where(
                GroceryList.id == gl_id,
                GroceryList.household_id == households[0].id,
            )
        )
    ).scalar_one_or_none()
    if vorhanden is None:
        raise HTTPException(status_code=404, detail="Einkaufsliste nicht gefunden.")

    return StreamingResponse(
        ereignisse(gl_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/grocery-lists/{gl_id}/export")
async def export_grocery_list(
    gl_id: UUID,
    fmt: str = Query("csv", alias="format", pattern="^(csv|txt)$"),
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Exportiert eine Einkaufsliste als CSV oder TXT.

    CSV: Semikolon-getrennt, UTF-8 mit BOM, CRLF – öffnet in deutschem Excel
    ohne Import-Dialog. Spalten: Menge; Einheit; Zutat; Gang.
    TXT: druckbare Liste mit Gang-Überschriften.
    Nur eigene Haushalte (IDOR-Schutz); fremde/nicht existierende Listen → 404.
    """
    repo = GroceryListRepository(db)
    gl = await repo.get_with_items(gl_id)
    gl = await require_grocery_owner(db, user_id, gl)  # IDOR-Schutz, 404

    # Supermarkt-Label für den TXT-Kopf (optional, Fallback "Rewe")
    supermarket = "Rewe"
    try:
        households = await get_user_households(db, user_id)
        for h in households:
            if h.id == gl.household_id:
                supermarket = (h.dietary_profile or {}).get("preferred_supermarket", "Rewe")
                break
    except Exception:
        pass  # Export darf nicht an optionalem Label scheitern

    # Items über das Repository laden: eager-load von ingredient, sonst
    # MissingGreenlet beim Zugriff auf item.ingredient in async-Session.
    gi_repo = GroceryItemRepository(db)
    raw_items = await gi_repo.get_by_list(gl.id)
    # Task 82: Gang-Reihenfolge richtet sich nach dem Supermarkt-Profil.
    rows = build_export_rows(raw_items, supermarket=supermarket)
    suffix = f"kw{gl.week_number}" if gl.week_number is not None else "monat"
    filename = f"einkaufsliste_{suffix}_{str(gl.id)[:8]}.{fmt}"

    if fmt == "csv":
        payload = "\ufeff" + build_export_csv(rows, supermarket=supermarket)
        media_type = "text/csv; charset=utf-8"
    else:
        payload = build_export_txt(rows, week_number=gl.week_number, supermarket=supermarket)
        media_type = "text/plain; charset=utf-8"

    return Response(
        content=payload.encode("utf-8"),
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/grocery-lists", response_model=list[GroceryListOut])
async def list_grocery_lists(
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Listet Einkaufslisten aller Haushalte des Users."""
    households = await get_user_households(db, user_id)
    hh_ids = [h.id for h in households]
    if not hh_ids:
        return []

    repo = GroceryListRepository(db)
    lists = await repo.get_all(
        repo.model_class.household_id.in_(hh_ids),
        order_by=repo.model_class.generated_at.desc(),
    )

    # S-06(c): Dieselbe Woche nicht mehrfach ausliefern.
    # Bisher aggregierte die API ueber alle Plaene des Haushalts, dadurch
    # erschien KW 49 nach jeder Regeneration erneut (dreifach im UI).
    # Regel: Der neueste Monatsplan deckt seine Wochen ab; aeltere Plaene
    # liefern nur Wochen, die der neueste Plan nicht enthaelt (z. B. Vorjahr
    # KW 1/2026 neben KW 1/2027).
    iso_years = await iso_year_by_week(db, [gl.monthly_plan_id for gl in lists])
    plan_rows = (
        await db.execute(
            select(MonthlyPlan.household_id, MonthlyPlan.id)
            .where(MonthlyPlan.household_id.in_(hh_ids))
            .order_by(
                MonthlyPlan.household_id,
                MonthlyPlan.generated_at.desc().nullslast(),
                MonthlyPlan.id,
            )
        )
    ).all()
    neuester_plan: dict = {}
    for hh_id, plan_id in plan_rows:
        neuester_plan.setdefault(hh_id, plan_id)

    def _wochen_key(gl) -> tuple:
        iso_jahr = iso_years.get((gl.monthly_plan_id, gl.week_number))
        return (gl.household_id, iso_jahr, gl.week_number)

    neu_keys = {
        _wochen_key(gl)
        for gl in lists
        if gl.week_number is not None
        and neuester_plan.get(gl.household_id) == gl.monthly_plan_id
    }
    lists = [
        gl
        for gl in lists
        if gl.monthly_plan_id is None
        or gl.week_number is None
        or neuester_plan.get(gl.household_id) == gl.monthly_plan_id
        or _wochen_key(gl) not in neu_keys
    ]

    # Letzte Sicherung (S-06c): Teilt sich eine KW auf mehrere Monatsplaene
    # (Altbestand aus der Zeit vor der Monatsgrenze), gewinnt der neueste
    # Plan. Listen desselben Plans bleiben erhalten – sie sind
    # Einkaufstag-Segmente ("Einkauf 1/2", "2/2"), keine Dubletten.
    _gruppen: dict = {}
    for gl in lists:
        if gl.week_number is None:
            _key = ("master", gl.id)
        else:
            _key = (
                gl.household_id,
                iso_years.get((gl.monthly_plan_id, gl.week_number)),
                gl.week_number,
            )
        _gruppen.setdefault(_key, []).append(gl)

    lists = []
    for _key, _gls in _gruppen.items():
        if len({g.monthly_plan_id for g in _gls}) > 1:
            _neuester = max(_gls, key=lambda g: g.generated_at or 0).monthly_plan_id
            _gls = [g for g in _gls if g.monthly_plan_id == _neuester]
        lists.extend(_gls)
    lists.sort(key=lambda g: g.generated_at or 0, reverse=True)

    # Supermarkt aus dietary_profile lesen
    supermarket = "Rewe"
    if households:
        dp = households[0].dietary_profile or {}
        supermarket = dp.get("preferred_supermarket", "Rewe")
    # SPR-006: Einkaufstage des Haushalts (1 = Mo … 7 = So).
    _shopping_days = shopping_days_from_profile(
        households[0].dietary_profile if households else None
    )

    gi_repo_list = GroceryItemRepository(db)
    # Task 75: ISO-Jahr je (Plan, KW) einmalig auflösen – kein N+1 und keine
    # geratene Jahresangabe, wenn ein Plan kein Wochen-Startdatum hat.
    # (Bereits fuer die Dublettenfilterung oben berechnet.)
    _bundesland = bundesland_from_profile(
        households[0].dietary_profile if households else None
    )
    heute = date.today()
    sortiert: list[tuple[tuple, GroceryListOut]] = []
    for gl in lists:
        # Explizit laden statt Lazy-Load auf gl.items (MissingGreenlet vermeiden)
        raw_items = await gi_repo_list.get_by_list(gl.id)
        items = sort_by_gang(
            [
                GroceryItemOut(
                    id=item.id,
                    ingredient_name=grocery_item_display_name(
                        item.ingredient.name if item.ingredient else str(item.ingredient_id),
                        item.notes,
                        item.category_override or "other",
                    ),
                    category=item.category_override or "other",
                    quantity_total=item.quantity_total,
                    unit=item.unit,
                    is_checked=item.is_checked,
                    notes=_clean_item_notes(item.notes),
                    is_pantry=is_pantry_staple(
                        item.ingredient.name if item.ingredient else None,
                        item.unit,
                    ),
                    purchase_hint=(
                        (
                            kaufmenge(
                                item.quantity_total,
                                item.unit,
                                item.ingredient.name if item.ingredient else "",
                                item.ingredient.category if item.ingredient else None,
                            )
                            or {}
                        ).get("hint")
                    ),
                )
                for item in raw_items
            ],
            name_key="ingredient_name",
            supermarket=supermarket,
        )
        # Task 85: segment_label ist kein DB-Feld. Wir leiten es aus der
        # Position ab, wenn mehrere Listen dieselbe KW teilen (Einkaufstage).
        # Task 75: Segmentierung gilt nur innerhalb desselben Plans – KW 1 aus
        # 2026 und KW 1 aus 2027 sind verschiedene Wochen, nicht zwei Segmente.
        _label = getattr(gl, "segment_label", None)
        if _label is None and not gl.is_master_list and gl.week_number is not None:
            _same_week = [
                g for g in lists
                if g.week_number == gl.week_number
                and g.monthly_plan_id == gl.monthly_plan_id
                and not g.is_master_list
            ]
            if len(_same_week) > 1:
                _idx = next((i for i, g in enumerate(_same_week) if g.id == gl.id), 0) + 1
                _label = f"Einkauf {_idx}/{len(_same_week)}"
        iso_jahr = (
            iso_years.get((gl.monthly_plan_id, gl.week_number))
            if gl.week_number is not None
            else None
        )
        schedule = await schedule_for_grocery_list(
            db, gl, _shopping_days, _bundesland
        )
        # SPR-048: Archiv nur, wenn die abgedeckte Woche komplett vorbei ist
        # (covers_until < heute) – nicht schon, weil die KW-Zahl kleiner ist.
        # Eine Januar-2027-Liste (KW 1) ist damit nie "Archiv" im Dezember.
        ende = schedule.get("covers_until")
        out = GroceryListOut(
            id=gl.id,
            week_number=gl.week_number,
            cw=gl.week_number,
            iso_year=iso_jahr,
            is_master_list=gl.is_master_list,
            generated_at=gl.generated_at,
            supermarket=supermarket,
            segment_label=_label,
            is_archive=bool(ende is not None and ende < heute),
            **_schedule_gl(schedule),
            items=items,
        )
        # Sortierschlüssel: Einkaufstag (bzw. Generierungsdatum), dann
        # (ISO-Jahr, KW). Ohne Jahr rutschten Januar-Listen ans Ende.
        stichtag = schedule.get("shopping_date") or (
            gl.generated_at.date() if gl.generated_at else date.min
        )
        _segment = 0
        if _label:
            try:
                _segment = int(_label.split(" ")[1].split("/")[0])
            except (IndexError, ValueError):
                _segment = 0
        sortiert.append(
            (
                (-stichtag.toordinal(), -(iso_jahr or 0), -(gl.week_number or 0), _segment),
                out,
            )
        )
    sortiert.sort(key=lambda paar: paar[0])
    return [out for _, out in sortiert]


@router.get("/grocery-lists/{gl_id}", response_model=GroceryListOut)
async def get_grocery_list(
    gl_id: UUID,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Gibt eine Einkaufsliste mit Items zurück."""
    repo = GroceryListRepository(db)
    gl = await repo.get_with_items(gl_id)
    gl = await require_grocery_owner(db, user_id, gl)  # IDOR-Schutz
    gi_repo = GroceryItemRepository(db)
    raw_items = await gi_repo.get_by_list(gl.id)

    # Supermarkt aus dem Haushaltsprofil lesen (Fallback "Rewe").
    supermarket = "Rewe"
    try:
        households = await get_user_households(db, user_id)
        for h in households:
            if h.id == gl.household_id:
                supermarket = (h.dietary_profile or {}).get("preferred_supermarket", "Rewe")
                break
    except Exception:
        pass

    items = []
    if raw_items:
        items = sort_by_gang(
            [
                GroceryItemOut(
                    id=item.id,
                    ingredient_name=grocery_item_display_name(
                        item.ingredient.name if item.ingredient else str(item.ingredient_id),
                        item.notes,
                        item.category_override or "other",
                    ),
                    category=item.category_override or "other",
                    quantity_total=item.quantity_total,
                    unit=item.unit,
                    is_checked=item.is_checked,
                    notes=_clean_item_notes(item.notes),
                    is_pantry=is_pantry_staple(
                        item.ingredient.name if item.ingredient else None,
                        item.unit,
                    ),
                    purchase_hint=(
                        (
                            kaufmenge(
                                item.quantity_total,
                                item.unit,
                                item.ingredient.name if item.ingredient else "",
                                item.ingredient.category if item.ingredient else None,
                            )
                            or {}
                        ).get("hint")
                    ),
                )
                for item in raw_items
            ],
            name_key="ingredient_name",
            supermarket=supermarket,
        )
    # Task 75: ISO-Jahr zur gespeicherten KW aus dem Wochen-Startdatum.
    iso_years = await iso_year_by_week(db, [gl.monthly_plan_id])

    # SPR-006: Einkaufstag, ab dem die Liste gilt.
    household_profile = None
    try:
        for h in await get_user_households(db, user_id):
            if h.id == gl.household_id:
                household_profile = h.dietary_profile
                break
    except Exception:
        household_profile = None
    schedule = await schedule_for_grocery_list(
        db, gl,
        shopping_days_from_profile(household_profile),
        bundesland_from_profile(household_profile),
    )
    _ende = schedule.get("covers_until")

    # F1: wie viele Gerichte dieser Woche wurden uebersprungen?
    skipped = 0
    try:
        from app.services.grocery_engine import iso_year_week as _iyw

        week_start = None
        if gl.monthly_plan_id is not None and gl.week_number is not None:
            weeks = (
                await db.execute(
                    select(WeeklyPlan).where(WeeklyPlan.monthly_plan_id == gl.monthly_plan_id)
                )
            ).scalars().all()
            for w in weeks:
                _jy, jw = _iyw(w.start_date)
                if (jw if jw is not None else w.week_number) == gl.week_number:
                    week_start = w.id
                    break
        if week_start is not None:
            skipped = int(
                (
                    await db.execute(
                        select(func.count(MealSlot.id)).where(
                            MealSlot.weekly_plan_id == week_start,
                            MealSlot.status == "skipped",
                            # BUG-3: Reste-Tage aendern die Einkaufsliste nicht -
                            # sie duerfen den Hinweis "Zutaten fehlen" nicht
                            # ausloesen.
                            MealSlot.is_repeat.is_(False),
                        )
                    )
                ).scalar()
                or 0
            )
    except Exception:
        skipped = 0

    return GroceryListOut(
        id=gl.id,
        week_number=gl.week_number,
        cw=gl.week_number,
        iso_year=(
            iso_years.get((gl.monthly_plan_id, gl.week_number))
            if gl.week_number is not None
            else None
        ),
        is_master_list=gl.is_master_list,
        generated_at=gl.generated_at,
        supermarket=supermarket,
        segment_label=getattr(gl, "segment_label", None),
        is_archive=bool(_ende is not None and _ende < date.today()),
        **_schedule_gl(schedule),
        skipped_slots=skipped,
        items=items,
    )


# ─── Stripe-Scaffold ──────────────────────────────────────────────────────

@router.post("/stripe/create-checkout-session")
async def create_checkout_session(user_id: str = Depends(get_current_user_id)):
    """Erzeugt einen Stripe-Checkout-Session-Stub (Testmodus)."""
    return {
        "stub": True,
        "message": "Stripe-Testmodus: Keine echte Zahlung ausgelöst.",
        "checkout_url": f"https://checkout.stripe.com/pay/test_session_{user_id[:8]}",
        "price_id": "price_monthly_2999",
        "amount": 2999,
        "currency": "eur",
    }


@router.post("/stripe/webhook")
async def stripe_webhook_stub():
    """Stripe-Webhook-Stub (noch ohne Verarbeitung)."""
    return {"status": "received", "handled": False, "note": "Webhook-Handler noch nicht implementiert."}