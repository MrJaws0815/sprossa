"""Tests für die OFF-Bewertung (AP-20) – reine Funktion, ohne Netz."""
from app.services.openfoodfacts import bewerte


def _produkt(**kwargs):
    basis = {
        "product_name_de": "Testprodukt",
        "nutriscore_grade": None,
        "nova_group": None,
        "labels_tags": [],
        "ingredients_text_de": None,
        "code": "123",
    }
    basis.update(kwargs)
    return basis


def test_bio_mit_gutem_nutriscore_und_kurzer_liste_ist_gruen():
    p = _produkt(
        nutriscore_grade="a",
        nova_group=1,
        labels_tags=["en:organic"],
        ingredients_text_de="Vollkornhaferflocken, Wasser",
    )
    erg = bewerte(p)
    assert erg["ampel"] == "gruen"
    assert erg["punkte"] == 100
    assert "Bio-Siegel" in erg["kriterien"]
    assert "kurze Zutatenliste" in " ".join(erg["kriterien"])


def test_ultraverarbeitet_mit_zucker_vorne_wird_rot_oder_gelb():
    p = _produkt(
        nutriscore_grade="e",
        nova_group=4,
        labels_tags=[],
        ingredients_text_de="Zucker, Palmfett, Kakaobutter, Molkenpulver, Emulgator, Aroma, Salz, Milchzucker, Haselnüsse, Vanillin, Stabilisator, Säuerungsmittel, Farbstoff, Trennmittel, Antioxidationsmittel, Gewürz",
    )
    erg = bewerte(p)
    assert erg["ampel"] in {"rot", "gelb"}
    assert any("Zucker an Stelle 1" in w for w in erg["warnungen"])
    assert any("stark verarbeitet" in w for w in erg["warnungen"])


def test_ohne_nutriscore_nie_rot():
    """Ohne Nutri-Score fehlt das Nährwert-Signal (z. B. Butter/Öl) – höchstens gelb."""
    p = _produkt(
        nutriscore_grade=None,
        nova_group=3,
        labels_tags=[],
        ingredients_text_de="Rahm, Milchsäurekulturen, Salz, Wasser, Emulgator, Aroma, Farbstoff, Stabilisator, Trennmittel, Antioxidationsmittel, Säuerungsmittel, Gewürz, Hefe, Zucker, Sirup, Glukose",
    )
    erg = bewerte(p)
    assert erg["ampel"] in {"gelb", "grau"}
    assert any("kein Nutri-Score" in w for w in erg["warnungen"])


def test_ohne_daten_kein_urteil():
    erg = bewerte(_produkt())
    assert erg["ampel"] == "grau"
    assert erg["datenlage"] < 50


def test_fairtrade_wird_erwaehnt_aber_nicht_als_bio_gezaehlt():
    p = _produkt(
        nutriscore_grade="b",
        nova_group=2,
        labels_tags=["en:fair-trade"],
        ingredients_text_de="Kakaobohnen, Rohrzucker, Kakaobutter",
    )
    erg = bewerte(p)
    assert "Fairtrade" in erg["kriterien"]
    assert "Bio-Siegel" not in erg["kriterien"]


def test_nutriscore_c_bringt_halbpunkte():
    p = _produkt(nutriscore_grade="c", nova_group=3, ingredients_text_de="Mehl, Wasser, Salz")
    erg = bewerte(p)
    assert erg["ampel"] in {"gelb", "gruen"}
    assert 40 <= erg["punkte"] <= 75
