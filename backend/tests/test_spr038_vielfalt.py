"""SPR-038 – Vielfalt im generierten Monatsplan (Regression ueber 12 Monate).

Prueft die drei Soll-Regeln aus dem Beta-Befund (Januar 2027):

1. Rezept-Familien (gleiche Basis wie Burrito/Taco-Bowl, Bolognese-Varianten
   oder Focaccia + Focaccia "(Hauptgericht-Version)"): max. 1x pro 14 Tage.
2. Hauptzutat (Linsen, Hackfleisch, Fisch): nicht an mehr als 2 Tagen in
   Folge - Reste-Tage zaehlen mit.
3. Brot/Beilage/Snack nicht als Abendessen.
4. Vielfalt-Regeln sind weich: sie duerfen niemals einen Slot kosten.

Die Verstoss-Pruefung ist bewusst im Test implementiert (Titel/Tags/Zutaten),
nicht aus dem Generator importiert - sonst wuerde der Test seine eigene Logik
pruefen. Der Generator wird ueber `generate_balanced_weekly_slots` in
derselben Monatsschleife wie `generate_and_persist_monthly_plan` aufgerufen
(geteilter `diversity_state`, Vorwochen-/Monats-IDs).
"""
from datetime import date, timedelta
from types import SimpleNamespace
import uuid

from app.services.plan_generator import (
    MAX_INGREDIENT_STREAK,
    _is_dinner_bread,
    _recipe_family,
    _recipe_main_ingredient,
    _strip_variant_suffix,
    generate_balanced_weekly_slots,
    weeks_in_month,
)

MONATE = [(2027, m) for m in range(1, 13)]


# ── Katalog ───────────────────────────────────────────────────────────────

def _rezept(
    title: str,
    tags: list[str] | None = None,
    zutaten: list[str] | None = None,
    cook_once: bool = True,
    role: str = "main",
):
    return SimpleNamespace(
        # Deterministische ID: `_shuffle_for_week` sortiert nach `str(id)`,
        # mit zufaelligen uuid4() ergab jeder Lauf eine andere Katalogfolge und
        # dieser Test schlug sporadisch fehl (2 von 10 Laeufen auf unveraendertem
        # Stand nachgemessen).
        id=uuid.uuid5(uuid.NAMESPACE_URL, f"spr038:{title}"),
        title=title,
        tags=tags or [],
        recipe_role=role,
        cook_once_eat_twice=cook_once,
        servings=4,
        prep_time_minutes=10,
        cook_time_minutes=20,
        ingredients=[
            SimpleNamespace(ingredient=SimpleNamespace(name=n))
            for n in (zutaten or [])
        ],
    )


