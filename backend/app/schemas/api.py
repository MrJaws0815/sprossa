"""Pydantic-Schemas für die API (Request/Response)"""
from datetime import date, datetime
from datetime import date as DateType
from typing import Optional
from uuid import UUID
from pydantic import BaseModel, EmailStr, Field, model_validator
from enum import Enum


# -- Enums ------------------------------------------------------------------

class MealType(str, Enum):
    breakfast = "breakfast"
    lunch = "lunch"
    dinner = "dinner"
    snack = "snack"


class Difficulty(str, Enum):
    easy = "easy"
    medium = "medium"
    advanced = "advanced"


class PlanStatus(str, Enum):
    draft = "draft"
    active = "active"
    archived = "archived"


# -- User -------------------------------------------------------------------

class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    display_name: str = Field(min_length=1, max_length=100)


class UserOut(BaseModel):
    id: UUID
    email: str
    display_name: str
    is_active: bool
    created_at: datetime
    # SPR-047: Admin-Kennzeichnung serverseitig (Default für alle Bestandsnutzer: user)
    role: str = "user"
    is_admin: bool = False

    class Config:
        from_attributes = True


# -- Household --------------------------------------------------------------

class HouseholdCreate(BaseModel):
    name: str
    dietary_profile: Optional[dict] = {}
    # Art. 9 DSGVO: Einwilligung in die Verarbeitung von Gesundheitsdaten (Allergien).
    # Der Server setzt daraus einen Zeitstempel; das Flag selbst wird nicht gespeichert.
    health_data_consent: bool = False


class HouseholdOut(BaseModel):
    id: UUID
    name: str
    dietary_profile: Optional[dict] = {}
    health_data_consent_at: Optional[datetime] = None
    created_at: datetime

    class Config:
        from_attributes = True


# -- Member -----------------------------------------------------------------

class MemberCreate(BaseModel):
    name: str
    age: Optional[int] = Field(default=None, ge=0, le=120)
    weight_kg: Optional[float] = None
    allergies: Optional[list[str]] = []
    # F-07: Abneigungen sind weiche Praeferenzen (kein Ausschluss)
    dislikes: Optional[list[str]] = []
    dietary_goals: Optional[dict] = {}
    notes: Optional[str] = None
    is_active: bool = True


class MemberUpdate(BaseModel):
    """Teil-Update eines Mitglieds (u. a. Portions-Faktor).

    `dietary_goals` wird zusammengefuehrt, nicht ersetzt: so kann die App einen
    einzelnen Schluessel (z. B. portion_factor) setzen, ohne andere Angaben
    desselben Mitglieds zu loeschen.
    """

    name: Optional[str] = Field(default=None, max_length=100)
    age: Optional[int] = Field(default=None, ge=0, le=120)
    weight_kg: Optional[float] = None
    dislikes: Optional[list[str]] = None
    dietary_goals: Optional[dict] = None
    is_active: Optional[bool] = None


class MemberOut(BaseModel):
    id: UUID
    household_id: UUID
    name: str
    age: Optional[int] = None
    weight_kg: Optional[float] = None
    allergies: Optional[list[str]] = []
    dislikes: Optional[list[str]] = []
    dietary_goals: Optional[dict] = {}
    notes: Optional[str] = None
    is_active: bool

    class Config:
        from_attributes = True


# -- Ingredient -------------------------------------------------------------

class IngredientCreate(BaseModel):
    name: str
    # REZ-001: optional — der Wizard schickt nur den Namen. Ohne Kategorie
    # landete die Zutat vorher in einem 422 und war nicht anlegbar.
    category: str = "Sonstiges"
    unit_default: str = "Stück"
    storage: Optional[str] = None
    # REZ-021: Eigene Zutaten sind erst „geprueft", wenn der Haushalt die
    # Allergene bestaetigt. Ohne Angabe bleibt der Status bewusst offen.
    allergens: list[str] = []
    allergens_checked: bool = False
    note: Optional[str] = None


