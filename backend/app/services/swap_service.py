"""Swap-Service: Rezept in einem MealSlot tauschen.

Task 32 – Rezept-SWAP.

Regeln:
- Owner-Check via ownership.py (IDOR-Schutz).
- Ernährungsprofil (diet_type) + Allergien aller Haushaltsmitglieder
  werden über die bestehende Filterlogik aus plan_generator.py geprüft.
- Niemals dasselbe Rezept zurückgeben, das bereits im Slot ist.
- Bevorzugt Rezepte, die im aktuellen Plan noch nicht vorkommen.
- Kein passendes Rezept → HTTP 409 (kein stiller Fallback).
- Einkaufsliste: Die betroffene Wochen-Einkaufsliste wird inkrementell
  aktualisiert (SPR-035): betroffene Mengen ändern sich, neue Artikel
  kommen dazu, wegfallende verschwinden – Häkchen unbetroffener Artikel
  bleiben stehen. Aggregation über denselben Service wie die initiale
  Listenerstellung (SPR-036).
"""
import hashlib
import logging
from typing import Optional
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

logger = logging.getLogger("sprossa.swap")

from app.core.ownership import require_plan_owner
from app.models.database import (
    MealSlot,
    Recipe,
    RecipeIngredient,
    WeeklyPlan,
    SwapHistory,
)
from app.repositories.household import HouseholdRepository
from app.repositories.member import MemberRepository
from app.repositories.plan import (
    MealSlotRepository,
    MonthlyPlanRepository,
    WeeklyPlanRepository,
)
from app.services.grocery_engine import (
    iso_year_week,
    sync_grocery_list_for_week,
)
from app.services.plan_generator import (
    _build_ingredient_index,
    _filter_by_allergens,
    _filter_by_diet,
    _filter_by_dislikes,
    _parse_dislikes,
    calculate_total_portions,
)


# ── SPR-033/034: Swap-Semantik ────────────────────────────────────────────
_COOK_ONCE_TAG = "cook_once"

# ── SPR-014: Saison-Fenster für Alternativen ──────────────────────────────
# Der Planmonat bestimmt, welche Saison-Tags als Vorschlag erlaubt sind.
# Wintersaison = Herbst + Winter + ganzjährig (Spargel im Dezember war das
# Symptom). Die Vormonate bleiben als Übergang erlaubt.
_SEASON_TAGS = {"frühling", "fruehling", "sommer", "herbst", "winter", "saisonal"}
_SEASON_ALLOWED_BY_MONTH: dict[int, set[str]] = {
    1: {"winter", "herbst"},
    2: {"winter", "herbst"},
    3: {"frühling", "winter"},
    4: {"frühling", "winter"},
    5: {"frühling"},
    6: {"sommer", "frühling"},
    7: {"sommer", "frühling"},
    8: {"sommer", "frühling"},
    9: {"herbst", "sommer"},
    10: {"herbst", "sommer"},
    11: {"herbst", "winter"},
    12: {"winter", "herbst"},
}


def _is_cook_once_recipe(recipe: Recipe) -> bool:
    """Cook-once-Eignung: Tag ODER Flag.

    Der Generator setzt beides, im Bestand tragen 10 Rezepte nur das Flag.
    Nur den Tag zu prüfen liess diese als 'nicht cook-once' durchrutschen.
    """
    tags = {t.lower().strip() for t in (getattr(recipe, "tags", None) or [])}
    return bool(getattr(recipe, "cook_once_eat_twice", False)) or _COOK_ONCE_TAG in tags


def _season_ok(recipe: Recipe, month: int) -> bool:
    """True, wenn das Rezept im Zielmonat saisonal vertretbar ist.

    Kein Saison-Tag oder nur 'saisonal' -> ganzjährig erlaubt.
    """
    tags = {t.lower().strip() for t in (getattr(recipe, "tags", None) or [])}
    season_tags = tags & _SEASON_TAGS
    explicit = season_tags - {"saisonal"}
    if not explicit:
        return True
    allowed = _SEASON_ALLOWED_BY_MONTH.get(month, set())
    normalized = {"frühling" if t == "fruehling" else t for t in explicit}
    return bool(normalized & allowed)


