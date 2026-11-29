
-- Cook-Once-Gerichte unter 30 Minuten sind Suppen, Pfannen, Auflaeufe und
-- Currys - die kocht man im Dezember genauso wie im Juli. Das "sommer"-Tag
-- schloss sie ueber den harten Saisonfilter im Winter aus, wodurch zu wenige
-- budgetkonforme Cook-Once-Rezepte uebrig blieben (G3).
-- Anwenden:
--   docker exec -i sprossa-test-db psql -U sprossa -d sprossa_test \
--     -v ON_ERROR_STOP=1 < backend/scripts/fix_cookonce_saison.sql
BEGIN;
UPDATE recipes
   SET tags = array_append(array_remove(tags, 'sommer'), 'saisonal')
 WHERE cook_once_eat_twice
   AND COALESCE(prep_time_minutes, 0) + COALESCE(cook_time_minutes, 0) <= 30
   AND 'sommer' = ANY(tags)
   AND NOT ('winter' = ANY(tags));
COMMIT;
