"""SPR-021: Tag 'schnell' aus den Seed-Quelldateien entfernen, wo prep+cook > 30 Min.

Ohne --apply nur zaehlen. Schreibt in BEIDE seed_data-Verzeichnisse (Repo-Root und
backend/), damit ein spaeterer Seed die Regel nicht zurueckholt.
"""
import json, sys
from pathlib import Path

ROOT = Path("/home/mrjaws/monatsmenue")
DATEIEN = [
    ROOT / "seed_data" / "recipes.json",
    ROOT / "seed_data" / "recipes_sammlung.json",
    ROOT / "seed_data" / "recipes_winter_co_2026.json",
    ROOT / "backend" / "seed_data" / "recipes.json",
    ROOT / "backend" / "seed_data" / "recipes_sammlung.json",
    ROOT / "backend" / "seed_data" / "recipes_winter_co_2026.json",
]
APPLY = "--apply" in sys.argv
LIMIT = 30


def entferne(daten):
    """Entfernt 'schnell' bei zu langer Gesamtzeit. Gibt (Anzahl, Titel) zurueck."""
    n, titel = 0, []
    for r in daten if isinstance(daten, list) else []:
        tags = r.get("tags") or []
        if "schnell" not in tags:
            continue
        total = (r.get("prep_time_minutes") or 0) + (r.get("cook_time_minutes") or 0)
        if total > LIMIT:
            tags = [t for t in tags if t != "schnell"]
            if APPLY:
                r["tags"] = tags
            n += 1
            titel.append(f"{r.get('title')} ({total} Min)")
    return n, titel


gesamt = 0
for pfad in DATEIEN:
    if not pfad.exists():
        print(f"  fehlt: {pfad.relative_to(ROOT)}")
        continue
    daten = json.loads(pfad.read_text(encoding="utf-8"))
    n, titel = entferne(daten)
    gesamt += n if "backend/" not in str(pfad.relative_to(ROOT)) else 0
    print(f"  {pfad.relative_to(ROOT)}: {n} Rezepte {'geändert' if APPLY else 'würden geändert'}")
    if APPLY and n:
        pfad.write_text(json.dumps(daten, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for t in titel[:3]:
        print(f"      - {t}")

print(f"\n{'Angewendet' if APPLY else 'Dry-Run'}: {gesamt} Rezepte in seed_data (Root-Zählung)")
