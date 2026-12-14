/**
 * SPR-017: Tag-Slugs in Anzeigenamen übersetzen – genau wie im Katalog.
 *
 * Befund E2E 14.12.2026: Das Rezeptdetail zeigte die Roh-Slugs `cook_once`
 * und `meal_prep`, während der Katalog dieselben Tags als „Cook Once, Eat
 * Twice" bzw. „Meal-Prep" anzeigte. Die Quelle ist `GET /meta/vocabulary`
 * (dieselbe Vokabelliste, aus der der Katalog seine Chips baut); der
 * Fallback hier deckt die internen Slugs ab, falls die Vokabelliste (noch)
 * nicht antwortet.
 */

/** Interne Slugs, die in der Vokabelliste nicht als Filter-Tag auftauchen. */
export const TAG_FALLBACK: Record<string, string> = {
  cook_once: "Cook-Once",
  meal_prep: "Meal-Prep",
  saisonal: "Saisonal",
  winter: "Winter",
  fruehling: "Frühling",
  sommer: "Sommer",
  herbst: "Herbst",
  // Altbestand: Allergene, die als deutsche Slugs in den Tags stehen.
  laktose: "Laktose",
  nuesse: "Nüsse",
};

/**
 * Altbestand-Slugs, die als Allergene zählen, aber nicht in der
 * 14er-EU-Liste aus `/meta/vocabulary` stehen (deutsche Schreibweisen alter
 * Rezepte). Sie dürfen nicht als normaler Tag-Chip erscheinen.
 */
export const LEGACY_ALLERGEN_SLUGS = ["laktose", "nuesse"];

/** `meal_prep` → „Mealprep" wäre falsch; erst Fallback, dann lesbar machen. */
export function tagAnzeige(slug: string, vocab?: Map<string, string>): string {
  if (!slug) return "";
  const ausVocab = vocab?.get(slug);
  if (ausVocab) return ausVocab;
  const bekannt = TAG_FALLBACK[slug];
  if (bekannt) return bekannt;
  const lesbar = slug.replace(/[_-]+/g, " ").trim();
  return lesbar.charAt(0).toUpperCase() + lesbar.slice(1);
}
