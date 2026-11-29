
-- Pasta, Risotto und Gnocchi sind ganzjaehrig. Das "sommer"-Tag schloss sie
-- im Winter durch den harten Saisonfilter aus, wodurch die gewaehlte Kueche
-- "italienisch" in vier von fuenf Wochen gar nicht im Plan auftauchte (B-04).
-- Anwenden:
--   docker exec -i sprossa-test-db psql -U sprossa -d sprossa_test \
--     -v ON_ERROR_STOP=1 < backend/scripts/fix_italienisch_saison.sql
BEGIN;
UPDATE recipes
   SET tags = array_append(array_remove(tags, 'sommer'), 'saisonal')
 WHERE 'italienisch' = ANY(tags)
   AND COALESCE(prep_time_minutes, 0) + COALESCE(cook_time_minutes, 0) <= 45
   AND 'sommer' = ANY(tags)
   AND NOT ('winter' = ANY(tags) OR 'herbst' = ANY(tags));
COMMIT;