class IngredientOut(BaseModel):
    id: UUID
    name: str
    category: str
    unit_default: str
    storage: Optional[str] = None
    allergens: list[str] = []
    allergens_checked: bool = False
    note: Optional[str] = None

    class Config:
        from_attributes = True


# -- Recipe -----------------------------------------------------------------

class RecipeIngredientCreate(BaseModel):
    ingredient_id: UUID
    # REZ-024: negative Mengen kamen mit 200 durch („-3 g Kartoffeln").
    quantity: float = Field(gt=0, le=100000)
    unit: str
    is_optional: bool = False
    substitution_ingredient_id: Optional[UUID] = None
    substitution_note: Optional[str] = None


class RecipeStepIn(BaseModel):
    """REZ-018: strukturierter Schritt (optional statt Rohtext)."""

    text: str
    timer_minutes: Optional[int] = Field(None, ge=0, le=1440)


class RecipeCreate(BaseModel):
    title: str
    description: Optional[str] = None
    servings: int = Field(4, ge=1, le=50)
    # REZ-004: Zeiten wurden ungeprueft gespeichert (-5 und 99999 kamen durch).
    prep_time_minutes: Optional[int] = Field(None, ge=0, le=1440)
    cook_time_minutes: Optional[int] = Field(None, ge=0, le=1440)
    difficulty: str = "easy"
    instructions: Optional[str] = None
    # REZ-018: Wenn `steps` kommt, wird `instructions` daraus abgeleitet
    # (eine Zeile pro Schritt) — beide Felder bleiben konsistent.
    steps: Optional[list[RecipeStepIn]] = None
    kid_friendly_tip: Optional[str] = None
    cook_once_eat_twice: bool = False
    # REZ-006: Rolle wurde im Wizard angeboten, aber nie gesendet/gespeichert.
    role: str = "main"
    tags: Optional[list[str]] = []
    ingredients: list[RecipeIngredientCreate] = []


class RecipeUpdate(BaseModel):
    """REZ-003: Bearbeiten eines eigenen Rezepts (alle Felder optional)."""

    title: Optional[str] = None
    description: Optional[str] = None
    servings: Optional[int] = Field(None, ge=1, le=50)
    prep_time_minutes: Optional[int] = Field(None, ge=0, le=1440)
    cook_time_minutes: Optional[int] = Field(None, ge=0, le=1440)
    difficulty: Optional[str] = None
    instructions: Optional[str] = None
    steps: Optional[list[RecipeStepIn]] = None
    kid_friendly_tip: Optional[str] = None
    cook_once_eat_twice: Optional[bool] = None
    role: Optional[str] = None
    tags: Optional[list[str]] = None
    ingredients: Optional[list[RecipeIngredientCreate]] = None


class RecipeIngredientOut(BaseModel):
    id: UUID
    ingredient_id: UUID
    ingredient_name: Optional[str] = None
    # Frontend liest `name` / `category`; ingredient_name bleibt aus Kompatibilität.
    name: Optional[str] = None
    category: Optional[str] = None
    quantity: float
    unit: str
    is_optional: bool = False
    substitution_note: Optional[str] = None


class TagOut(BaseModel):
    slug: str
    label: str
    gruppe: str


class AllergenOut(BaseModel):
    slug: str
    label: str


