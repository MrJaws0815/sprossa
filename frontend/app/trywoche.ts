/**
 * Probier-Planer – Daten und Auswahl (LP-25).
 *
 * Reine Funktion ohne React, damit die Regeln testbar sind. Die Gerichte
 * stehen so im Katalog (Titel und Minuten aus `recipes`); nur die
 * Reste-Variante ist eine Ableitung, kein eigener Katalogeintrag.
 *
 * Regeln (Review Runde 2):
 *  1. Mo–Fr gilt `min <= zeit`, auch fuer Kochtage. Sa/So sind frei (max 60).
 *  2. Kein Gericht zweimal in der Woche.
 *  3. "Alles" enthaelt mindestens zwei Fleischgerichte, "Flexitarisch"
 *     hoechstens eins, "Vegetarisch" keins.
 *  4. Kochtag und Reste-Tag bleiben ein Paar auf zwei Folgetagen.
 */

export type Diet = "all" | "flex" | "veg";

/** fleisch = true bedeutet: nur fuer "Alles" geeignet. */
export type Gericht = { id: string; plate: string; titel: string; min: number; fleisch: boolean };

/** Kochtag und Reste-Tag gehören zusammen. */
export type Paar = { koch: Gericht; rest: Gericht };

const KOCHPAARE: Paar[] = [
  {
    koch: { id: "chili-mais", plate: "chili", titel: "Chili-Mais-Pfanne mit Avocado", min: 10, fleisch: false },
    rest: { id: "chili-mais-rest", plate: "chilirice", titel: "Chili-Mais-Reste mit Reis", min: 5, fleisch: false },
  },
  {
    koch: { id: "reis-ei", plate: "chilirice", titel: "Gebratener Reis mit Ei und Erbsen", min: 20, fleisch: false },
    rest: { id: "reis-ei-rest", plate: "chilirice", titel: "Reis-Reste mit Ei", min: 5, fleisch: false },
  },
  {
    koch: { id: "haehnchen-pasta", plate: "pasta", titel: "Hähnchen-Tomaten-Pasta mit Zucchini", min: 25, fleisch: true },
    rest: { id: "haehnchen-pasta-rest", plate: "pasta", titel: "Pasta-Reste mit Hähnchen", min: 5, fleisch: true },
  },
  {
    koch: { id: "nachos-chili", plate: "quesadilla", titel: "Nachos mit Chili und Käseüberbacken", min: 25, fleisch: true },
    rest: { id: "nachos-chili-rest", plate: "quesadilla", titel: "Chili-Reste mit Nachos", min: 5, fleisch: true },
  },
];

const EINZEL: Gericht[] = [
  { id: "caprese", plate: "salad", titel: "Caprese-Salat mit Büffelmozzarella", min: 10, fleisch: false },
  { id: "wrap-feta", plate: "quesadilla", titel: "Wrap mit Feta, Paprika und Kräuterquark", min: 10, fleisch: false },
  { id: "ruehrei", plate: "flamm", titel: "Rührei mit Tomaten und Schnittlauch", min: 12, fleisch: false },
  { id: "tortellini", plate: "pasta", titel: "Tortellini in Tomaten-Sahne-Soße", min: 13, fleisch: false },
  { id: "gnocchi", plate: "pasta", titel: "Gnocchi-Pfanne mit Champignons und Spinat", min: 14, fleisch: false },
  { id: "toast-hawaii", plate: "flamm", titel: "Toast Hawaii mit Schinken und Ananas", min: 14, fleisch: true },
  { id: "currywurst", plate: "burger", titel: "Currywurst-Sauce mit Pommes", min: 15, fleisch: true },
  { id: "mapo-tofu", plate: "curry", titel: "Mapo Tofu – Seidentofu in Chili-Sauce", min: 20, fleisch: true },
  { id: "carbonara", plate: "pasta", titel: "Spaghetti Carbonara", min: 22, fleisch: true },
  { id: "mongolian-beef", plate: "noodles", titel: "Mongolian Beef mit Frühlingszwiebeln", min: 25, fleisch: true },
];

export const TAGE = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"] as const;

export type Slot = {
  tag: number;
  id: string;
  plate: string;
  titel: string;
  min: number;
  art: "cook" | "left" | "";
};

