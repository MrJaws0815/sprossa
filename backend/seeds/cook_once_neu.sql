-- Cook-Once-Eat-Twice Rezepte (15 neue Rezepte, Sprossa)
-- Zubereitung + Kochzeit je <= 30 Min., zum Aufwaermen am Folgetag geeignet
-- Verteilung: 5x Fleisch, 4x vegetarisch, 3x Fisch, 3x vegan
-- Kuechen (je 3x): deutsch, italienisch, mexikanisch, asiatisch, orientalisch

BEGIN;

-- 1) Zutaten anlegen (bei bestehendem Namen unveraendert)
INSERT INTO ingredients (id, name, category, unit_default) VALUES
  ('22222222-0000-0000-0000-000000000001', 'Apfelessig', 'Vorrat & Konserven', 'EL'),
  ('22222222-0000-0000-0000-000000000002', 'Basilikum (frisch)', 'Gemüse', 'Bund'),
  ('22222222-0000-0000-0000-000000000003', 'Blattspinat (TK)', 'Tiefkühl', 'g'),
  ('22222222-0000-0000-0000-000000000004', 'Braune Linsen', 'Vorrat & Konserven', 'g'),
  ('22222222-0000-0000-0000-000000000005', 'Brokkoli', 'Gemüse', 'Stück'),
  ('22222222-0000-0000-0000-000000000006', 'Couscous', 'Vorrat & Konserven', 'g'),
  ('22222222-0000-0000-0000-000000000007', 'Eier', 'Milchprodukte & Eier', 'Stück'),
  ('22222222-0000-0000-0000-000000000008', 'Erbsen (TK)', 'Tiefkühl', 'g'),
  ('22222222-0000-0000-0000-000000000009', 'Frühlingszwiebeln', 'Gemüse', 'Stück'),
  ('22222222-0000-0000-0000-000000000010', 'Gekochter Reis (vom Vortag)', 'Vorrat & Konserven', 'g'),
  ('22222222-0000-0000-0000-000000000011', 'Gemüsebrühe', 'Gewürze', 'ml'),
  ('22222222-0000-0000-0000-000000000012', 'Geriebener Käse (Cheddar oder Mozzarella)', 'Milchprodukte & Eier', 'g'),
  ('22222222-0000-0000-0000-000000000013', 'Hackfleisch (gemischt)', 'Fleisch', 'g'),
  ('22222222-0000-0000-0000-000000000014', 'Honig', 'Vorrat & Konserven', 'EL'),
  ('22222222-0000-0000-0000-000000000015', 'Hähnchenbrust', 'Fleisch', 'g'),
  ('22222222-0000-0000-0000-000000000016', 'Ingwer', 'Gemüse', 'Stück'),
  ('22222222-0000-0000-0000-000000000017', 'Kabeljaufilet', 'Fisch', 'g'),
  ('22222222-0000-0000-0000-000000000018', 'Kartoffeln', 'Gemüse', 'Stück'),
  ('22222222-0000-0000-0000-000000000019', 'Kartoffeln (gekocht)', 'Gemüse', 'Stück'),
  ('22222222-0000-0000-0000-000000000020', 'Kichererbsen (Dose)', 'Vorrat & Konserven', 'Dose'),
  ('22222222-0000-0000-0000-000000000021', 'Kidneybohnen (Dose)', 'Vorrat & Konserven', 'Dose'),
  ('22222222-0000-0000-0000-000000000022', 'Knoblauch', 'Sonstiges', 'Zehe'),
  ('22222222-0000-0000-0000-000000000023', 'Kreuzkümmel', 'Gewürze', 'TL'),
  ('22222222-0000-0000-0000-000000000024', 'Lachsfilet ohne Haut', 'Fisch', 'Stück'),
  ('22222222-0000-0000-0000-000000000025', 'Limette', 'Obst', 'Stück'),
  ('22222222-0000-0000-0000-000000000026', 'Mais (Dose)', 'Vorrat & Konserven', 'Dose'),
  ('22222222-0000-0000-0000-000000000027', 'Mozzarella (gerieben)', 'Milchprodukte & Eier', 'g'),
  ('22222222-0000-0000-0000-000000000028', 'Möhren', 'Gemüse', 'Stück'),
  ('22222222-0000-0000-0000-000000000029', 'Olivenöl', 'Vorrat & Konserven', 'EL'),
  ('22222222-0000-0000-0000-000000000030', 'Oregano', 'Gewürze', 'TL'),
  ('22222222-0000-0000-0000-000000000031', 'Paprika (bunt)', 'Gemüse', 'Stück'),
  ('22222222-0000-0000-0000-000000000032', 'Paprikapulver', 'Gewürze', 'Prise'),
  ('22222222-0000-0000-0000-000000000033', 'Parmesan (gerieben)', 'Milchprodukte & Eier', 'g'),
  ('22222222-0000-0000-0000-000000000034', 'Passierte Tomaten', 'Vorrat & Konserven', 'ml'),
  ('22222222-0000-0000-0000-000000000035', 'Petersilie (gehackt)', 'Gemüse', 'EL'),
  ('22222222-0000-0000-0000-000000000036', 'Pfeffer', 'Gewürze', 'TL'),
  ('22222222-0000-0000-0000-000000000037', 'Reis (Basmati oder Jasmin)', 'Vorrat & Konserven', 'g'),
  ('22222222-0000-0000-0000-000000000038', 'Salsa', 'Vorrat & Konserven', 'g'),
  ('22222222-0000-0000-0000-000000000039', 'Salz', 'Gewürze', 'Prise'),
  ('22222222-0000-0000-0000-000000000040', 'Schwarze Bohnen (Dose)', 'Vorrat & Konserven', 'Dose'),
  ('22222222-0000-0000-0000-000000000041', 'Sojasauce', 'Vorrat & Konserven', 'EL'),
  ('22222222-0000-0000-0000-000000000042', 'Spaghetti', 'Vorrat & Konserven', 'g'),
  ('22222222-0000-0000-0000-000000000043', 'Tomaten (Dose)', 'Vorrat & Konserven', 'g'),
  ('22222222-0000-0000-0000-000000000044', 'Tomatenmark', 'Vorrat & Konserven', 'EL'),
  ('22222222-0000-0000-0000-000000000045', 'Tortillas', 'Sonstiges', 'Stück'),
  ('22222222-0000-0000-0000-000000000046', 'Zitronensaft', 'Obst', 'EL'),
  ('22222222-0000-0000-0000-000000000047', 'Zucchini', 'Gemüse', 'Stück'),
  ('22222222-0000-0000-0000-000000000048', 'Zuckerschoten', 'Gemüse', 'g'),
  ('22222222-0000-0000-0000-000000000049', 'Zwiebeln', 'Gemüse', 'Stück'),
  ('22222222-0000-0000-0000-000000000050', 'Öl', 'Vorrat & Konserven', 'TL')
ON CONFLICT (name) DO NOTHING;

