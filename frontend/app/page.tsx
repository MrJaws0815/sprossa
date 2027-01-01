// Landing-Build: ohne diese Zeile erzwingt `middleware.ts` dynamisches Rendern,
// `next build` gibt dann keine statische HTML mehr aus (build_landing.sh).
export const dynamic = "force-static";

import Link from "next/link";
import CtaStart from "./CtaStart";
import TryPlanner from "./TryPlanner";
import HeroBewegung from "./HeroBewegung";
import StoryScroll from "./StoryScroll";
import { plate } from "./plates";

/* ─── Teller als inline-SVG ─────────────────────────────────────────────── */
// Achtung: `key` ist in React ein reservierter Prop und kommt im Bauteil
// NICHT an - deshalb heisst der Prop `gericht`.
function Teller({ gericht }: { gericht: string }) {
  // Breite kommt vom Container (clamp / Prozent), der Teller fuellt sie.
  return (
    <div
      aria-hidden="true"
      className="block aspect-square w-full"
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
  ["512 Rezepte, alltagstauglich", "Von der schnellen Pfanne bis zum Sonntagsbraten, mit Kochschritten für Einsteiger."],
  ["Portionen für euren Haushalt", "Wer mitisst, zählt mit: Kinder anteilig, Erwachsene voll – ohne Nachrechnen."],
  ["Einkaufsliste nach Markt sortiert", "Obst, Brot, Kühlregal, Konserven: in der Reihenfolge eures Supermarkts."],
  ["Kochtag und Reste-Tag", "Ein Kochtag, ein Reste-Tag am Folgetag. Doppelt kochen heißt nicht doppelt arbeiten."],
  ["Tauschen ohne Neuanfang", "Vorschläge im selben Zeitbudget, Tausch jederzeit rückgängig zu machen."],
  ["Allergien beim Planen ausgeschlossen", "Alle 14 EU-Hauptallergene je Rezept hinterlegt – die Packung prüft ihr beim Einkauf."],
  ["Nährwerte je Portion", "kcal und Protein pro Portion, aus echten Zutaten gerechnet."],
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
          "Essensplaner für den ganzen Monat: Abendessen für jeden Tag, Rezepte mit Kochschritten und eine Einkaufsliste, sortiert nach dem eigenen Supermarkt.",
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

/**
 * Monatsraster mit Wochentagen und einem Gericht je Tag.
 * Ab dem 25. zeigen wir den Folgemonat: wer jetzt startet, plant nicht mehr
 * die letzten Tage des laufenden Monats (Review Runde 2).
 */
function monat() {
  const jetzt = new Date();
  const naechster = jetzt.getDate() >= 25;
  const jahr = naechster && jetzt.getMonth() === 11 ? jetzt.getFullYear() + 1 : jetzt.getFullYear();
  const nummer = naechster ? (jetzt.getMonth() + 1) % 12 : jetzt.getMonth();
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
        <section className="relative isolate overflow-hidden bg-sprossa-dark text-white" aria-label="Einstieg">
          <HeroBewegung />

          {/* Tiefenebenen: Farbverlauf, Licht, Teller. Bewegen sich beim
              Scrollen leicht gegenläufig (HeroBewegung, 0–1000 px). */}
          <div
            className="tiefe pointer-events-none absolute inset-0"
            data-k="0.05"
            style={{
              background:
                "linear-gradient(90deg,transparent 49.8%,rgba(38,48,43,.2) 50%,transparent 50.4%) 0 0/190px 100%,linear-gradient(100deg,#2C5F34 45%,#3A7D44)",
            }}
            aria-hidden="true"
          />
          <div
            className="tiefe pointer-events-none absolute inset-0"
            data-k="0.1"
            style={{
              background: "radial-gradient(circle at 78% 42%, rgba(58,125,68,.53), transparent 42%)",
            }}
            aria-hidden="true"
          />

          <div className="relative z-10 mx-auto flex max-w-[1240px] items-center px-6 py-14 lg:min-h-[min(760px,calc(100vh-72px))] lg:py-16">
            <div className="w-full max-w-[560px]">
              <h1 className="font-display text-[clamp(38px,5.2vw,72px)] font-semibold leading-[1] tracking-[-.5px] text-balance">
                Einmal geplant.
                <br />
                Ein Monat versorgt.
              </h1>
              <p className="mt-6 max-w-[31em] text-[clamp(18px,2vw,20px)] leading-[1.6] text-sprossa-sage">
                Einmal planen, dann fragt abends keiner mehr „Was kochen
                wir?“ – 31 Abende stehen, die Einkaufsliste läuft in
                Markt-Reihenfolge mit.
              </p>
              <div className="mt-6 flex flex-wrap items-center gap-x-6 gap-y-3">
                <CtaStart position="hero" hell>
                  Monat kostenlos planen
                </CtaStart>
                <a
                  href="#probieren"
                  className="py-3 text-[17px] font-extrabold text-white underline underline-offset-[5px]"
                >
                  Erst ausprobieren
                </a>
              </div>
              <p className="mt-4 text-[15px] text-sprossa-sage">
                Kostenlos, ohne Zahlungsmittel. In rund 3 Minuten eingerichtet.
              </p>
            </div>
          </div>

          {/* Sechs Randteller (Ebene 0.2) und der grosse Donnerstag-Teller
              (Ebene 0.08). Jeder Teller setzt sich beim Laden an seinen
              Platz – gestaffelt, wie im Entwurf. */}
          <div
            className="tiefe pointer-events-none absolute inset-y-0 left-1/2 hidden w-[min(100%,1700px)] -translate-x-1/2 md:block"
            data-k="0.2"
            aria-hidden="true"
          >
            {([
              ["47%", "-9%", "clamp(180px,18vw,270px)", "quesadilla", "Montag", -10, 0.25],
              ["69%", "-14%", "clamp(170px,16vw,240px)", "salad", "Dienstag", 8, 0.32],
              ["87%", "7%", "clamp(190px,19vw,290px)", "teriyaki", "Mittwoch", 8, 0.4],
              ["88%", "53%", "clamp(180px,17vw,260px)", "chilirice", "Freitag", 0, 0.48],
              ["75%", "78%", "clamp(180px,18vw,270px)", "burger", "Samstag", 12, 0.56],
              ["47%", "79%", "clamp(180px,17vw,250px)", "flamm", "Sonntag", 0, 0.64],
            ] as [string, string, string, string, string, number, number][]).map(
              ([links, oben, breite, gericht, tag, drehung, verzoegerung]) => (
                <div
                  key={tag}
                  className="teller-platz"
                  style={{
                    left: links,
                    top: oben,
                    width: breite,
                    "--r": `${drehung}deg`,
                    "--t": `${verzoegerung}s`,
                  } as React.CSSProperties}
                >
                  <Teller gericht={gericht} />
                  <b>{tag}</b>
                </div>
              ),
            )}
          </div>

          <div
            className="tiefe pointer-events-none absolute inset-y-0 left-1/2 hidden w-[min(100%,1700px)] -translate-x-1/2 md:block"
            data-k="0.08"
            aria-hidden="true"
          >
            <div
              className="teller-platz"
              style={{ left: "57%", top: "22%", width: "clamp(330px,33vw,500px)", "--t": "0.1s" } as React.CSSProperties}
            >
              <Teller gericht="chili" />
              <b>Donnerstag</b>
            </div>
          </div>

          {/* Mobil: grosser Teller, vier angeschnittene am Rand. */}
          <div className="pointer-events-none relative h-[380px] md:hidden" aria-hidden="true">
            <div className="tiefe absolute inset-0" data-k="0.08">
              <div
                className="teller-platz"
                style={{ left: "calc(50% - 130px)", top: "30px", width: "260px", "--t": "0.1s" } as React.CSSProperties}
              >
                <Teller gericht="chili" />
                <b>Donnerstag</b>
              </div>
            </div>
            <div className="tiefe absolute inset-0" data-k="0.2">
              {([
                ["-34px", "10px", 150, "quesadilla", "Mo", -10, 0.25],
                ["calc(100% - 118px)", "0px", 150, "salad", "Mi", 8, 0.32],
                ["calc(100% - 112px)", "230px", 160, "burger", "Sa", 8, 0.4],
                ["-46px", "226px", 160, "flamm", "So", 0, 0.48],
              ] as [string, string, number, string, string, number, number][]).map(
                ([links, oben, breite, gericht, tag, drehung, verzoegerung]) => (
                  <div
                    key={tag}
                    className="teller-platz"
                    style={{
                      left: links,
                      top: oben,
                      width: breite,
                      "--r": `${drehung}deg`,
                      "--t": `${verzoegerung}s`,
                    } as React.CSSProperties}
                  >
                    <Teller gericht={gericht} />
                    <b>{tag}</b>
                  </div>
                ),
              )}
            </div>
          </div>
        </section>

        {/* ═══ PROBIER-PLANER ═══ */}
        <TryPlanner />

        {/* ═══ GESCHICHTE ═══ */}
        <StoryScroll />

        {/* ═══ DER MONAT ═══ */}
        <section className="bg-sprossa-cream py-16 lg:py-24" aria-labelledby="monat-titel">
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
              {kalender.zellen.map(({ tag, plate: gericht, reste }, i) => (
                <div
                  key={tag}
                  className={`relative aspect-[1.18] overflow-hidden rounded-[clamp(9px,1.2vw,18px)] p-[clamp(4px,.8vw,12px)] ${
                    reste ? "bg-sprossa-sage" : "bg-white"
                  }`}
                  style={{ "--n": i } as React.CSSProperties}
                >
                  <b className="relative z-10 text-[clamp(13px,1.2vw,17px)] leading-none text-sprossa-ink">{tag}</b>
                  {/* Teller fuellen 72 % des Feldes, unten rechts. */}
                  <div className="absolute bottom-[6%] right-[7%] w-[72%]">
                    <Teller gericht={gericht} />
                  </div>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* ═══ ALLERGIEN UND DATEN ═══ */}
        <section className="bg-sprossa-dark py-16 text-white lg:py-24" aria-labelledby="care-titel">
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
        <section className="bg-sprossa-cream py-16 lg:py-24" id="fragen" aria-labelledby="fragen-titel">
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
        <section className="relative overflow-hidden bg-sprossa-green py-16 text-white lg:py-24">
          <div className="relative z-10 mx-auto max-w-[1240px] px-6">
            <h2 className="max-w-[13em] font-display text-[clamp(28px,3.6vw,44px)] font-semibold leading-[1.12] text-balance">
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
          {/* Teller gross und angeschnitten: die Zahl steht im Text, das Bild
              darf über den Rand laufen. */}
          <div
            className="pointer-events-none absolute -right-[6%] top-1/2 hidden -translate-y-1/2 w-[clamp(300px,38vw,560px)] lg:block"
            aria-hidden="true"
          >
            <Teller gericht="chili" />
          </div>
          <div className="pointer-events-none absolute bottom-[-140px] left-1/2 mx-auto hidden w-[380px] -translate-x-1/2 sm:block lg:hidden" aria-hidden="true">
            <Teller gericht="chili" />
          </div>
        </section>

        {/* ═══ FUNKTIONEN UND FUSS ═══ */}
        <div className="mx-auto max-w-[1240px] px-6">
          <section className="pt-14" aria-labelledby="funktionen-titel">
            <h2
              id="funktionen-titel"
              className="mb-3 text-[13px] font-extrabold uppercase tracking-[.14em] text-sprossa-dark"
            >
              Alle Funktionen
            </h2>
            <p className="max-w-[62ch] text-[15px] leading-[1.6] text-sprossa-muted-strong">
              Monatsplan, Portionen für euren Haushalt, Einkaufsliste nach Markt,
              Kochtag und Reste-Tag, Tausch, Allergien, Nährwerte – die
              ausführliche Liste steht auf der Funktionsseite.
            </p>
            <p className="mt-2 text-[14px] text-sprossa-muted-strong">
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