def _katalog() -> list:
    """Rezeptkatalog mit den Provokationen aus dem Befund.

    Genug unabhaengige Gerichte, damit die Regeln erfuellbar sind - nur dann
    ist ein Verstoss ein Generatorfehler und nicht ein zu kleiner Vorrat.
    """
    rezepte = [
        # Tex-Mex-Familie: Burrito Bowl (2 Varianten) + Taco Bowl + Taco Lasagne
        _rezept("Burrito Bowl mit Hackfleisch", ["mexikanisch"], ["Reis", "Hackfleisch"]),
        _rezept("Burrito Bowl mit Rinderhack und Reis", ["mexikanisch"], ["Reis", "Hackfleisch"]),
        _rezept("Taco Bowl mit Hackfleisch und Reis", ["mexikanisch"], ["Reis", "Hackfleisch"]),
        _rezept("Taco Lasagne mit Rinderhack", ["mexikanisch"], ["Hackfleisch", "Nudeln"]),
        _rezept("Fisch-Tacos mit Krautsalat", ["mexikanisch"], ["Kabeljau", "Kohl"]),
        # Bolognese-Varianten
        _rezept("Rinderhack-Bolognese mit Spaghetti", ["italienisch"], ["Hackfleisch", "Spaghetti"]),
        _rezept("Linsen-Bolognese mit Spaghetti", ["italienisch"], ["Linsen", "Spaghetti"]),
        _rezept("Bolognese mit Rotwein und Sellerie", ["italienisch"], ["Hackfleisch", "Sellerie"]),
        # Focaccia: Brot-Kategorie, einmal mit Varianten-Suffix
        _rezept("Focaccia mit Rosmarin und Meersalz", ["italienisch", "brot"], ["Mehl"]),
        _rezept(
            "Focaccia mit Rosmarin und Meersalz (Hauptgericht-Version)",
            ["italienisch"], ["Mehl"],
        ),
        # Linsen
        _rezept("Linsen-Dal mit Naan-Brot", ["orientalisch"], ["Linsen", "Naan"]),
        _rezept("Rotes Linsen-Dal mit Spinat", ["orientalisch"], ["Linsen", "Spinat"]),
        _rezept("Linseneintopf mit Möhren und Kartoffeln", ["deutsch"], ["Linsen", "Kartoffeln"]),
        _rezept("Linsen-Kichererbsen-Eintopf", ["orientalisch"], ["Linsen", "Kichererbsen"]),
        # Gnocchi / Fischstaebchen / Pasta / Suppen
        _rezept("Gnocchi al Pesto", ["italienisch"], ["Gnocchi", "Basilikum"]),
        _rezept("Gnocchi-Pfanne mit Spinat", ["italienisch"], ["Gnocchi", "Spinat"]),
        _rezept("Fischstäbchen-Auflauf mit Erbsen", ["deutsch"], ["Fischstäbchen", "Erbsen"]),
        _rezept("Selbstgemachte Ofen-Fischstäbchen", ["deutsch"], ["Kabeljau", "Semmelbrösel"]),
        _rezept("Lasagne al Forno", ["italienisch"], ["Nudeln", "Hackfleisch"]),
        _rezept("Cannelloni Ricotta e Spinaci", ["italienisch"], ["Nudeln", "Ricotta"]),
        _rezept("Pizza Margherita", ["italienisch"], ["Mehl", "Tomaten"]),
        _rezept("Pizza Prosciutto e Funghi", ["italienisch"], ["Mehl", "Schinken"]),
        _rezept("Minestrone", ["italienisch"], ["Bohnen", "Nudeln"]),
        _rezept("Kürbissuppe mit Ingwer", ["deutsch"], ["Kürbis"]),
        _rezept("Kartoffelsuppe mit Würstchen", ["deutsch"], ["Kartoffeln", "Würstchen"]),
        _rezept("Miso-Suppe mit Tofu", ["asiatisch"], ["Tofu", "Miso"]),
        # Weitere unabhaengige Hauptgerichte
        _rezept("Hähnchen-Curry mit Reis", ["asiatisch"], ["Hähnchen", "Reis"]),
        _rezept("Vegetarisches Thai-Curry", ["asiatisch"], ["Tofu", "Kokosmilch"]),
        _rezept("Kichererbsen-Curry mit Spinat", ["asiatisch"], ["Kichererbsen", "Spinat"]),
        _rezept("Gebratener Reis mit Ei", ["asiatisch"], ["Reis", "Ei"]),
        _rezept("Hähnchen-Brokkoli-Wok", ["asiatisch"], ["Hähnchen", "Brokkoli"]),
        _rezept("Rindergulasch mit Paprika", ["deutsch"], ["Rindfleisch", "Paprika"]),
        _rezept("Schweinebraten mit Biersauce", ["deutsch"], ["Schweinefleisch"]),
        _rezept("Königsberger Klopse", ["deutsch"], ["Hackfleisch", "Kapern"]),
        _rezept("Frikadellen mit Kartoffelsalat", ["deutsch"], ["Hackfleisch", "Kartoffeln"]),
        _rezept("Kohlrouladen mit Hackfüllung", ["deutsch"], ["Hackfleisch", "Kohl"]),
        _rezept("Tortilla Española", ["spanisch"], ["Kartoffeln", "Ei"]),
        _rezept("Paella mit Meeresfrüchten", ["spanisch"], ["Reis", "Garnelen"]),
        _rezept("Lachsfilet mit Ofengemüse", ["deutsch"], ["Lachs", "Zucchini"]),
        _rezept("Kabeljau auf Wurzelgemüse", ["deutsch"], ["Kabeljau", "Möhren"]),
        _rezept("Forelle mit Mandelkruste", ["deutsch"], ["Forelle", "Mandeln"]),
        _rezept("Thunfisch-Pasta", ["italienisch"], ["Thunfisch", "Nudeln"]),
        _rezept("Risotto ai Funghi", ["italienisch"], ["Reis", "Pilze"]),
        _rezept("Käsespätzle mit Röstzwiebeln", ["deutsch"], ["Mehl", "Käse"]),
        _rezept("Gemüse-Lasagne mit Zucchini", ["italienisch"], ["Nudeln", "Zucchini"]),
        _rezept("Falafel mit Hummus", ["orientalisch"], ["Kichererbsen", "Mehl"]),
        _rezept("Couscous mit Gemüse und Halloumi", ["orientalisch"], ["Couscous", "Halloumi"]),
        _rezept("Chili con Carne", ["mexikanisch"], ["Hackfleisch", "Bohnen"]),
        _rezept("Enchiladas mit Hähnchen", ["mexikanisch"], ["Hähnchen", "Tortillas"]),
        _rezept("Quesadillas mit Bohnen", ["mexikanisch"], ["Bohnen", "Käse"]),
        _rezept("Nachos mit Chili", ["mexikanisch"], ["Maischips", "Hackfleisch"]),
        _rezept("Ofengemüse mit Feta", ["deutsch"], ["Zucchini", "Feta"]),
        _rezept("Kartoffel-Paprika-Pfanne mit Rührei", ["deutsch"], ["Kartoffeln", "Ei"]),
        _rezept("Blumenkohl-Wedges mit Dip", ["deutsch"], ["Blumenkohl"]),
        _rezept("Bohneneintopf mit Speck", ["deutsch"], ["Bohnen", "Speck"]),
        _rezept("Erbseneintopf mit Würstchen", ["deutsch"], ["Erbsen", "Würstchen"]),
        _rezept("Poke Bowl mit Thunfisch", ["asiatisch"], ["Reis", "Thunfisch"]),
        _rezept("Quinoa-Bowl mit Avocado", ["amerikanisch"], ["Quinoa", "Avocado"]),
        _rezept("Buddha Bowl mit Kichererbsen", ["amerikanisch"], ["Kichererbsen", "Reis"]),
        _rezept("Tofu-Gemüse-Pfanne", ["asiatisch"], ["Tofu", "Brokkoli"]),
        _rezept("Rindersteak mit Ofenkartoffeln", ["deutsch"], ["Rindfleisch", "Kartoffeln"]),
        _rezept("Hähnchen-Tajine mit Aprikosen", ["orientalisch"], ["Hähnchen", "Aprikosen"]),
        _rezept("Lamm-Kebab mit Couscous", ["orientalisch"], ["Lamm", "Couscous"]),
        _rezept("Kürbis-Linsen-Curry", ["asiatisch"], ["Kürbis", "Linsen"]),
        _rezept("Spinat-Ricotta-Gnocchi", ["italienisch"], ["Gnocchi", "Ricotta"]),
    ]
    return rezepte


