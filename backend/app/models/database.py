"""SQLAlchemy-Datenbankmodelle für Monatsmenü"""
import uuid
from datetime import date, datetime, UTC
from typing import Optional

from sqlalchemy import (
    Boolean, Date, DateTime, Enum, Float, ForeignKey, Integer, String, Text,
    JSON, UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID, ARRAY
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


# -- Utility ----------------------------------------------------------------

def _uuid() -> uuid.UUID:
    return uuid.uuid4()


def _utcnow() -> datetime:
    return datetime.now(UTC)


# -- Enums ------------------------------------------------------------------

MealType = Enum(
    "breakfast", "lunch", "dinner", "snack",
    name="meal_type",
)

Difficulty = Enum(
    "easy", "medium", "advanced",
    name="difficulty",
)

PlanStatus = Enum(
    "draft", "active", "archived",
    name="plan_status",
)

IngredientCategory = Enum(
    "vegetables", "fruit", "meat", "dairy", "grains",
    "spices", "canned", "frozen", "condiments", "other",
    name="ingredient_category",
)


# -- Tables -----------------------------------------------------------------

class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str] = mapped_column(String(100), nullable=False)
    stripe_customer_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    reset_token: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, index=True)
    reset_token_expires: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    # Nachweis der Zustimmung zu AGB und Datenschutz bei der Registrierung.
    terms_accepted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    # Letzter erfolgreicher Login (KPI "aktive Nutzer", schnelle Abfrage ohne Join).
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    # SPR-047: Rolle für Admin-Rechte. Bestandsnutzer sind 'user'; die
    # Admin-Oberfläche prüft serverseitig `is_admin` (= role == 'admin'),
    # nie ein clientseitiges Flag.
    role: Mapped[str] = mapped_column(
        String(20), nullable=False, default="user", server_default="user"
    )

    households: Mapped[list["Household"]] = relationship("Household", back_populates="owner")


class Household(Base):
    __tablename__ = "households"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    dietary_profile: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True, default=dict)
    # Art. 9 DSGVO: Allergien sind Gesundheitsdaten. Zeitstempel der ausdruecklichen
    # Einwilligung; NULL = keine Einwilligung erteilt. Wird nie automatisch zurueckgesetzt,
    # damit der Nachweis erhalten bleibt (Widerruf = separater Vorgang).
    health_data_consent_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    # L-06: Abo-Stufe und Plan-Kontingent. In der Beta bleiben beide auf free /
    # unbegrenzt; die Felder machen die Grenze konfigurierbar, statt sie spaeter
    # hart in den Code zu schreiben.
    subscription_tier: Mapped[str] = mapped_column(String(20), nullable=False, default="free")
    plan_quota: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    owner: Mapped["User"] = relationship("User", back_populates="households")
    members: Mapped[list["Member"]] = relationship("Member", back_populates="household", cascade="all, delete-orphan")
    recipes: Mapped[list["Recipe"]] = relationship("Recipe", back_populates="household", cascade="all, delete-orphan")
    weekly_plans: Mapped[list["WeeklyPlan"]] = relationship("WeeklyPlan", back_populates="household", cascade="all, delete-orphan")
    monthly_plans: Mapped[list["MonthlyPlan"]] = relationship("MonthlyPlan", back_populates="household", cascade="all, delete-orphan")
    grocery_lists: Mapped[list["GroceryList"]] = relationship("GroceryList", back_populates="household", cascade="all, delete-orphan")


class Member(Base):
    __tablename__ = "members"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    household_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("households.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    age: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    weight_kg: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    allergies: Mapped[Optional[list[str]]] = mapped_column(ARRAY(String), nullable=True, default=list)
    # F-07: "mag nicht" - weiche Praeferenz, kein hartes Ausschlusskriterium
    dislikes: Mapped[Optional[list[str]]] = mapped_column(ARRAY(String), nullable=True, default=list)
    dietary_goals: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True, default=dict)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    household: Mapped["Household"] = relationship("Household", back_populates="members")