def _time_budget_minutes(target_minutes: Optional[int]) -> Optional[int]:
    """Obergrenze 'bis X Min': +20 %, mindestens +10 Minuten."""
    if target_minutes is None or target_minutes <= 0:
        return None
    return max(int(round(target_minutes * 1.2)), target_minutes + 10)


def _slot_variation_key(slot_id: UUID, recipe_id: UUID) -> str:
    """Deterministischer, slot-abhängiger Sortierschlüssel (SPR-014).

    Zwei Tage mit gleichem Zeitfenster sollen nicht dieselbe Liste sehen.
    """
    return hashlib.md5(f"{slot_id}:{recipe_id}".encode()).hexdigest()



def _household_multiplier(recipe: Recipe, household_portions: float) -> float:
    """Normaler Portionsfaktor: Haushaltsportionen / Rezeptbasis."""
    base = float(getattr(recipe, "servings", None) or 4)
    if base <= 0:
        base = 4.0
    return round(max(household_portions, 0.1) / base, 3)


def _is_cook_once_slot(
    slot: MealSlot,
    new_recipe: Recipe,
    old_recipe_id: UUID,
    all_recipes: list[Recipe],
) -> bool:
    """War der getauschte Slot ein Cook-once-Tag (also Quelle eines Reste-Slots)?

    Kriterium ist das ALTE Rezept: nur wenn es cook_once-tauglich ist, gibt es
    einen abhaengigen Reste-Tag. Ein bereits als Reste markierter Slot ist
    selbst nie die Quelle (SPR-034-Fall).
    """
    if getattr(slot, "is_repeat", False):
        return False
    old = next((r for r in all_recipes if r.id == old_recipe_id), None)
    if old is None:
        return False
    return _is_cook_once_recipe(old)


async def _sync_dependent_repeat_slots(
    db: AsyncSession,
    *,
    slot: MealSlot,
    old_recipe_id: UUID,
    new_recipe: Recipe,
    household_portions: float,
    replacement_pool: Optional[list[Recipe]] = None,
    used_recipe_ids: Optional[set[UUID]] = None,
) -> None:
    """Zieht die Reste-Slots eines getauschten Cook-once-Tags mit (SPR-033/043).

    Verknuepfung ist implizit: gleicher Monatsplan, is_repeat=True und
    recipe_id == altes Quellrezept. Ergebnis haengt an der Eignung des neuen
    Gerichts:
    - cook_once-tauglich  -> Reste-Tag bleibt Reste-Tag, zeigt aber das neue
      Gericht (Multiplikator 2x Haushalt, wie im Generator).
    - sonst (SPR-043)     -> der Folgetag darf NICHT dasselbe Gericht als
      eigenstaendige Mahlzeit zeigen. Er bekommt ein unabhaengiges Gericht aus
      dem gefilterten Pool. Ist keins frei, bleibt er als "Reste von gestern"
      markiert (is_repeat=True) mit verdoppelter Menge.
    """
    weekly = slot.weekly_plan_id
    # NUT-021: Nur der Reste-Tag DIREKT nach diesem Kochtag gehoert zu ihm.
    # Vorher wurde ueber das Rezept gesucht — standen zwei Kochtag-Paare mit
    # demselben Gericht in einer Woche (18./19. und 20./21.), aenderte ein
    # Tausch am 20. auch den Reste-Tag vom 18. Er zeigte danach ein Gericht
    # im Plan, das erst zwei Tage spaeter gekocht wird.
    from datetime import timedelta as _timedelta

    stmt = (
        select(MealSlot)
        .join(WeeklyPlan, MealSlot.weekly_plan_id == WeeklyPlan.id)
        .where(
            MealSlot.weekly_plan_id == weekly,
            MealSlot.is_repeat.is_(True),
            MealSlot.recipe_id == old_recipe_id,
            MealSlot.id != slot.id,
        )
    )
    # Nur die Reste-Tage NACH diesem Kochtag, und davon nur die des
    # naechstgelegenen Datums (der Generator darf einen Reste-Tag auf den
    # naechsten freien Tag schieben).
    alle = list((await db.execute(stmt)).scalars().all())
    if slot.date is None:
        # Slots ohne Datum (Tests, Skelett-Generierung): nur das Rezept
        # verbindet sie, dann bleibt es beim bisherigen Verhalten.
        dependents = alle
    else:
        kandidaten = [
            d for d in alle if d.date is not None and d.date > slot.date
        ]
        dependents = (
            [d for d in kandidaten if d.date == min(d.date for d in kandidaten)]
            if kandidaten
            else []
        )
    if not dependents:
        return

    new_is_cook_once = _is_cook_once_recipe(new_recipe)
    base = _household_multiplier(new_recipe, household_portions)

    pool = replacement_pool or []
    used = set(used_recipe_ids or set())
    used.add(new_recipe.id)
    replacement = next((r for r in pool if r.id not in used), None)

    for dep in dependents:
        if new_is_cook_once:
            dep.recipe_id = new_recipe.id
            dep.is_repeat = True
            dep.servings_multiplier = round(base * 2, 3)
        elif replacement is not None:
            # SPR-043: unabhaengiges Gericht statt Dublette des Kochtags.
            dep.recipe_id = replacement.id
            dep.is_repeat = False
            dep.servings_multiplier = _household_multiplier(
                replacement, household_portions
            )
        else:
            # Kein freies Gericht: ausdruecklich als Reste kennzeichnen und
            # die doppelte Menge setzen (AK erlaubt diese Variante).
            dep.recipe_id = new_recipe.id
            dep.is_repeat = True
            dep.servings_multiplier = round(base * 2, 3)
    await db.flush()