# ── Monatsschleife wie im Generator (ohne DB) ─────────────────────────────

def _monate_durchlaufen(rezepte: list, monate=MONATE) -> list[dict]:
    from app.services.plan_generator import _diversity_state

    alle_slots: list[dict] = []
    vielfalt = _diversity_state()
    previous_week_ids: set = set()
    monat_verwendet: set = set()
    cook_once_verwendet: set = set()
    cook_once_einsaetze: dict = {}
    kuechen_zaehler: dict = {}
    diaet_zaehler: dict = {}
    recipe_map = {r.id: r for r in rezepte}
    cook_once_ids = [r.id for r in rezepte if r.cook_once_eat_twice]

    for jahr, monat in monate:
        erster = date(jahr, monat, 1)
        letzter = date(jahr, monat, __import__("calendar").monthrange(jahr, monat)[1])
        first_day = erster - timedelta(days=erster.weekday())
        monat_verwendet = set()
        previous_week_ids = set()
        woche = 0
        for woche_roh in range(weeks_in_month(monat, jahr)):
            week_start = first_day + timedelta(weeks=woche_roh)
            if week_start + timedelta(days=6) < erster or week_start > letzter:
                continue
            woche += 1
            slots = generate_balanced_weekly_slots(
                week_number=woche,
                start_date=week_start,
                available_recipes=rezepte,
                cook_once_ids=cook_once_ids,
                recipe_map=recipe_map,
                total_portions=3.7,
                previous_week_ids=previous_week_ids,
                month_used_ids=monat_verwendet,
                cook_once_enabled=True,
                cook_once_count=2,
                cook_once_verwendet=cook_once_verwendet,
                cook_once_einsaetze=cook_once_einsaetze,
                cuisine_counter_start=kuechen_zaehler,
                diet_counter=diaet_zaehler,
                diversity_state=vielfalt,
                # Wie der Generator: nur Tage des Zielmonats zaehlen fuer den
                # Vielfalt-Zustand. Am Monatswechsel wird eine Woche zweimal
                # erzeugt - der erste Durchlauf darf den Zustand nicht
                # ueberschreiben (BUG-5: Hackfleisch 29./30.09. + 01.10.).
                days_in_month={
                    d
                    for d in range(1, 8)
                    if erster <= week_start + timedelta(days=d - 1) <= letzter
                },
            )
            slots = [s for s in slots if erster <= s["date"] <= letzter]
            alle_slots.extend(slots)
            for s in slots:
                if s.get("cook_once_tag"):
                    cook_once_verwendet.add(s["recipe_id"])
                    cook_once_einsaetze[s["recipe_id"]] = cook_once_einsaetze.get(s["recipe_id"], 0) + 1
            monat_verwendet.update(s["recipe_id"] for s in slots)
            previous_week_ids = {s["recipe_id"] for s in slots}
    return alle_slots


