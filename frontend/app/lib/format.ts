/**
 * Mengen-Anzeige für Einkaufslisten und Rezepte.
 *
 * Problem vorher: rohe Floats aus der DB wurden per `toFixed(2)` gezeigt –
 * "1.85 Stück Avocado", "0.62 Ei", "1.00 Bund Petersilie". Im Supermarkt
 * unbrauchbar und ein direkter Vertrauensbruch bei einer App, die behauptet,
 * Einkaufen einfacher zu machen.
 *
 * Regeln (de-DE, Komma als Dezimaltrenner):
 *  - Zählbare Einheiten (Stück, Bund, Dose, Packung, Scheibe, Zehe, Prise):
 *    IMMER aufrunden, mindestens 1. Halbe Zitronen oder 2,5 Granatäpfel kann
 *    man im Supermarkt nicht kaufen (Befund U4 aus dem UX-Review).
 *  - Gramm / Milliliter: bis 100 → 5er-Schritte, darüber 10er-Schritte.
 *    Ab 1000 wird in kg/l umgerechnet (2590 g → 2,6 kg).
 *  - Kilogramm / Liter: eine Nachkommastelle, ganze Werte ohne Komma.
 *  - Esslöffel/Teelöffel: auf 0,5 runden. In der Einkaufsliste werden sie
 *    nicht angezeigt (siehe U5/Vorratssektion), in Rezepten bleiben sie.
 *  - Alles andere: eine Nachkommastelle.
 */

const COUNT_UNITS = new Set([
  "stück", "stk", "st", "bund", "dose", "dosen", "packung", "packungen",
  "scheibe", "scheiben", "zehe", "zehen", "prise", "prisen", "kopf", "köpfe",
  "becher", "glas", "gläser", "beutel", "päckchen", "kugel", "kugeln",
  "ei", "eier", "zwiebel", "zwiebeln", "kartoffel", "kartoffeln", "tomate",
  "tomaten", "gurke", "gurken", "paprika", "karotte", "karotten", "möhre",
  "möhren", "zitrone", "zitronen", "limette", "limetten", "blatt", "blätter",
  "stange", "stangen", "stängel", "salat", "kohlrabi", "zucchini", "aubergine",
  "avocado", "avocados", "banane", "bananen", "apfel", "äpfel", "birne",
  "birnen", "orange", "orangen", "lauch", "porree", "sellerie", "ingwer",
]);

const GRAM_UNITS = new Set(["g", "gramm", "ml", "milliliter"]);
const KILO_UNITS = new Set(["kg", "kilogramm", "l", "liter"]);

function normalizeUnit(unit: string | null | undefined): string {
  return (unit ?? "").trim().toLowerCase();
}

/** Kaufmännisch runden (halbe Werte auf, wie im Supermarkt üblich). */
function roundTo(value: number, step: number): number {
  if (step <= 0) return value;
  return Math.round(value / step) * step;
}

/** Zahl als deutscher String: Komma, keine unnötigen Nullen. */
function deNumber(value: number, maxDecimals: number): string {
  const rounded = Number(value.toFixed(maxDecimals));
  if (Number.isInteger(rounded)) return String(rounded);
  return rounded.toFixed(maxDecimals).replace(/0+$/, "").replace(/\.$/, "").replace(".", ",");
}

/** Anzeige-Modus: Einkaufsliste rundet kaufmännisch, Rezept bleibt exakt. */
export type QuantityMode = "einkauf" | "rezept";

export function formatQuantity(
  quantity: number | string | null | undefined,
  unit: string | null | undefined,
  mode: QuantityMode = "einkauf",
): string {
  const raw = typeof quantity === "string" ? Number.parseFloat(quantity) : quantity;
  if (raw == null || Number.isNaN(raw)) return "—";

  // Zusammengefasste Einheiten aus der Liste ("g + 2 Stück"): unverändert
  // ausgeben, die Zahl gehört nur zum ersten Teil.
  const rohEinheit = (unit ?? "").trim();
  if (rohEinheit.includes("+")) {
    return `${deNumber(raw, 2)} ${rohEinheit}`;
  }

  const u = normalizeUnit(unit);
  let value: number;
  let decimals: number;

  if (COUNT_UNITS.has(u)) {
    if (mode === "rezept") {
      // Im Rezept bleibt die skalierte Menge stehen (0,3 Zwiebel ist dort
      // korrekt), auf eine Nachkommastelle.
      value = Math.max(0.1, roundTo(raw, 0.1));
      decimals = 1;
    } else {
      // Einkauf: ganze Stücke, im Supermarkt gibt es keine halbe Zitrone.
      value = Math.max(1, Math.ceil(raw - 1e-9));
      decimals = 0;
    }
  } else if (u === "el" || u === "tl" || u === "esslöffel" || u === "teelöffel") {
    // Löffel: auf halbe Schritte, aber nie 3,7 EL.
    value = Math.max(0.5, roundTo(raw, 0.5));
    decimals = 1;
  } else if (GRAM_UNITS.has(u)) {
    // Nach dem Runden kann 999 g zu 1000 g werden – dann in kg wechseln.
    const roundedGram = raw < 100 ? Math.max(5, roundTo(raw, 5)) : Math.max(10, roundTo(raw, 10));
    if (roundedGram >= 1000) {
      const numberKg = deNumber(roundTo(roundedGram / 1000, 0.1), 1);
      return `${numberKg} ${u === "ml" || u === "milliliter" ? "l" : "kg"}`;
    }
    if (raw >= 1000) {
      // 2590 g → 2,6 kg (sauberer lesbar im Laden)
      const numberKg = deNumber(roundTo(raw / 1000, 0.1), 1);
      return `${numberKg} ${u === "ml" || u === "milliliter" ? "l" : "kg"}`;
    }
    value = roundedGram;
    decimals = 0;
  } else if (KILO_UNITS.has(u)) {
    value = Math.max(0.1, roundTo(raw, 0.1));
    decimals = 1;
  } else {
    value = roundTo(raw, 0.1);
    decimals = 1;
  }

  const number = deNumber(value, decimals);
  const unitLabel = (unit ?? "").trim();
  return unitLabel ? `${number} ${unitLabel}` : number;
}

/** Kurzform ohne Einheit – für Stellen, wo die Einheit in einer eigenen Spalte steht. */
export function formatQuantityValue(
  quantity: number | string | null | undefined,
  unit: string | null | undefined,
  mode: QuantityMode = "einkauf",
): string {
  const full = formatQuantity(quantity, unit, mode);
  const unitLabel = (unit ?? "").trim();
  return unitLabel && full.endsWith(unitLabel)
    ? full.slice(0, full.length - unitLabel.length).trim()
    : full;
}
