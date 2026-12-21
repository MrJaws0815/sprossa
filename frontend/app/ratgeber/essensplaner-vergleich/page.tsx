import type { Metadata } from "next";
import Link from "next/link";

/**
 * SEO-Seite B (AP-14): „Essensplaner für Familien im Vergleich".
 *
 * Ziel-Keyword: `essensplaner familie` (Zweit: `essensplaner familie app`,
 * `einkaufsliste app familie`).
 *
 * Bewusst KEINE Preis- oder Leistungsversprechen über fremde Anbieter: Preise
 * und Funktionsumfang ändern sich, und Behauptungen über Wettbewerber wären
 * ohne aktuelle Quelle unseriös. Stattdessen: Prüfkriterien + ehrliche
 * Einordnung der App-Typen. Namentliche Nennung nur dort, wo es um die
 * Kategorie geht (z. B. Bring! als reine Einkaufslisten-App).
 */

export const metadata: Metadata = {
  title: "Essensplaner für Familien im Vergleich: 7 Prüfkriterien",
  description:
    "Woran man einen guten Familien-Essensplaner erkennt: Wochen- vs. Monatsplan, Portionen pro Person, deutsche Supermärkte, Einkaufsliste, Export. Mit Checkliste.",
  alternates: { canonical: "/ratgeber/essensplaner-vergleich" },
  openGraph: {
    title: "Essensplaner für Familien im Vergleich: 7 Prüfkriterien",
    description:
      "Wer Familien-Essensplaner vergleicht, sollte auf sieben Dinge achten – nicht auf die Zahl der Rezepte.",
    type: "article",
    url: "/ratgeber/essensplaner-vergleich",
  },
};

const KRITERIEN = [
  {
    titel: "1. Wochenplan oder Monatsplan?",
    text:
      "Die meisten Planer planen sieben Tage. Für Familien ist das der größte Unterschied: Ein Monatsplan spart drei von vier Planungsrunden. Prüffrage: Kann die App den Zeitraum frei wählen – oder nur „diese Woche“?",
  },
  {
    titel: "2. Rechnet sie Portionen pro Person?",
    text:
      "„Für 4 Personen“ ist keine Portionsangabe. Ein Kind isst weniger als ein Erwachsener, und nicht jeden Tag gleich. Prüffrage: Kannst du pro Familienmitglied Alter und Portionsgröße hinterlegen?",
  },
  {
    titel: "3. Kennt sie Allergien und Abneigungen – auch beim Einkauf?",
    text:
      "Viele Planer filtern Rezepte, vergessen aber die Einkaufsliste. Prüffrage: Steht eine Zutat, die ein Kind nicht isst, am Ende trotzdem auf der Liste?",
  },
  {
    titel: "4. Passt die Einkaufsliste zum deutschen Supermarkt?",
    text:
      "Eine Liste nach Gängen des gewählten Markts spart im Laden echte Wege. Prüffrage: Sortiert die App nach Obst, Gemüse, Kühlregal, Vorrat – und bleibt das beim Marktwechsel erhalten?",
  },
  {
    titel: "5. Werden Mengen kaufbar gerundet?",
    text:
      "Rezepte rechnen in Kochmengen („300 g Butter“), gekauft wird in Packungen („2 × 250 g“). Prüffrage: Zeigt die App die kaufbare Menge, oder muss man im Laden selbst rechnen?",
  },
  {
    titel: "6. Gibt es einen Weg in die Einkaufs-App?",
    text:
      "Viele Familien haken im Supermarkt in Bring! oder einer geteilten Notiz ab. Prüffrage: Lässt sich die Liste exportieren – als Datei, als Link oder direkt in eine Einkaufs-App?",
  },
  {
    titel: "7. Woher kommen die Produktdaten?",
    text:
      "Wenn eine App Produkte empfiehlt oder bewertet: Steht dabei, woher die Angaben stammen und wie aktuell sie sind? Prüffrage: Ist die Quelle genannt (z. B. Open Food Facts) und die Bewertung nachvollziehbar – oder nur ein Sternchen?",
  },
];

