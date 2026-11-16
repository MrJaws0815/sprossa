#!/usr/bin/env python3
"""Baut die Pinterest-Pin-Queue: Titel, Beschreibung, Board, Termin, URL.

20 Pins aus den Vorlagen, verteilt auf die fuenf Boards, zwei pro Woche
(Dienstag und Samstag, 10:00). Jeder Pin bekommt ein eigenes utm_content,
damit im Dashboard sichtbar ist, welcher Pin Waitlist-Eintraege bringt.

Ergebnis: tmp/pin_queue.json
"""
import json
import re
from datetime import date, timedelta
from pathlib import Path

DIST = Path("/home/mrjaws/monatsmenue/dist/pins")
# Nicht in tmp/: der Ordner wird gepruned (Dateien nach 24h weg). Die Queue
# muss ueber Wochen halten, der Cron-Job liest sie zweimal pro Woche.
OUT = Path("/home/mrjaws/monatsmenue/data/pin_queue.json")
BASE = "https://sprossa.de/media/pins/vorlagen"
UTM = ("https://www.sprossa.de/?utm_source=pinterest&utm_medium=pin"
       "&utm_campaign=early_access&utm_content={slug}")

# Board-IDs aus der Pinterest-API
BOARDS = {
    "familie": "1100496927636418633",
    "plan": "1100496927636418634",
    "einkauf": "1100496927636418635",
    "cookonce": "1100496927636418636",
    "saison": "1100496927636418637",
}

# pin -> (board, titel, beschreibung, slug)
PINS = {
    1: ("familie", "Cremige Kürbissuppe ohne Sahne: Herbstessen für die Familie",
        "Süß, cremig und ohne Sahne – die Hokkaido-Kürbissuppe steht in 45 Minuten auf dem Tisch und reicht für vier. Sprossa plant solche Gerichte in euren Monat, mit Zutaten aus dem deutschen Supermarkt und einer Einkaufsliste, die alles zusammenfasst. Kostenlosen Early Access sichern.",
        "kuerbissuppe_11"),
    2: ("familie", "Monatsplan für Familien: in 3 Schritten entspannt kochen",
        "Profil anlegen, Plan generieren, einkaufen gehen – mehr braucht es nicht. Sprossa erstellt einen Monatsplan, der zu euren Kindern, Allergien und eurem Zeitbudget passt. Danach steht jeden Abend eine Antwort auf die Frage bereit. Jetzt Early Access sichern.",
        "sofunktioniert_12"),
    3: ("einkauf", "Einkaufsliste nach Supermarkt sortiert: Gemüse, Frische, Kühlregal",
        "Nie wieder dreimal an derselben Regalreihe vorbei: Sprossa sortiert die Einkaufsliste nach dem Weg durch den Laden. Alle Zutaten aus dem Monatsplan in einer Liste, abhakbar. Kostenlosen Early Access sichern.",
        "einkauf_snippet_13"),
    4: ("familie", "Vorher Zettelchaos, nachher ein Plan: Familienessen organisieren",
        "Was kochen wir? Zettelwirtschaft, vergessene Zutaten, Stress um 18 Uhr. Mit Sprossa steht der ganze Monat vorher fest – digitaler Plan, Liste dabei, alles im Blick. Jetzt Early Access sichern.",
        "vorhernachher_14"),
    5: ("plan", "Spaghetti Carbonara in 22 Minuten: Feierabendessen für vier",
        "Ein Gericht, das in 22 Minuten fertig ist und vier satt macht – ohne Fertigsoße. Sprossa plant schnelle Gerichte genau dann ein, wenn der Tag voll ist. Kostenlosen Early Access sichern.",
        "carbonara_15"),
    6: ("plan", "Der ganze Monat auf einen Blick: Rezepte, die mitwachsen",
        "Ein Monatsplan statt sieben Tagesentscheidungen. Sprossa wählt saisonale Rezepte, passt sie an die Familie an und erzeugt daraus eine Einkaufsliste. Jetzt Early Access sichern.",
        "monat_klug_16"),
    7: ("einkauf", "Planen spart Geld: weniger Spontankäufe, weniger Wegwerfen",
        "Wer vorher weiß, was gekocht wird, kauft gezielter ein. Sprossa fasst alle Zutaten des Monats in einer Liste zusammen – nach Abteilungen sortiert, ohne doppelte Posten. Kostenlosen Early Access sichern.",
        "planen_sparen_17"),
    8: ("plan", "Vom Stress zum Flow: Familienessen mit Plan",
        "Statt jeden Abend neu zu entscheiden, steht der Monat. Das nimmt Druck aus dem Feierabend und bringt Ruhe in die Küche. Sprossa plant vor – mit Rezepten, die zur Familie passen. Jetzt Early Access sichern.",
        "stress_flow_18"),
    9: ("einkauf", "Quinoa Bowl für zwei Tage: einmal kochen, zweimal essen",
        "Bowl vorbereiten, morgen mitnehmen oder aufwärmen – 35 Minuten Aufwand für zwei Abende. Sprossa plant solche Gerichte bewusst ein und rechnet die Portionen so, dass am zweiten Abend nichts fehlt.",
        "quinoabowl_19"),
    10: ("plan", "Aus dem Plan wird die Liste: eine Einkaufsliste für alles",
        "Der Monatsplan erzeugt die Einkaufsliste automatisch – mit Mengen, die zu den Portionen passen. Kein Abschreiben, kein Zusammenzählen. Kostenlosen Early Access sichern.",
        "plan_liste_20"),
    11: ("einkauf", "Einkaufen wie ein Profi: ein Weg, alles dabei",
        "Die Liste führt einmal durch den Laden statt dreimal hin und zurück. Gruppiert nach Obst und Gemüse, Frische, Kühlregal und Vorrat. Jetzt Early Access sichern.",
        "profi_einkauf_21"),
    12: ("familie", "Kinder in die Küche: gemeinsam vorbereiten entspannt den Abend",
        "Wer mitschneiden darf, isst eher mit. Sprossa-Rezepte haben Schritte, die Kinder übernehmen können – und einen Kindertipp bei jedem Gericht. Kostenlosen Early Access sichern.",
        "kinder_tipp_22"),
    13: ("cookonce", "Chili con Carne für zwei Tage: ein Topf, zwei Abende",
        "65 Minuten kochen, zwei Abende essen. Das Chili wird am zweiten Tag besser – und ihr spart einen kompletten Kochabend. Sprossa plant Cook-once-Gerichte fest im Monat ein.",
        "chili_23"),
    14: ("cookonce", "Cook once, eat twice: warum Reste kein Zufall sein sollten",
        "Reste entstehen sonst aus Zufall – oder gar nicht. Sprossa plant die zweite Portion von Anfang an mit, statt sie übrig zu lassen. Vier solcher Gerichte im Monat sind vier geschenkte Abende.",
        "cookonce_24"),
    15: ("cookonce", "Clever kaufen für zwei Tage: die doppelte Portion einplanen",
        "Wer für zwei Abende kocht, kauft einmal ein. Die Einkaufsliste zeigt die doppelte Menge direkt an – kein Nachkaufen am zweiten Tag. Kostenlosen Early Access sichern.",
        "doppelt_kaufen_25"),
    16: ("familie", "Reste sind kein Problem: was am zweiten Tag besser schmeckt",
        "Eintopf, Chili, Auflauf: viele Gerichte gewinnen über Nacht. Sprossa markiert sie im Plan und sagt, was sich am nächsten Tag lohnt. Jetzt Early Access sichern.",
        "reste_tipp_26"),
    17: ("saison", "Kürbis-Pasta mit Salbei in 15 Minuten: Herbst auf dem Teller",
        "Kürbis, Salbei, Parmesan – ein Herbstgericht, das in 15 Minuten fertig ist. Sprossa plant saisonale Gerichte dann ein, wenn die Zutaten wirklich gut sind. Kostenlosen Early Access sichern.",
        "kuerbispasta_27"),
    18: ("saison", "Saisonal kochen: warum der Kalender den Geschmack bestimmt",
        "Kürbis im Herbst, Grünkohl im Winter, Spargel im Frühling. Sprossa richtet den Monatsplan nach der Saison aus – günstiger, besser und nachhaltiger. Jetzt Early Access sichern.",
        "saisonal_28"),
    19: ("saison", "Saisonale Einkaufsliste: was gerade wirklich gut ist",
        "Die Einkaufsliste zeigt, was gerade Saison hat, statt Erdbeeren im Dezember. Alles in einer Liste, nach Abteilungen sortiert. Kostenlosen Early Access sichern.",
        "saison_liste_29"),
    20: ("familie", "Immer dasselbe war gestern: Abwechslung ohne Aufwand",
        "Nudeln mit Soße, jede Woche. Sprossa bringt Abwechslung in den Monat, ohne dass ihr euch etwas ausdenken müsst – 477 Rezepte, passend zu euren Vorlieben. Jetzt Early Access sichern.",
        "abwechslung_30"),
}

