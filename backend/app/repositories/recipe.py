"""RecipeRepository – DB-Zugriff auf Recipes + RecipeIngredients."""
import re
from typing import Optional

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.allergens import kanonisch as allergen_kanonisch
from app.models.database import (
    Ingredient, MealSlot, MonthlyPlan, Recipe, RecipeIngredient, WeeklyPlan,
)
from app.repositories.base import BaseRepository

_UMLAUTE = (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss"))


def _normalisiere_suche(text: str) -> str:
    """SPR-046: gleiche Normalisierung wie `normalisiereSuche` im Frontend.

    Kleinbuchstaben, ä/ö/ü/ß -> ae/oe/ue/ss, alles andere als Trenner.
    """
    t = (text or "").lower()
    for a, b in _UMLAUTE:
        t = t.replace(a, b)
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def _suche_tokens(q: Optional[str]) -> list[str]:
    n = _normalisiere_suche(q or "")
    return n.split(" ") if n else []


def _normalisiert_sql(spalte):
    """Normalisierter Spaltenausdruck fuer die Token-Suche (Postgres)."""
    expr = func.lower(spalte)
    for a, b in _UMLAUTE:
        expr = func.replace(expr, a, b)
    return expr


def _als_liste(value) -> list[str]:
    """FastAPI-Default `Query(...)` darf nicht als Iterable missbraucht werden."""
    if isinstance(value, str):
        return [value] if value else []
    if isinstance(value, (list, tuple, set)):
        return [str(v) for v in value if v]
    return []


class RecipeRepository(BaseRepository[Recipe]):
    """Repository für Recipe-Tabelle."""

    def __init__(self, session: AsyncSession):
        super().__init__(session, Recipe)

    async def get_with_ingredients(self, recipe_id: object) -> Optional[Recipe]:
        """Lädt ein Rezept inklusive aller Zutaten (eager loaded)."""
        stmt = (
            select(Recipe)
            .where(Recipe.id == recipe_id)
            .options(
                selectinload(Recipe.ingredients).selectinload(RecipeIngredient.ingredient)
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_household(self, household_id: object) -> list[Recipe]:
        """Listet alle Rezepte eines Households."""
        return await self.get_all(self.model_class.household_id == household_id)

    async def list_filtered(
        self,
        household_ids: list,
        planned_only: bool = False,
        search: Optional[str] = None,
        difficulty: Optional[str] = None,
        max_time: Optional[int] = None,
        tag: Optional[str] = None,
        q: Optional[str] = None,
        tags: Optional[list[str]] = None,
        without_allergens: Optional[list[str]] = None,
    ) -> list[Recipe]:
        """Rezeptliste mit optionalen Filtern (GET /recipes).

        planned_only=True liefert nur Rezepte, die in MealSlots der Pläne
        der angegebenen Haushalte vorkommen (DISTINCT recipe_id).

        SPR-046: `q` ist eine Token-Suche ueber Titel UND Zutatennamen
        (alle Woerter muessen vorkommen, Umlaute ae/oe/ue normalisiert).
        `tags` ist mehrfach und verlangt ALLE Tags; `without_allergens`
        schliesst Rezepte mit einem dieser kanonischen Allergene aus.
        Alle Filter sind UND-verknuepft.
        """
        stmt = select(Recipe)
        if planned_only:
            if not household_ids:
                return []
            planned_ids = (
                select(MealSlot.recipe_id)
                .join(WeeklyPlan, MealSlot.weekly_plan_id == WeeklyPlan.id)
                .join(MonthlyPlan, WeeklyPlan.monthly_plan_id == MonthlyPlan.id)
                .where(MonthlyPlan.household_id.in_(household_ids))
                .distinct()
            )
            stmt = stmt.where(Recipe.id.in_(planned_ids))
        if search:
            pattern = f"%{search.strip()}%"
            stmt = stmt.where(or_(
                Recipe.title.ilike(pattern),
                Recipe.description.ilike(pattern),
            ))
        if difficulty:
            stmt = stmt.where(Recipe.difficulty == difficulty)
        if max_time is not None:
            total_time = func.coalesce(Recipe.prep_time_minutes, 0) + func.coalesce(
                Recipe.cook_time_minutes, 0
            )
            stmt = stmt.where(total_time <= max_time)
        # Einzel-Tag (Alt-Parameter `tag`) und Mehrfach-Tags schliessen sich
        # nicht aus: beide muessen erfuellt sein.
        tag_list = [t for t in [tag, *_als_liste(tags)] if t]
        for t in tag_list:
            # REZ-023: „vegetarisch" muss auch vegane Rezepte treffen — vegan
            # ist eine Teilmenge davon. Vorher blieb der Filter leer, obwohl
            # Rezepte als vegan markiert waren.
            if str(t).strip().lower() in ("vegetarisch", "vegan"):
                stmt = stmt.where(Recipe.tags.overlap(["vegetarisch", "vegan"]))
            else:
                stmt = stmt.where(Recipe.tags.contains([t]))
        for roh in _als_liste(without_allergens):
            a = allergen_kanonisch(roh)
            if not a:
                continue
            # NULL-Arrays zaehlen als "enthaelt nichts".
            stmt = stmt.where(or_(
                Recipe.allergens.is_(None),
                ~Recipe.allergens.contains([a]),
            ))
        if isinstance(q, str) and q.strip():
            tokens = _suche_tokens(q)
            for token in tokens:
                pattern = f"%{token}%"
                zutaten_treffer = (
                    select(RecipeIngredient.id)
                    .join(Ingredient, RecipeIngredient.ingredient_id == Ingredient.id)
                    .where(
                        RecipeIngredient.recipe_id == Recipe.id,
                        _normalisiert_sql(Ingredient.name).ilike(pattern),
                    )
                    .exists()
                )
                stmt = stmt.where(and_(
                    or_(
                        _normalisiert_sql(Recipe.title).ilike(pattern),
                        zutaten_treffer,
                    )
                ))
        stmt = stmt.order_by(Recipe.title)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def search_by_allergens(
        self, household_id: object, allergen_names: list[str]
    ) -> list[Recipe]:
        """Findet Rezepte, die KEINE der genannten Allergene enthalten.

        Hinweis: Vereinfachte Version – prüft über die verknüpften Zutaten
        (Allergen-Mapping müsste in einer späteren Iteration über
        Ingredient.allergen_flag o. Ä. laufen).
        """
        # Aktuell: Alle Rezepte des Households (Filter-Logik kommt später)
        return await self.get_by_household(household_id)

    async def get_public(self) -> list[Recipe]:
        """Listet alle öffentlichen Rezepte."""
        return await self.get_all(self.model_class.is_public.is_(True))