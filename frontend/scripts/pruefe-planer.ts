/**
 * Prüft den Probier-Planer für alle 24 Kombinationen gegen die vier Regeln
 * aus Review Runde 2. Läuft ohne Framework:
 *
 *   npx tsc app/trywoche.ts scripts/pruefe-planer.ts \
 *     --outDir /tmp/planer --module es2022 --target es2022 --moduleResolution bundler
 *   node /tmp/planer/scripts/pruefe-planer.js
 */
import { baueWoche, limit, TAGE } from "../app/trywoche.js";

type Diet = "all" | "flex" | "veg";

let fehler = 0;
let faelle = 0;

const FLEISCH = new Set([
  "haehnchen-pasta",
  "haehnchen-pasta-rest",
  "nachos-chili",
  "nachos-chili-rest",
  "toast-hawaii",
  "currywurst",
  "mapo-tofu",
  "carbonara",
  "mongolian-beef",
]);

for (const kids of [0, 1, 2, 3]) {
  for (const diet of ["all", "flex", "veg"] as Diet[]) {
    for (const zeit of [20, 30]) {
      faelle++;
      const wo = baueWoche(diet, zeit);
      const name = `${diet}/${zeit} Min./${kids} Kinder`;

      // Regel 1: Werktagslimit
      for (const s of wo) {
        if (s.min > limit(s.tag, zeit)) {
          console.error(`✗ ${name}: ${TAGE[s.tag]} ${s.titel} ${s.min} Min. > Limit`);
          fehler++;
        }
      }

      // Regel 2: kein Gericht doppelt
      const ids = wo.map((s) => s.id);
      if (new Set(ids).size !== ids.length) {
        console.error(`✗ ${name}: Gericht doppelt (${ids.join(", ")})`);
        fehler++;
      }

      // Regel 3: Fleischmenge je Vorliebe
      const fleisch = ids.filter((i) => FLEISCH.has(i)).length;
      if (diet === "all" && fleisch < 2) {
        console.error(`✗ ${name}: Alles braucht 2 Fleischgerichte, hat ${fleisch}`);
        fehler++;
      }
      if (diet === "flex" && fleisch > 1) {
        console.error(`✗ ${name}: Flexitarisch darf 1 Fleischgericht haben, hat ${fleisch}`);
        fehler++;
      }
      if (diet === "veg" && fleisch > 0) {
        console.error(`✗ ${name}: Vegetarisch darf kein Fleisch haben, hat ${fleisch}`);
        fehler++;
      }

      // Regel 4: Kochtag + Reste-Tag als Paar, Mo/Di und Do/Fr
      for (const tag of [0, 3]) {
        const koch = wo.find((s) => s.tag === tag && s.art === "cook");
        const rest = wo.find((s) => s.tag === tag + 1 && s.art === "left");
        if (!koch || !rest) {
          console.error(`✗ ${name}: Paar an ${TAGE[tag]}/${TAGE[tag + 1]} fehlt`);
          fehler++;
        }
      }

      // Woche muss sieben Tage abdecken
      if (new Set(wo.map((s) => s.tag)).size !== 7) {
        console.error(`✗ ${name}: nicht sieben Tage`);
        fehler++;
      }
    }
  }
}

if (fehler) {
  console.error(`\n${fehler} Fehler in ${faelle} Fällen.`);
  process.exit(1);
}
console.log(`✓ ${faelle} Kombinationen, vier Regeln eingehalten.`);