class Ingredient(Base):
    __tablename__ = "ingredients"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(50), nullable=False)  # stores IngredientCategory values
    unit_default: Mapped[str] = mapped_column(String(20), default="Stück")
    storage: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)  # "Kühlschrank", "Vorrat", "Tiefkühler"
    # REZ-001: NULL = Katalogzutat (fuer alle sichtbar), gesetzt = eigene Zutat
    # des Haushalts. Eindeutigkeit: Katalognamen global, eigene je Haushalt
    # (partielle Indizes uq_ingredients_catalog_name / _household_name).
    household_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("households.id", ondelete="CASCADE"), nullable=True, index=True
    )
    # REZ-021: Allergene je Zutat. `allergens_checked` unterscheidet gepflegte
    # Katalogzutaten (true) von selbst angelegten (false: „unbekannt").
    # Vorher galten eigene Zutaten stillschweigend als allergenfrei und vegan.
    allergens: Mapped[list] = mapped_column(JSON, default=list)
    allergens_checked: Mapped[bool] = mapped_column(Boolean, default=False)
    # REZ-011: Klartext-Notiz aus dem Katalognamen („festkochend", „optional")
    note: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    recipe_ingredients: Mapped[list["RecipeIngredient"]] = relationship(
        "RecipeIngredient", back_populates="ingredient",
        cascade="all, delete-orphan",
        foreign_keys="[RecipeIngredient.ingredient_id]",
    )


class Recipe(Base):
    __tablename__ = "recipes"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    household_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("households.id"), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    # 'main' = vollstaendige Mahlzeit, 'side' = Beilage/Dip/Salat. Nur 'main'
    # darf im Monatsplan als Abendessen landen.
    recipe_role: Mapped[str] = mapped_column(String(20), nullable=False, default="main", server_default="main")
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    servings: Mapped[int] = mapped_column(Integer, default=4)
    prep_time_minutes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    cook_time_minutes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    difficulty: Mapped[str] = mapped_column(String(20), default="easy")
    instructions: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    image_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    source: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    is_public: Mapped[bool] = mapped_column(Boolean, default=False)
    kid_friendly_tip: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    cook_once_eat_twice: Mapped[bool] = mapped_column(Boolean, default=False)
    leftover_recipe_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("recipes.id"), nullable=True
    )
    tags: Mapped[Optional[list[str]]] = mapped_column(ARRAY(String), nullable=True, default=list)
    # F-06: 14 EU-Hauptallergene, auf Zutatenebene erkannt (core/allergens.py)
    allergens: Mapped[Optional[list[str]]] = mapped_column(ARRAY(String), nullable=True, default=list)
    # REZ-021: false, sobald eine Zutat mit unbekannten Allergenen im Rezept
    # steckt. Wird beim Schreiben berechnet, damit Listen-Endpunkte keinen Join
    # brauchen.
    allergens_complete: Mapped[bool] = mapped_column(Boolean, default=True)
    # REZ-018: strukturierte Zubereitung [{index, text, timer_minutes}].
    # `instructions` bleibt als Rohtext (eine Zeile pro Schritt) daneben stehen.
    steps: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    # F2: eigene Rezepte. Katalogrezepte haben keinen Urheber und
    # is_user_created=False; image_source trennt gelieferte Bilder ('catalog')
    # von selbst hochgeladenen ('household').
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    is_user_created: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false", nullable=False
    )
    image_source: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    household: Mapped["Household"] = relationship("Household", back_populates="recipes")
    ingredients: Mapped[list["RecipeIngredient"]] = relationship(
        "RecipeIngredient", back_populates="recipe", cascade="all, delete-orphan"
    )


class RecipeIngredient(Base):
    __tablename__ = "recipe_ingredients"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    recipe_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("recipes.id"), nullable=False)
    ingredient_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("ingredients.id"), nullable=False)
    quantity: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str] = mapped_column(String(20), nullable=False)
    is_optional: Mapped[bool] = mapped_column(Boolean, default=False)
    substitution_ingredient_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ingredients.id"), nullable=True
    )
    substitution_note: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    pre_processed: Mapped[bool] = mapped_column(Boolean, default=False)

    recipe: Mapped["Recipe"] = relationship("Recipe", back_populates="ingredients")
    ingredient: Mapped["Ingredient"] = relationship(
        "Ingredient", back_populates="recipe_ingredients",
        foreign_keys=[ingredient_id],
    )


class MonthlyPlan(Base):
    __tablename__ = "monthly_plans"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    household_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("households.id"), nullable=False)
    month: Mapped[int] = mapped_column(Integer, nullable=False)
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="draft")
    focus_tags: Mapped[Optional[list[str]]] = mapped_column(ARRAY(String), nullable=True, default=list)
    generated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    total_portions: Mapped[Optional[float]] = mapped_column(Float, nullable=True, default=None)

    household: Mapped["Household"] = relationship("Household", back_populates="monthly_plans")
    weekly_plans: Mapped[list["WeeklyPlan"]] = relationship("WeeklyPlan", back_populates="monthly_plan", cascade="all, delete-orphan")
    grocery_lists: Mapped[list["GroceryList"]] = relationship("GroceryList", back_populates="monthly_plan", cascade="all, delete-orphan")


