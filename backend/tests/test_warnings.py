"""Tests für den Rückruf-Abgleich (AP-10) – reine Funktionen, ohne Netz."""
from datetime import datetime, timezone

from app.services.warnings import finde_treffer, normalisiere, parse_rss


class _Warnung:
    def __init__(self, title, reason=None, company=None, published_at=None, url=None):
        self.id = "w1"
        self.title = title
        self.reason = reason
        self.company = company
        self.published_at = published_at or datetime(2026, 12, 18, tzinfo=timezone.utc)
        self.url = url or "https://www.lebensmittelwarnung.de/x"


def test_normalisierung_umlaute_und_sonderzeichen():
    assert normalisiere("Käse-Spätzle") == "kase spatzle"
    assert normalisiere("Müsli") == "musli"
    assert normalisiere("Straße") == "strasse"
    assert normalisiere("  Bio „Müsli“  ") == "bio musli"


def test_treffer_bei_identischem_wort():
    warnungen = [_Warnung("K-Classic Spinat gehackt, erntefrisch tiefgefroren")]
    treffer = finde_treffer([("item-1", "Spinat")], warnungen)
    assert len(treffer) == 1


def test_butter_trifft_nicht_butterbiscuits():
    """Strikte Wortgleichheit: kein Alarm bei ähnlichen Produktnamen."""
    warnungen = [_Warnung("Kägi Butterbiscuits")]
    assert finde_treffer([("item-1", "Butter")], warnungen) == []


def test_kreuzkuemmel_trifft_nicht_kuemmel():
    warnungen = [_Warnung("Knackwurst ohne Kümmel")]
    assert finde_treffer([("item-1", "Kreuzkümmel (gemahlen)")], warnungen) == []


def test_kein_treffer_bei_unbeteiligten_zutaten():
    warnungen = [_Warnung("Fenchelsalami 150 Gramm")]
    assert finde_treffer([("item-1", "Tomaten"), ("item-2", "Reis")], warnungen) == []


def test_generische_woerter_loesen_keinen_alarm_aus():
    warnungen = [_Warnung("Verschiedene Sorten Frischkäse 200 Gramm Packung")]
    treffer = finde_treffer([("item-1", "Butter")], warnungen)
    assert treffer == []


def test_parse_rss_liest_titel_grund_und_datum():
    xml = """<?xml version="1.0"?><rss><channel><item>
    <title>Testwurst 100 Gramm</title>
    <link>https://www.lebensmittelwarnung.de/meldung/1</link>
    <pubDate>Fri, 18 Dec 2026 15:10:00 +0100</pubDate>
    <description><![CDATA[Grund der Meldung: Fremdkörper  Haltbarkeit: 25.12.2026
    Hersteller / Inverkehrbringer: Test GmbH, Berlin]]></description>
    <guid>https://www.lebensmittelwarnung.de/meldung/1</guid>
    </item></channel></rss>"""
    daten = parse_rss(xml)
    assert len(daten) == 1
    d = daten[0]
    assert d["title"] == "Testwurst 100 Gramm"
    assert d["reason"] == "Fremdkörper"
    assert d["company"].startswith("Test GmbH")
    assert d["published_at"].year == 2026