class RecipeOut(BaseModel):
    id: UUID
    title: str
    description: Optional[str] = None
    image_url: Optional[str] = None
    servings: float
    prep_time_minutes: Optional[int] = None
    cook_time_minutes: Optional[int] = None
    difficulty: str
    instructions: Optional[str] = None
    kid_friendly_tip: Optional[str] = None
    cook_once_eat_twice: bool
    tags: list[str] = []
    # F-05/F-06: Anzeigenamen statt Roh-Slugs, Allergene getrennt
    tag_labels: list[str] = []
    # SPR-049: Kanonische Allergen-Slugs (Quelle: Recipe.allergens) und
    # Klartext-Labels. Immer beide Felder, leer statt null - das UI soll
    # nicht aus Tags raten muessen.
    allergens: list[str] = []
    allergen_labels: list[str] = []
    # REZ-021: false, wenn eine Zutat mit unbekannten Allergenen enthalten ist
    allergens_complete: bool = True
    # REZ-018: strukturierte Schritte [{index, text, timer_minutes}]
    steps: list[dict] = []
    ingredients: list[RecipeIngredientOut] = []
    # NUT-016: Naehrwerte je Portion, sofern belastbar (>= 80 % Abdeckung).
    # None heisst „nicht verfuegbar" — nicht 0.
    kcal_per_serving: Optional[float] = None
    protein_per_serving: Optional[float] = None
    nutrition_coverage: Optional[float] = None
    created_at: datetime
    # F4: Favorit dieses Haushalts (Lesezeichen, unabhaengig von der Bewertung)
    is_favorite: bool = False
    # REZ-017: Besitz/Sichtbarkeit, damit das UI Bearbeiten/Löschen und das
    # Badge „Eigenes Rezept" ohne Raten entscheiden kann.
    is_own: bool = False
    source: str = "catalog"
    role: str = "main"
    image_source: Optional[str] = None

    class Config:
        from_attributes = True


class NutritionBandOut(BaseModel):
    """Vergleichsband fuer die Wochenkarte — haushaltsweit gewaehlt."""

    kcal_min: float
    kcal_max: float
    label: str  # "wenig" | "mittel" | "viel"


class WeekNutritionOut(BaseModel):
    """F3: Naehrwerte der laufenden Woche, je Person und Tag."""

    persons: int = 1
    days: list[dict] = []          # [{"date": "2026-12-27", "kcal": 812.0, ...}]
    avg_kcal: Optional[float] = None
    avg_protein: Optional[float] = None
    avg_carbs: Optional[float] = None
    avg_fat: Optional[float] = None
    coverage: float = 0.0
    is_estimate: bool = True
    band: Optional[NutritionBandOut] = None
    planned_meals: int = 0
    # NUT-003: wie viele Mahlzeiten in die Zahlen eingeflossen sind
    evaluated_meals: int = 0


class RecipeNutritionOut(BaseModel):
    """F3: Naehrwerte je Portion, mit Abdeckung und Schaetzhinweis."""

    kcal_per_serving: Optional[float] = None
    protein_per_serving: Optional[float] = None
    carbs_per_serving: Optional[float] = None
    fat_per_serving: Optional[float] = None
    # 0..1 — Anteil der Zutatenmenge, der durch belegte Werte gedeckt ist.
    coverage: float = 0.0
    # True: die Anzeige nennt es "Schaetzung" und keine Scheingenauigkeit.
    is_estimate: bool = True


class RecipeDetailOut(RecipeOut):
    """SPR-049: Einzelrezept liefert Allergene explizit mit.

    Eigener Typ, damit die Detailroute beide Felder garantiert befuellt und
    Aenderungen an der Liste die Detailantwort nicht stillschweigend
    mitverschieben.
    """

    allergens: list[str] = []
    allergen_labels: list[str] = []
    # F3: None, wenn das Rezept noch nicht gerechnet wurde (Altbestand).
    nutrition: Optional[RecipeNutritionOut] = None


# -- Plans ------------------------------------------------------------------

class MealSlotCreate(BaseModel):
    day_of_week: int = Field(ge=1, le=7)
    meal_type: str
    recipe_id: UUID
    servings_multiplier: float = 1.0
    is_repeat: bool = False


class WeeklyPlanCreate(BaseModel):
    week_number: int = Field(ge=1, le=53)
    start_date: Optional[date] = None
    meal_slots: list[MealSlotCreate] = []


