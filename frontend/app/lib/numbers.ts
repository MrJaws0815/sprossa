/**
 * SPR-016: Zentrale Zahlenformatierung für die ganze App.
 *
 * Befund E2E 14.12.2026: dieselbe Zahl stand an drei Stellen in drei
 * Schreibweisen – Dashboard „6.7 Portionen", Plan „6,7 Portionen", Profil
 * „×1.00" und „Gesamtfaktor: 3.35". Ursache waren handgebaute
 * `toFixed().replace(".", ",")`-Ketten, die je nach Stelle anders rundeten.
 *
 * Regel: jede Zahl für Menschen läuft hier durch `Intl.NumberFormat("de-DE")`.
 * `format.ts` bleibt unverändert – es kümmert sich um Mengen mit Einheiten
 * (Runden nach Einheit, g→kg), diese Datei nur um Zahlen ohne Einheit.
 */

const cache = new Map<string, Intl.NumberFormat>();

function nf(min: number, max: number): Intl.NumberFormat {
  const key = `${min}:${max}`;
  let f = cache.get(key);
  if (!f) {
    f = new Intl.NumberFormat("de-DE", {
      minimumFractionDigits: min,
      maximumFractionDigits: max,
    });
    cache.set(key, f);
  }
  return f;
}

/** Zahl mit deutschem Komma. Standard: 0–2 Nachkommastellen. */
export function formatNumber(
  value: number | string | null | undefined,
  minDecimals = 0,
  maxDecimals = 2,
): string {
  const n = typeof value === "string" ? Number.parseFloat(value) : value;
  if (n == null || !Number.isFinite(n as number)) return "–";
  return nf(minDecimals, maxDecimals).format(n as number);
}

/** Portionen: eine Nachkommastelle, aber ohne „4,0" (4 bleibt 4). */
export function formatPortions(value: number | string | null | undefined): string {
  return formatNumber(value, 0, 1);
}

/** Portionsfaktor wie „×1,00" bzw. „×0,85" – immer zwei Stellen. */
export function formatMultiplier(value: number | string | null | undefined): string {
  return `×${formatNumber(value, 2, 2)}`;
}

/** Minuten wie „45 Min." – Tausenderpunkt kommt aus Intl. */
export function formatMinutes(value: number | string | null | undefined): string {
  return `${formatNumber(value, 0, 0)} Min.`;
}