def _slot_payload(slot: MealSlot, recipe: Recipe) -> dict:
    """Baut die API-Response für einen getauschten Slot."""
    return {
        "id": slot.id,
        "recipe": {
            "id": recipe.id,
            "title": recipe.title,
            "description": recipe.description,
            "servings": recipe.servings,
            "prep_time_minutes": recipe.prep_time_minutes,
            "cook_time_minutes": recipe.cook_time_minutes,
            "difficulty": recipe.difficulty,
            "tags": recipe.tags or [],
        },
        "day": slot.day_of_week,
        "meal_type": slot.meal_type,
        "portions": slot.servings_multiplier,
    }


async def _load_all_recipes_with_ingredients(db: AsyncSession) -> list[Recipe]:
    """Alle Rezepte, die als Ersatz in Frage kommen.

    Beilagen ('side': Dip, Salat, Rotkohl) sind ausgeschlossen - sonst koennte
    man sich per Tausch ein Rotkohl-Abendessen in den Plan holen.
    """
    stmt = (
        select(Recipe)
        .where(Recipe.recipe_role == "main")
        .options(
            selectinload(Recipe.ingredients).selectinload(RecipeIngredient.ingredient)
        )
    )
    result = await db.execute(stmt)
    # REZ-020: Rezepte ohne Zutaten oder ohne Zubereitung sind keine
    # Tauschvorschlaege — sonst landet ein leerer Entwurf im Plan.
    alle = list(result.scalars().all())
    brauchbar = [
        r for r in alle
        if (r.ingredients or []) and (r.instructions or "").strip()
    ]
    # Wie im Generator: der Filter darf den Pool nicht leer laufen lassen
    # (Haushalte mit ausschliesslich unvollstaendigen Rezepten).
    return brauchbar or alle


def _minutes(recipe: object) -> int:
    return int(getattr(recipe, "prep_time_minutes", 0) or 0) + int(
        getattr(recipe, "cook_time_minutes", 0) or 0
    )