class WeeklyPlan(Base):
    __tablename__ = "weekly_plans"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    household_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("households.id"), nullable=False)
    monthly_plan_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("monthly_plans.id"), nullable=False)
    week_number: Mapped[int] = mapped_column(Integer, nullable=False)
    start_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    household: Mapped["Household"] = relationship("Household", back_populates="weekly_plans")
    monthly_plan: Mapped["MonthlyPlan"] = relationship("MonthlyPlan", back_populates="weekly_plans")
    meal_slots: Mapped[list["MealSlot"]] = relationship("MealSlot", back_populates="weekly_plan", cascade="all, delete-orphan")


class MealSlot(Base):
    __tablename__ = "meal_slots"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    weekly_plan_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("weekly_plans.id"), nullable=False)
    day_of_week: Mapped[int] = mapped_column(Integer, nullable=False)  # 1=Monday..7=Sunday
    # S-01: Konkretes Kalenderdatum des Slots. Vorher war nur der Wochentag
    # bekannt, deshalb verglich das Dashboard Wochentagsnamen und zeigte das
    # falsche Gericht. Die Zuordnung laeuft jetzt ueber das Datum.
    date: Mapped[Optional[date]] = mapped_column(Date, nullable=True, index=True)
    meal_type: Mapped[str] = mapped_column(String(20), nullable=False)
    recipe_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("recipes.id"), nullable=False)
    servings_multiplier: Mapped[float] = mapped_column(Float, default=1.0)
    is_repeat: Mapped[bool] = mapped_column(Boolean, default=False)
    original_meal_slot_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("meal_slots.id"), nullable=True
    )
    # F1/BUG-1: Wenn ein Kochtag uebersprungen wird, muss sein Restetag mit.
    # Hier steht, welcher Slot ihn mitgenommen hat - nur so laesst sich beim
    # Rueckgaengigmachen genau dieser Restetag wieder aktivieren, ohne einen
    # vom Nutzer selbst uebersprungenen Tag zu reaktivieren.
    skip_source_slot_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    # SPR-045: Zeitpunkt des letzten manuellen Tauschs. Wird automatisch
    # gesetzt, sobald `recipe_id` eines PERSISTENTEN Slots geändert wird
    # (siehe Event-Listener unten) – nicht beim Anlegen into der Planung.
    manually_swapped_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # F1: 'planned' = wie geplant, 'skipped' = heute wird selbst gekocht.
    # Ein übersprungener Slot bleibt erhalten (rückgängig machen, Nachvoll-
    # ziehbarkeit), fällt aber aus der Einkaufsliste heraus.
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="planned", server_default="planned"
    )
    skipped_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    weekly_plan: Mapped["WeeklyPlan"] = relationship("WeeklyPlan", back_populates="meal_slots")
    recipe: Mapped["Recipe"] = relationship("Recipe")


class GroceryList(Base):
    __tablename__ = "grocery_lists"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    household_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("households.id"), nullable=False)
    monthly_plan_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("monthly_plans.id"), nullable=True
    )
    week_number: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # NULL = Monatsliste
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    is_master_list: Mapped[bool] = mapped_column(Boolean, default=False)
    # AP-08: Opaker Freigabe-Slug. NULL = Liste ist nicht öffentlich. Erst wenn
    # der Nutzer aktiv "Für Bring! teilen" wählt, wird ein Slug gesetzt; nur
    # dann liefert der öffentliche Endpunkt die Artikel (ohne Haushaltsbezug).
    share_slug: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, unique=True)
    # F1: Namen der abgehakten Artikel, die beim Ueberspringen eines Gerichts
    # aus der Liste fielen. Beim Rueckgaengigmachen werden ihre Haken wieder
    # gesetzt - wer die Avocado schon gekauft hat, soll sie nicht erneut
    # abhaken muessen.
    paused_checks: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)

    household: Mapped["Household"] = relationship("Household", back_populates="grocery_lists")
    monthly_plan: Mapped["MonthlyPlan"] = relationship("MonthlyPlan", back_populates="grocery_lists")
    items: Mapped[list["GroceryItem"]] = relationship("GroceryItem", back_populates="grocery_list", cascade="all, delete-orphan")


