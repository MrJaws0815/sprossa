"""NUT-017: Welche Gerichte gelten als Abendessen?

Der Testbericht hat 62-kcal-Hauptgerichte angeprangert. Die erste Fassung hat
deshalb alles unter 250 kcal aus dem Plan geworfen — und damit auch Suppen,
die ein vollwertiges Abendessen sind. Seit der Rückmeldung gilt für Suppen
eine eigene, tiefere Untergrenze.
"""

from app.services.nutrition import (
    MIN_KCAL_HAUPTGERICHT,
    MIN_KCAL_SUPPE,
    ist_suppe,
    mindest_kcal,
)


def test_suppe_wird_auch_ohne_tag_erkannt() -> None:
    """Die Kürbissuppe trägt die Tags einer Pasta — nur der Titel verrät sie."""
    assert ist_suppe("Cremige Hokkaido-Kürbissuppe")
    assert ist_suppe("Miso-Suppe mit Tofu", ["asiatisch", "suppe"])
    assert ist_suppe("Linseneintopf", []) is False


def test_suppe_darf_leicht_sein() -> None:
    """108 kcal Miso-Suppe ist ein Abendessen, 108 kcal Spiegelei nicht."""
    assert mindest_kcal("Miso-Suppe mit Tofu und Frühlingszwiebeln") == MIN_KCAL_SUPPE
    assert mindest_kcal("Rührei mit Tomaten") == MIN_KCAL_HAUPTGERICHT
    assert MIN_KCAL_SUPPE < MIN_KCAL_HAUPTGERICHT


def test_leichte_gerichte_bleiben_im_plan() -> None:
    """Suppen, Salat und Rührei sind Abendessen, nicht Ausschlussgründe.

    Die Untergrenze ist eine Notbremse gegen kaputte Daten (der Testbericht
    sah 62-kcal-Teller), nicht gegen leichte Gerichte.
    """
    katalog = [
        ("Miso-Suppe mit Tofu", 109.0),
        ("Suppe mit Tortellini in Brühe", 126.0),
        ("Cremige Hokkaido-Kürbissuppe", 195.0),
        ("Tabbouleh – Bulgur-Petersilien-Salat", 183.0),
        ("Frühlingskräuter-Rührei mit Sauerampfer", 193.0),
        ("Frühlingsgemüse-Wok mit jungen Kartoffeln", 203.0),
    ]
    for titel, kcal in katalog:
        assert kcal >= mindest_kcal(titel), f"{titel} darf nicht rausfliegen"


def test_kaputte_daten_bleiben_draussen() -> None:
    """Ein 62-kcal-„Rührei aus 8 Eiern" ist ein Datenfehler, kein Gericht."""
    assert 62.0 < mindest_kcal("Rührei mit Tomaten und Schnittlauch")
    assert 62.0 < mindest_kcal("Toast Hawaii")