async def suggest_slot_alternatives(
    db: AsyncSession,
    user_id: str,
    plan_id: UUID,
    slot_id: UUID,
    limit: int = 6,
) -> list[dict]:
    """SPR-014: Bis zu `limit` Alternativen fuer einen Slot.

    Filter (wie beim Tausch, plus Saison/Zeit/Abneigungen):
    - Ernaehrungsprofil + Allergien des Haushalts
    - Saison-Tags passend zum Planmonat (Winter = herbst/winter + ganzjaehrig)
    - Zeitbudget "bis X Min" (+20 % um die Originaldauer statt exakt gleich)
    - Abneigungen (weiche Praeferenz, wie im Generator)
    - Rezepte, die im selben Monatsplan schon vorkommen, fliegen raus
    - deterministisch slot-abhaengige Reihenfolge, damit zwei Tage nicht
      dieselbe Liste sehen.
    """
    plan_repo = MonthlyPlanRepository(db)
    plan = await plan_repo.get(plan_id)
    await require_plan_owner(db, user_id, plan)
    assert plan is not None

    slot_repo = MealSlotRepository(db)
    slot = await slot_repo.get(slot_id)
    if not slot:
        raise HTTPException(status_code=404, detail="Slot nicht gefunden.")

    household_repo = HouseholdRepository(db)
    household = await household_repo.get(plan.household_id)
    dietary_profile = (household.dietary_profile or {}) if household else {}

    member_repo = MemberRepository(db)
    members = await member_repo.get_active_by_household(plan.household_id)
    member_allergies: list[str] = []
    member_dislikes: set[str] = set()
    for m in members:
        member_allergies.extend(m.allergies or [])
        for d in (m.dislikes or []):
            member_dislikes.add(str(d))
    member_allergies = sorted({a.strip().lower() for a in member_allergies if a})

    all_recipes = await _load_all_recipes_with_ingredients(db)
    filtered = _filter_by_diet(all_recipes, dietary_profile)
    if member_allergies and filtered:
        ing_id_to_name, recipe_ing_ids, ing_id_to_cat = _build_ingredient_index(filtered)
        filtered = _filter_by_allergens(
            filtered, member_allergies, ing_id_to_name, ing_id_to_cat, recipe_ing_ids
        )

    # Abneigungen: Profil + Mitglieder, weiche Regel (wie im Generator).
    disliked = _parse_dislikes(dietary_profile) | {
        d.strip().lower() for d in member_dislikes if d and d.strip()
    }
    if disliked and filtered:
        ing_id_to_name, recipe_ing_ids, _cat = _build_ingredient_index(filtered)
        filtered = _filter_by_dislikes(
            filtered, disliked, ing_id_to_name, recipe_ing_ids
        )

    # Saison: Planmonat ist massgeblich, nicht der Tag des Slots.
    filtered = [r for r in filtered if _season_ok(r, plan.month)]

    plan_full = await plan_repo.get_with_weekly(plan_id)
    im_plan: set[UUID] = set()
    for wp in (plan_full.weekly_plans or []) if plan_full else []:
        for s in (wp.meal_slots or []):
            im_plan.add(s.recipe_id)

    aktuell = next((r for r in all_recipes if r.id == slot.recipe_id), None)
    ziel_minuten = _minutes(aktuell) if aktuell else None
    budget = _time_budget_minutes(ziel_minuten)

    kandidaten = [
        r for r in filtered
        if r.id != slot.recipe_id and r.id not in im_plan
    ]

    # Zeitfenster: bevorzugt "bis Budget"; der Rest dient als Fallback, damit
    # ein enger Monatsplan nicht leer laeuft.
    if budget is not None and ziel_minuten is not None:
        in_budget = [r for r in kandidaten if 0 < _minutes(r) <= budget]
        out_budget = sorted(
            [r for r in kandidaten if r not in in_budget],
            key=lambda r: abs(_minutes(r) - ziel_minuten),
        )
    else:
        in_budget = list(kandidaten)
        out_budget = []

    # Deterministisch pro Slot: gleiche Zeitnaehe wird slot-spezifisch
    # aufgeloest, damit zwei Tage unterschiedliche Vorschlaege bekommen.
    # 15-Minuten-Buckets halten die Zeitnaehe grob zusammen.
    if ziel_minuten is not None:
        in_budget.sort(key=lambda r: (
            abs(_minutes(r) - ziel_minuten) // 15,
            _slot_variation_key(slot_id, r.id),
        ))
    else:
        in_budget.sort(key=lambda r: _slot_variation_key(slot_id, r.id))

    # NUT-007: Die Nährwert-Vorliebe muss auch hier wirken — sonst bekamen
    # „kräftig/viel" und „leicht/wenig" exakt dieselben fünf Vorschläge,
    # darunter eines mit 822 und eines mit 71 kcal. Gewichtung wie im
    # Generator: Rang sortiert, Zeitnähe bleibt der erste Filter.
    from app.models.database import RecipeNutrition
    from app.services.plan_generator import vorliebe_rang_map

    nrows = (
        await db.execute(
            select(
                RecipeNutrition.recipe_id,
                RecipeNutrition.kcal_per_serving,
                RecipeNutrition.protein_per_serving,
                RecipeNutrition.coverage,
            )
        )
    ).all()
    nutrition_map = {
        rid: {"kcal_per_serving": kcal, "protein_per_serving": prot, "coverage": cov}
        for rid, kcal, prot, cov in nrows
    }
    prefs = (dietary_profile or {}).get("nutrition_prefs") or {}
    rang = vorliebe_rang_map(kandidaten, nutrition_map, prefs) or {}

    stopfe = lambda r: (nutrition_map.get(r.id) or {})

    def _sortierschluessel(r) -> tuple:
        zeit = (
            abs(_minutes(r) - ziel_minuten) // 15 if ziel_minuten is not None else 0
        )
        return (zeit, -float(rang.get(r.id, 0.5)), _slot_variation_key(slot_id, r.id))

    in_budget.sort(key=_sortierschluessel)
    out_budget.sort(key=_sortierschluessel)
    ranked = in_budget + out_budget

    try:
        limit = max(1, min(int(limit), 20))
    except (TypeError, ValueError):
        limit = 6

    return [
        {
            "recipe_id": str(r.id),
            "title": r.title,
            "minutes": _minutes(r),
            "image_url": getattr(r, "image_url", None),
            "cook_once": _is_cook_once_recipe(r),
            # NUT-007: Wer tauscht, will sehen, wogegen er tauscht.
            "kcal_per_serving": stopfe(r).get("kcal_per_serving"),
            "protein_per_serving": stopfe(r).get("protein_per_serving"),
            "coverage": stopfe(r).get("coverage"),
        }
        for r in ranked[:limit]
    ]