# ── Verstoss-Pruefung (unabhaengig vom Generator) ─────────────────────────

def _familie(titel: str) -> str:
    """Familien-Basis im Test: Varianten-Suffix ignorieren, dann Wortstamm."""
    t = titel.lower()
    for suffix in ("(hauptgericht-version)", "(beilage-version)"):
        t = t.replace(suffix, "")
    if any(k in t for k in ("burrito", "taco")):
        return "texmex"
    if "bolognese" in t:
        return "bolognese"
    if "focaccia" in t:
        return "focaccia"
    if "lasagne" in t or "cannelloni" in t:
        return "lasagne"
    if "gnocchi" in t:
        return "gnocchi"
    if "fischstäbchen" in t or "fischstaebchen" in t:
        return "fischstaebchen"
    if "curry" in t:
        return "curry"
    if "eintopf" in t:
        return "eintopf"
    if "suppe" in t:
        return "suppe"
    if "pizza" in t:
        return "pizza"
    return "basis:" + " ".join(t.split())


def _zutat(rezept) -> str | None:
    t = rezept.title.lower()
    if "linse" in t:
        return "linsen"
    if any(k in t for k in ("fisch", "lachs", "forelle", "kabeljau", "thunfisch", "garnele")):
        return "fisch"
    if any(k in t for k in ("hack", "frikadell", "bolognese", "klopse")):
        return "hackfleisch"
    for eintrag in getattr(rezept, "ingredients", []):
        name = eintrag.ingredient.name.lower()
        if "linse" in name:
            return "linsen"
        if any(k in name for k in ("fisch", "lachs", "kabeljau", "thunfisch", "garnele")):
            return "fisch"
        if "hack" in name:
            return "hackfleisch"
    return None


