/**
 * SPR-019: Suche und Filter für den Rezeptkatalog – als reine Funktionen.
 *
 * Befund E2E 14.12.2026: „käse spätzle" fand 0 Treffer, obwohl „Käsespätzle"
 * im Katalog steht. Die Suche ging als *ein* String ans Backend
 * (`ILIKE '%käse spätzle%'`), und Umlaute wurden überhaupt nicht normalisiert
 * („haehnchen" fand nichts).
 *
 * Regeln hier:
 *  - alle Suchwörter müssen vorkommen, Reihenfolge egal („käse spätzle"
 *    findet „Käsespätzle", weil beide Wörter im Titel stecken)
 *  - ä/ö/ü/ß werden zu ae/oe/ue/ss normalisiert – auf beiden Seiten
 *  - Satzzeichen und mehrfache Leerzeichen zählen nicht
 *
 * Die Zutatensuche fehlt bewusst: die Rezeptliste der API liefert keine
 * Zutaten (Backend-Abhängigkeit, siehe docs/e2e-fixstatus-w1-frontend.md).
 */

export type RecipeLike = {
  /** NUT-016: Naehrwerte je Portion, sofern belastbar (sonst null). */
  kcal_per_serving?: number | null;
  protein_per_serving?: number | null;
  id?: string;
  title?: string | null;
  description?: string | null;
  tags?: string[];
  tag_labels?: string[];
  allergens?: string[];
  difficulty?: string | null;
  prep_time_minutes?: number | null;
  cook_time_minutes?: number | null;
};

/** Kleinbuchstaben, Umlaute aufgelöst, nur a–z/0–9/Leerzeichen. */
export function normalisiereSuche(s: string): string {
  return (s ?? "")
    .toLowerCase()
    .replace(/ä/g, "ae")
    .replace(/ö/g, "oe")
    .replace(/ü/g, "ue")
    .replace(/ß/g, "ss")
    .replace(/[^a-z0-9]+/g, " ")
    .trim();
}

/** Suchbegriff → Wörter. Leere Eingabe = keine Einschränkung. */
export function sucheToken(s: string): string[] {
  const n = normalisiereSuche(s);
  return n ? n.split(" ").filter(Boolean) : [];
}

/** Alle Wörter müssen im Titel/Beschreibung/Tags stecken. */
export function passtZurSuche(
  recipe: RecipeLike,
  tokens: string[],
  tagLabel: (slug: string) => string = (s) => s,
): boolean {
  if (tokens.length === 0) return true;
  const heu = normalisiereSuche(
    [
      recipe.title ?? "",
      recipe.description ?? "",
      ...(recipe.tags ?? []).map((t) => tagLabel(t)),
      ...(recipe.tag_labels ?? []),
    ].join(" "),
  );
  return tokens.every((t) => heu.includes(t));
}

export type FilterOptionen = {
  /** NUT-016: nur Rezepte mit mindestens 20 g Protein je Portion. */
  nurProteinreich?: boolean;
  tokens?: string[];
  /** Mehrfachauswahl: ALLE gewählten Tags müssen am Rezept stehen. */
  tags?: string[];
  /** „ohne …": Rezepte mit einem dieser Allergene fliegen raus. */
  ohne?: string[];
  difficulty?: string;
  maxTime?: string | number;
  nurGeplante?: boolean;
  geplanteIds?: Set<string> | string[];
  tagLabel?: (slug: string) => string;
};

/**
 * SPR-002a: Alt-Schreibweisen auf die 14 EU-Allergene abbilden.
 *
 * Profil- und URL-Eingaben von früher heißen „laktose" bzw. „nuesse", das
 * strukturierte Rezeptfeld (`RecipeOut.allergens`) führt „milch" und
 * „schalenfruechte". Ohne Auflösung liefe der „ohne"-Filter bei alten Links
 * ins Leere.
 */
const ALLERGEN_ALIASE: Record<string, string> = {
  laktose: "milch",
  milch: "milch",
  nuesse: "schalenfruechte",
  nuss: "schalenfruechte",
  nuts: "schalenfruechte",
  schalenfruechte: "schalenfruechte",
  eier: "ei",
  ei: "ei",
  egg: "ei",
  erdnuesse: "erdnuss",
  erdnuss: "erdnuss",
  garnelen: "krebstiere",
  meeresfruechte: "weichtiere",
  thunfisch: "fisch",
  lachs: "fisch",
};

/** Allergen-Slug kanonisch machen (klein, Umlaute aufgelöst, Alt-Namen gemappt). */
export function kanonischesAllergen(slug: string): string {
  const n = normalisiereSuche(slug).replace(/ /g, "_");
  return ALLERGEN_ALIASE[n] ?? n;
}

export function filtereRezepte<T extends RecipeLike>(rezepte: T[], opt: FilterOptionen): T[] {
  const tokens = opt.tokens ?? [];
  const tags = opt.tags ?? [];
  const ohne = (opt.ohne ?? []).map(kanonischesAllergen).filter(Boolean);
  const geplant = opt.geplanteIds instanceof Set ? opt.geplanteIds : new Set(opt.geplanteIds ?? []);
  const maxTime = opt.maxTime ? Number(opt.maxTime) : 0;

  return rezepte.filter((r) => {
    if (opt.difficulty && r.difficulty !== opt.difficulty) return false;
    if (maxTime > 0) {
      const min = (Number(r.prep_time_minutes) || 0) + (Number(r.cook_time_minutes) || 0);
      if (min > maxTime) return false;
    }
    if (opt.nurGeplante && r.id != null && !geplant.has(r.id)) return false;
    if (opt.nurProteinreich) {
      const protein = r.protein_per_serving;
      if (protein == null || Number(protein) < 20) return false;
    }
    if (tags.length > 0 && !tags.every((t) => (r.tags ?? []).includes(t))) return false;
    if (
      ohne.length > 0 &&
      (r.allergens ?? []).some((a) => ohne.includes(kanonischesAllergen(a)))
    )
      return false;
    return passtZurSuche(r, tokens, opt.tagLabel);
  });
}