async def _wochen_slots(db: AsyncSession, weekly_plan_id: UUID) -> list[MealSlot]:
    """Alle Slots einer Woche, nach Wochentag sortiert."""
    rows = (
        await db.execute(
            select(MealSlot)
            .where(MealSlot.weekly_plan_id == weekly_plan_id)
            .order_by(MealSlot.day_of_week)
        )
    ).scalars().all()
    return list(rows)


def _slot_snapshot(slots: list[MealSlot]) -> list[dict]:
    """Zustand der Slots fuer ein exaktes Undo (BUG-11)."""
    return [
        {
            "slot_id": str(s.id),
            "recipe_id": str(s.recipe_id),
            "is_repeat": bool(s.is_repeat),
            "servings_multiplier": float(s.servings_multiplier or 1.0),
        }
        for s in slots
    ]


def _normalisiere_paar(
    slots: list[MealSlot],
    day: int,
    *,
    war_restetag: bool,
) -> None:
    """Bringt Kochtag/Reste-Paar nach einem Tausch wieder in Ordnung.

    Nutzerbefund 23.12. (BUG-7/BUG-9):
    - Ein Tausch am Kochtag liess den Restetag bestehen, setzte die Menge aber
      auf einfach - es wurde zu wenig gekocht und eingekauft.
    - Ein Tausch am Restetag liess den Kochtag auf der doppelten Menge stehen,
      obwohl niemand die Reste isst.

    Gerechnet wird bewusst mit dem vorhandenen Faktor des Slots, nicht mit
    `_household_multiplier`: so bleiben Plaene unangetastet, deren Portionen
    sich seit der Generierung geaendert haben, und Nachbartage werden nur
    angefasst, wenn ihr Paar sich wirklich aendert.
    """
    by_day = {s.day_of_week: s for s in slots}
    slot = by_day.get(day)
    if slot is None:
        return

    if war_restetag:
        # Der getauschte Tag isst keine Reste mehr: der Kochtag am Vortag
        # kocht wieder die einfache Menge (er war fuer das Paar verdoppelt).
        vor = by_day.get(day - 1)
        if vor is not None and not vor.is_repeat and (vor.servings_multiplier or 0) > 0:
            vor.servings_multiplier = round(vor.servings_multiplier / 2, 3)
        return

    nach = by_day.get(day + 1)
    if nach is None:
        return
    if nach.is_repeat and nach.recipe_id == slot.recipe_id:
        # Paar steht: Kochtag und Restetag tragen die doppelte Menge.
        slot.servings_multiplier = round((slot.servings_multiplier or 1.0) * 2, 3)
        nach.servings_multiplier = slot.servings_multiplier
    elif nach.is_repeat:
        # Folgetag zeigt noch das alte Gericht als "Reste" - das gibt es nicht
        # mehr, also steht der Tag fuer sich.
        nach.is_repeat = False