class MonthlyPlanCreate(BaseModel):
    month: int = Field(ge=1, le=12)
    year: int
    focus_tags: Optional[list[str]] = []
    # true = neu mischen. Ohne Flag ist die Generierung reproduzierbar
    # (gleicher Monat + gleiche Config => gleicher Plan, z. B. fuer Tests).
    reshuffle: bool = False
    # SPR-045: Tage bis einschließlich heute (bzw. bis zum Ende der laufenden
    # Woche) bleiben unangetastet; neu geplant wird erst ab morgen.
    only_from_tomorrow: bool = False
    # SPR-045: Manuell getauschte Slots bleiben nach der Neuplanung erhalten.
    keep_swaps: bool = False

    @model_validator(mode="after")
    def _validate_month_scope(self):
        """Nur aktueller oder naechster Monat ist planbar (Jahresueberlauf beachten)."""
        today = date.today()
        if today.month == 12:
            next_month, next_year = 1, today.year + 1
        else:
            next_month, next_year = today.month + 1, today.year
        allowed = {(today.year, today.month), (next_year, next_month)}
        if (self.year, self.month) not in allowed:
            raise ValueError(
                "Plaene koennen nur fuer den aktuellen oder naechsten Monat "
                "erstellt werden."
            )
        return self


class MonthlyPlanOut(BaseModel):
    id: UUID
    household_id: UUID
    month: int
    year: int
    month_name: str = ""  # deutscher Monatsname, z.B. "Oktober"
    weeks_count: int = 0
    recipe_count: int = 0  # distinct Rezepte im Plan
    status: str
    focus_tags: Optional[list[str]] = []
    generated_at: Optional[datetime] = None
    notes: Optional[str] = None
    total_portions: Optional[float] = None

    class Config:
        from_attributes = True


# -- WeeklyPlan / MealSlot --------------------------------------------------

class MealSlotOut(BaseModel):
    id: UUID
    day_of_week: int
    # S-01: konkretes Kalenderdatum (ISO). Frontend ordnet "Heute" darueber zu,
    # nicht mehr ueber den Wochentagsnamen. Achtung: Feldname `date` wuerde die
    # Annotation `Optional[date]` auf den Default (None) aufloesen - deshalb DateType.
    date: Optional[DateType] = None
    meal_type: str
    recipe_id: UUID
    recipe_title: Optional[str] = None
    recipe_servings: Optional[int] = None
    # NUT-016: Naehrwerte je Portion (None = nicht belastbar)
    kcal_per_serving: Optional[float] = None
    protein_per_serving: Optional[float] = None
    servings_multiplier: float
    is_repeat: bool
    # F1: 'planned' oder 'skipped' (heute wird selbst gekocht)
    status: str = "planned"
    skipped_at: Optional[datetime] = None
    # F4: Rezept ist Favorit dieses Haushalts (Stern direkt im Plan)
    is_favorite: bool = False

    class Config:
        from_attributes = True


class WeeklyPlanOut(BaseModel):
    id: UUID
    week_number: int
    start_date: Optional[date] = None
    cw: Optional[int] = None  # Kalenderwoche (ISO), vom Backend berechnet
    meal_slots: list[MealSlotOut] = []
    notes: Optional[str] = None

    class Config:
        from_attributes = True


# -- Household Update --------------------------------------------------------

class HouseholdUpdate(BaseModel):
    name: Optional[str] = None
    dietary_profile: Optional[dict] = None
    # Art. 9 DSGVO: Einwilligung in Gesundheitsdaten (Allergien). True setzt einmalig
    # den Zeitstempel; False widerruft (Zeitstempel bleibt als Nachweis erhalten).
    health_data_consent: Optional[bool] = None
    health_data_consent_revoked: Optional[bool] = None

    @model_validator(mode="after")
    def _validate_shopping_days(self):
        """Task 74/75: Mindestens ein Einkaufstag bei Nicht-Master-Liste.

        - `shopping_frequency` "nach_bedarf" (oder leer/fehlend) = Master-Liste:
          leere `shopping_days` sind erlaubt.
        - Sonst: Liste muss mindestens 1 Eintrag haben, Werte 1..7,
          keine Duplikate.
        """
        if self.dietary_profile is None:
            return self
        dp = self.dietary_profile
        shopping_days = dp.get("shopping_days")
        shopping_frequency = dp.get("shopping_frequency")

        # Master-Liste: keine Pflicht (konsistent mit plan_generator.py)
        is_master = shopping_frequency in (None, "", "nach_bedarf")

        if shopping_days is not None and not is_master:
            if not isinstance(shopping_days, list):
                raise ValueError("shopping_days muss eine Liste sein.")
            if len(shopping_days) < 1:
                raise ValueError("Mindestens ein Einkaufstag muss ausgewaehlt werden.")
            normalized = []
            for day in shopping_days:
                try:
                    d = int(day)
                except (TypeError, ValueError):
                    raise ValueError("Einkaufstage muessen zwischen 1 und 7 liegen.")
                if not (1 <= d <= 7):
                    raise ValueError("Einkaufstage muessen zwischen 1 und 7 liegen.")
                normalized.append(d)
            if len(normalized) != len(set(normalized)):
                raise ValueError("Einkaufstage duerfen nicht doppelt vorkommen.")
        return self


