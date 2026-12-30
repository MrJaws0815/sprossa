// Landing-Build: ohne diese Zeile erzwingt `middleware.ts` dynamisches Rendern,
// `next build` gibt dann keine statische HTML mehr aus (build_landing.sh).
export const dynamic = "force-static";

import Link from "next/link";
import CtaStart from "./CtaStart";
import TryPlanner from "./TryPlanner";
import StoryScroll from "./StoryScroll";
import { plate } from "./plates";

/* ─── Teller als inline-SVG ─────────────────────────────────────────────── */
// Achtung: `key` ist in React ein reservierter Prop und kommt im Bauteil
// NICHT an - deshalb heisst der Prop `gericht`.
function Teller({ gericht, size }: { gericht: string; size: number }) {
  return (
    <div
      aria-hidden="true"
      style={{ width: size, height: size }}
      dangerouslySetInnerHTML={{ __html: plate(gericht) }}
    />
  );
}

/**
 * LP-24: Landingpage nach dem Design-Paket (30.12.2026).
 *
 * Drei Dinge anders als vorher: Es gibt Bilder (gezeichnete Teller statt
 * keiner), Besucher probieren eine Woche aus bevor sie sich registrieren,
 * und eine Geschichte in drei Szenen ersetzt die acht gleich grossen
 * Funktionskacheln. Farben bleiben die CI-Werte (Blattgruen, Creme, Amber
 * fuer den Hauptbutton auf dunklem Grund).
 */

/* ─── Echter Katalog, keine erfundenen Gerichte ────────────────────────── */
const FUNKTIONEN = [
  ["Monatsplan statt Wochenpuzzle", "Einmal geplant, stehen 31 Abendessen. Kein Sonntagsrätsel mehr."],
  ["512 Rezepte, familientauglich", "Von der schnellen Pfanne bis zum Sonntagsbraten, mit Kochschritten für Einsteiger."],
  ["Portionen für eure Familie", "Kinder zählen anteilig, Erwachsene voll – ohne Nachrechnen."],
  ["Einkaufsliste nach Markt sortiert", "Obst, Brot, Kühlregal, Konserven: in der Reihenfolge eures Supermarkts."],
  ["Kochtag und Reste-Tag", "Ein Kochtag, ein Reste-Tag am Folgetag. Doppelt kochen heißt nicht doppelt arbeiten."],
  ["Tauschen ohne Neuanfang", "Vorschläge im selben Zeitbudget, Tausch jederzeit rückgängig zu machen."],
  ["Allergien beim Planen ausgeschlossen", "Alle 14 EU-Hauptallergene je Rezept hinterlegt – die Packung prüft ihr beim Einkauf."],
  ["Nährwerte je Portion", "kcal und Protein, aus echten Zutaten gerechnet – auf der Rezeptseite, nicht im Einstieg."],
];

const ALLERGENE = [
  "Gluten",
  "Krebstiere",
  "Eier",
  "Fisch",
  "Erdnüsse",
  "Soja",
  "Milch",
  "Schalenfrüchte",
  "Sellerie",
  "Senf",
  "Sesam",
  "Sulfite",
  "Lupinen",
  "Weichtiere",
];

const FAQ: [string, string][] = [
  [
    "Was kostet Sprossa?",
    "Aktuell nichts. Es gibt keine automatische Zahlung und keinen Abo-Zwang. Wenn später ein Zusatzangebot kommt, sagen wir es vorher – nichts schaltet sich von selbst ein.",
  ],
  [
    "Wie lange dauert die Einrichtung?",
    "Fünf kurze Schritte, zusammen etwa drei Minuten: wer mitisst, was gegessen wird, wie viel Zeit bleibt, wo ihr einkauft. Danach steht der Plan.",
  ],
  [
    "Und wenn uns ein Gericht nicht passt?",
    "Ihr tauscht es gegen einen Vorschlag mit ähnlicher Kochzeit. Der übrige Plan bleibt stehen, und ihr könnt den Tausch rückgängig machen.",
  ],
  [
    "Welche Supermärkte werden unterstützt?",
    "Rewe, Edeka, Aldi und Lidl. Die Liste folgt dem typischen Weg durch den Markt, damit niemand zweimal zum Käse läuft.",
  ],
  [
    "Wie sicher ist der Allergie-Filter?",
    "Alle 14 EU-Hauptallergene sind pro Rezept hinterlegt, der Filter greift schon bei der Planung. Die Angaben auf der Packung bleiben maßgeblich.",
  ],
];