class GroceryItem(Base):
    __tablename__ = "grocery_items"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    grocery_list_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("grocery_lists.id"), nullable=False)
    ingredient_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("ingredients.id"), nullable=False)
    quantity_total: Mapped[float] = mapped_column(Float, nullable=False)
    # 60 statt 20: zusammengefasste Einheiten ("ml + 1,5 EL", "g + 3 Stück")
    # sprengen sonst das Feld und die Plan-Generierung scheitert mit 500.
    unit: Mapped[str] = mapped_column(String(60), nullable=False)
    quantity_purchased: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    is_checked: Mapped[bool] = mapped_column(Boolean, default=False)
    category_override: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    grocery_list: Mapped["GroceryList"] = relationship("GroceryList", back_populates="items")
    ingredient: Mapped["Ingredient"] = relationship("Ingredient")


# ─── Qualitätshinweise (AP-09) ──────────────────────────────────────────

class QualityHint(Base):
    """Redaktioneller Hinweis zur Einkaufsliste (Zutat- oder Gang-Ebene).

    Keine Testergebnisse Dritter (lizenzpflichtig), keine Gesundheitsaussagen:
    vorsichtige eigene Formulierung + Verweis auf die zuständige Stelle.
    """

    __tablename__ = "quality_hints"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    match_type: Mapped[str] = mapped_column(String(20), nullable=False)  # 'ingredient' | 'gang'
    match_value: Mapped[str] = mapped_column(String(120), nullable=False)  # Zutat (klein) oder Gang-Label
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    source_name: Mapped[str] = mapped_column(String(120), nullable=False)
    source_url: Mapped[str] = mapped_column(String(300), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


# ─── Amtliche Rückrufe (AP-10) ──────────────────────────────────────────

class ProductWarning(Base):
    """Amtliche Lebensmittel-/Produktwarnung aus dem BVL-RSS.

    Reiner Spiegel der Meldung (Titel, Grund, Firma, Datum, Link). Sprossa
    bewertet nichts und leitet keine Kaufentscheidung ab.
    """

    __tablename__ = "product_warnings"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    guid: Mapped[str] = mapped_column(String(400), nullable=False, unique=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    reason: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    company: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    published_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    url: Mapped[Optional[str]] = mapped_column(String(400), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


# ─── Waitlist (persistente Beta-Warteschlange) ──────────────────────────

class WaitlistEntryModel(Base):
    __tablename__ = "waitlist"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    household_size: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    confirmed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    confirmation_token: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, index=True)
    confirmation_sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    confirmed_ip: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)
    source: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    utm_campaign: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


# ─── Pageview (Traffic-Tracking Landingpage) ────────────────────────────

class PantryItem(Base):
    """L-03: Vorratsabgleich ("Was ist noch da?").

    Bewusst am Zutaten-Namen gehaengt und nicht am Bestand der Einkaufsliste:
    Was im Schrank steht, ist selten die exakte Menge aus einem Rezept.
    """
    __tablename__ = "pantry_item"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    household_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("households.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    quantity: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    unit: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))


class RecipeFavorite(Base):
    """F4: Favorit eines Rezepts (haushaltsweit).

    Bewusst getrennt von `RecipeRating`: "mag ich" ist eine Bewertung, die den
    Generator beeinflusst; ein Favorit ist ein Lesezeichen. Beides laesst sich
    unabhaengig kombinieren ("mag ich" + Favorit ist normal, "mag ich nicht" +
    Favorit erlaubt, gibt aber keinen Generatorbonus).
    """
    __tablename__ = "recipe_favorite"
    __table_args__ = (UniqueConstraint("household_id", "recipe_id", name="uq_favorite_household_recipe"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    household_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("households.id"), nullable=False, index=True)
    recipe_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("recipes.id"), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))


class RecipeRating(Base):
    """L-05: Bewertung eines Rezepts durch einen Haushalt.

    Haushaltsweit statt pro Person: In einer Familie kocht selten nur einer,
    und eine 4-Personen-Bewertung pro Rezept waere mehr Pflege als Nutzen.
    """
    __tablename__ = "recipe_rating"
    __table_args__ = (UniqueConstraint("household_id", "recipe_id", name="uq_rating_household_recipe"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    household_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("households.id"), nullable=False, index=True)
    recipe_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("recipes.id"), nullable=False, index=True)
    rating: Mapped[int] = mapped_column(Integer, nullable=False)  # +1 = mag ich, -1 = mag ich nicht
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))


