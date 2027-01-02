import type { Metadata } from "next";
import Link from "next/link";

/**
 * SEO-Seite C: „Essensplan Januar" (AP-14-Nachfolger).
 *
 * Ziel-Keyword: `essensplan januar` (Zweit: `januar essensplan familie`,
 * `gesund essen januar`, `meal prep januar`).
 *
 * Warum dieses Thema: Der Januar ist der Monat mit den meisten Vorsätzen und
 * dem größten Abstand zwischen Anspruch und Alltag. Wir verkaufen keine
 * Diätberatung (siehe NUT-018) — der Artikel handelt von Planung, Einkauf und
 * Zeit, nicht von Abnehmen. Alle Gerichte sind echte Katalogeinträge.
 */

export const metadata: Metadata = {
  title: "Essensplan Januar: 31 Abende planen, statt jeden Tag neu entscheiden",
  description:
    "Warum der Januar der beste Monat zum Essenplanen ist: Lieferdienst-Rückfall, Spontankäufe, Vorsatz-Druck – und wie ein Monatsplan mit Einkaufsliste in Markt-Reihenfolge das löst.",
  alternates: { canonical: "/ratgeber/essensplan-januar" },
  openGraph: {
    title: "Essensplan Januar: 31 Abende planen, statt jeden Tag neu entscheiden",
    description:
      "Der Januar ist der Monat der Vorsätze — und der Monat, in dem Essensplanung am meisten bringt. Ein Plan für 31 Abende, ein Einkauf in Markt-Reihenfolge, Reste-Tage inklusive.",
    type: "article",
    url: "/ratgeber/essensplan-januar",
  },
};

const JANUAR_PROBLEME = [
  {
    titel: "Der Lieferdienst-Rückfall",
    text:
      "Zwei Wochen Urlaub, unregelmäßige Tage, keine Einkäufe: Im Januar landet öfter etwas auf dem Tisch, das niemand geplant hat. Das ist kein Charakterproblem, sondern eine Entscheidung, die jeden Abend neu getroffen werden muss – meistens dann, wenn alle schon hungrig sind.",
  },
  {
    titel: "Der Einkauf ohne Liste",
    text:
      "Wer ohne Liste einkauft, kauft nach Appetit statt nach Plan: dreimal Milch, einmal zu viel Frischkäse, und am Ende fehlt trotzdem die eine Zutat fürs Abendessen. Das Geld ist nicht weg, weil man zu viel kauft – sondern weil man zweimal kauft.",
  },
  {
    titel: "Der Vorsatz-Druck",
    text:
      "Im Januar sollen plötzlich alle alles gleichzeitig ändern: weniger Zucker, mehr Gemüse, weniger Geld, mehr Sport. Ein Essensplan ist keine Diät und verspricht keine Kilos. Er nimmt eine einzige Entscheidung aus dem Tag — die Frage, was es heute gibt.",
  },
];

const WARUM_JANUAR = [
  {
    titel: "Der Monat hat 31 Abende",
    text:
      "Ein Wochenplan deckt sieben davon ab. Die restlichen 24 entscheidet man spontan — und genau dort entstehen die Take-away-Abende. Ein Monatsplan entscheidet alle 31 auf einmal.",
  },
  {
    titel: "Die Einkäufe sind im Januar planbarer",
    text:
      "Nach den Feiertagen ist der Kühlschrank leer und der Vorrat bekannt. Wer jetzt einmal durchgeht, weiß vier Wochen lang, was fehlt. Das ist der Moment, in dem eine Liste nach Marktbereichen am meisten spart.",
  },
  {
    titel: "Reste-Tage passen zum Januar",
    text:
      "Wer im Januar sparen will, muss nicht weniger kochen – sondern weniger wegwerfen. Ein Kochtag für zwei Abende heißt: eine Portion mehr, ein Abend weniger Arbeit, und am nächsten Tag fünf Minuten bis zum Essen.",
  },
];

const KOCHTAGE = [
  ["Montag", "Chili-Mais-Pfanne mit Avocado", "10 Min.", "kocht für Dienstag"],
  ["Dienstag", "Chili-Mais-Reste mit Reis", "5 Min.", "Reste von Montag"],
  ["Mittwoch", "Caprese-Salat mit Büffelmozzarella", "10 Min.", "schnell"],
  ["Donnerstag", "Gebratener Reis mit Ei und Erbsen", "20 Min.", "kocht für Freitag"],
  ["Freitag", "Reis-Reste mit Ei", "5 Min.", "Reste von Donnerstag"],
  ["Samstag", "Wrap mit Feta, Paprika und Kräuterquark", "10 Min.", "ohne Kochen"],
  ["Sonntag", "Tortellini in Tomaten-Sahne-Soße", "13 Min.", "Sonntag, kurz"],
];