async def undo_swap(
    db: AsyncSession,
    user_id: str,
    plan_id: UUID,
    swap_id: UUID,
) -> dict:
    """Macht einen Tausch exakt rueckgaengig (BUG-11, BUG-7, BUG-9).

    Stellt die in `before_state` gesicherten Slots wieder her - Rezept,
    is_repeat und Portionsfaktor. Damit kommt auch ein Kochtag/Reste-Paar
    zurueck, das der Tausch auseinandergerissen hat, und das Original steht
    nach einem Reload wieder im Plan.
    """
    plan_repo = MonthlyPlanRepository(db)
    plan = await plan_repo.get(plan_id)
    await require_plan_owner(db, user_id, plan)
    assert plan is not None

    eintrag = await db.get(SwapHistory, swap_id)
    if eintrag is None or eintrag.plan_id != plan_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Tausch nicht gefunden.",
        )
    if not eintrag.before_state:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Für diesen Tausch ist kein Originalzustand gesichert "
                "(Eintrag aus der Zeit vor dem 23.12.)."
            ),
        )

    slot_repo = MealSlotRepository(db)
    weekly_id: Optional[UUID] = None
    for eintrag_slot in eintrag.before_state:
        slot = await slot_repo.get(UUID(str(eintrag_slot["slot_id"])))
        if slot is None:
            continue
        slot.recipe_id = UUID(str(eintrag_slot["recipe_id"]))
        slot.is_repeat = bool(eintrag_slot.get("is_repeat"))
        slot.servings_multiplier = float(eintrag_slot.get("servings_multiplier") or 1.0)
        weekly_id = slot.weekly_plan_id
    await db.flush()

    # Der Tausch ist zurueckgenommen - der Verlaufseintrag hat sich erledigt.
    # Sonst stuende „Zuletzt getauscht" weiter am Slot (OPT-14).
    await db.delete(eintrag)
    await db.flush()

    if weekly_id is not None:
        weekly_repo = WeeklyPlanRepository(db)
        weekly = await weekly_repo.get(weekly_id)
        weekly_full = await weekly_repo.get_with_slots(weekly_id) if weekly else None
        if weekly_full:
            _iso_year, iso_week = iso_year_week(weekly.start_date)
            await sync_grocery_list_for_week(
                weekly_full, db,
                household_id=plan.household_id,
                monthly_plan_id=plan_id,
                week_number=iso_week if iso_week is not None else weekly.week_number,
            )

    await db.flush()
    return {"plan_id": str(plan_id), "undone": str(swap_id)}