# Zwei Termine pro Woche: Dienstag und Samstag, 10:00
START = date(2026, 11, 17)
TERMINE = []
d = START
while len(TERMINE) < 20:
    if d.weekday() in (1, 5):  # Di=1, Sa=5
        TERMINE.append(d)
    d += timedelta(days=1)


def dateiname(n: int) -> str:
    treffer = sorted(DIST.glob(f"pin-{n:02d}-*.png"))
    return treffer[0].name if treffer else ""


def main() -> int:
    queue = []
    for n in range(1, 21):
        board_key, titel, beschreibung, slug = PINS[n]
        datei = dateiname(n)
        if not datei:
            print(f"Pin {n}: keine Datei")
            continue
        queue.append({
            "pin": n,
            "board_key": board_key,
            "board_id": BOARDS[board_key],
            "datei": datei,
            "url": f"{BASE}/{datei}",
            "link": UTM.format(slug=slug),
            "title": titel,
            "description": beschreibung,
            "run_at": f"{TERMINE[n-1].isoformat()}T10:00:00+01:00",
        })

    OUT.write_text(json.dumps(queue, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{len(queue)} Pins in der Queue\n")
    for q in queue:
        print(f"  {q['run_at'][:10]}  {q['title'][:52]:54s} {len(q['description'])} Zeichen")
    # Zeichenlimits
    lang = [q["pin"] for q in queue if len(q["title"]) > 100 or len(q["description"]) > 500]
    print("\nZeichenlimit verletzt:", lang or "keine")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