const SITE = "https://sprossa.de";

/**
 * Strukturierte Daten in einem @graph — Marke, Website, Anwendung und FAQ.
 * Alle Angaben sind belegbar (kein Preis ausser 0, keine Bewertungen).
 */
function strukturDaten() {
  return {
    "@context": "https://schema.org",
    "@graph": [
      {
        "@type": "Organization",
        "@id": `${SITE}/#organisation`,
        name: "Sprossa",
        url: SITE,
        logo: { "@type": "ImageObject", url: `${SITE}/icon-512.png`, width: 512, height: 512 },
        slogan: "Einmal geplant. Ein Monat versorgt.",
        email: "hallo@sprossa.de",
      },
      {
        "@type": "WebSite",
        "@id": `${SITE}/#website`,
        url: SITE,
        name: "Sprossa",
        inLanguage: "de-DE",
        publisher: { "@id": `${SITE}/#organisation` },
      },
      {
        "@type": "SoftwareApplication",
        "@id": `${SITE}/#app`,
        name: "Sprossa",
        applicationCategory: "LifestyleApplication",
        applicationSubCategory: "Essensplaner",
        operatingSystem: "Web",
        url: SITE,
        inLanguage: "de-DE",
        description:
          "Familien-Essensplaner für den ganzen Monat: Abendessen für jeden Tag, Rezepte mit Kinder-Tipps und eine Einkaufsliste, sortiert nach dem eigenen Supermarkt.",
        offers: { "@type": "Offer", price: "0", priceCurrency: "EUR" },
        featureList: FUNKTIONEN.map(([titel]) => titel),
        publisher: { "@id": `${SITE}/#organisation` },
      },
      {
        "@type": "FAQPage",
        "@id": `${SITE}/#faq`,
        mainEntity: FAQ.map(([frage, antwort]) => ({
          "@type": "Question",
          name: frage,
          acceptedAnswer: { "@type": "Answer", text: antwort },
        })),
      },
    ],
  };
}

/** Monatsraster: aktueller Monat mit Wochentagen und einem Gericht je Tag. */
function monat() {
  const jetzt = new Date();
  const jahr = jetzt.getFullYear();
  const nummer = jetzt.getMonth();
  const erster = new Date(jahr, nummer, 1);
  const tage = new Date(jahr, nummer + 1, 0).getDate();
  const start = (erster.getDay() + 6) % 7; // Montag = 0

  const paare: [string, string][] = [
    ["quesadilla", "salad"],
    ["chili", "chilirice"],
    ["soup", "pasta"],
    ["curry", "salad"],
  ];
  const rotation = ["teriyaki", "burger", "noodles", "flamm", "pasta", "bolo"];

  let paarIndex = 0;
  let rotIndex = 0;
  let letztes: [string, string] | null = null;
  let reste = 0;
  const zellen: { tag: number; plate: string; reste: boolean }[] = [];

  for (let d = 1; d <= tage; d++) {
    const w = (start + d - 1) % 7;
    if (w === 0 || w === 3) {
      letztes = paare[paarIndex++ % paare.length];
      zellen.push({ tag: d, plate: letztes[0], reste: false });
    } else if ((w === 1 || w === 4) && letztes) {
      zellen.push({ tag: d, plate: letztes[1], reste: true });
      reste++;
    } else {
      zellen.push({ tag: d, plate: rotation[rotIndex++ % rotation.length], reste: false });
    }
  }

  const name = erster.toLocaleDateString("de-DE", { month: "long" });
  return { name, start, zellen, reste, tage };
}