async def swap_slot_recipe(
    db: AsyncSession,
    user_id: str,
    plan_id: UUID,
    slot_id: UUID,
    requested_recipe_id: Optional[UUID] = None,
) -> dict:
    """Tauscht das Rezept eines MealSlots und liefert den aktualisierten Slot.

    Raises:
        HTTPException 404: Plan/Slot/Rezept nicht gefunden.
        HTTPException 403: Plan gehört nicht zum Haushalt des Users (IDOR).
        HTTPException 409: Kein passendes Rezept bzw. gewähltes Rezept
                           verletzt Diet-/Allergen-Constraints.
    """
    # ── 1. Owner-Check (IDOR) ────────────────────────────────────────────
    plan_repo = MonthlyPlanRepository(db)
    plan = await plan_repo.get(plan_id)
    await require_plan_owner(db, user_id, plan)
    assert plan is not None  # require_plan_owner raises 404 when None

    # ── 2. Slot laden + Zugehörigkeit prüfen ─────────────────────────────
    slot_repo = MealSlotRepository(db)
    slot = await slot_repo.get(slot_id)
    if not slot:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Slot nicht gefunden.",
        )

    weekly_repo = WeeklyPlanRepository(db)
    weekly = await weekly_repo.get(slot.weekly_plan_id)
    if not weekly or weekly.monthly_plan_id != plan_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Slot gehört nicht zu diesem Plan.",
        )

    # ── 3. Constraints ermitteln (Diet + Allergien) ──────────────────────
    household_repo = HouseholdRepository(db)
    household = await household_repo.get(plan.household_id)
    dietary_profile = (household.dietary_profile or {}) if household else {}

    member_repo = MemberRepository(db)
    members = await member_repo.get_active_by_household(plan.household_id)
    member_allergies: list[str] = []
    for m in members:
        member_allergies.extend(m.allergies or [])
    # Deduplizieren + normalisieren (wie in plan_generator.py)
    member_allergies = sorted({a.strip().lower() for a in member_allergies if a})

    # SPR-034: Haushaltsportionen – Bezugsgroesse fuer den "normalen"
    # Multiplikator eines frisch gekochten Gerichts.
    household_portions = calculate_total_portions([
        {
            "member_id": m.id,
            "age": m.age,
            "weight_kg": m.weight_kg,
            "allergies": m.allergies or [],
            "dietary_goals": m.dietary_goals or {},
        }
        for m in members if m.is_active
    ])

    # ── 4. Alle Rezepte laden und filtern (bestehende Logik) ─────────────
    all_recipes = await _load_all_recipes_with_ingredients(db)
    if not all_recipes:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Keine Rezepte vorhanden. Bitte zuerst Rezepte anlegen.",
        )

    filtered = _filter_by_diet(all_recipes, dietary_profile)

    if member_allergies and filtered:
        ing_id_to_name, recipe_ing_ids, ing_id_to_cat = _build_ingredient_index(filtered)
        filtered = _filter_by_allergens(
            filtered, member_allergies,
            ing_id_to_name, ing_id_to_cat, recipe_ing_ids,
        )

    if not filtered:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Kein passendes Rezept für die Ernährungsweise und Allergien "
                "des Haushalts gefunden. Bitte passe das Profil oder die "
                "Allergien an."
            ),
        )

    # ── 5. Rezepte im aktuellen Plan ermitteln ──────────────────────────
    plan_full = await plan_repo.get_with_weekly(plan_id)
    recipes_in_plan: set[UUID] = set()
    for wp in (plan_full.weekly_plans or []) if plan_full else []:
        for s in (wp.meal_slots or []):
            recipes_in_plan.add(s.recipe_id)

    current_recipe_id = slot.recipe_id

    # Kandidaten: gefiltert, nicht im Plan, nicht das aktuelle Rezept
    candidates = [
        r for r in filtered
        if r.id not in recipes_in_plan and r.id != current_recipe_id
    ]
    # Fallback: gefiltert, nicht das aktuelle Rezept (Wiederholung erlaubt)
    if not candidates:
        candidates = [r for r in filtered if r.id != current_recipe_id]

    # ── 6. Rezept auswählen ─────────────────────────────────────────────
    if requested_recipe_id is not None:
        if requested_recipe_id == current_recipe_id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Das gewählte Rezept ist bereits im Slot.",
            )

        requested = next((r for r in all_recipes if r.id == requested_recipe_id), None)
        if requested is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Rezept nicht gefunden.",
            )

        if requested.id not in {r.id for r in filtered}:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Das gewählte Rezept erfüllt die Ernährungsweise oder "
                    "Allergie-Anforderungen des Haushalts nicht."
                ),
            )
        selected = requested
    else:
        if not candidates:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Kein passendes alternatives Rezept gefunden. "
                    "Bitte passe die Filter an oder lege neue Rezepte an."
                ),
            )
        # Bevorzugt: erster Kandidat, der nicht im Plan vorkommt
        selected = candidates[0]

    # ── 7. Slot aktualisieren ───────────────────────────────────────────
    # SPR-034: Ein getauschter Slot ist ein NEUES Gericht – es ist weder ein
    # Reste-Tag (is_repeat muss weg, sonst bleibt das 🔐-Icon und die Zutaten
    # werden von der Einkaufsliste uebersprungen) noch behaelt es den
    # Cook-once-Multiplikator (sonst "6,7 Portionen" fuer ein frisch gekochtes
    # Gericht). Portionen = Haushaltsfaktor des neuen Rezepts.
    old_recipe_id = slot.recipe_id
    war_restetag = bool(getattr(slot, "is_repeat", False))
    was_cook_once = _is_cook_once_slot(slot, selected, old_recipe_id, all_recipes)

    # BUG-11: Zustand der betroffenen Slots sichern, BEVOR etwas geaendert wird.
    # Betroffen sind der Slot selbst und seine Paar-Nachbarn (Kochtag/Reste),
    # weil ein Tausch die Mengen beider Tage aendert. Nur damit laesst sich der
    # Tausch spaeter exakt zuruecknehmen - auch nach einem Reload.
    try:
        wochen_vorher = await _wochen_slots(db, slot.weekly_plan_id)
        betroffen = [
            s for s in wochen_vorher
            if abs(s.day_of_week - slot.day_of_week) <= 1
        ]
        snapshot = _slot_snapshot(betroffen)
    except Exception as exc:
        logger.warning("Swap-Snapshot nicht erstellt: %s", exc)
        snapshot = None

    # SPR-050: Tausch persistieren (wer, wann, von -> nach). Scheitert nie am Swap.
    try:
        db.add(
            SwapHistory(
                plan_id=plan_id,
                slot_id=slot_id,
                from_recipe_id=old_recipe_id,
                to_recipe_id=selected.id,
                actor_id=UUID(str(user_id)) if user_id else None,
                before_state=snapshot,
            )
        )
    except Exception as exc:  # Protokoll ist Beiwerk, nicht Voraussetzung
        logger.warning("Swap-Verlauf nicht geschrieben: %s", exc)
    slot.recipe_id = selected.id
    slot.is_repeat = False
    slot.servings_multiplier = _household_multiplier(selected, household_portions)
    await db.flush()

    # SPR-033: War der getauschte Slot ein Cook-once-Tag, haengt ein Reste-Slot
    # an ihm. Die Verknuepfung ist implizit ueber (gleicher Plan, is_repeat,
    # gleiches Quellrezept) – ein eigenes repeat_of_slot_id gibt es im Modell
    # nicht. Ohne diesen Schritt zeigt der Reste-Tag weiter das alte Gericht,
    # das niemand mehr kocht, und seine Zutaten fehlen auf der Liste.
    if was_cook_once:
        await _sync_dependent_repeat_slots(
            db,
            slot=slot,
            old_recipe_id=old_recipe_id,
            new_recipe=selected,
            household_portions=household_portions,
            replacement_pool=filtered,
            used_recipe_ids=recipes_in_plan,
        )

    # BUG-7/BUG-9: Mengen des Paars neu bestimmen. Ein Kochtag mit Restetag
    # kocht doppelt (sonst fehlt das Essen fuer den zweiten Tag), ein Restetag
    # ohne Kochtag wird ein eigenes Gericht mit einfacher Menge (sonst wird
    # doppelt gekocht, ohne dass jemand die Reste isst).
    _normalisiere_paar(
        await _wochen_slots(db, slot.weekly_plan_id),
        slot.day_of_week,
        war_restetag=war_restetag,
    )
    await db.flush()

    # Task 74: Einkaufslisten tragen die ISO-Kalenderwoche, nicht den internen
    # Monatszähler (weekly.week_number, 1..5). Maßgeblich ist – genau wie im
    # Generator (plan_generator.py) – das Startdatum der Woche, damit Swap und
    # Neu-Generierung dieselbe KW erzeugen. Das Slot-Datum ist ungeeignet:
    # day_of_week zählt relativ zum Startdatum und kann in einer anderen
    # ISO-Woche landen (z. B. Woche ab Do 31.12.2026, Slot Tag 5 = Mo 04.01.2027).
    _iso_year, iso_week = iso_year_week(weekly.start_date)
    if iso_week is None:
        # Altbestand ohne Startdatum: einzige verfügbare Information.
        iso_week = weekly.week_number
    # Hinweis: weekly.week_number bleibt der interne Wochenzähler (1..5).

    # ── 8. Einkaufsliste der betroffenen Woche inkrementell aktualisieren
    # SPR-035: Vorher wurden Liste + Items der Woche gelöscht und neu erzeugt –
    # damit waren alle Häkchen weg. Jetzt läuft ein Diff: betroffene Mengen
    # werden angepasst, neue Artikel ergänzt, wegfallende entfernt; Häkchen
    # unbetroffener Artikel bleiben stehen (Aggregation über denselben
    # Service wie die initiale Listenerstellung, SPR-036).
    weekly_full = await weekly_repo.get_with_slots(weekly.id)
    if weekly_full:
        await sync_grocery_list_for_week(
            weekly_full, db,
            household_id=plan.household_id,
            monthly_plan_id=plan_id,
            week_number=iso_week,
        )

    # Kein commit hier: die Route bzw. die get_db-Dependency committet.
    # So bleibt die Funktion testbar (Rollback im Test-Fixture).
    await db.flush()
    await db.refresh(slot)

    return _slot_payload(slot, selected)
