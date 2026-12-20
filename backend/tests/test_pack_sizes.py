"""Tests für Kaufmengen/Packungsgrößen (AP-11)."""
from app.services.pack_sizes import kaufmenge, packung


def test_butter_300_gramm_ergibt_zwei_packungen():
    kauf = kaufmenge(300, "g", "Butter", "Milchprodukte & Eier")
    assert kauf is not None
    assert kauf["packs"] == 2
    assert kauf["total"] == 500
    assert kauf["hint"] == "2 × 250 g"


def test_exakte_packungsmenge_kein_hinweis():
    """250 g Butter = genau eine Packung → kein zusätzlicher Text."""
    assert kaufmenge(250, "g", "Butter", "Milchprodukte & Eier") is None


def test_milch_in_litern():
    kauf = kaufmenge(1200, "ml", "Milch", "Milchprodukte & Eier")
    assert kauf is not None
    assert kauf["packs"] == 2
    assert kauf["hint"] == "2 × 1.000 ml"


def test_gewuerz_nutzt_kategorie_vorgabe():
    kauf = kaufmenge(7, "g", "Kurkuma", "Gewürze")
    assert kauf is not None
    assert kauf["packs"] == 1
    assert kauf["pack_size"] == 50


def test_nicht_packbare_einheiten_bleiben_leer():
    assert kaufmenge(2, "Bund", "Petersilie", "Gemüse") is None
    assert kaufmenge(3, "Zehen", "Knoblauch", "Gemüse") is None
    assert kaufmenge(1, "Prise", "Salz", "Gewürze") is None


def test_unbekannte_kategorie_ohne_einzelwert():
    assert packung("Drachenfruchtpulver", "Sonstiges", "g") is None


def test_eier_werden_gezaehlt():
    """6er-Pack ist die gängige Kleinpackung (Rewe-Bio-Eier 6 Stück)."""
    kauf = kaufmenge(8, "Stück", "Eier", "Milchprodukte & Eier")
    assert kauf is not None
    assert kauf["packs"] == 2
    assert kauf["hint"] == "2 × 6 Stück"


def test_menge_null_oder_negativ():
    assert kaufmenge(0, "g", "Butter", "Milchprodukte & Eier") is None
    assert kaufmenge(-5, "g", "Butter", "Milchprodukte & Eier") is None
