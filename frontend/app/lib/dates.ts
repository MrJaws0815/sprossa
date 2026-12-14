// Deutsche Monatsnamen + ISO-Kalenderwoche (ohne externe Abhängigkeiten).

export const GERMAN_MONTHS = [
  "Januar", "Februar", "März", "April", "Mai", "Juni",
  "Juli", "August", "September", "Oktober", "November", "Dezember",
] as const;

/** 1-basiert: germanMonth(10) -> "Oktober" */
export function germanMonth(month: number): string {
  return GERMAN_MONTHS[month - 1] ?? String(month);
}

/** "Oktober 2026" */
export function germanMonthYear(month: number, year: number): string {
  return `${germanMonth(month)} ${year}`;
}

/** ISO-8601 Kalenderwoche (Montag als Wochenstart, KW 1 enthält den 4. Januar). */
export function isoWeek(date: Date = new Date()): number {
  const d = new Date(Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()));
  const dayNum = d.getUTCDay() || 7; // Sonntag = 7
  d.setUTCDate(d.getUTCDate() + 4 - dayNum);
  const yearStart = new Date(Date.UTC(d.getUTCFullYear(), 0, 1));
  return Math.ceil(((d.getTime() - yearStart.getTime()) / 86400000 + 1) / 7);
}

/** "Oktober 2026" für einen Monatsplan, mit Fallback auf month/year. */
export function planLabel(p: { month?: number | null; year?: number | null }): string {
  if (p?.month && p?.year) return germanMonthYear(p.month, p.year);
  return "–";
}

/** ISO-Woche als "2026-KW51" – stabiler Schlüssel für Sortierung/Dedupe. */
export function isoWeekKey(date: Date): string {
  const d = new Date(Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()));
  d.setUTCDate(d.getUTCDate() + 4 - (d.getUTCDay() || 7));
  return `${d.getUTCFullYear()}-KW${isoWeek(date)}`;
}

/** Montag der ISO-Kalenderwoche (Jan-4-Regel, UTC – keine Sommerzeit-Verschiebung). */
export function mondayOfIsoWeek(kw: number, jahr: number): Date {
  const jan4 = new Date(Date.UTC(jahr, 0, 4));
  const montag = new Date(jan4);
  montag.setUTCDate(jan4.getUTCDate() - ((jan4.getUTCDay() + 6) % 7));
  montag.setUTCDate(montag.getUTCDate() + (kw - 1) * 7);
  return montag;
}

/** "14.12." – Tag und Monat, ohne Jahr. */
export function formatDayMonth(date: Date, utc = false): string {
  const d = utc ? date.getUTCDate() : date.getDate();
  const m = (utc ? date.getUTCMonth() : date.getMonth()) + 1;
  return `${String(d).padStart(2, "0")}.${String(m).padStart(2, "0")}.`;
}

/**
 * SPR-024: Einheitliche Wochenbezeichnung „KW 51 · 14.–20.12.".
 *
 * Vorher stand im Plan „Woche 1–5" (Position im Monat) und in der
 * Einkaufsliste „KW 51" (ISO-Woche) – dieselbe Woche hatte zwei Namen.
 * Der Bereich wird aus dem echten Startdatum abgeleitet; das Jahr hängt nur
 * dran, wenn es nicht das laufende ist (sonst wird die Zeile unnötig lang).
 */
export function kwRange(start: Date, ende?: Date, utc = false): string {
  const e = ende ?? new Date(start.getTime() + 6 * 86400000);
  const kw = isoWeek(start);
  const sTag = String(utc ? start.getUTCDate() : start.getDate()).padStart(2, "0");
  const sMonat = (utc ? start.getUTCMonth() : start.getMonth()) + 1;
  const eMonat = (utc ? e.getUTCMonth() : e.getMonth()) + 1;
  const endeText = formatDayMonth(e, utc);
  // Innerhalb eines Monats ohne führende Null am Starttag („7.–13.12."),
  // über die Monatsgrenze mit vollständigem Datum („28.12.–03.01.").
  const bereich =
    sMonat === eMonat
      ? `${Number(sTag)}.–${endeText}`
      : `${formatDayMonth(start, utc)}–${endeText}`;
  const jahr = utc ? e.getUTCFullYear() : e.getFullYear();
  const mitJahr = jahr !== new Date().getFullYear() ? `${bereich}${jahr}` : bereich;
  return `KW ${kw} · ${mitJahr}`;
}