const FAQ = [
  {
    frage: "Ist ein Essensplan im Januar nicht zu spät?",
    antwort:
      "Nein. Ein Monatsplan beginnt mit dem nächsten Einkauf, nicht mit dem 1. Januar. Wer am 12. startet, plant die restlichen 19 Abende des Monats — das sind mehr Abende, als ein Wochenplan je abdeckt.",
  },
  {
    frage: "Muss ich dafür Vorsätze haben?",
    antwort:
      "Nein. Sprossa ist kein Vorsatz-Tool. Es entscheidet, was an welchem Tag auf den Tisch kommt, und schreibt die Einkaufsliste dazu. Was ihr esst, bleibt eure Entscheidung.",
  },
  {
    frage: "Was, wenn ein Gericht nicht passt?",
    antwort:
      "Ihr tauscht es gegen einen Vorschlag im selben Zeitbudget. Der übrige Plan bleibt stehen, und der Tausch lässt sich rückgängig machen — auch nach dem Neuladen.",
  },
  {
    frage: "Wie lange dauert die Einrichtung wirklich?",
    antwort:
      "Fünf kurze Schritte, zusammen etwa drei Minuten: wer mitisst, was gegessen wird, wie viel Zeit an Werktagen bleibt, wo ihr einkauft. Danach steht der Plan für den ganzen Monat.",
  },
];