def _ist_brot(rezept) -> bool:
    if (getattr(rezept, "recipe_role", "main") or "main") != "main":
        return True
    if {t.lower() for t in (rezept.tags or [])} & {"brot", "beilage", "snack", "dessert", "dip"}:
        return True
    return rezept.title.lower().startswith(("focaccia", "brötchen", "baguette", "ciabatta"))


def _verstoesse(slots: list[dict], recipe_map: dict) -> dict:
    normal = sorted(
        (s for s in slots if not s.get("is_repeat")),
        key=lambda s: s["date"],
    )
    familien_letzte: dict[str, date] = {}
    familien_verstoesse = []
    for s in normal:
        r = recipe_map[s["recipe_id"]]
        fam = _familie(r.title)
        vorher = familien_letzte.get(fam)
        if vorher is not None and (s["date"] - vorher).days < 14:
            familien_verstoesse.append((fam, str(vorher), str(s["date"]), r.title))
        familien_letzte[fam] = s["date"]

    # Reste-Tage zaehlen als Folgetag derselben Hauptzutat mit.
    tage_pro_zutat: dict[str, set[date]] = {}
    for s in sorted(slots, key=lambda s: s["date"]):
        r = recipe_map[s["recipe_id"]]
        z = _zutat(r)
        if z:
            tage_pro_zutat.setdefault(z, set()).add(s["date"])
    zutat_verstoesse = []
    for zutat, tage in tage_pro_zutat.items():
        tage = sorted(tage)
        lauf = 1
        for vorher, jetzt in zip(tage, tage[1:]):
            lauf = lauf + 1 if (jetzt - vorher).days == 1 else 1
            if lauf > MAX_INGREDIENT_STREAK:
                zutat_verstoesse.append((zutat, str(jetzt), lauf))

    brot_verstoesse = [
        (str(s["date"]), recipe_map[s["recipe_id"]].title)
        for s in normal
        if _ist_brot(recipe_map[s["recipe_id"]])
    ]
    return {
        "familien": familien_verstoesse,
        "zutaten": zutat_verstoesse,
        "brot": brot_verstoesse,
    }


# ── Tests ─────────────────────────────────────────────────────────────────

def test_12_monate_ohne_vielfalt_verstoesse():
    rezepte = _katalog()
    slots = _monate_durchlaufen(rezepte)
    recipe_map = {r.id: r for r in rezepte}

    # Grundlage: 12 Monate, jeder Tag genau ein Abendessen.
    assert len(slots) == 365
    assert len({s["date"] for s in slots}) == 365

    verstoesse = _verstoesse(slots, recipe_map)
    assert verstoesse["familien"] == [], verstoesse["familien"]
    assert verstoesse["zutaten"] == [], verstoesse["zutaten"]
    assert verstoesse["brot"] == [], verstoesse["brot"]


def test_januar_2027_hat_keine_burrito_focaccia_linsen_haeufung():
    """Der konkrete Befund: Burrito 3x, Focaccia als Abendessen, 4x Linsen."""
    rezepte = _katalog()
    slots = [s for s in _monate_durchlaufen(rezepte, [(2027, 1)])]
    recipe_map = {r.id: r for r in rezepte}

    titel = [recipe_map[s["recipe_id"]].title for s in slots if not s.get("is_repeat")]
    texmex = [t for t in titel if _familie(t) == "texmex"]
    assert len(texmex) <= 2, texmex  # 31 Tage -> max. 2 Familien-Slots
    assert not [t for t in titel if t.lower().startswith("focaccia")], titel

    # Linsen maximal 2 Tage in Folge - nie vier.
    tage = sorted(s["date"] for s in slots if _zutat(recipe_map[s["recipe_id"]]) == "linsen")
    lauf = 1
    for vorher, jetzt in zip(tage, tage[1:]):
        lauf = lauf + 1 if (jetzt - vorher).days == 1 else 1
        assert lauf <= MAX_INGREDIENT_STREAK, tage