class LoginEvent(Base):
    """Ein erfolgreicher Login (KPI-Zaehlung, ausser Betriebsdaten kein Inhalt).

    Bewusst minimal: nur Nutzer und Zeitpunkt - keine IP, kein User-Agent.
    Grundlage fuer "Logins", "aktive Nutzer" und die Tagesverteilung im
    internen Dashboard. Aufbewahrung: 12 Monate (app/jobs/purge_login_events.py).
    """

    __tablename__ = "login_event"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), index=True
    )


class ProductEvent(Base):
    """T-04: Cookieloses Produkt-Event (signup, plan_generated, ...).

    Kein Personenbezug: Ereignisname, optionale Zusatzwerte als JSON und ein
    Session-Hash wie bei den Seitenaufrufen.
    """
    __tablename__ = "product_event"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    event: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    props: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    session_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))


class PageviewModel(Base):
    """Einzelner Seitenaufruf der Landingpage – Grundlage für das interne Dashboard.

    Bewusst ohne IP-Adresse und ohne Cookie: `session_hash` ist ein täglich
    wechselnder Hash aus (IP + User-Agent + Tagesdatum), damit eindeutige
    Besucher zählbar bleiben, ohne personenbezogene Daten zu speichern.
    """
    __tablename__ = "pageview"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )
    path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    referrer: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    utm_source: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)
    utm_medium: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    utm_campaign: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    utm_content: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    session_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    device: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)


class FeedbackMessage(Base):
    """Nachricht aus dem Kontaktformular.

    Die IP wird nur als Hash gespeichert: fuer Rate-Limiting und
    Missbrauchserkennung reicht das, die Klartext-IP braucht niemand (DSGVO).
    """
    __tablename__ = "feedback_messages"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )
    name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    category: Mapped[str] = mapped_column(String(40), default="allgemein")
    message: Mapped[str] = mapped_column(Text)
    context: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    ip_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(20), default="neu")


# ─── Feedback-Board (Kanban mit Up-/Downvotes) ──────────────────────────────

FEEDBACK_STATUSES = (
    "waitlist",     # gesammelt, noch nicht bewertet
    "backlog",      # angenommen, noch nicht geplant
    "design",
    "development",
    "test",
    "ready",        # Ready for Deploy
    "released",
)

FEEDBACK_TYPES = ("idee", "feature", "bug", "lob", "sonstiges")


class FeedbackItem(Base):
    """Ein Eintrag auf dem oeffentlichen Feedback-Board.

    Zaehler (votes_up/votes_down) werden bei jede Stimme mitgeschrieben, damit
    die Liste ohne Aggregation ueber alle Stimmen sortiert werden kann. Die
    Wahrheit bleibt die Tabelle feedback_votes - sie kann jederzeit neu
    gezaehlt werden (siehe scripts/feedback_recount.py).

    Personenbezug: Es gibt keinen Account-Zwang. Zur Missbrauchsbremse wird
    wie beim Kontaktformular nur ein Hash gespeichert (IP bzw. Sitzung).
    """

    __tablename__ = "feedback_items"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    type: Mapped[str] = mapped_column(String(20), default="idee", index=True)
    status: Mapped[str] = mapped_column(String(20), default="waitlist", index=True)
    author_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    author_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    ip_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    votes_up: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    votes_down: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    released_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    votes: Mapped[list["FeedbackVote"]] = relationship(
        "FeedbackVote", back_populates="item", cascade="all, delete-orphan"
    )


# -- SPR-045: Undo-Fenster ---------------------------------------------------

class PlanSnapshot(Base):
    """24-h-Sicherung eines Monatsplans vor einer Neuplanung.

    Die Plan-Generierung ersetzt Wochen/Slots eines Plans in-place. Damit
    "Neu planen" rueckgaengig gemacht werden kann, wird der alte Stand vorher
    als JSON abgelegt. Abgelaufene Snapshots werden beim naechsten Zugriff
    geloescht; `POST /plans/{id}/restore` spielt den juengsten gueltigen zurueck.
    """

    __tablename__ = "plan_snapshots"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    household_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("households.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    monthly_plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("monthly_plans.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # Grund der Sicherung (z. B. "regenerate") - fuer Bericht/Debugging.
    reason: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)


# SPR-045: Ein manueller Tausch aendert `recipe_id` eines bereits gespeicherten
# Slots. Genau das markiert den Slot als "getauscht" - die Planung selbst legt
# neue Slots an (kein Setzen von recipe_id auf persistenten Objekten).
from sqlalchemy import event as _sa_event  # noqa: E402