export default function RatgeberJanuar() {
  return (
    <main id="main">
      <article className="mx-auto max-w-[760px] px-6 py-12">
        <p className="mb-2 text-[13px] font-extrabold uppercase tracking-[.14em] text-sprossa-dark">
          Ratgeber · Planung
        </p>
        <h1 className="font-display text-[clamp(32px,4.2vw,48px)] font-semibold leading-[1.08] text-balance text-sprossa-ink">
          Essensplan Januar: 31 Abende planen, statt jeden Tag neu entscheiden
        </h1>
        <p className="mt-4 max-w-[62ch] text-[18px] leading-[1.65] text-sprossa-muted-strong">
          Der Januar ist der Monat der Vorsätze — und der Monat, in dem die
          Frage „Was kochen wir?" am häufigsten unbeantwortet bleibt. Warum ein
          Monatsplan gerade jetzt mehr bringt als jede gute Absicht.
        </p>

        <section className="mt-10">
          <h2 className="font-display text-[28px] font-semibold text-sprossa-ink">
            Drei Januar-Probleme, die nichts mit Disziplin zu tun haben
          </h2>
          <div className="mt-4 grid gap-4">
            {JANUAR_PROBLEME.map((p) => (
              <div className="rounded-[18px] border border-sprossa-ink/10 bg-white p-5">
                <h3 className="text-[19px] font-extrabold text-sprossa-ink">{p.titel}</h3>
                <p className="mt-1 text-[16px] leading-[1.65] text-sprossa-muted-strong">{p.text}</p>
              </div>
            ))}
          </div>
        </section>

        <section className="mt-10">
          <h2 className="font-display text-[28px] font-semibold text-sprossa-ink">
            Warum der Januar der beste Monat zum Planen ist
          </h2>
          <dl className="mt-4 space-y-5">
            {WARUM_JANUAR.map((w) => (
              <div>
                <dt className="text-[19px] font-extrabold text-sprossa-ink">{w.titel}</dt>
                <dd className="mt-1 max-w-[62ch] text-[16px] leading-[1.65] text-sprossa-muted-strong">
                  {w.text}
                </dd>
              </div>
            ))}
          </dl>
        </section>

        <section className="mt-10">
          <h2 className="font-display text-[28px] font-semibold text-sprossa-ink">
            So sieht eine Januar-Woche aus
          </h2>
          <p className="mt-2 max-w-[62ch] text-[16px] leading-[1.65] text-sprossa-muted-strong">
            Sieben Abende aus dem echten Katalog, mit den Zeiten, die am Rezept
            stehen. Zwei Kochtage, zwei Reste-Tage, drei kurze Gerichte — an
            keinem Werktag über 20 Minuten.
          </p>
          <ol className="mt-4 list-none p-0">
            {KOCHTAGE.map(([tag, gericht, min, hinweis]) => (
              <li
                key={tag}
                className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 border-b border-sprossa-ink/10 py-3"
              >
                <span className="min-w-[92px] text-[15px] font-extrabold text-sprossa-dark">{tag}</span>
                <span className="flex-1 text-[16px] text-sprossa-ink">{gericht}</span>
                <span className="text-[14px] text-sprossa-muted-strong">{min}</span>
                <span className="text-[13px] text-sprossa-muted-strong">{hinweis}</span>
              </li>
            ))}
          </ol>
          <p className="mt-3 text-[14px] text-sprossa-muted-strong">
            Eine Auswahl aus 512 Rezepten. In der App steht an jedem Tag ein
            Gericht, das zu euren Zeiten, Vorlieben und Allergenen passt.
          </p>
        </section>

        <section className="mt-10">
          <h2 className="font-display text-[28px] font-semibold text-sprossa-ink">
            Was der Plan im Januar übernimmt
          </h2>
          <ul className="mt-3 grid list-none gap-3 p-0 sm:grid-cols-2">
            {[
              ["31 Abende statt sieben", "Der Monat ist am Tag der Einrichtung entschieden."],
              ["Einkauf in Markt-Reihenfolge", "Obst, Gemüse, Brot, Kühlregal, Konserven – ein Weg durch den Laden."],
              ["Kochtag und Reste-Tag als Paar", "Ein Topf, zwei Abende; am zweiten Tag steht das Essen in fünf Minuten."],
              ["Portionen für euren Haushalt", "Wer mitisst, zählt mit – Kinder anteilig, Erwachsene voll."],
              ["Allergene beim Planen ausgeschlossen", "Alle 14 EU-Hauptallergene je Rezept hinterlegt; die Packung prüft ihr beim Einkauf."],
              ["Tauschen statt neu planen", "Vorschläge im selben Zeitbudget, jeder Tausch rückgängig zu machen."],
            ].map(([titel, text]) => (
              <li className="rounded-[16px] bg-sprossa-sage p-4">
                <p className="text-[16px] font-extrabold text-sprossa-ink">{titel}</p>
                <p className="mt-1 text-[14px] leading-[1.55] text-sprossa-muted-strong">{text}</p>
              </li>
            ))}
          </ul>
        </section>

        <section className="mt-10 rounded-[20px] bg-sprossa-sage p-5">
          <h2 className="font-display text-[22px] font-semibold text-sprossa-ink">
            Einmal ausprobieren, ohne Konto
          </h2>
          <p className="mt-2 text-[16px] leading-[1.6] text-sprossa-muted-strong">
            Auf der Startseite stellt ihr drei Angaben ein und seht sofort eine
            Beispielwoche. Wenn sie passt, wird daraus in drei Minuten der
            Monat.
          </p>
          <p className="mt-4 flex flex-wrap gap-3">
            <Link
              href="/#probieren"
              className="inline-flex min-h-[44px] items-center rounded-[12px] bg-sprossa-green px-4 font-extrabold text-white no-underline"
            >
              Woche zusammenstellen
            </Link>
            <Link
              href="/register"
              className="inline-flex min-h-[44px] items-center rounded-[12px] border border-sprossa-green px-4 font-extrabold text-sprossa-green no-underline"
            >
              Kostenlos starten
            </Link>
          </p>
        </section>

        <section className="mt-10">
          <h2 className="font-display text-[28px] font-semibold text-sprossa-ink">Häufige Fragen</h2>
          <dl className="mt-2 space-y-4">
            {FAQ.map((f) => (
              <div>
                <dt className="text-[18px] font-extrabold text-sprossa-ink">{f.frage}</dt>
                <dd className="mt-1 text-[16px] leading-[1.65] text-sprossa-muted-strong">{f.antwort}</dd>
              </div>
            ))}
          </dl>
        </section>

        <footer className="mt-10 border-t border-sprossa-ink/10 pt-4 text-[14px] text-sprossa-muted-strong">
          <p>
            Weiterlesen:{" "}
            <Link href="/ratgeber/essensplan-familie" className="underline">
              Essensplan für die Familie: einmal planen, den Monat entspannen
            </Link>{" "}
            und{" "}
            <Link href="/ratgeber/essensplaner-vergleich" className="underline">
              die 7 Prüfkriterien für Essensplaner
            </Link>
            . Transparenz: Diese Seite beschreibt unseren eigenen Planer; wir
            verkaufen Sprossa. Sprossa ist keine Ernährungs- oder Diätberatung.
          </p>
        </footer>
      </article>
    </main>
  );
}