def test_vielfalt_kostet_keinen_slot():
    """Kleiner Vorrat, nur eine Familie und zwei Hauptzutaten: Plan bleibt voll.

    Vielfalt ist weich - bei Konflikt wird gelockert, statt Slots zu opfern.
    """
    rezepte = [
        _rezept("Burrito Bowl mit Hackfleisch", ["mexikanisch"], ["Hackfleisch"]),
        _rezept("Taco Bowl mit Hackfleisch", ["mexikanisch"], ["Hackfleisch"]),
        _rezept("Linsen-Bolognese", ["italienisch"], ["Linsen"]),
        _rezept("Linsen-Dal", ["orientalisch"], ["Linsen"]),
        _rezept("Rinderhack-Bolognese", ["italienisch"], ["Hackfleisch"]),
        _rezept("Linseneintopf", ["deutsch"], ["Linsen"]),
    ]
    from app.services.plan_generator import _diversity_state

    state = _diversity_state()
    slots = generate_balanced_weekly_slots(
        week_number=1,
        start_date=date(2027, 1, 4),
        available_recipes=rezepte,
        cook_once_ids=[],
        recipe_map={r.id: r for r in rezepte},
        cook_once_enabled=False,
        diversity_state=state,
    )
    assert len(slots) == 7
    assert state["relaxations"] > 0, "bei 2 Familien muss gelockert worden sein"


def test_titel_reproduzierbar():
    rezepte = _katalog()
    titel1 = [
        {r.id: r.title for r in rezepte}[s["recipe_id"]]
        for s in _monate_durchlaufen(rezepte, [(2027, 1)])
    ]
    titel2 = [
        {r.id: r.title for r in rezepte}[s["recipe_id"]]
        for s in _monate_durchlaufen(rezepte, [(2027, 1)])
    ]
    assert titel1 == titel2


# ── Einheiten: Normalisierung und Kategorien ──────────────────────────────

def test_varianten_suffix_wird_entfernt():
    assert (
        _strip_variant_suffix("Focaccia mit Rosmarin (Hauptgericht-Version)")
        == "Focaccia mit Rosmarin"
    )
    # Andere Klammern bleiben stehen (echte Zusatzinfo).
    assert (
        _strip_variant_suffix("Pizza Prosciutto e Funghi (Schinken und Pilze)")
        == "Pizza Prosciutto e Funghi (Schinken und Pilze)"
    )


def test_focaccia_variante_ist_dieselbe_familie():
    a = _rezept("Focaccia mit Rosmarin und Meersalz", ["italienisch"])
    b = _rezept("Focaccia mit Rosmarin und Meersalz (Hauptgericht-Version)", ["italienisch"])
    assert _recipe_family(a) == _recipe_family(b) == "focaccia"


def test_taco_lasagne_gehoert_zur_texmex_familie():
    assert _recipe_family(_rezept("Taco Lasagne mit Rinderhack")) == "texmex"


def test_brot_beilage_snack_ist_kein_abendessen():
    assert _is_dinner_bread(_rezept("Focaccia mit Rosmarin", ["italienisch"]))
    assert _is_dinner_bread(_rezept("Linsen-Beilage mit Karotten", role="side"))
    assert _is_dinner_bread(_rezept("Kichererbsen-Snack", ["snack"]))
    # Gericht mit Brot als Beilage bleibt Hauptgericht.
    assert not _is_dinner_bread(_rezept("Linsen-Dal mit Naan-Brot", ["orientalisch"]))


def test_hauptzutat_aus_zutaten_erkannt():
    r = _rezept("Ofengemüse mit Feta", ["deutsch"], ["Linsen", "Feta"])
    assert _recipe_main_ingredient(r) == "linsen"
    assert _recipe_main_ingredient(_rezept("Forellen-Frikadellen")) == "fisch"