-- 2) Rezepte anlegen
INSERT INTO recipes (id, household_id, title, description, servings, prep_time_minutes, cook_time_minutes, difficulty, instructions, image_url, source, is_public, kid_friendly_tip, cook_once_eat_twice, leftover_recipe_id, tags, created_at, recipe_role, allergens) VALUES
  ('11111111-0000-0000-0000-000000000001', '55d4189a-4f8c-4a01-9fc2-d7b2d2b206f4', 'Hackfleisch-Kartoffel-Pfanne mit Paprika', 'Schnelle Familienpfanne mit würzigem Hackfleisch, buntem Paprika und gebratenen Kartoffeln – lässt sich am nächsten Tag prima aufwärmen.', 4, 10, 20, 'einfach', '1. Kartoffeln in Scheiben schneiden und in der Hälfte des Öls goldbraun braten, beiseitestellen.
2. Zwiebeln fein würfeln, Paprika in Streifen schneiden.
3. Restliches Öl erhitzen, Zwiebeln glasig dünsten, Hackfleisch darin krümelig anbraten.
4. Tomatenmark und Paprikapulver einrühren und kurz mitrösten.
5. Paprika und Kartoffeln zugeben, mit Salz und Pfeffer abschmecken und 5 Min. durchziehen lassen.', NULL, 'Sprossa Redaktion', true, 'Die Kinder können die Paprika waschen und in Streifen schneiden.', true, NULL, ARRAY['deutsch','fleisch','pfanne','familie','kinderfreundlich','schnell','cook_once']::varchar[], now(), 'main', ARRAY[]::varchar[]),
  ('11111111-0000-0000-0000-000000000002', '55d4189a-4f8c-4a01-9fc2-d7b2d2b206f4', 'Hähnchen-Tomaten-Pasta mit Zucchini', 'Cremige Tomatenpasta mit zartem Hähnchen und Zucchini – ein italienischer Klassiker, der aufgewärmt noch besser schmeckt.', 4, 10, 15, 'einfach', '1. Spaghetti in Salzwasser bissfest kochen.
2. Hähnchenbrust in Streifen schneiden, in Olivenöl rundum anbraten.
3. Knoblauch fein hacken, Zucchini in halbe Scheiben schneiden und kurz mitbraten.
4. Passierte Tomaten und Oregano zugeben, 8 Min. köcheln lassen.
5. Spaghetti unterheben, mit Salz und Pfeffer abschmecken und mit Parmesan servieren.', NULL, 'Sprossa Redaktion', true, 'Kinder können den Parmesan reiben und über die Pasta streuen.', true, NULL, ARRAY['italienisch','fleisch','pasta','familie','schnell','cook_once']::varchar[], now(), 'main', ARRAY['gluten','laktose']::varchar[]),
  ('11111111-0000-0000-0000-000000000003', '55d4189a-4f8c-4a01-9fc2-d7b2d2b206f4', 'Hähnchen-Taco-Pfanne mit Mais und Paprika', 'Würzige mexikanische Hähnchenpfanne mit Mais, Paprika und Reis – kinderfreundlich abgeschmeckt und ideal zum Aufwärmen.', 4, 8, 17, 'einfach', '1. Reis nach Packungsanleitung garen.
2. Hähnchenbrust in Würfel schneiden, in Öl scharf anbraten.
3. Zwiebeln und Paprika in Streifen schneiden, zugeben und 5 Min. mitbraten.
4. Tomaten (Dose), Mais, Kreuzkümmel und Paprikapulver einrühren.
5. 8 Min. köcheln lassen, mit Salz und Pfeffer abschmecken und mit dem Reis servieren.', NULL, 'Sprossa Redaktion', true, 'Die Kinder dürfen den Mais abtropfen lassen und dazugeben.', true, NULL, ARRAY['mexikanisch','fleisch','pfanne','familie','kinderfreundlich','schnell','cook_once']::varchar[], now(), 'main', ARRAY[]::varchar[]),
  ('11111111-0000-0000-0000-000000000004', '55d4189a-4f8c-4a01-9fc2-d7b2d2b206f4', 'Hähnchen-Brokkoli-Wok mit Reis', 'Schneller asiatischer Wok mit Hähnchen, Brokkoli und einer milden Honig-Sojasauce – am Folgetag genauso lecker.', 4, 10, 15, 'einfach', '1. Reis nach Packungsanleitung garen.
2. Hähnchenbrust in Streifen schneiden.
3. Ingwer und Knoblauch fein hacken, Möhren in Scheiben schneiden.
4. Öl im Wok erhitzen, Hähnchen darin anbraten, Gemüse zugeben und 6 Min. pfannenrühren.
5. Sojasauce und Honig einrühren, 2 Min. durchziehen lassen und mit dem Reis servieren.', NULL, 'Sprossa Redaktion', true, 'Kinder können den Brokkoli in kleine Röschen zupfen.', true, NULL, ARRAY['asiatisch','fleisch','pfanne','familie','kinderfreundlich','schnell','cook_once']::varchar[], now(), 'main', ARRAY['soja']::varchar[]),
  ('11111111-0000-0000-0000-000000000005', '55d4189a-4f8c-4a01-9fc2-d7b2d2b206f4', 'Orientalischer Hähnchen-Kichererbsen-Eintopf mit Couscous', 'Wärmender Eintopf mit Hähnchen, Kichererbsen und Tomaten auf orientalische Art – perfekt zum Vorbereiten und Aufwärmen.', 4, 10, 20, 'mittel', '1. Zwiebeln und Knoblauch fein würfeln, in Olivenöl andünsten.
2. Hähnchenbrust in Würfel schneiden und rundum anbraten.
3. Tomaten (Dose), Kichererbsen, Gemüsebrühe, Kreuzkümmel und Paprikapulver zugeben.
4. 15 Min. köcheln lassen, mit Salz und Pfeffer abschmecken.
5. Couscous mit heißer Brühe quellen lassen, mit der Gabel auflockern und zum Eintopf servieren.', NULL, 'Sprossa Redaktion', true, 'Kinder können den Couscous mit der Gabel auflockern.', true, NULL, ARRAY['orientalisch','fleisch','eintopf','familie','cook_once']::varchar[], now(), 'main', ARRAY['gluten']::varchar[]),
  ('11111111-0000-0000-0000-000000000006', '55d4189a-4f8c-4a01-9fc2-d7b2d2b206f4', 'Lachs-Tomaten-Pasta', 'Fruchtige Tomatenpasta mit zartem Lachsfilet – schnell gemacht und am nächsten Tag wunderbar aufgewärmt.', 4, 8, 15, 'einfach', '1. Spaghetti in Salzwasser bissfest kochen.
2. Knoblauch fein hacken, Zucchini in Scheiben schneiden und in Olivenöl anbraten.
3. Passierte Tomaten zugeben und 8 Min. köcheln lassen.
4. Lachsfilet in Würfel schneiden, zugeben und 4 Min. sanft garen.
5. Mit Zitronensaft, Salz und Pfeffer abschmecken und die Spaghetti unterheben.', NULL, 'Sprossa Redaktion', true, 'Kinder können die Zucchini waschen und mit dem Kochlöffel umrühren.', true, NULL, ARRAY['italienisch','fisch','pasta','familie','schnell','cook_once']::varchar[], now(), 'main', ARRAY['gluten','fisch']::varchar[]),
  ('11111111-0000-0000-0000-000000000007', '55d4189a-4f8c-4a01-9fc2-d7b2d2b206f4', 'Lachs-Teriyaki-Reis-Pfanne', 'Milde asiatische Reis-Pfanne mit Lachs, Zuckerschoten und einer leichten Teriyaki-Note – ideal fürs Meal Prep.', 4, 10, 15, 'mittel', '1. Reis nach Packungsanleitung garen.
2. Sojasauce und Honig zu einer Sauce verrühren.
3. Lachsfilet in Würfel schneiden, in Öl kurz anbraten und herausnehmen.
4. Ingwer und Zuckerschoten im Wok 4 Min. pfannenrühren.
5. Lachs und Sauce zugeben, 3 Min. garen und mit Frühlingszwiebeln über dem Reis servieren.', NULL, 'Sprossa Redaktion', true, 'Die Kinder können die Frühlingszwiebeln waschen und in Ringe schneiden.', true, NULL, ARRAY['asiatisch','fisch','pfanne','familie','schnell','cook_once']::varchar[], now(), 'main', ARRAY['fisch','soja']::varchar[]),
  ('11111111-0000-0000-0000-000000000008', '55d4189a-4f8c-4a01-9fc2-d7b2d2b206f4', 'Orientalisches Fischfilet mit Kichererbsen und Reis', 'Zartes Kabeljaufilet in würziger Tomaten-Kichererbsen-Sauce mit Reis – ein Eintopfgericht, das am Folgetag besonders gut schmeckt.', 4, 8, 17, 'mittel', '1. Reis nach Packungsanleitung garen.
2. Zwiebeln und Knoblauch fein würfeln, in Olivenöl andünsten.
3. Tomaten (Dose), Kichererbsen und Kreuzkümmel zugeben und 8 Min. köcheln lassen.
4. Kabeljaufilet in Stücke schneiden und 6 Min. in der Sauce sanft garen.
5. Mit Zitronensaft und Salz abschmecken und mit dem Reis servieren.', NULL, 'Sprossa Redaktion', true, 'Kinder können den Reis umrühren und den Teller am Ende mit Petersilie bestreuen.', true, NULL, ARRAY['orientalisch','fisch','pfanne','familie','schnell','cook_once']::varchar[], now(), 'main', ARRAY['fisch']::varchar[]),
  ('11111111-0000-0000-0000-000000000009', '55d4189a-4f8c-4a01-9fc2-d7b2d2b206f4', 'Kartoffel-Paprika-Pfanne mit Rührei', 'Deftiges Bauernfrühstück mit Kartoffeln, Paprika und cremigem Rührei – ein vegetarischer Familienklassiker zum Aufwärmen.', 4, 10, 20, 'einfach', '1. Kartoffeln in Scheiben schneiden und in der Hälfte des Öls goldbraun braten.
2. Zwiebeln und Paprika in Streifen schneiden und 6 Min. mitbraten.
3. Eier verquirlen, mit Salz und Pfeffer würzen.
4. Restliches Öl zugeben, Eiermasse darübergießen und bei kleiner Hitze stocken lassen.
5. Mit der Gabel durchziehen und mit gehackter Petersilie bestreuen.', NULL, 'Sprossa Redaktion', true, 'Kinder können die Eier aufschlagen und mit einer Gabel verquirlen.', true, NULL, ARRAY['deutsch','vegetarisch','pfanne','familie','kinderfreundlich','schnell','cook_once']::varchar[], now(), 'main', ARRAY['ei']::varchar[]),
  ('11111111-0000-0000-0000-000000000010', '55d4189a-4f8c-4a01-9fc2-d7b2d2b206f4', 'Cremige Tomaten-Zucchini-Pasta mit Mozzarella', 'Schnelle italienische Pasta mit Zucchini, fruchtiger Tomatensauce und geschmolzenem Mozzarella – vegetarisch und familientauglich.', 4, 8, 15, 'einfach', '1. Spaghetti in Salzwasser bissfest kochen.
2. Knoblauch fein hacken, Zucchini in Scheiben schneiden und in Olivenöl anbraten.
3. Passierte Tomaten zugeben und 8 Min. köcheln lassen.
4. Spaghetti unterheben, Mozzarella darüberstreuen und zugedeckt schmelzen lassen.
5. Mit Salz, Pfeffer und frischem Basilikum abschmecken.', NULL, 'Sprossa Redaktion', true, 'Kinder können den Mozzarella zerpflücken und über die Pasta geben.', true, NULL, ARRAY['italienisch','vegetarisch','pasta','familie','kinderfreundlich','schnell','cook_once']::varchar[], now(), 'main', ARRAY['gluten','laktose']::varchar[]),
  ('11111111-0000-0000-0000-000000000011', '55d4189a-4f8c-4a01-9fc2-d7b2d2b206f4', 'Vegetarische Quesadillas mit Bohnen und Käse', 'Knusprige mexikanische Quesadillas mit Kidneybohnen, Mais und Käse – am Folgetag kurz in der Pfanne aufgewärmt wieder knusprig.', 4, 10, 15, 'einfach', '1. Zwiebeln und Paprika fein würfeln, in Öl anbraten.
2. Kidneybohnen, Mais und Kreuzkümmel zugeben und 5 Min. köcheln lassen.
3. Tortillas mit der Bohnenmasse und geriebenem Käse belegen und zusammenklappen.
4. In einer Pfanne von beiden Seiten knusprig braten.
5. In Ecken schneiden und mit Salsa servieren.', NULL, 'Sprossa Redaktion', true, 'Kinder können die Tortillas mit Bohnen und Käse belegen und zusammenklappen.', true, NULL, ARRAY['mexikanisch','vegetarisch','wrap','familie','kinderfreundlich','schnell','cook_once']::varchar[], now(), 'main', ARRAY['gluten','laktose']::varchar[]),
  ('11111111-0000-0000-0000-000000000012', '55d4189a-4f8c-4a01-9fc2-d7b2d2b206f4', 'Gebratener Reis mit Ei und Gemüse', 'Klassischer asiatischer Bratreis mit Ei, Erbsen und Möhren – ideal, um übrig gebliebenen Reis zu verwerten und aufzuwärmen.', 4, 10, 15, 'einfach', '1. Öl im Wok erhitzen und die verquirlten Eier darin stocken lassen, beiseiteschieben.
2. Ingwer und Möhren fein schneiden und 4 Min. pfannenrühren.
3. Erbsen und gekochten Reis zugeben und alles gut durchmischen.
4. Sojasauce einrühren und den Reis 3 Min. heiß werden lassen.
5. Ei unterheben, mit Frühlingszwiebeln bestreuen und servieren.', NULL, 'Sprossa Redaktion', true, 'Kinder können die Eier verquirlen und das Gemüse abmessen.', true, NULL, ARRAY['asiatisch','vegetarisch','reis','familie','kinderfreundlich','schnell','cook_once']::varchar[], now(), 'main', ARRAY['ei','soja']::varchar[]),
  ('11111111-0000-0000-0000-000000000013', '55d4189a-4f8c-4a01-9fc2-d7b2d2b206f4', 'Deutscher Linseneintopf mit Möhren und Kartoffeln', 'Herzhafter veganer Linseneintopf mit Möhren und Kartoffeln – wärmt doppelt, denn er schmeckt am zweiten Tag noch besser.', 4, 10, 20, 'einfach', '1. Zwiebeln fein würfeln und in Öl andünsten.
2. Tomatenmark einrühren und kurz mitrösten.
3. Möhren und Kartoffeln in Würfel schneiden und zugeben.
4. Linsen und Gemüsebrühe angießen und 20 Min. köcheln lassen.
5. Mit Apfelessig, Salz und Pfeffer kräftig abschmecken.', NULL, 'Sprossa Redaktion', true, 'Kinder können die Möhren schälen und in Scheiben schneiden.', true, NULL, ARRAY['deutsch','vegan','eintopf','familie','gesund','cook_once']::varchar[], now(), 'main', ARRAY[]::varchar[]),
  ('11111111-0000-0000-0000-000000000014', '55d4189a-4f8c-4a01-9fc2-d7b2d2b206f4', 'Orientalischer Kichererbsen-Eintopf mit Spinat', 'Würziger veganer Eintopf mit Kichererbsen, Tomaten und Spinat – reich an Hülsenfrüchten und perfekt zum Aufwärmen.', 4, 10, 20, 'einfach', '1. Zwiebeln und Knoblauch fein würfeln, in Olivenöl andünsten.
2. Kreuzkümmel und Paprikapulver einrühren und kurz mitrösten.
3. Tomaten (Dose) und Kichererbsen zugeben und 10 Min. köcheln lassen.
4. Spinat unterheben und 5 Min. weitergaren.
5. Mit Gemüsebrühe, Salz und Pfeffer abschmecken.', NULL, 'Sprossa Redaktion', true, 'Kinder können den Spinat aus dem Tiefkühlfach holen und die Gewürze abmessen.', true, NULL, ARRAY['orientalisch','vegan','eintopf','familie','gesund','cook_once']::varchar[], now(), 'main', ARRAY[]::varchar[]),
  ('11111111-0000-0000-0000-000000000015', '55d4189a-4f8c-4a01-9fc2-d7b2d2b206f4', 'Schwarze-Bohnen-Pfanne mit Reis und Mais', 'Vegane mexikanische Reispfanne mit schwarzen Bohnen, Mais und Limette – günstig, gesund und ideal fürs Meal Prep.', 4, 8, 15, 'einfach', '1. Reis nach Packungsanleitung garen.
2. Zwiebeln fein würfeln und in Öl andünsten.
3. Paprika in Würfel schneiden und zugeben.
4. Schwarze Bohnen, Mais, Tomatenmark und Kreuzkümmel einrühren und 8 Min. köcheln lassen.
5. Mit Limettensaft und Salz abschmecken und mit dem Reis servieren.', NULL, 'Sprossa Redaktion', true, 'Kinder können die Limette auspressen und den Mais abtropfen lassen.', true, NULL, ARRAY['mexikanisch','vegan','reis','familie','kinderfreundlich','gesund','schnell','cook_once']::varchar[], now(), 'main', ARRAY[]::varchar[])
ON CONFLICT (id) DO NOTHING;

-- 3) Rezept-Zutaten verknuepfen
INSERT INTO recipe_ingredients (id, recipe_id, ingredient_id, quantity, unit, is_optional, substitution_note, pre_processed) VALUES
  ('33333333-0000-0000-0000-000000000001', '11111111-0000-0000-0000-000000000001', (SELECT id FROM ingredients WHERE name = 'Hackfleisch (gemischt)'), 500, 'g', false, NULL, false),
  ('33333333-0000-0000-0000-000000000002', '11111111-0000-0000-0000-000000000001', (SELECT id FROM ingredients WHERE name = 'Kartoffeln (gekocht)'), 600, 'g', false, NULL, true),
  ('33333333-0000-0000-0000-000000000003', '11111111-0000-0000-0000-000000000001', (SELECT id FROM ingredients WHERE name = 'Zwiebeln'), 1, 'Stück', false, NULL, false),
  ('33333333-0000-0000-0000-000000000004', '11111111-0000-0000-0000-000000000001', (SELECT id FROM ingredients WHERE name = 'Paprika (bunt)'), 2, 'Stück', false, NULL, false),
  ('33333333-0000-0000-0000-000000000005', '11111111-0000-0000-0000-000000000001', (SELECT id FROM ingredients WHERE name = 'Tomatenmark'), 2, 'EL', false, NULL, false),
  ('33333333-0000-0000-0000-000000000006', '11111111-0000-0000-0000-000000000001', (SELECT id FROM ingredients WHERE name = 'Öl'), 2, 'EL', false, NULL, false),
  ('33333333-0000-0000-0000-000000000007', '11111111-0000-0000-0000-000000000001', (SELECT id FROM ingredients WHERE name = 'Paprikapulver'), 1, 'TL', false, NULL, false),
  ('33333333-0000-0000-0000-000000000008', '11111111-0000-0000-0000-000000000001', (SELECT id FROM ingredients WHERE name = 'Salz'), 1, 'Prise', false, NULL, false),
  ('33333333-0000-0000-0000-000000000009', '11111111-0000-0000-0000-000000000001', (SELECT id FROM ingredients WHERE name = 'Pfeffer'), 1, 'TL', false, NULL, false),
  ('33333333-0000-0000-0000-000000000010', '11111111-0000-0000-0000-000000000002', (SELECT id FROM ingredients WHERE name = 'Hähnchenbrust'), 400, 'g', false, NULL, false),
  ('33333333-0000-0000-0000-000000000011', '11111111-0000-0000-0000-000000000002', (SELECT id FROM ingredients WHERE name = 'Spaghetti'), 400, 'g', false, NULL, false),
  ('33333333-0000-0000-0000-000000000012', '11111111-0000-0000-0000-000000000002', (SELECT id FROM ingredients WHERE name = 'Passierte Tomaten'), 400, 'ml', false, NULL, false),
  ('33333333-0000-0000-0000-000000000013', '11111111-0000-0000-0000-000000000002', (SELECT id FROM ingredients WHERE name = 'Zucchini'), 1, 'Stück', false, NULL, false),
  ('33333333-0000-0000-0000-000000000014', '11111111-0000-0000-0000-000000000002', (SELECT id FROM ingredients WHERE name = 'Knoblauch'), 2, 'Zehe', false, NULL, false),
  ('33333333-0000-0000-0000-000000000015', '11111111-0000-0000-0000-000000000002', (SELECT id FROM ingredients WHERE name = 'Olivenöl'), 2, 'EL', false, NULL, false),
  ('33333333-0000-0000-0000-000000000016', '11111111-0000-0000-0000-000000000002', (SELECT id FROM ingredients WHERE name = 'Oregano'), 1, 'TL', false, NULL, false),
  ('33333333-0000-0000-0000-000000000017', '11111111-0000-0000-0000-000000000002', (SELECT id FROM ingredients WHERE name = 'Salz'), 1, 'Prise', false, NULL, false),
  ('33333333-0000-0000-0000-000000000018', '11111111-0000-0000-0000-000000000002', (SELECT id FROM ingredients WHERE name = 'Pfeffer'), 1, 'TL', false, NULL, false),
  ('33333333-0000-0000-0000-000000000019', '11111111-0000-0000-0000-000000000002', (SELECT id FROM ingredients WHERE name = 'Parmesan (gerieben)'), 40, 'g', true, NULL, false),
  ('33333333-0000-0000-0000-000000000020', '11111111-0000-0000-0000-000000000003', (SELECT id FROM ingredients WHERE name = 'Hähnchenbrust'), 400, 'g', false, NULL, false),
  ('33333333-0000-0000-0000-000000000021', '11111111-0000-0000-0000-000000000003', (SELECT id FROM ingredients WHERE name = 'Mais (Dose)'), 1, 'Dose', false, NULL, false),
  ('33333333-0000-0000-0000-000000000022', '11111111-0000-0000-0000-000000000003', (SELECT id FROM ingredients WHERE name = 'Paprika (bunt)'), 2, 'Stück', false, NULL, false),
  ('33333333-0000-0000-0000-000000000023', '11111111-0000-0000-0000-000000000003', (SELECT id FROM ingredients WHERE name = 'Zwiebeln'), 1, 'Stück', false, NULL, false),
  ('33333333-0000-0000-0000-000000000024', '11111111-0000-0000-0000-000000000003', (SELECT id FROM ingredients WHERE name = 'Tomaten (Dose)'), 400, 'g', false, NULL, false),
  ('33333333-0000-0000-0000-000000000025', '11111111-0000-0000-0000-000000000003', (SELECT id FROM ingredients WHERE name = 'Kreuzkümmel'), 1, 'TL', false, NULL, false),
  ('33333333-0000-0000-0000-000000000026', '11111111-0000-0000-0000-000000000003', (SELECT id FROM ingredients WHERE name = 'Paprikapulver'), 1, 'TL', false, NULL, false),
  ('33333333-0000-0000-0000-000000000027', '11111111-0000-0000-0000-000000000003', (SELECT id FROM ingredients WHERE name = 'Öl'), 2, 'EL', false, NULL, false),
  ('33333333-0000-0000-0000-000000000028', '11111111-0000-0000-0000-000000000003', (SELECT id FROM ingredients WHERE name = 'Reis (Basmati oder Jasmin)'), 300, 'g', false, NULL, false),
  ('33333333-0000-0000-0000-000000000029', '11111111-0000-0000-0000-000000000003', (SELECT id FROM ingredients WHERE name = 'Salz'), 1, 'Prise', false, NULL, false),
  ('33333333-0000-0000-0000-000000000030', '11111111-0000-0000-0000-000000000004', (SELECT id FROM ingredients WHERE name = 'Hähnchenbrust'), 400, 'g', false, NULL, false),
  ('33333333-0000-0000-0000-000000000031', '11111111-0000-0000-0000-000000000004', (SELECT id FROM ingredients WHERE name = 'Brokkoli'), 1, 'Stück', false, NULL, false),
  ('33333333-0000-0000-0000-000000000032', '11111111-0000-0000-0000-000000000004', (SELECT id FROM ingredients WHERE name = 'Sojasauce'), 4, 'EL', false, NULL, false),
  ('33333333-0000-0000-0000-000000000033', '11111111-0000-0000-0000-000000000004', (SELECT id FROM ingredients WHERE name = 'Ingwer'), 1, 'Stück', false, NULL, false),
  ('33333333-0000-0000-0000-000000000034', '11111111-0000-0000-0000-000000000004', (SELECT id FROM ingredients WHERE name = 'Knoblauch'), 2, 'Zehe', false, NULL, false),
  ('33333333-0000-0000-0000-000000000035', '11111111-0000-0000-0000-000000000004', (SELECT id FROM ingredients WHERE name = 'Reis (Basmati oder Jasmin)'), 300, 'g', false, NULL, false),
  ('33333333-0000-0000-0000-000000000036', '11111111-0000-0000-0000-000000000004', (SELECT id FROM ingredients WHERE name = 'Öl'), 2, 'EL', false, NULL, false),
  ('33333333-0000-0000-0000-000000000037', '11111111-0000-0000-0000-000000000004', (SELECT id FROM ingredients WHERE name = 'Möhren'), 2, 'Stück', false, NULL, false),
  ('33333333-0000-0000-0000-000000000038', '11111111-0000-0000-0000-000000000004', (SELECT id FROM ingredients WHERE name = 'Honig'), 1, 'EL', false, NULL, false),
  ('33333333-0000-0000-0000-000000000039', '11111111-0000-0000-0000-000000000004', (SELECT id FROM ingredients WHERE name = 'Salz'), 1, 'Prise', false, NULL, false),
  ('33333333-0000-0000-0000-000000000040', '11111111-0000-0000-0000-000000000005', (SELECT id FROM ingredients WHERE name = 'Hähnchenbrust'), 400, 'g', false, NULL, false),
  ('33333333-0000-0000-0000-000000000041', '11111111-0000-0000-0000-000000000005', (SELECT id FROM ingredients WHERE name = 'Kichererbsen (Dose)'), 1, 'Dose', false, NULL, false),
  ('33333333-0000-0000-0000-000000000042', '11111111-0000-0000-0000-000000000005', (SELECT id FROM ingredients WHERE name = 'Couscous'), 250, 'g', false, NULL, false),
  ('33333333-0000-0000-0000-000000000043', '11111111-0000-0000-0000-000000000005', (SELECT id FROM ingredients WHERE name = 'Tomaten (Dose)'), 400, 'g', false, NULL, false),
  ('33333333-0000-0000-0000-000000000044', '11111111-0000-0000-0000-000000000005', (SELECT id FROM ingredients WHERE name = 'Zwiebeln'), 1, 'Stück', false, NULL, false),
  ('33333333-0000-0000-0000-000000000045', '11111111-0000-0000-0000-000000000005', (SELECT id FROM ingredients WHERE name = 'Knoblauch'), 2, 'Zehe', false, NULL, false),
  ('33333333-0000-0000-0000-000000000046', '11111111-0000-0000-0000-000000000005', (SELECT id FROM ingredients WHERE name = 'Kreuzkümmel'), 1, 'TL', false, NULL, false),
  ('33333333-0000-0000-0000-000000000047', '11111111-0000-0000-0000-000000000005', (SELECT id FROM ingredients WHERE name = 'Paprikapulver'), 1, 'TL', false, NULL, false),
  ('33333333-0000-0000-0000-000000000048', '11111111-0000-0000-0000-000000000005', (SELECT id FROM ingredients WHERE name = 'Olivenöl'), 2, 'EL', false, NULL, false),
  ('33333333-0000-0000-0000-000000000049', '11111111-0000-0000-0000-000000000005', (SELECT id FROM ingredients WHERE name = 'Gemüsebrühe'), 400, 'ml', false, NULL, false),
  ('33333333-0000-0000-0000-000000000050', '11111111-0000-0000-0000-000000000005', (SELECT id FROM ingredients WHERE name = 'Salz'), 1, 'Prise', false, NULL, false),
  ('33333333-0000-0000-0000-000000000051', '11111111-0000-0000-0000-000000000006', (SELECT id FROM ingredients WHERE name = 'Lachsfilet ohne Haut'), 400, 'g', false, NULL, false),
  ('33333333-0000-0000-0000-000000000052', '11111111-0000-0000-0000-000000000006', (SELECT id FROM ingredients WHERE name = 'Spaghetti'), 400, 'g', false, NULL, false),
  ('33333333-0000-0000-0000-000000000053', '11111111-0000-0000-0000-000000000006', (SELECT id FROM ingredients WHERE name = 'Passierte Tomaten'), 400, 'ml', false, NULL, false),
  ('33333333-0000-0000-0000-000000000054', '11111111-0000-0000-0000-000000000006', (SELECT id FROM ingredients WHERE name = 'Knoblauch'), 2, 'Zehe', false, NULL, false),
  ('33333333-0000-0000-0000-000000000055', '11111111-0000-0000-0000-000000000006', (SELECT id FROM ingredients WHERE name = 'Zucchini'), 1, 'Stück', false, NULL, false),
  ('33333333-0000-0000-0000-000000000056', '11111111-0000-0000-0000-000000000006', (SELECT id FROM ingredients WHERE name = 'Olivenöl'), 2, 'EL', false, NULL, false),
  ('33333333-0000-0000-0000-000000000057', '11111111-0000-0000-0000-000000000006', (SELECT id FROM ingredients WHERE name = 'Zitronensaft'), 2, 'EL', false, NULL, false),
  ('33333333-0000-0000-0000-000000000058', '11111111-0000-0000-0000-000000000006', (SELECT id FROM ingredients WHERE name = 'Salz'), 1, 'Prise', false, NULL, false),
  ('33333333-0000-0000-0000-000000000059', '11111111-0000-0000-0000-000000000006', (SELECT id FROM ingredients WHERE name = 'Pfeffer'), 1, 'TL', false, NULL, false),
  ('33333333-0000-0000-0000-000000000060', '11111111-0000-0000-0000-000000000007', (SELECT id FROM ingredients WHERE name = 'Lachsfilet ohne Haut'), 400, 'g', false, NULL, false),
  ('33333333-0000-0000-0000-000000000061', '11111111-0000-0000-0000-000000000007', (SELECT id FROM ingredients WHERE name = 'Reis (Basmati oder Jasmin)'), 300, 'g', false, NULL, false),
  ('33333333-0000-0000-0000-000000000062', '11111111-0000-0000-0000-000000000007', (SELECT id FROM ingredients WHERE name = 'Sojasauce'), 4, 'EL', false, NULL, false),
  ('33333333-0000-0000-0000-000000000063', '11111111-0000-0000-0000-000000000007', (SELECT id FROM ingredients WHERE name = 'Honig'), 1, 'EL', false, NULL, false),
  ('33333333-0000-0000-0000-000000000064', '11111111-0000-0000-0000-000000000007', (SELECT id FROM ingredients WHERE name = 'Ingwer'), 1, 'Stück', false, NULL, false),
  ('33333333-0000-0000-0000-000000000065', '11111111-0000-0000-0000-000000000007', (SELECT id FROM ingredients WHERE name = 'Zuckerschoten'), 200, 'g', false, NULL, false),
  ('33333333-0000-0000-0000-000000000066', '11111111-0000-0000-0000-000000000007', (SELECT id FROM ingredients WHERE name = 'Öl'), 2, 'EL', false, NULL, false),
  ('33333333-0000-0000-0000-000000000067', '11111111-0000-0000-0000-000000000007', (SELECT id FROM ingredients WHERE name = 'Frühlingszwiebeln'), 2, 'Stück', true, NULL, false),
  ('33333333-0000-0000-0000-000000000068', '11111111-0000-0000-0000-000000000008', (SELECT id FROM ingredients WHERE name = 'Kabeljaufilet'), 400, 'g', false, NULL, false),
  ('33333333-0000-0000-0000-000000000069', '11111111-0000-0000-0000-000000000008', (SELECT id FROM ingredients WHERE name = 'Reis (Basmati oder Jasmin)'), 300, 'g', false, NULL, false),
  ('33333333-0000-0000-0000-000000000070', '11111111-0000-0000-0000-000000000008', (SELECT id FROM ingredients WHERE name = 'Kichererbsen (Dose)'), 1, 'Dose', false, NULL, false),
  ('33333333-0000-0000-0000-000000000071', '11111111-0000-0000-0000-000000000008', (SELECT id FROM ingredients WHERE name = 'Tomaten (Dose)'), 400, 'g', false, NULL, false),
  ('33333333-0000-0000-0000-000000000072', '11111111-0000-0000-0000-000000000008', (SELECT id FROM ingredients WHERE name = 'Zwiebeln'), 1, 'Stück', false, NULL, false),
  ('33333333-0000-0000-0000-000000000073', '11111111-0000-0000-0000-000000000008', (SELECT id FROM ingredients WHERE name = 'Knoblauch'), 2, 'Zehe', false, NULL, false),
  ('33333333-0000-0000-0000-000000000074', '11111111-0000-0000-0000-000000000008', (SELECT id FROM ingredients WHERE name = 'Kreuzkümmel'), 1, 'TL', false, NULL, false),
  ('33333333-0000-0000-0000-000000000075', '11111111-0000-0000-0000-000000000008', (SELECT id FROM ingredients WHERE name = 'Olivenöl'), 2, 'EL', false, NULL, false),
  ('33333333-0000-0000-0000-000000000076', '11111111-0000-0000-0000-000000000008', (SELECT id FROM ingredients WHERE name = 'Zitronensaft'), 2, 'EL', false, NULL, false),
  ('33333333-0000-0000-0000-000000000077', '11111111-0000-0000-0000-000000000008', (SELECT id FROM ingredients WHERE name = 'Salz'), 1, 'Prise', false, NULL, false),
  ('33333333-0000-0000-0000-000000000078', '11111111-0000-0000-0000-000000000009', (SELECT id FROM ingredients WHERE name = 'Kartoffeln (gekocht)'), 600, 'g', false, NULL, true),
  ('33333333-0000-0000-0000-000000000079', '11111111-0000-0000-0000-000000000009', (SELECT id FROM ingredients WHERE name = 'Eier'), 6, 'Stück', false, NULL, false),
  ('33333333-0000-0000-0000-000000000080', '11111111-0000-0000-0000-000000000009', (SELECT id FROM ingredients WHERE name = 'Paprika (bunt)'), 2, 'Stück', false, NULL, false),
  ('33333333-0000-0000-0000-000000000081', '11111111-0000-0000-0000-000000000009', (SELECT id FROM ingredients WHERE name = 'Zwiebeln'), 1, 'Stück', false, NULL, false),
  ('33333333-0000-0000-0000-000000000082', '11111111-0000-0000-0000-000000000009', (SELECT id FROM ingredients WHERE name = 'Öl'), 2, 'EL', false, NULL, false),
  ('33333333-0000-0000-0000-000000000083', '11111111-0000-0000-0000-000000000009', (SELECT id FROM ingredients WHERE name = 'Petersilie (gehackt)'), 2, 'EL', true, NULL, false),
  ('33333333-0000-0000-0000-000000000084', '11111111-0000-0000-0000-000000000009', (SELECT id FROM ingredients WHERE name = 'Salz'), 1, 'Prise', false, NULL, false),
  ('33333333-0000-0000-0000-000000000085', '11111111-0000-0000-0000-000000000009', (SELECT id FROM ingredients WHERE name = 'Pfeffer'), 1, 'TL', false, NULL, false),
  ('33333333-0000-0000-0000-000000000086', '11111111-0000-0000-0000-000000000010', (SELECT id FROM ingredients WHERE name = 'Spaghetti'), 400, 'g', false, NULL, false),
  ('33333333-0000-0000-0000-000000000087', '11111111-0000-0000-0000-000000000010', (SELECT id FROM ingredients WHERE name = 'Passierte Tomaten'), 400, 'ml', false, NULL, false),
  ('33333333-0000-0000-0000-000000000088', '11111111-0000-0000-0000-000000000010', (SELECT id FROM ingredients WHERE name = 'Zucchini'), 2, 'Stück', false, NULL, false),
  ('33333333-0000-0000-0000-000000000089', '11111111-0000-0000-0000-000000000010', (SELECT id FROM ingredients WHERE name = 'Mozzarella (gerieben)'), 150, 'g', false, NULL, false),
  ('33333333-0000-0000-0000-000000000090', '11111111-0000-0000-0000-000000000010', (SELECT id FROM ingredients WHERE name = 'Knoblauch'), 2, 'Zehe', false, NULL, false),
  ('33333333-0000-0000-0000-000000000091', '11111111-0000-0000-0000-000000000010', (SELECT id FROM ingredients WHERE name = 'Olivenöl'), 2, 'EL', false, NULL, false),
  ('33333333-0000-0000-0000-000000000092', '11111111-0000-0000-0000-000000000010', (SELECT id FROM ingredients WHERE name = 'Basilikum (frisch)'), 1, 'Bund', true, NULL, false),
  ('33333333-0000-0000-0000-000000000093', '11111111-0000-0000-0000-000000000010', (SELECT id FROM ingredients WHERE name = 'Salz'), 1, 'Prise', false, NULL, false),
  ('33333333-0000-0000-0000-000000000094', '11111111-0000-0000-0000-000000000010', (SELECT id FROM ingredients WHERE name = 'Pfeffer'), 1, 'TL', false, NULL, false),
  ('33333333-0000-0000-0000-000000000095', '11111111-0000-0000-0000-000000000011', (SELECT id FROM ingredients WHERE name = 'Tortillas'), 8, 'Stück', false, NULL, false),
  ('33333333-0000-0000-0000-000000000096', '11111111-0000-0000-0000-000000000011', (SELECT id FROM ingredients WHERE name = 'Kidneybohnen (Dose)'), 1, 'Dose', false, NULL, false),
  ('33333333-0000-0000-0000-000000000097', '11111111-0000-0000-0000-000000000011', (SELECT id FROM ingredients WHERE name = 'Mais (Dose)'), 1, 'Dose', false, NULL, false),
  ('33333333-0000-0000-0000-000000000098', '11111111-0000-0000-0000-000000000011', (SELECT id FROM ingredients WHERE name = 'Geriebener Käse (Cheddar oder Mozzarella)'), 200, 'g', false, NULL, false),
  ('33333333-0000-0000-0000-000000000099', '11111111-0000-0000-0000-000000000011', (SELECT id FROM ingredients WHERE name = 'Paprika (bunt)'), 1, 'Stück', false, NULL, false),
  ('33333333-0000-0000-0000-000000000100', '11111111-0000-0000-0000-000000000011', (SELECT id FROM ingredients WHERE name = 'Zwiebeln'), 1, 'Stück', false, NULL, false),
  ('33333333-0000-0000-0000-000000000101', '11111111-0000-0000-0000-000000000011', (SELECT id FROM ingredients WHERE name = 'Kreuzkümmel'), 1, 'TL', false, NULL, false),
  ('33333333-0000-0000-0000-000000000102', '11111111-0000-0000-0000-000000000011', (SELECT id FROM ingredients WHERE name = 'Öl'), 2, 'EL', false, NULL, false),
  ('33333333-0000-0000-0000-000000000103', '11111111-0000-0000-0000-000000000011', (SELECT id FROM ingredients WHERE name = 'Salsa'), 200, 'g', true, NULL, false),
  ('33333333-0000-0000-0000-000000000104', '11111111-0000-0000-0000-000000000012', (SELECT id FROM ingredients WHERE name = 'Gekochter Reis (vom Vortag)'), 600, 'g', false, NULL, true),
  ('33333333-0000-0000-0000-000000000105', '11111111-0000-0000-0000-000000000012', (SELECT id FROM ingredients WHERE name = 'Eier'), 4, 'Stück', false, NULL, false),
  ('33333333-0000-0000-0000-000000000106', '11111111-0000-0000-0000-000000000012', (SELECT id FROM ingredients WHERE name = 'Erbsen (TK)'), 200, 'g', false, NULL, false),
  ('33333333-0000-0000-0000-000000000107', '11111111-0000-0000-0000-000000000012', (SELECT id FROM ingredients WHERE name = 'Möhren'), 2, 'Stück', false, NULL, false),
  ('33333333-0000-0000-0000-000000000108', '11111111-0000-0000-0000-000000000012', (SELECT id FROM ingredients WHERE name = 'Frühlingszwiebeln'), 3, 'Stück', false, NULL, false),
  ('33333333-0000-0000-0000-000000000109', '11111111-0000-0000-0000-000000000012', (SELECT id FROM ingredients WHERE name = 'Sojasauce'), 3, 'EL', false, NULL, false),
  ('33333333-0000-0000-0000-000000000110', '11111111-0000-0000-0000-000000000012', (SELECT id FROM ingredients WHERE name = 'Öl'), 2, 'EL', false, NULL, false),
  ('33333333-0000-0000-0000-000000000111', '11111111-0000-0000-0000-000000000012', (SELECT id FROM ingredients WHERE name = 'Ingwer'), 1, 'Stück', false, NULL, false),
  ('33333333-0000-0000-0000-000000000112', '11111111-0000-0000-0000-000000000013', (SELECT id FROM ingredients WHERE name = 'Braune Linsen'), 250, 'g', false, NULL, false),
  ('33333333-0000-0000-0000-000000000113', '11111111-0000-0000-0000-000000000013', (SELECT id FROM ingredients WHERE name = 'Kartoffeln'), 400, 'g', false, NULL, false),
  ('33333333-0000-0000-0000-000000000114', '11111111-0000-0000-0000-000000000013', (SELECT id FROM ingredients WHERE name = 'Möhren'), 3, 'Stück', false, NULL, false),
  ('33333333-0000-0000-0000-000000000115', '11111111-0000-0000-0000-000000000013', (SELECT id FROM ingredients WHERE name = 'Zwiebeln'), 1, 'Stück', false, NULL, false),
  ('33333333-0000-0000-0000-000000000116', '11111111-0000-0000-0000-000000000013', (SELECT id FROM ingredients WHERE name = 'Gemüsebrühe'), 1000, 'ml', false, NULL, false),
  ('33333333-0000-0000-0000-000000000117', '11111111-0000-0000-0000-000000000013', (SELECT id FROM ingredients WHERE name = 'Tomatenmark'), 2, 'EL', false, NULL, false),
  ('33333333-0000-0000-0000-000000000118', '11111111-0000-0000-0000-000000000013', (SELECT id FROM ingredients WHERE name = 'Öl'), 2, 'EL', false, NULL, false),
  ('33333333-0000-0000-0000-000000000119', '11111111-0000-0000-0000-000000000013', (SELECT id FROM ingredients WHERE name = 'Apfelessig'), 1, 'EL', true, NULL, false),
  ('33333333-0000-0000-0000-000000000120', '11111111-0000-0000-0000-000000000013', (SELECT id FROM ingredients WHERE name = 'Salz'), 1, 'Prise', false, NULL, false),
  ('33333333-0000-0000-0000-000000000121', '11111111-0000-0000-0000-000000000013', (SELECT id FROM ingredients WHERE name = 'Pfeffer'), 1, 'TL', false, NULL, false),
  ('33333333-0000-0000-0000-000000000122', '11111111-0000-0000-0000-000000000014', (SELECT id FROM ingredients WHERE name = 'Kichererbsen (Dose)'), 2, 'Dose', false, NULL, false),
  ('33333333-0000-0000-0000-000000000123', '11111111-0000-0000-0000-000000000014', (SELECT id FROM ingredients WHERE name = 'Tomaten (Dose)'), 400, 'g', false, NULL, false),
  ('33333333-0000-0000-0000-000000000124', '11111111-0000-0000-0000-000000000014', (SELECT id FROM ingredients WHERE name = 'Blattspinat (TK)'), 300, 'g', false, NULL, false),
  ('33333333-0000-0000-0000-000000000125', '11111111-0000-0000-0000-000000000014', (SELECT id FROM ingredients WHERE name = 'Zwiebeln'), 1, 'Stück', false, NULL, false),
  ('33333333-0000-0000-0000-000000000126', '11111111-0000-0000-0000-000000000014', (SELECT id FROM ingredients WHERE name = 'Knoblauch'), 3, 'Zehe', false, NULL, false),
  ('33333333-0000-0000-0000-000000000127', '11111111-0000-0000-0000-000000000014', (SELECT id FROM ingredients WHERE name = 'Kreuzkümmel'), 1, 'TL', false, NULL, false),
  ('33333333-0000-0000-0000-000000000128', '11111111-0000-0000-0000-000000000014', (SELECT id FROM ingredients WHERE name = 'Paprikapulver'), 1, 'TL', false, NULL, false),
  ('33333333-0000-0000-0000-000000000129', '11111111-0000-0000-0000-000000000014', (SELECT id FROM ingredients WHERE name = 'Olivenöl'), 2, 'EL', false, NULL, false),
  ('33333333-0000-0000-0000-000000000130', '11111111-0000-0000-0000-000000000014', (SELECT id FROM ingredients WHERE name = 'Gemüsebrühe'), 200, 'ml', false, NULL, false),
  ('33333333-0000-0000-0000-000000000131', '11111111-0000-0000-0000-000000000014', (SELECT id FROM ingredients WHERE name = 'Salz'), 1, 'Prise', false, NULL, false),
  ('33333333-0000-0000-0000-000000000132', '11111111-0000-0000-0000-000000000015', (SELECT id FROM ingredients WHERE name = 'Schwarze Bohnen (Dose)'), 2, 'Dose', false, NULL, false),
  ('33333333-0000-0000-0000-000000000133', '11111111-0000-0000-0000-000000000015', (SELECT id FROM ingredients WHERE name = 'Reis (Basmati oder Jasmin)'), 300, 'g', false, NULL, false),
  ('33333333-0000-0000-0000-000000000134', '11111111-0000-0000-0000-000000000015', (SELECT id FROM ingredients WHERE name = 'Mais (Dose)'), 1, 'Dose', false, NULL, false),
  ('33333333-0000-0000-0000-000000000135', '11111111-0000-0000-0000-000000000015', (SELECT id FROM ingredients WHERE name = 'Paprika (bunt)'), 1, 'Stück', false, NULL, false),
  ('33333333-0000-0000-0000-000000000136', '11111111-0000-0000-0000-000000000015', (SELECT id FROM ingredients WHERE name = 'Zwiebeln'), 1, 'Stück', false, NULL, false),
  ('33333333-0000-0000-0000-000000000137', '11111111-0000-0000-0000-000000000015', (SELECT id FROM ingredients WHERE name = 'Tomatenmark'), 2, 'EL', false, NULL, false),
  ('33333333-0000-0000-0000-000000000138', '11111111-0000-0000-0000-000000000015', (SELECT id FROM ingredients WHERE name = 'Kreuzkümmel'), 1, 'TL', false, NULL, false),
  ('33333333-0000-0000-0000-000000000139', '11111111-0000-0000-0000-000000000015', (SELECT id FROM ingredients WHERE name = 'Öl'), 2, 'EL', false, NULL, false),
  ('33333333-0000-0000-0000-000000000140', '11111111-0000-0000-0000-000000000015', (SELECT id FROM ingredients WHERE name = 'Limette'), 1, 'Stück', false, NULL, false),
  ('33333333-0000-0000-0000-000000000141', '11111111-0000-0000-0000-000000000015', (SELECT id FROM ingredients WHERE name = 'Salz'), 1, 'Prise', false, NULL, false)
ON CONFLICT (id) DO NOTHING;

COMMIT;
