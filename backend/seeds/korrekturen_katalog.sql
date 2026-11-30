-- S-04/S-02: Fehler aus dem Katalog-Audit beheben
-- Belege: backend/seeds/datenqualitaet_bericht.md
BEGIN;

-- 1) Tippfehler in Titeln
UPDATE recipes SET title = 'Leipziger Allerlei'
 WHERE title = 'Leipziger Allerei';
UPDATE recipes SET title = 'Chorizo-Quesadillas mit Avocado'
 WHERE title = 'Chorizo-Queasadillas mit Avocado';
UPDATE recipes SET title = 'Quesadillas mit Mais, Bohnen und Käse'
 WHERE title = 'Quesadillas mit Mais, Bohnen und Kässe';

-- 2) Falsche Kuechen-Tags
-- Tortilla Espanola ist ein spanisches Gericht. Spanisch ist keine Kueche der
-- App; "mexikanisch" ist schlicht falsch. Wir setzen den neutralen Tag
-- "europaesich" nicht ein, sondern entfernen die falsche Zuordnung und
-- behalten nur die sachlichen Eigenschaften.
UPDATE recipes SET tags = array_remove(tags, 'mexikanisch')
 WHERE title ILIKE 'Tortilla Española%';

-- Currys: deutsch -> asiatisch, Tajine/Bowl/Salat -> orientalisch
UPDATE recipes SET tags = (array_remove(tags, 'deutsch') || ARRAY['asiatisch'])::varchar[]
 WHERE title IN ('Hähnchen-Curry mit Basmatireis', 'Rotes Linsen-Curry mit Reis');
UPDATE recipes SET tags = (array_remove(tags, 'deutsch') || ARRAY['orientalisch'])::varchar[]
 WHERE title LIKE 'Lamm-Tajine%';
-- Marokkanischer Kichererbsen-Salat ohne Kueche-Tag
UPDATE recipes SET tags = (tags || ARRAY['orientalisch'])::varchar[]
 WHERE title LIKE 'Marokkanischer Kichererbsen-Salat%' AND NOT ('orientalisch' = ANY(tags));

COMMIT;