/** Mo–Fr das gewählte Limit, Sa/So frei bis 60 Minuten. */
export function limit(tag: number, zeit: number): number {
  return tag < 5 ? zeit : 60;
}

/** Fleisch-Ziel je Ernährungsvorliebe. */
function fleischZiel(diet: Diet): { min: number; max: number } {
  if (diet === "all") return { min: 2, max: 7 };
  if (diet === "flex") return { min: 0, max: 1 };
  return { min: 0, max: 0 };
}

function erlaubt(g: Gericht, diet: Diet): boolean {
  return diet === "all" ? true : diet === "flex" ? true : !g.fleisch;
}

/**
 * Baut die Woche. Wirft, wenn eine Regel nicht erfüllbar ist – ein falscher
 * Plan ist schlimmer als ein sichtbarer Fehler beim Testen.
 */
export function baueWoche(diet: Diet, zeit: number): Slot[] {
  const ziel = fleischZiel(diet);
  const benutzt = new Set<string>();
  const woche: Slot[] = [];
  let fleisch = 0;

  const nimmPaar = (maxTag: number): Paar => {
    const kandidaten = KOCHPAARE.filter(
      (p) => p.koch.min <= limit(maxTag, zeit) && !benutzt.has(p.koch.id),
    );
    if (kandidaten.length === 0) throw new Error(`Kein Kochpaar für Tag ${maxTag}, ${diet}, ${zeit} Min.`);
    // "Alles" bekommt zuerst ein Fleischpaar, wenn noch eines fehlt.
    const bevorzugt =
      diet === "all" && fleisch < ziel.min
        ? kandidaten.find((p) => p.koch.fleisch)
        : kandidaten.find((p) => !p.koch.fleisch) ?? kandidaten[0];
    const paar = bevorzugt ?? kandidaten[0];
    benutzt.add(paar.koch.id);
    benutzt.add(paar.rest.id);
    if (paar.koch.fleisch) fleisch += 1;
    return paar;
  };

  const nimmEinzel = (tag: number): Gericht => {
    const kandidaten = EINZEL.filter(
      (g) => g.min <= limit(tag, zeit) && !benutzt.has(g.id) && erlaubt(g, diet),
    );
    if (kandidaten.length === 0) throw new Error(`Kein Gericht für Tag ${tag}, ${diet}, ${zeit} Min.`);
    const brauchtFleisch = diet === "all" && fleisch < ziel.min;
    // Flexitarisch hoechstens eins, vegetarisch keins: Fleisch nur, wenn
    // das Ziel es verlangt - nicht, weil es zufaellig oben in der Liste steht.
    const pool = brauchtFleisch
      ? kandidaten.filter((g) => g.fleisch)
      : fleisch >= ziel.max
        ? kandidaten.filter((g) => !g.fleisch)
        : kandidaten;
    const g = pool[0] ?? kandidaten[0];
    if (!g) throw new Error(`Kein passendes Gericht für Tag ${tag}, ${diet}, ${zeit} Min.`);
    benutzt.add(g.id);
    if (g.fleisch) fleisch += 1;
    return g;
  };

  const paar = (p: Paar, tag: number) => {
    woche.push({ tag, id: p.koch.id, plate: p.koch.plate, titel: p.koch.titel, min: p.koch.min, art: "cook" });
    woche.push({ tag: tag + 1, id: p.rest.id, plate: p.rest.plate, titel: p.rest.titel, min: p.rest.min, art: "left" });
  };

  const einzel = (tag: number) => {
    const g = nimmEinzel(tag);
    woche.push({ tag, id: g.id, plate: g.plate, titel: g.titel, min: g.min, art: "" });
  };

  paar(nimmPaar(0), 0); // Mo kocht, Di Reste
  einzel(2); // Mi
  paar(nimmPaar(3), 3); // Do kocht, Fr Reste
  einzel(5); // Sa
  einzel(6); // So

  if (fleisch < ziel.min) {
    throw new Error(`${diet} braucht ${ziel.min} Fleischgerichte, gefunden ${fleisch}.`);
  }
  return woche.sort((a, b) => a.tag - b.tag);
}