@_sa_event.listens_for(MealSlot.recipe_id, "set", retval=False)
def _mark_manual_swap(target: MealSlot, value, oldvalue, initiator) -> None:  # noqa: ANN001
    if oldvalue is None or value == oldvalue:
        return
    state = target.__dict__.get("_sa_instance_state")
    # Nur bestehende Zeilen: beim INSERT ist die Instanz noch nicht persistent.
    if state is None or not state.persistent:
        return
    target.manually_swapped_at = _utcnow()


class FeedbackVote(Base):
    """Eine Stimme pro Item und Waehler (unique) - umschaltbar, nie doppelt."""

    __tablename__ = "feedback_votes"
    __table_args__ = (
        UniqueConstraint("item_id", "voter_hash", name="uq_feedback_vote_item_voter"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    item_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("feedback_items.id", ondelete="CASCADE"), nullable=False,
        index=True,
    )
    voter_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    direction: Mapped[int] = mapped_column(Integer, nullable=False)  # 1 oder -1
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )

    item: Mapped["FeedbackItem"] = relationship("FeedbackItem", back_populates="votes")


class AdminAudit(Base):
    """SPR-031: Audit-Trail für interne Aenderungen (Board-Verwaltung).

    Wer (gehashte IP, kein Klartext), wann, was (Aktion + Objekt). Reines
    Protokoll: keine personenbezogenen Inhalte ausser der Aktion selbst, damit
    der Trail die Loeschung eines Eintrags nicht selbst wieder begruendet.
    """

    __tablename__ = "admin_audit"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    actor_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(40), nullable=False)  # z. B. "feedback.update"
    object_type: Mapped[str] = mapped_column(String(40), nullable=False)  # z. B. "feedback_item"
    object_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), nullable=True)
    detail: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)  # "status->released"
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)


class SwapHistory(Base):
    """SPR-050: persistierter Tausch-Verlauf je Plan.

    Vorher lebte der Verlauf nur in der Browser-Sitzung (SPR-039, Undo-Toast);
    nach einem Reload war nicht mehr nachvollziehbar, was getauscht wurde.
    """

    __tablename__ = "swap_history"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("monthly_plans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    slot_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    from_recipe_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), nullable=True)
    to_recipe_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    actor_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), nullable=True)
    # F4/BUG-11: Zustand der betroffenen Slots VOR dem Tausch (Rezept,
    # is_repeat, Multiplikator). Nur damit laesst sich ein Tausch exakt
    # rueckgaengig machen - auch nach einem Reload. NULL = Altbestand ohne Undo.
    before_state: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)


class IngredientNutrition(Base):
    """F3: Naehrwerte je Zutat (pro 100 g), mit Herkunft und Trefferqualitaet.

    `grams_per_unit` haelt die Kuechenmasse je Einheit (EL, TL, Stueck) — davon
    leben zwei Features: die Naehrwertrechnung und die Einkaufsliste.
    """

    __tablename__ = "ingredient_nutrition"
    # Muss zum ON CONFLICT im Dienst passen — und zu der Migration. Fehlt der
    # Constraint, scheitert jedes Schreiben mit „no unique or exclusion
    # constraint matching the ON CONFLICT specification" (in Tests, die das
    # Schema aus den Modellen bauen, sofort sichtbar).
    __table_args__ = (
        UniqueConstraint("ingredient_id", name="uq_ingredient_nutrition_ingredient"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    ingredient_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ingredients.id", ondelete="CASCADE"), nullable=False, index=True
    )
    kcal_100g: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    protein_100g: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    carbs_100g: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    fat_100g: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    fiber_100g: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    sugar_100g: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    sodium_mg_100g: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    grams_per_unit: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    specific_gravity: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    source: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    source_url: Mapped[Optional[str]] = mapped_column(String(400), nullable=True)
    matched_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    confidence: Mapped[str] = mapped_column(String(20), nullable=False, default="estimated")
    updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class RecipeNutrition(Base):
    """F3: Cache der Naehrwerte je Portion.

    Wird beim Speichern eines Rezepts neu gerechnet, nicht in der Anzeige.
    `coverage` sagt, wie viel der Menge belegt ist; darunter zeigt die Oberflaeche
    "Schaetzung" statt einer Zahl.
    """

    __tablename__ = "recipe_nutrition"
    __table_args__ = (
        UniqueConstraint("recipe_id", name="uq_recipe_nutrition_recipe"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    recipe_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("recipes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    kcal_per_serving: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    protein_per_serving: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    carbs_per_serving: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    fat_per_serving: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    coverage: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    is_estimate: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    computed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)