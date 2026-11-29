"""F-05/F-06: Rezepte mit Anzeigenamen anreichern.

Die API liefert weiterhin die Roh-Slugs (stabil fuer Filter), zusaetzlich
aber `tag_labels` und `allergen_labels` in Klartext - das UI muss keine
eigene Uebersetzungstabelle pflegen.
"""

from __future__ import annotations

from app.core.allergens import anzeige as allergen_anzeige
from app.core.tags import anzeige as tag_anzeige


def tags_anzeigen(tags: list[str] | None) -> list[str]:
    return [tag_anzeige(t) for t in (tags or [])]


def allergene_anzeigen(allergene: list[str] | None) -> list[str]:
    return [allergen_anzeige(a) for a in (allergene or [])]


def anreichern(recipe) -> dict:
    """Ergaenzt ein ORM-Rezept um die Anzeigenamen (ohne es zu veraendern)."""
    d = {
        "tag_labels": tags_anzeigen(list(recipe.tags or [])),
        "allergen_labels": allergene_anzeigen(list(recipe.allergens or [])),
    }
    return d
