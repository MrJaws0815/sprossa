-- B-12: Falsche Zutaten-Kategorien korrigieren (idempotent).
-- Befund Review: Naturtofu stand unter 'Milchprodukte & Eier', frischer
-- Koriander unter 'Gewuerze'. Anwenden:
--   docker exec -i sprossa-test-db psql -U sprossa -d sprossa_test \
--     -v ON_ERROR_STOP=1 < backend/scripts/fix_ingredient_categories.sql
BEGIN;

UPDATE ingredients
   SET category = 'Sonstiges'
 WHERE name ILIKE '%tofu%'
   AND category IS DISTINCT FROM 'Sonstiges';

UPDATE ingredients
   SET category = 'Gemüse'
 WHERE (
         name ILIKE '%koriander%'
      OR name ILIKE '%petersilie%'
      OR (name ILIKE '%dill%'   AND name ILIKE '%frisch%')
      OR (name ILIKE '%minze%'  AND name ILIKE '%frisch%')
       )
   AND category IS DISTINCT FROM 'Gemüse';

COMMIT;
