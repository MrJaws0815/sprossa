import type { Metadata } from "next";
import Link from "next/link";

/**
 * Ratgeber-Übersicht (AP-14). Zwei Seiten, ein Einstieg — dient der internen
 * Verlinkung und als Hub für künftige Inhalte.
 */

export const metadata: Metadata = {
  title: "Ratgeber: Essensplanung für Familien",
  description:
    "Zwei Leitfäden zur Familien-Essensplanung: Monatsplan statt Wochenplan – und woran man einen guten Essensplaner erkennt.",
  alternates: { canonical: "/ratgeber" },
};

const SEITEN = [
  {
    href: "/ratgeber/essensplan-familie",
    titel: "Essensplan für die Familie: einmal planen, den Monat entspannen",
    text:
      "Warum die wöchentliche Planungsrunde Zeit und Geld kostet, was Studien zu Lebensmittelabfällen zeigen und wie ein Monatsplan im Alltag aussieht.",
  },
  {
    href: "/ratgeber/essensplaner-vergleich",
    titel: "Essensplaner für Familien im Vergleich: die 7 Prüfkriterien",
    text:
      "Woran man einen guten Familien-Essensplaner erkennt – Planungshorizont, Portionen pro Person, Allergien, Supermarktbezug, kaufbare Mengen, Export, Datenquelle.",
  },
];

export default function RatgeberPage() {
  return (
    <main className="mx-auto max-w-2xl px-5 py-12">
      <nav className="mb-8 text-sm">
        <Link href="/" className="font-bold text-sprossa-dark underline">
          ← Zurück zu Sprossa
        </Link>
      </nav>

      <h1 className="font-display text-3xl font-bold text-sprossa-ink">Ratgeber</h1>
      <p className="mt-2 text-sprossa-muted-strong">
        Praxiswissen zur Familien-Essensplanung — ohne Werbeversprechen.
      </p>

      <ul className="mt-8 space-y-4">
        {SEITEN.map((s) => (
          <li key={s.href} className="rounded-xl border border-sprossa-ink/10 p-4">
            <Link href={s.href} className="font-display text-lg font-bold text-sprossa-ink underline">
              {s.titel}
            </Link>
            <p className="mt-1 text-sm text-sprossa-muted-strong">{s.text}</p>
          </li>
        ))}
      </ul>
    </main>
  );
}
