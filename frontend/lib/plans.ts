/**
 * SPR-010: Monatspläne chronologisch sortieren und als Schlüssel formatieren.
 *
 * Befund E2E 14.12.2026: Die Monats-Tabs standen in der Reihenfolge
 * „Januar 2027 · November 2026 · Dezember 2026". Ursache ist die API-Sortierung
 * nach Monat ohne Jahr (GET /plans) – der 1. Januar stand deshalb vor dem
 * November. Sortiert wird hier nach `year, month`, nie nach Monat allein.
 */

export type PlanLike = {
  id?: string;
  month?: number | null;
  year?: number | null;
  recipe_count?: number | null;
};

/** "2026-12" – der Wert, der in der URL steht (?month=2026-12). */
export function monatsSchluessel(month: number, year: number): string {
  return `${year}-${String(month).padStart(2, "0")}`;
}

/** Chronologisch: erst Jahr, dann Monat. */
export function sortierePlaene<T extends PlanLike>(plaene: T[]): T[] {
  return [...plaene].sort(
    (a, b) =>
      Number(a?.year ?? 0) - Number(b?.year ?? 0) ||
      Number(a?.month ?? 0) - Number(b?.month ?? 0),
  );
}

/** Liegt der Monat im laufenden Kalenderjahr/-monat? */
export function istAktuellerMonat(month: number, year: number, jetzt: Date = new Date()): boolean {
  return month === jetzt.getMonth() + 1 && year === jetzt.getFullYear();
}

/**
 * Die eine Monat-Auswahl: alle planbaren Monate plus alle Monate, für die es
 * einen Plan gibt – dedupliziert über den Monatsschlüssel, chronologisch.
 */
export function monatAuswahl(
  plaene: PlanLike[],
  planbareMonate: { month: number; year: number }[],
): { month: number; year: number; hasPlan: boolean }[] {
  const map = new Map<string, { month: number; year: number; hasPlan: boolean }>();
  for (const m of planbareMonate) {
    map.set(monatsSchluessel(m.month, m.year), { ...m, hasPlan: false });
  }
  for (const p of plaene) {
    if (p?.month == null || p?.year == null) continue;
    map.set(monatsSchluessel(p.month, p.year), { month: p.month, year: p.year, hasPlan: true });
  }
  return [...map.values()].sort((a, b) => a.year - b.year || a.month - b.month);
}