export default function HomePage() {
  const kalender = monat();

  return (
    <>
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-0 focus:top-0 focus:z-50 focus:rounded-br-xl focus:bg-sprossa-green focus:px-[18px] focus:py-3 focus:font-extrabold focus:text-white"
      >
        Zum Inhalt springen
      </a>

      <script
        type="application/ld+json"
        // Statisches Schema aus eigenen Texten – kein Nutzer-Input.
        dangerouslySetInnerHTML={{ __html: JSON.stringify(strukturDaten()) }}
      />

      <main id="main">
        {/* ═══ EINSTIEG ═══ */}
        <section className="relative overflow-hidden bg-sprossa-dark text-white" aria-label="Einstieg">
          <div className="relative mx-auto grid max-w-[1240px] items-center gap-10 px-6 py-14 lg:min-h-[min(680px,calc(100vh-72px))] lg:grid-cols-[minmax(0,.95fr)_minmax(0,1.05fr)] lg:py-16">
            <div className="relative z-10 max-w-[560px]">
              <h1 className="font-display text-[clamp(36px,5vw,60px)] font-semibold leading-[1.04] tracking-[-.5px]">
                Einmal geplant.
                <br />
                Ein Monat versorgt.
              </h1>
              <p className="mt-6 max-w-[31em] text-[19px] leading-[1.6] text-sprossa-sage">
                Sprossa plant eurer Familie 31 Abendessen und schreibt die
                Einkaufsliste in der Reihenfolge, in der ihr durch euren
                Supermarkt lauft.
              </p>
              <div className="mt-8 flex flex-wrap items-center gap-x-6 gap-y-3">
                <CtaStart position="hero" hell>
                  Monat kostenlos planen
                </CtaStart>
                <a href="#probieren" className="text-[17px] font-extrabold text-white underline underline-offset-4">
                  Erst ausprobieren
                </a>
              </div>
              <p className="mt-5 text-[15px] text-sprossa-sage">
                Kostenlos, ohne Zahlungsmittel. In rund 3 Minuten eingerichtet.
              </p>
            </div>

            {/* Eine Woche als Teller: sieben Gerichte, Donnerstag als Kochtag
                mit dem grossen Topf. Kein Ueberlagern — jedes Gericht hat
                seinen Platz im Raster. */}
            <div className="grid grid-cols-2 items-center gap-x-2 gap-y-4 sm:grid-cols-4">
              {[
                ["quesadilla", "Montag"],
                ["salad", "Dienstag"],
                ["teriyaki", "Mittwoch"],
                ["chili", "Donnerstag"],
                ["chilirice", "Freitag"],
                ["burger", "Samstag"],
                ["noodles", "Sonntag"],
              ].map(([key, tag]) => (
                <div key={key} className="flex flex-col items-center gap-1.5">
                  <Teller gericht={key} size={96} />
                  <span className="rounded-full bg-white px-2.5 py-0.5 text-[12px] font-extrabold text-sprossa-ink">
                    {tag}
                  </span>
                </div>
              ))}
              <div className="flex flex-col items-center justify-center gap-1 rounded-[16px] border border-white/15 px-3 py-4">
                <span className="font-display text-[26px] font-semibold leading-none text-white">31</span>
                <span className="text-[13px] font-bold text-sprossa-sage">Abendessen</span>
              </div>
            </div>
          </div>
        </section>

        {/* ═══ PROBIER-PLANER ═══ */}
        <TryPlanner />

        {/* ═══ GESCHICHTE ═══ */}
        <StoryScroll />

        {/* ═══ DER MONAT ═══ */}
        <section className="bg-sprossa-cream py-16" aria-labelledby="monat-titel">
          <div className="mx-auto max-w-[1240px] px-6">
            <div className="mb-8 flex flex-wrap items-end justify-between gap-4">
              <h2 id="monat-titel" className="font-display text-[clamp(28px,3.6vw,44px)] font-semibold leading-[1.1] text-sprossa-ink">
                So sieht euer {kalender.name} aus
              </h2>
              <p className="max-w-[38ch] text-[16px] leading-[1.6] text-sprossa-muted-strong">
                {kalender.tage} Abendessen, davon {kalender.reste} aus Resten in
                5 Minuten. Reste-Tage sind grün hinterlegt.
              </p>
            </div>
            <div
              className="grid grid-cols-7 gap-1 sm:gap-2"
              role="img"
              aria-label={`Kalender ${kalender.name} mit einem Gericht an jedem Tag`}
            >
              {["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"].map((tag) => (
                <i key={tag} className="px-1 pb-1 text-[13px] font-extrabold not-italic text-sprossa-dark">
                  {tag}
                </i>
              ))}
              {Array.from({ length: kalender.start }).map((_, i) => (
                <div key={`leer-${i}`} aria-hidden="true" />
              ))}
              {kalender.zellen.map(({ tag, plate: gericht, reste }) => (
                <div
                  key={tag}
                  className={`relative rounded-[10px] p-1.5 ${reste ? "bg-sprossa-sage" : "bg-white"}`}
                >
                  <b className="relative z-10 text-[13px] font-extrabold leading-none text-sprossa-ink">{tag}</b>
                  <span className="mx-auto mt-1 block w-[84%]">
                    <Teller gericht={gericht} size={54} />
                  </span>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* ═══ ALLERGIEN UND DATEN ═══ */}
        <section className="bg-sprossa-dark py-16 text-white" aria-labelledby="care-titel">
          <div className="mx-auto grid max-w-[1240px] gap-10 px-6 lg:grid-cols-2 lg:gap-16">
            <div>
              <h2 id="care-titel" className="font-display text-[clamp(26px,3.2vw,40px)] font-semibold leading-[1.12]">
                Was ihr nicht vertragt, kommt nicht in den Plan
              </h2>
              <p className="mt-5 max-w-[52ch] text-[17px] leading-[1.65] text-sprossa-sage">
                Alle 14 EU-Hauptallergene sind je Rezept hinterlegt und werden
                schon beim Planen ausgeschlossen. Prüft beim Einkauf trotzdem
                die Packung.
              </p>
              <ul className="mt-6 flex flex-wrap gap-2 list-none p-0">
                {ALLERGENE.map((a) => (
                  <li key={a} className="rounded-full bg-white/10 px-3.5 py-1.5 text-[15px] font-bold">
                    {a}
                  </li>
                ))}
              </ul>
            </div>
            <dl className="grid gap-6">
              {[
                ["Server in Deutschland", "Eure Daten bleiben in der EU. Kein Transfer in Drittländer."],
                ["Kein Tracking, keine Werbung", "Keine Werbenetzwerke, keine Cookies von Dritten, keine Profilbildung."],
                ["Allergieangaben nur mit Zustimmung", "Ohne Einwilligung bleibt die App sonst voll nutzbar."],
                ["Jederzeit exportieren oder löschen", "Im Profil, ohne Rückfrage per E-Mail."],
              ].map(([titel, text]) => (
                <div key={titel}>
                  <dt className="text-[19px] font-extrabold">{titel}</dt>
                  <dd className="mt-1 max-w-[56ch] text-[16px] leading-[1.6] text-sprossa-sage">{text}</dd>
                </div>
              ))}
            </dl>
          </div>
        </section>

        {/* ═══ FRAGEN UND RATGEBER ═══ */}
        <section className="bg-sprossa-cream py-16" id="fragen" aria-labelledby="fragen-titel">
          <div className="mx-auto grid max-w-[1240px] gap-10 px-6 lg:grid-cols-[1.25fr_.75fr] lg:gap-16">
            <div>
              <h2 id="fragen-titel" className="mb-5 font-display text-[clamp(26px,3.2vw,38px)] font-semibold text-sprossa-ink">
                Häufige Fragen
              </h2>
              {FAQ.map(([frage, antwort], i) => (
                <details key={frage} open={i === 0} className="border-b border-sprossa-ink/12">
                  <summary className="flex min-h-[44px] cursor-pointer list-none justify-between gap-5 py-4 text-[18px] font-extrabold text-sprossa-ink">
                    {frage}
                  </summary>
                  <p className="pb-5 text-[16px] leading-[1.65] text-sprossa-muted-strong">{antwort}</p>
                </details>
              ))}
            </div>
            <div>
              <h2 className="font-display text-[26px] font-semibold text-sprossa-ink">Aus dem Ratgeber</h2>
              {[
                ["/ratgeber/essensplan-familie", "Essensplan für die Familie: einmal planen, den Monat entspannen"],
                ["/ratgeber/essensplaner-vergleich", "Essensplaner im Vergleich: die 7 Prüfkriterien"],
                ["/ratgeber", "Alle Beiträge im Ratgeber"],
              ].map(([href, titel]) => (
                <Link
                  key={href}
                  href={href}
                  className="block border-b border-sprossa-ink/12 py-4 text-[17px] font-extrabold leading-[1.35] text-sprossa-ink no-underline hover:text-sprossa-green hover:underline"
                >
                  {titel}
                </Link>
              ))}
            </div>
          </div>
        </section>

        {/* ═══ ABSCHLUSS ═══ */}
        <section className="relative overflow-hidden bg-sprossa-green py-16 text-white">
          <div className="mx-auto grid max-w-[1240px] items-center gap-8 px-6 lg:grid-cols-[1.15fr_.85fr]">
            <div>
              <h2 className="max-w-[13em] font-display text-[clamp(28px,3.6vw,44px)] font-semibold leading-[1.12]">
                Heute Abend wisst ihr, was es den ganzen Monat gibt
              </h2>
              <div className="mt-7">
                <CtaStart position="ende" creme>
                  Monat kostenlos planen
                </CtaStart>
              </div>
              <p className="mt-4 text-[15px] text-white">
                Kostenlos, ohne Zahlungsmittel, jederzeit löschbar.
              </p>
            </div>
            <div className="mx-auto w-[min(60vw,300px)]">
              <Teller gericht="chili" size={300} />
            </div>
          </div>
        </section>

        {/* ═══ FUNKTIONEN UND FUSS ═══ */}
        <div className="mx-auto max-w-[1240px] px-6">
          <section className="pt-14" aria-labelledby="funktionen-titel">
            <h2
              id="funktionen-titel"
              className="mb-6 text-[13px] font-extrabold uppercase tracking-[.14em] text-sprossa-dark"
            >
              Alle Funktionen
            </h2>
            <div className="grid gap-x-8 gap-y-5 sm:grid-cols-2 lg:grid-cols-4">
              {FUNKTIONEN.map(([titel, text]) => (
                <div className="border-t border-sprossa-ink/12 pt-3">
                  <p className="text-[14px] font-extrabold text-sprossa-ink">{titel}</p>
                  <p className="mt-1 text-[14px] leading-[1.55] text-sprossa-muted-strong">{text}</p>
                </div>
              ))}
            </div>
            <p className="mt-5 text-[14px] text-sprossa-muted-strong">
              <Link href="/features" className="font-bold text-sprossa-green underline">
                Alle Funktionen im Detail
              </Link>
            </p>
          </section>

          <footer className="mt-10 flex flex-col justify-between gap-3 border-t border-sprossa-ink/12 pt-6 pb-9 text-[13px] text-sprossa-muted-strong sm:flex-row sm:flex-wrap">
            <span>Sprossa · einmal geplant, ein Monat versorgt</span>
            <nav className="flex flex-wrap gap-[18px]" aria-label="Rechtliches">
              {[
                ["/impressum", "Impressum"],
                ["/datenschutz", "Datenschutz"],
                ["/agb", "AGB"],
                ["/bildnachweis", "Bildnachweis"],
                ["/neuigkeiten", "Neuigkeiten"],
                ["/feedback/board", "Wunschliste"],
                ["mailto:hallo@sprossa.de", "Kontakt"],
              ].map(([href, titel]) => (
                <a
                  key={href}
                  href={href}
                  className="inline-flex min-h-11 items-center font-bold text-sprossa-dark no-underline hover:underline"
                >
                  {titel}
                </a>
              ))}
            </nav>
          </footer>
        </div>
      </main>
    </>
  );
}
