
-- Fischgerichte sind ganzjaehrig verfuegbar (TK-Lachs, Konserven, Zuchtfisch).
-- Als "sommer" getaggt schliesst sie der Saisonfilter im Winter komplett aus.
-- Anwenden:
--   docker exec -i sprossa-test-db psql -U sprossa -d sprossa_test \
--     -v ON_ERROR_STOP=1 < backend/scripts/fix_fisch_saison.sql
BEGIN;
UPDATE recipes
   SET tags = array_append(array_remove(tags, 'sommer'), 'saisonal')
 WHERE 'fisch' = ANY(tags) AND 'sommer' = ANY(tags);
COMMIT;
