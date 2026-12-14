"""SPR-002a: Allergen-Ausschluss auf dem strukturierten Feld ``allergens``.

Befund: ``_filter_by_allergens`` las nur ``r.tags`` plus eine Zutaten-Heuristik.
Das kanonische Feld ``Recipe.allergens`` (F-06, 14 EU-Allergene) wurde von der
Engine nie benutzt - ein Rezept mit ``allergens=["gluten"]``, aber ohne
Gluten-Tag und mit Zutaten, die kein Schluesselwort tragen, landete im Plan
(real: „Spätzle-Pfanne mit Käse und Röstzwiebeln").

Dieser Test haelt die Reihenfolge fest:
 1. ``allergens`` primaer,
 2. Tags nur als Fallback fuer Rezepte OHNE Befund,
 3. Zutaten-Heuristik als dritte Stufe (und einziger Schutz bei leerem Array).
"""
from types import SimpleNamespace
from uuid import uuid4

from app.core.allergens import kanonisch
from app.services.plan_generator import (
    _build_allergen_keys,
    _filter_by_allergens,
    _recipe_allergen_keys,
)


def _recipe(title: str, allergens=None, tags=None):
    return SimpleNamespace(
        id=uuid4(),
        title=title,
        allergens=allergens,
        tags=tags or [],
    )


def _filter(recipes, allergies, ingredients=None):
    """Ruft den Filter mit optionalem Zutaten-Index auf."""
    ing_name, ing_cat, rec_ing = {}, {}, {}
    if ingredients:
        for rid, zutaten in ingredients.items():
            ids = []
            for zname, zcat in zutaten:
                iid = uuid4()
                ing_name[iid] = zname
                ing_cat[iid] = zcat
                ids.append(iid)
            rec_ing[rid] = ids
    return _filter_by_allergens(recipes, allergies, ing_name, ing_cat, rec_ing)


class TestNomenklatur:
    """Alte Profil-Schreibweisen muessen das neue Feld treffen (beide Wege)."""

    def test_milch_und_laktose_sind_derselbe_schluessel(self):
        assert _build_allergen_keys(["milch"]) == _build_allergen_keys(["laktose"])
        assert _build_allergen_keys(["Laktose"]) == {"milch"}

    def test_schalenfruechte_und_nuesse_sind_derselbe_schluessel(self):
        assert _build_allergen_keys(["schalenfruechte"]) == _build_allergen_keys(["nuesse"])
        assert _build_allergen_keys(["Nüsse"]) == {"schalenfruechte"}

    def test_kanonisch_ist_die_grundlage(self):
        assert kanonisch("laktose") == "milch"
        assert kanonisch("nuesse") == "schalenfruechte"

    def test_alte_eingabe_trifft_neues_rezeptfeld(self):
        """Profil sagt "laktose", Rezept sagt "milch" -> muss ausschliessen."""
        rezept = _recipe("Käsespätzle", allergens=["milch"])
        assert _filter([rezept], ["laktose"]) == []

    def test_alte_rezeptschreibweise_trifft_neue_eingabe(self):
        """Rezept sagt "nuesse" (Altbestand), Profil sagt "schalenfruechte"."""
        rezept = _recipe("Nusskuchen", allergens=["nuesse"])
        assert _filter([rezept], ["schalenfruechte"]) == []


class TestReihenfolge:
    def test_allergen_ohne_tag_wird_ausgeschlossen(self):
        """Der eigentliche Bug: allergens=["gluten"], kein Gluten-Tag."""
        rezept = _recipe("Spätzle-Pfanne", allergens=["gluten", "milch"], tags=["vegetarisch"])
        assert _recipe_allergen_keys(rezept) == {"gluten", "milch"}
        assert _filter([rezept], ["gluten"]) == []

    def test_tag_zaehlt_nur_ohne_befund(self):
        rezept = _recipe("Alte Karte", allergens=[], tags=["gluten"])
        assert _filter([rezept], ["gluten"]) == []

    def test_leeres_array_ist_keine_freigabe(self):
        """allergens=[] + Gluten-Zutat: die Heuristik muss greifen."""
        rezept = _recipe("Unbestaetigte Lasagne", allergens=[])
        out = _filter([rezept], ["gluten"], {rezept.id: [("Weizenmehl", "Getreide")]})
        assert out == []

    def test_unbekannt_ohne_allergen_bleibt(self):
        rezept = _recipe("Gemüsepfanne", allergens=[])
        out = _filter([rezept], ["gluten"], {rezept.id: [("Zucchini", "Gemüse")]})
        assert out == [rezept]


class TestGlutenPlan:
    """AK: Allergie "gluten" -> kein Rezept mit gluten in allergens im Plan."""

    def test_lasagne_und_spaghetti_fliegen_raus(self):
        lasagne = _recipe("Lasagne", allergens=["gluten", "milch"])
        spaghetti = _recipe("Spaghetti Bolognese", allergens=["gluten"])
        salat = _recipe("Bunter Salat", allergens=[])
        out = _filter(
            [lasagne, spaghetti, salat],
            ["gluten"],
            {
                lasagne.id: [("Tomaten", "Gemüse")],
                spaghetti.id: [("Rinderhack", "Fleisch")],
                salat.id: [("Kopfsalat", "Gemüse")],
            },
        )
        assert [r.title for r in out] == ["Bunter Salat"]
        assert all("gluten" not in (r.allergens or []) for r in out)

    def test_gluten_allergie_laesst_nur_glutenfreie_durch(self):
        rezepte = [
            _recipe("Lasagne", allergens=["gluten"]),
            _recipe("Spaghetti", allergens=["gluten", "ei"]),
            _recipe("Gemüsecurry", allergens=["sellerie"]),
            _recipe("Obstsalat", allergens=[]),
        ]
        out = _filter(rezepte, ["Gluten"])
        assert {r.title for r in out} == {"Gemüsecurry", "Obstsalat"}


class TestNegativprobe:
    def test_genussmittel_ist_kein_nuss_treffer(self):
        """„Genussmittel" beginnt mit „genus", nicht mit einem Nuss-Stamm."""
        rezept = _recipe("Genussmittel-Probe", allergens=[])
        out = _filter(
            [rezept],
            ["schalenfruechte"],
            {rezept.id: [("Genussmittel", "Sonstiges")]},
        )
        assert out == [rezept]
        assert _recipe_allergen_keys(rezept) is None