const TYPEN = [
  {
    name: "Reine Einkaufslisten-Apps",
    beispiel: "z. B. Bring!",
    gut: "Teilen im Haushalt, Abhaken im Laden, Erinnerungen.",
    fehlt: "Kein Plan, keine Rezepte, keine Portionen – die Liste muss man selbst schreiben.",
    fuer: "Wer den Plan schon hat und nur die Liste digital braucht.",
  },
  {
    name: "Rezeptportale mit Merkliste",
    beispiel: "große Kochseiten",
    gut: "Riesige Rezeptauswahl, Inspiration, Bewertungen.",
    fehlt: "Kein Monatsraster, keine automatische Liste, keine Portionslogik pro Kind.",
    fuer: "Wer Rezepte sucht, aber gern selbst plant.",
  },
  {
    name: "KI-Wochenplaner",
    beispiel: "diverse Apps",
    gut: "Schneller Vorschlag für sieben Tage, oft mit Vorlieben-Filter.",
    fehlt: "Meist nur Wochenhorizont, Kinderprofile selten, Listen oft ohne Supermarktbezug.",
    fuer: "Wer kurzfristig Abwechslung braucht.",
  },
  {
    name: "Familien-Planer mit Monatshorizont",
    beispiel: "Sprossa",
    gut: "Einmal planen für den Monat, Portionen pro Person, Einkaufsliste nach Markt-Gängen inklusive kaufbarer Packungsgrößen, Bring!-Export.",
    fehlt: "Jünger als die großen Portale – weniger Rezepte als ein Kochportal mit zehntausend Gerichten.",
    fuer: "Familien, die Planung als Last empfinden und Ruhe im Alltag wollen.",
  },
];

const FAQ = [
  {
    frage: "Was ist der wichtigste Unterschied zwischen Essensplanern?",
    antwort:
      "Der Planungshorizont. Sieben Tage oder ein ganzer Monat – das entscheidet, ob du vier Mal im Monat planst oder ein Mal. Alles andere ist danach Detail.",
  },
  {
    frage: "Brauche ich Kinderprofile wirklich?",
    antwort:
      "Wenn die Portionen passen sollen, ja. Ohne sie kochst du entweder zu viel oder für ein Kind extra. Der Aufwand für die Einrichtung ist einmalig und klein.",
  },
  {
    frage: "Kann ich meine Einkaufsliste in Bring! übernehmen?",
    antwort:
      "Bei Sprossa ja: Die Liste lässt sich über einen Freigabe-Link in Bring! importieren, ebenso einzelne Rezepte. Bei anderen Anbietern lohnt der Blick in die Export-Funktion – viele bieten nur PDF.",
  },
  {
    frage: "Sind mehr Rezepte automatisch besser?",
    antwort:
      "Nein. Für den Alltag zählt, dass die Gerichte zur Familie passen und die Mengen stimmen. Ein Katalog mit 300 passenden Rezepten schlägt 10.000, von denen die Hälfte ausscheidet.",
  },
  {
    frage: "Woran erkenne ich, ob eine Produktbewertung seriös ist?",
    antwort:
      "Daran, ob die Kriterien und die Datenquelle genannt sind. Beispiel Sprossa: Nutri-Score, Verarbeitungsgrad, Bio-Siegel und Zutatenliste, Daten von Open Food Facts (offene Datenbank) – keine Testergebnisse Dritter, keine Gesundheitsversprechen.",
  },
];