# -- Grocery ----------------------------------------------------------------

class GroceryItemOut(BaseModel):
    id: UUID
    ingredient_name: str
    category: str
    quantity_total: float
    unit: str
    is_checked: bool
    notes: Optional[str] = None
    # Task 81: Varianten-Info (z. B. "festkochend, mehligkochend") –
    # ingredient_name enthält bereits den zusammengesetzten Anzeigenamen.
    variants: Optional[list[str]] = None
    # U5: Grundvorrat (Salz, Pfeffer, Oel …) → eigene, eingeklappte Sektion
    # "Hast du wahrscheinlich da", ohne Mengenangabe.
    is_pantry: bool = False
    # AP-11: kaufbare Packung („2 × 250 g"), berechnet aus üblicher Packungsgröße.
    purchase_hint: Optional[str] = None


class GroceryListOut(BaseModel):
    id: UUID
    week_number: Optional[int] = None
    cw: Optional[int] = None  # ISO-Kalenderwoche (Alias zu week_number nach Task 61)
    # Task 75: ISO-Jahr zur KW. week_number allein ist über einen Jahreswechsel
    # nicht eindeutig (KW 1 kann zu 2026 oder 2027 gehören), deshalb braucht das
    # Frontend beides, um die "aktuelle" Liste zu treffen. NULL = unbekannt
    # (Altbestand ohne Wochen-Startdatum bzw. Monatsliste).
    iso_year: Optional[int] = None
    is_master_list: bool
    generated_at: datetime
    # F-08: Der Plan entsteht jetzt VOR der Marktwahl (Schritt 3 statt 4),
    # also ist supermarket beim ersten Generieren None. Ohne Optional warf
    # jede Liste einen 500 - die Einkaufsliste war komplett unbenutzbar.
    supermarket: Optional[str] = None
    # Task 85: Segment-Label (z. B. "Einkauf Mo bis Mi"). Kein DB-Feld;
    # wird aus shopping_days abgeleitet bzw. vom Generator mitgegeben.
    segment_label: Optional[str] = None
    # SPR-006: Einkaufstag, ab dem die Liste gilt (Sa 12.12. für 14.–20.12.).
    # Der jüngste Einkaufstag am oder vor der ersten Mahlzeit der Liste.
    shopping_date: Optional[DateType] = None
    # SPR-007: Feiertags-Vorziehen. `shopping_date_unshifted` ist der
    # ursprünglich berechnete Tag (z. B. Sa 26.12.), `_shifted_reason` =
    # "feiertag", `_holiday` der Name (z. B. "2. Weihnachtstag").
    shopping_date_unshifted: Optional[DateType] = None
    shopping_date_shifted_reason: Optional[str] = None
    shopping_date_holiday: Optional[str] = None
    covers_from: Optional[DateType] = None
    covers_until: Optional[DateType] = None
    # SPR-048: Nur Listen, deren Woche vollständig vorbei ist, gehören ins
    # Archiv. Serverseitig berechnet – nicht mehr aus der KW allein ableiten.
    is_archive: bool = False
    # F1: Anzahl der Gerichte, die in dieser Woche uebersprungen wurden.
    # Die UI erklaert damit, warum Zutaten fehlen (statt stiller Schwund).
    skipped_slots: int = 0
    items: list[GroceryItemOut] = []