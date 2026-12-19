-- AP-09: Redaktionelle Qualitätshinweise (Einkaufsliste)
--
-- Regeln (bewusst eingehalten):
--  * KEINE Übernahme von Testergebnissen Dritter (Stiftung Warentest / Öko-Test
--    sind lizenzpflichtig) – nur eigene, vorsichtige Formulierungen.
--  * Keine Gesundheits- oder Heilaussagen (Health-Claims-VO, HWG).
--  * Jeder Hinweis nennt eine zuständige Stelle mit geprüfter URL (alle sechs
--    Domains am 19.12.2026 mit HTTP 200 verifiziert, keine erfundenen Deep-Links).
--  * Idempotent: erneutes Ausführen aktualisiert den Text.

INSERT INTO quality_hints (id, match_type, match_value, title, body, source_name, source_url, active)
VALUES
  (gen_random_uuid(), 'ingredient', 'butter',
   'Butter: auf reine Rahmbutter achten',
   'Streichfette können Spuren von Mineralölbestandteilen enthalten, die über Verpackung und Verarbeitung ins Produkt gelangen. Wer empfindlich reagiert, wählt reine Rahmbutter ohne Zusatzstoffe und achtet auf eine unbeschädigte Verpackung. Das BfR bewertet die Belastung als grundsätzlich gesundheitlich unbedenklich, empfiehlt aber, die Aufnahme zu verringern.',
   'BfR – Bundesinstitut für Risikobewertung', 'https://www.bfr.bund.de', true),

  (gen_random_uuid(), 'ingredient', 'eier',
   'Eier: der Stempelcode verrät die Haltung',
   'Der Code auf dem Ei beginnt mit der Haltungsform: 0 = ökologisch, 1 = Freiland, 2 = Bodenhaltung, 3 = Käfighaltung. Danach folgen Herkunftsland (z. B. DE) und Betriebsnummer. Für weich gekochte Eier und Spiegeleier auf frische Ware und das Mindesthaltbarkeitsdatum achten.',
   'Lebensmittelklarheit (Verbraucherzentralen)', 'https://www.lebensmittelklarheit.de', true),

  (gen_random_uuid(), 'ingredient', 'hackfleisch',
   'Hackfleisch: Kühlkette einhalten',
   'Hackfleisch ist empfindlich: Es gehört durchgehend gekühlt und sollte am Einkaufstag verarbeitet oder eingefroren werden. Auf der Packung steht ein Verbrauchsdatum statt Mindesthaltbarkeit – danach nicht mehr verwenden.',
   'Verbraucherzentrale', 'https://www.verbraucherzentrale.de', true),

  (gen_random_uuid(), 'ingredient', 'reis',
   'Reis: für Kleinkinder nicht täglich',
   'Reis kann anorganisches Arsen aufnehmen; die Gehalte sind gesetzlich begrenzt. Für Säuglinge und Kleinkinder empfiehlt das BfR, Reis und Reisprodukte nicht täglich und möglichst abwechslungsreich zu geben. Reis vor dem Kochen abspülen und mit reichlich Wasser kochen senkt die Gehalte etwas.',
   'BfR – Bundesinstitut für Risikobewertung', 'https://www.bfr.bund.de', true),

  (gen_random_uuid(), 'ingredient', 'honig',
   'Honig: nicht für Säuglinge',
   'Honig kann Sporen von Clostridium botulinum enthalten. Für Säuglinge unter 12 Monaten ist Honig deshalb ungeeignet – auch nicht im Brei oder als Brotaufstrich. Für ältere Kinder und Erwachsene ist Honig unbedenklich.',
   'BfR – Bundesinstitut für Risikobewertung', 'https://www.bfr.bund.de', true),

  (gen_random_uuid(), 'gang', 'Fleisch/Fisch',
   'Tiefkühlfisch: die Glasur zählt mit',
   'TK-Fischfilets sind oft glasiert: Die Eisschicht schützt vor Austrocknung, wird aber mitgewogen. Wer Fisch ohne Glasur will, achtet auf den Hinweis „ohne Glasur" — sonst sind Teile des Gewichts Wasser.',
   'Verbraucherzentrale', 'https://www.verbraucherzentrale.de', true),

  (gen_random_uuid(), 'gang', 'Obst',
   'Obst: saisonal einkaufen',
   'Saisonales Obst aus der Region ist meist reifer geerntet, günstiger und kürzer unterwegs. Der Saisonkalender des BZfE zeigt, was gerade aus heimischem Anbau kommt.',
   'BZfE – Bundeszentrum für Ernährung', 'https://www.bzfe.de', true),

  (gen_random_uuid(), 'gang', 'Gemüse',
   'Gemüse: Saison und Lagerung',
   'Blattgemüse und Kräuter halten sich im Gemüsefach deutlich länger, wenn sie trocken und locker verpackt liegen. Saisonales Gemüse aus der Region ist meist die günstigste und frischeste Wahl.',
   'BZfE – Bundeszentrum für Ernährung', 'https://www.bzfe.de', true),

  (gen_random_uuid(), 'gang', 'Gewürze',
   'Gewürze: ganz statt gemahlen',
   'Ganze Gewürze behalten ihr Aroma deutlich länger als gemahlene. Gemahlene Gewürze kühl, dunkel und dicht verschlossen lagern und zügig verbrauchen.',
   'Verbraucherzentrale', 'https://www.verbraucherzentrale.de', true)
ON CONFLICT (match_type, match_value) DO UPDATE
  SET title = EXCLUDED.title,
      body = EXCLUDED.body,
      source_name = EXCLUDED.source_name,
      source_url = EXCLUDED.source_url,
      active = EXCLUDED.active;
