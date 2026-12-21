import type { Metadata } from "next";
import Link from "next/link";

/**
 * SEO-Seite A (AP-14): „Essensplan für die Familie" — Monatsplan, Zeit & Geld.
 *
 * Ziel-Keyword: `essensplan familie` (Zweit: `monatsplan essen familie`).
 * Quelle der Keyword-Wahl: Obsidian „SEO Keyword-Recherche 2026-12-20".
 *
 * Regeln für diese Seite:
 *  - keine Gesundheitsversprechen, keine Testergebnisse Dritter
 *  - Zahlen nur mit Quelle und nur, wenn sie belegt sind
 *  - kein Werbe-Sprech: der Text soll auch ohne Registrierung nützlich sein
 */

export const metadata: Metadata = {
  title: "Essensplan für die Familie: Zeit & Geld sparen",
  description:
    "Einmal im Monat planen statt jede Woche neu: Wie ein Familien-Essensplan mit saisonaler Einkaufsliste Zeit, Geld und Nerven spart – mit belegten Zahlen.",
  alternates: { canonical: "/ratgeber/essensplan-familie" },
  openGraph: {
    title: "Essensplan für die Familie: Zeit & Geld sparen",
    description:
      "Monatsplan statt Wochenplan: was das für Familien wirklich bringt – und wo die Grenzen liegen.",
    type: "article",
    url: "/ratgeber/essensplan-familie",
  },
};

const FAQ = [
  {
    frage: "Ist ein Monatsplan nicht unflexibel?",
    antwort:
      "Die Grundstruktur steht, einzelne Tage lassen sich tauschen. Wer eine Mahlzeit verschiebt oder tauscht, verliert die Einkaufsliste nicht – die Mengen bleiben ja gleich.",
  },
  {
    frage: "Wie lange dauert die Einrichtung?",
    antwort:
      "Für Haushaltsgröße, Allergien und Abneigungen braucht es einmalig etwa zehn Minuten. Danach ist es ein Planungslauf pro Monat statt vier pro Monat.",
  },
  {
    frage: "Funktioniert das mit Allergien und Abneigungen?",
    antwort:
      "Ja, wenn der Planer sie pro Person kennt. Wichtig ist, dass die Abneigungen nicht nur beim Planen, sondern auch bei der Einkaufsliste berücksichtigt werden – sonst steht Zutat X trotzdem auf der Liste.",
  },
  {
    frage: "Spare ich damit wirklich Geld?",
    antwort:
      "Der größte Hebel ist nicht der Stückpreis, sondern der Einkauf: weniger Spontankäufe, weniger Nachkäufe, weniger weggeworfene Lebensmittel. Wie viel das ausmacht, hängt vom Haushalt ab – belegte Größenordnungen stehen oben im Text.",
  },
  {
    frage: "Brauche ich dafür eine App?",
    antwort:
      "Nein. Ein Zettel mit vier Wochen und eine Einkaufsliste funktionieren auch. Eine App hilft beim Rechnen der Mengen, beim Sortieren nach Supermarkt-Gängen und beim Abhaken im Laden.",
  },
];