export default function EssensplanerVergleichPage() {
  const article = {
    "@context": "https://schema.org",
    "@type": "Article",
    headline: "Essensplaner für Familien im Vergleich: die 7 Prüfkriterien",
    description:
      "Checkliste für den Vergleich von Familien-Essensplanern: Planungshorizont, Portionen pro Person, Allergien, Supermarktbezug, kaufbare Mengen, Export, Datenquelle.",
    author: { "@type": "Organization", name: "Sprossa" },
    publisher: { "@type": "Organization", name: "Sprossa" },
    mainEntityOfPage: "https://sprossa.de/ratgeber/essensplaner-vergleich",
    inLanguage: "de-DE",
  };
  const faq = {
    "@context": "https://schema.org",
    "@type": "FAQPage",
    mainEntity: FAQ.map((f) => ({
      "@type": "Question",
      name: f.frage,
      acceptedAnswer: { "@type": "Answer", text: f.antwort },
    })),
  };

  return (
    <main className="mx-auto max-w-2xl px-5 py-12">
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(article) }}
      />
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(faq) }} />

      <nav className="mb-8 text-sm">
        <Link href="/" className="font-bold text-sprossa-dark underline">
          ← Zurück zu Sprossa
        </Link>
        <span className="mx-2 text-sprossa-muted">·</span>
        <Link href="/ratgeber" className="text-sprossa-muted-strong underline">
          Alle Ratgeber
        </Link>
      </nav>

      <article className="space-y-6 text-sprossa-ink">
        <header>
          <p className="text-xs font-bold uppercase tracking-wide text-sprossa-muted">Ratgeber</p>
          <h1 className="mt-2 font-display text-3xl font-bold text-sprossa-ink">
            Essensplaner für Familien im Vergleich: die 7 Prüfkriterien
          </h1>
          <p className="mt-3 text-sprossa-muted-strong">
            Wer Essensplaner vergleicht, schaut meist zuerst auf die Rezeptzahl. Dabei entscheidet
            etwas anderes darüber, ob der Planer im Alltag funktioniert – diese sieben Punkte.
          </p>
        </header>

        <section>
          <h2 className="font-display text-xl font-bold">Die sieben Kriterien</h2>
          <dl className="mt-2 space-y-3">
            {KRITERIEN.map((k) => (
              <div key={k.titel}>
                <dt className="font-semibold">{k.titel}</dt>
                <dd className="mt-1 text-sprossa-muted-strong">{k.text}</dd>
              </div>
            ))}
          </dl>
        </section>

        <section>
          <h2 className="font-display text-xl font-bold">Die vier App-Typen – wofür sie taugen</h2>
          <p className="mt-2">
            Statt Namen und Preise zu vergleichen (beides ändert sich ständig), lohnt die Einordnung
            nach Typ. Fast jede App lässt sich einem dieser vier zuordnen:
          </p>
          <div className="mt-3 space-y-4">
            {TYPEN.map((t) => (
              <div key={t.name} className="rounded-lg border border-sprossa-ink/10 p-3">
                <h3 className="font-semibold">
                  {t.name}{" "}
                  <span className="text-sm font-normal text-sprossa-muted">({t.beispiel})</span>
                </h3>
                <p className="mt-1 text-sm">
                  <strong>Kann:</strong> {t.gut}
                </p>
                <p className="mt-1 text-sm">
                  <strong>Kann nicht:</strong> {t.fehlt}
                </p>
                <p className="mt-1 text-sm text-sprossa-muted-strong">
                  <strong>Passt zu:</strong> {t.fuer}
                </p>
              </div>
            ))}
          </div>
        </section>

        <section>
          <h2 className="font-display text-xl font-bold">Wo Sprossa in diesem Vergleich steht</h2>
          <p className="mt-2">
            Sprossa ist der vierte Typ: Monatsplan für Familien, Portionen pro Person, Einkaufsliste
            nach den Gängen des gewählten Supermarkts inklusive kaufbarer Packungsgrößen
            („300 g Butter“ → „2 × 250 g“), Export nach Bring!, Produktvergleich auf Basis von Open
            Food Facts und amtliche Rückruf-Hinweise zu Artikeln auf der Liste.
          </p>
          <p className="mt-2">
            Und wo wir schwächer sind: Die Rezeptauswahl ist kleiner als bei einem etablierten
            Kochportal, und es gibt keine Community-Bewertungen. Wenn du vor allem Inspiration suchst,
            ist ein Rezeptportal die bessere Wahl – wenn du Ruhe im Alltag willst, ein Monatsplaner.
          </p>
        </section>

        <section className="rounded-xl bg-sprossa-sage/40 p-4">
          <h2 className="font-display text-lg font-bold">Checkliste zum Ausprobieren</h2>
          <p className="mt-2 text-sm">
            Nimm einen echten Wochenplan aus deinem Haushalt und spiele ihn in der Testversion durch.
            Wenn die App die kaufbare Menge zeigt, die Liste nach Gängen sortiert und die Zutat, die
            dein Kind nicht isst, nicht auf der Liste landet, passt sie.
          </p>
          <p className="mt-3">
            <Link
              href="/register"
              className="inline-block rounded-lg bg-sprossa-green px-4 py-2 font-bold text-white"
            >
              Sprossa kostenlos testen
            </Link>
          </p>
        </section>

        <section>
          <h2 className="font-display text-xl font-bold">Häufige Fragen</h2>
          <dl className="mt-2 space-y-3">
            {FAQ.map((f) => (
              <div key={f.frage}>
                <dt className="font-semibold">{f.frage}</dt>
                <dd className="mt-1 text-sprossa-muted-strong">{f.antwort}</dd>
              </div>
            ))}
          </dl>
        </section>

        <footer className="border-t border-sprossa-ink/10 pt-4 text-sm">
          <p className="text-sprossa-muted-strong">
            Weiterlesen:{" "}
            <Link href="/ratgeber/essensplan-familie" className="underline">
              Essensplan für die Familie: einmal planen, den Monat entspannen
            </Link>
            . Transparenz: Diese Seite beschreibt den Markt aus unserer Sicht; wir verkaufen Sprossa.
            Preise und Funktionsumfang anderer Anbieter nennen wir bewusst nicht, weil sie sich
            ändern.
          </p>
        </footer>
      </article>
    </main>
  );
}
