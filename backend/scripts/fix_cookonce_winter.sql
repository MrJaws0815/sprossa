-- Saisonalitaet der Kochtag-Rezepte korrigieren (Befund 01.12.2026).
-- Diese fuenf Gerichte sind im Winter problemlos kochbar, waren aber nur mit
-- Fruehling/Sommer/Herbst getaggt. Folge: der Cook-Once-Vorrat schrumpfte im
-- Dezember auf vier Gerichte und es gab nur noch ein Paar pro Woche.
-- Idempotent: 'winter' wird nur ergaenzt, wenn es fehlt.
UPDATE recipes
SET tags = array_append(tags, 'winter')
WHERE title IN (
    'Hähnchen-Curry mit Basmatireis',
    'Linsen-Bolognese mit Vollkorn-Spaghetti',
    'Rinderhack-Bolognese mit Vollkorn-Spaghetti',
    'Cremige Hokkaido-Kürbissuppe',
    'Kartoffel-Gemüse-Auflauf mit Crème fraîche'
)
AND NOT ('winter' = ANY(tags));

-- Kontrolle: wintertaugliche Kochtag-Rezepte im 45-Minuten-Budget
SELECT count(*) AS kochtag_vorrat_winter
FROM recipes
WHERE cook_once_eat_twice
  AND coalesce(prep_time_minutes, 0) + coalesce(cook_time_minutes, 0) <= 45
  AND (
        'winter' = ANY(tags)
        OR NOT (tags && ARRAY['frühling', 'sommer', 'herbst']::varchar[])
      );