export default function EssensplanFamiliePage() {
  const article = {
    "@context": "https://schema.org",
    "@type": "Article",
    headline: "Essensplan für die Familie: einmal planen, den Monat entspannen",
    description:
      "Wie ein Familien-Essensplan mit saisonaler Einkaufsliste Zeit und Geld spart – mit belegten Zahlen zu Lebensmittelabfällen.",
    author: { "@type": "Organization", name: "Sprossa" },
    publisher: { "@type": "Organization", name: "Sprossa" },
    mainEntityOfPage: "https://sprossa.de/ratgeber/essensplan-familie",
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
            Essensplan für die Familie: einmal planen, den Monat entspannen
          </h1>
          <p className="mt-3 text-sprossa-muted-strong">
            „Was kochen wir heute?“ ist die häufigste Frage in Familienhaushalten. Ein Essensplan
            beantwortet sie – nicht jeden Abend neu, sondern für einen ganzen Monat.
          </p>
        </header>

        <section>
          <h2 className="font-display text-xl font-bold">Das eigentliche Problem ist die Schleife</h2>
          <p className="mt-2">
            Die meisten Familien planen wöchentlich. Das heißt: vier Mal im Monat Rezepte
            zusammensuchen, vier Mal entscheiden, was eingekauft wird, vier Mal eine Liste
            schreiben. Jede dieser Runden kostet nicht nur Zeit, sondern auch Geld – weil in der
            Hektik mehr im Wagen landet als geplant, und weil Vergessenes später nachgekauft wird
            (meist teurer, meist im kleinen Laden um die Ecke).
          </p>
          <p className="mt-2">
            Dazu kommt die mentale Last: Wer den Plan im Kopf hat, plant permanent mit. Diese Last
            liegt in den meisten Haushalten bei einer Person.
          </p>
        </section>

        <section>
          <h2 className="font-display text-xl font-bold">Monatsplan statt Wochenplan: was das ändert</h2>
          <ul className="mt-2 list-disc space-y-1 pl-5">
            <li>
              <strong>Ein Planungslauf statt vier.</strong> Aus vier überschaubaren Runden wird eine
              Sitzung – danach ist Ruhe.
            </li>
            <li>
              <strong>Mengen lassen sich zusammenfassen.</strong> Wer vier Wochen einzeln plant, kauft
              vier Mal eine halbe Packung. Wer den Monat zusammen plant, kauft eine ganze und
              verbraucht sie.
            </li>
            <li>
              <strong>Der Einkauf wird planbar.</strong> Einmal oder zweimal pro Woche, mit vollständiger
              Liste – statt drei kleiner Panik-Einkäufe.
            </li>
            <li>
              <strong>Saison lässt sich einplanen.</strong> Im Monatsraster sieht man, was über den
              Zeitraum günstig und reif ist, statt jede Woche neu zu googeln.
            </li>
          </ul>
        </section>

        <section>
          <h2 className="font-display text-xl font-bold">Was das an Lebensmitteln spart – belegt</h2>
          <p className="mt-2">
            Der Effekt von Einkaufs- und Mengenplanung auf Lebensmittelabfälle ist untersucht:
          </p>
          <ul className="mt-2 list-disc space-y-1 pl-5">
            <li>
              Das Projekt <strong>DiFo 2.0</strong> (TU Berlin / Slow Food Deutschland, gefördert vom
              Bundesministerium für Landwirtschaft, Ernährung und Heimat, September 2026) zeigt:
              Nach Maßnahmen zu Einkaufsplanung, Lagerung, Haltbarkeit und Resteverwertung sanken die{" "}
              <strong>vermeidbaren</strong> Lebensmittelabfälle privater Haushalte um{" "}
              <strong>27,1 %</strong> (Gesamtmenge −16,1 %).
            </li>
            <li>
              Das Citizen-Science-Projekt <strong>„Deutschland rettet Lebensmittel!“</strong> (BMEL,
              2022) kommt auf rund <strong>25 %</strong> weniger Abfall bei Haushalten, die nach den
              „10 Goldenen Regeln“ planten, einkauften und lagerten.
            </li>
          </ul>
          <p className="mt-2 text-sm text-sprossa-muted-strong">
            Wichtig zur Einordnung: Das sind Studienergebnisse für Haushalte, die ihre Planung
            tatsächlich umgestellt haben – keine Garantie für den einzelnen Haushalt. Und es geht um
            vermeidbaren Abfall, nicht um den Einkaufspreis.
          </p>
        </section>

        <section>
          <h2 className="font-display text-xl font-bold">Der Punkt, den die meisten Planer vergessen: Portionen</h2>
          <p className="mt-2">
            Ein Plan, der für „4 Personen“ rechnet, passt selten. Ein Erwachsener isst anders als ein
            Kind, ein Kind isst diese Woche anders als nächste. Wer das ignoriert, kocht doppelt – einmal
            für die Familie, einmal fürs Kind, das „das nicht mag“.
          </p>
          <p className="mt-2">
            Deshalb lohnt ein Planer, der Portionen pro Person rechnet und Abneigungen sowie Allergien
            nicht nur beim Rezept, sondern auch beim Einkauf berücksichtigt. Sonst steht die Zutat
            trotzdem auf der Liste, die niemand isst.
          </p>
        </section>

        <section>
          <h2 className="font-display text-xl font-bold">Wochenplan vs. Monatsplan im Vergleich</h2>
          <div className="mt-3 overflow-x-auto">
            <table className="w-full border-collapse text-sm">
              <thead>
                <tr className="border-b border-sprossa-ink/15 text-left">
                  <th className="py-2 pr-3 font-bold">Kriterium</th>
                  <th className="py-2 pr-3 font-bold">Wochenplan</th>
                  <th className="py-2 font-bold">Monatsplan</th>
                </tr>
              </thead>
              <tbody>
                <tr className="border-b border-sprossa-ink/10">
                  <td className="py-2 pr-3">Planungsaufwand</td>
                  <td className="py-2 pr-3">4× pro Monat</td>
                  <td className="py-2">1× pro Monat</td>
                </tr>
                <tr className="border-b border-sprossa-ink/10">
                  <td className="py-2 pr-3">Entscheidungen</td>
                  <td className="py-2 pr-3">jede Woche neu</td>
                  <td className="py-2">einmal, dann Ruhe</td>
                </tr>
                <tr className="border-b border-sprossa-ink/10">
                  <td className="py-2 pr-3">Mengen zusammenfassen</td>
                  <td className="py-2 pr-3">kaum möglich</td>
                  <td className="py-2">möglich</td>
                </tr>
                <tr className="border-b border-sprossa-ink/10">
                  <td className="py-2 pr-3">Saison eingeplant</td>
                  <td className="py-2 pr-3">pro Woche neu</td>
                  <td className="py-2">im Monatsraster</td>
                </tr>
                <tr>
                  <td className="py-2 pr-3">Flexibilität</td>
                  <td className="py-2 pr-3">hoch</td>
                  <td className="py-2">hoch, wenn Tage tauschbar bleiben</td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>

        <section>
          <h2 className="font-display text-xl font-bold">Für wen sich ein Monatsplan lohnt – und für wen nicht</h2>
          <p className="mt-2">
            <strong>Lohnt sich</strong> für Haushalte mit geregelter Woche, in denen regelmäßig gekocht
            wird und Planung als Last empfunden wird. <strong>Weniger</strong> für Menschen, die
            spontan kochen wollen und ohnehin fast täglich einkaufen.
          </p>
        </section>

        <section>
          <h2 className="font-display text-xl font-bold">So setzt du es diese Woche um</h2>
          <ol className="mt-2 list-decimal space-y-1 pl-5">
            <li>Vier Wochen aufschreiben, nicht sieben Tage. Grob reicht: Gericht + ungefähre Portionen.</li>
            <li>Zutaten zusammenfassen: Was kommt mehrfach vor? Das ist dein Sammelposten.</li>
            <li>Nach Supermarkt-Gängen sortieren – spart im Laden die Wege und die Rückwege.</li>
            <li>Mengen auf kaufbare Packungen runden („300 g Butter“ → „2 × 250 g“).</li>
            <li>Liste teilen. Wer für alle einkauft, sollte nicht raten müssen.</li>
          </ol>
        </section>

        <section className="rounded-xl bg-sprossa-sage/40 p-4">
          <h2 className="font-display text-lg font-bold">Wo Sprossa das übernimmt</h2>
          <p className="mt-2 text-sm">
            Sprossa erstellt aus Haushaltsgröße, Allergien und Abneigungen einen Plan für den ganzen
            Monat, rechnet Portionen pro Person, erzeugt daraus eine Einkaufsliste nach Gängen des
            gewählten Supermarkts (inklusive kaufbarer Packungsgrößen) und lässt sich nach Bring!
            exportieren. Kostenlos testen, ohne Kreditkarte.
          </p>
          <p className="mt-3">
            <Link
              href="/register"
              className="inline-block rounded-lg bg-sprossa-green px-4 py-2 font-bold text-white"
            >
              Kostenlos registrieren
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
            Quellen: DiFo 2.0 (TU Berlin / Slow Food Deutschland / BMLEH, 09/2026), „Deutschland rettet
            Lebensmittel!“ (BMEL, 2022). Weiterlesen:{" "}
            <Link href="/ratgeber/essensplaner-vergleich" className="underline">
              Essensplaner für Familien im Vergleich
            </Link>
            .
          </p>
        </footer>
      </article>
    </main>
  );
}
