// Landing-Build: ohne diese Zeile erzwingt `middleware.ts` dynamisches Rendern,
// `next build` gibt dann keine statische HTML mehr aus (build_landing.sh).
export const dynamic = "force-static";

import Link from "next/link";
import CtaStart from "./CtaStart";

/* ─── Icon-Sprache (statt Emoji) ─────────────────────────────────────────── */
function IconClock() {
  return (
    <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#3A7D44" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <circle cx="12" cy="12" r="9" />
      <path d="M12 7v5l3 2" />
    </svg>
  );
}

function IconRepeat() {
  return (
    <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#3A7D44" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M17 2l4 4-4 4" />
      <path d="M3 11V9a4 4 0 0 1 4-4h14" />
      <path d="M7 22l-4-4 4-4" />
      <path d="M21 13v2a4 4 0 0 1-4 4H3" />
    </svg>
  );
}

function IconFamily() {
  return (
    <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#3A7D44" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <circle cx="9" cy="8" r="3.2" />
      <path d="M2.5 20a6.5 6.5 0 0 1 13 0M17 5.5a3 3 0 0 1 0 5.8M18 20a6 6 0 0 0-3-5.2" />
    </svg>
  );
}

function IconBasket() {
  return (
    <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#3A7D44" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M4 9h16l-1.4 10.2A2 2 0 0 1 16.6 21H7.4a2 2 0 0 1-2-1.8L4 9Z" />
      <path d="M8.5 9 12 3l3.5 6" />
    </svg>
  );
}

function IconCart({ size = 18 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="#2C5F34" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className="shrink-0">
      <circle cx="9" cy="21" r="1" />
      <circle cx="20" cy="21" r="1" />
      <path d="M1 1h4l2.7 13.4a2 2 0 0 0 2 1.6h9.7a2 2 0 0 0 2-1.6L23 6H6" />
    </svg>
  );
}

function IconBook() {
  return (
    <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#3A7D44" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M4 4.5A2.5 2.5 0 0 1 6.5 2h11v20H6.5a2.5 2.5 0 0 1-2.5-2.5V4.5Z" />
      <path d="M8 2v20" />
    </svg>
  );
}

function IconSwap() {
  return (
    <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#3A7D44" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M4 8h11l4-4M20 16H9l-4 4" />
      <path d="M8 3l-4 5h9" />
    </svg>
  );
}

function IconLeaf() {
  return (
    <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#3A7D44" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M20 4a16 16 0 0 0-10 10V20l3-9" />
      <path d="M4 20h6" />
    </svg>
  );
}

function IconScale() {
  return (
    <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#3A7D44" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M12 4a8 8 0 1 0 0 8M4 20h16" />
      <path d="M12 12v8" />
    </svg>
  );
}

// Beispielwoche aus dem echten Rezeptkatalog (Titel, Minuten, kcal, Protein
// je Portion stehen so in der Datenbank). Erfundene Gerichte haben hier
// nichts zu suchen: Wer die Seite liest, will sehen, was Sprossa wirklich
// kocht.
const WEEK = [
  ["Mo", "Bohnen-Quesadillas mit Paprika und Käse", "Cook once", "30 Min.", "648 kcal"],
  ["Di", "Quesadillas-Reste mit Salat", "Eat twice", "5 Min.", "410 kcal"],
  ["Mi", "Chicken Teriyaki mit Reis", "Schnell", "30 Min.", "485 kcal"],
  ["Do", "Chili sin Carne mit Kidneybohnen und Mais", "Cook once", "30 Min.", "689 kcal"],
  ["Fr", "Chili-Reste mit Reis", "Eat twice", "5 Min.", "520 kcal"],
  ["Sa", "Beyond Burger (veggie BBQ)", "Genuss", "25 Min.", "679 kcal"],
  ["So", "Bami Goreng – Indonesische Bratnudeln", "Sonntag", "25 Min.", "446 kcal"],
] as const;

/** Was Sprossa kann — jede Zeile steht für eine Funktion, die live ist. */
const FEATURES = [
  {
    icon: <IconClock />,
    title: "Monatsplan statt Wochenpuzzle",
    desc: "Einmal geplant, stehen 31 Abendessen. Kein Sonntagsrätsel mehr, was die Woche bringt.",
  },
  {
    icon: <IconBook />,
    title: "512 Rezepte, familientauglich",
    desc: "Von der schnellen Pfanne bis zum Sonntagsbraten – mit Kochschritten, die auch ohne Vorkenntnisse klappen.",
  },
  {
    icon: <IconFamily />,
    title: "Portionen für eure Familie",
    desc: "Kinder zählen anteilig, Erwachsene voll: Die Mengen passen, ohne dass jemand nachrechnen muss.",
  },
  {
    icon: <IconBasket />,
    title: "Einkaufsliste nach Markt sortiert",
    desc: "Obst, Kühlregal, Konserven – in der Reihenfolge, in der ihr durch Rewe, Edeka, Aldi oder Lidl lauft.",
  },
  {
    icon: <IconCart />,
    title: "Cook once, eat twice",
    desc: "Ein Kochtag, ein Reste-Tag am Folgetag. Doppelt kochen heißt nicht doppelt arbeiten.",
  },
  {
    icon: <IconSwap />,
    title: "Tauschen ohne Neuanfang",
    desc: "Ein Gericht passt nicht? Vorschläge erscheinen im selben Zeitbudget, kcal und Protein im Blick. Rückgängig jederzeit.",
  },
  {
    icon: <IconLeaf />,
    title: "Allergien zuverlässig gefiltert",
    desc: "Alle 14 EU-Hauptallergene je Rezept hinterlegt – was ihr ausschließt, kommt nicht in den Plan.",
  },
  {
    icon: <IconScale />,
    title: "Nährwerte je Portion",
    desc: "kcal und Protein pro Portion, aus echten Zutaten gerechnet. Und wenn ihr mögt: lieber etwas leichter oder kräftiger planen.",
  },
];

const SCHRITTE = [
  {
    num: "1",
    title: "Wer isst mit?",
    desc: "Erwachsene, Kinder, Ess-Typ und Allergien. Sprossa kümmert sich um Kinder-Portionen – ihr müsst nichts umrechnen.",
  },
  {
    num: "2",
    title: "Wie viel Zeit bleibt?",
    desc: "Werktags 30 Minuten, Sonntag mehr? Sagt es einmal, und der Plan hält sich daran.",
  },
  {
    num: "3",
    title: "Plan, Liste, fertig",
    desc: "Der Monat steht, die Einkaufsliste ist sortiert. Tauschen geht immer, ohne dass der Plan zerfällt.",
  },
];

const FAQ: [string, string][] = [
  [
    "Was ist Sprossa genau?",
    "Sprossa ist ein Familien-Essensplaner: ein Abendessen für jeden Tag des Monats, dazu Rezepte mit Kochschritten und Kinder-Tipps, Portionen passend zur Familie und eine Einkaufsliste, die nach eurem Supermarkt sortiert ist. Kein Kurswissen, keine Ernährungslehre – einfach ein Monat, der schon geplant ist.",
  ],
  [
    "Für wen ist Sprossa gedacht?",
    "Für Familien und Paare, die abends nicht jede Woche neu überlegen wollen, was gekocht wird. Der Plan passt sich an Personenzahl, Zeitbudget, Ess-Typ und Allergien an.",
  ],
  [
    "Wie lange dauert die Einrichtung?",
    "Fünf kurze Schritte, in Summe etwa drei Minuten: wer mitisst, was gegessen wird, wie viel Zeit bleibt, wo ihr einkauft – danach steht der Plan. Alles Weitere lässt sich später im Profil ändern.",
  ],
  [
    "Was kostet Sprossa?",
    "Sprossa ist aktuell kostenlos nutzbar. Es gibt keine automatische Zahlung und keinen Abo-Zwang: Wer jetzt startet, plant ohne Kosten. Wenn später ein Zusatzangebot kommt, sagen wir es vorher und nichts schaltet sich von selbst ein.",
  ],
  [
    "Welche Supermärkte werden unterstützt?",
    "Rewe, Edeka, Aldi und Lidl. Die Einkaufsliste ist nach dem typischen Weg durch den Markt sortiert, damit ihr nicht doppelt laufen müsst.",
  ],
  [
    "Wie sicher ist der Allergie-Filter?",
    "Alle 14 EU-Hauptallergene sind pro Rezept hinterlegt, und der Filter greift schon bei der Planung – nicht erst bei der Einkaufsliste. Allergieangaben sind Gesundheitsdaten und werden nur mit ausdrücklicher Einwilligung verarbeitet; ohne Einwilligung bleibt die App sonst voll nutzbar.",
  ],
  [
    "Was passiert mit unseren Daten?",
    "Sie liegen auf Servern in Deutschland, es gibt kein Tracking durch Werbenetzwerke. Ihr könnt eure Daten exportieren und das Konto jederzeit selbst löschen.",
  ],
];

/**
 * LP-22: Strukturierte Daten in einem @graph.
 *
 * Vorher stand hier nur das FAQPage. Damit Suchmaschinen Marke, Website und
 * die Anwendung selbst zuordnen können, kommen Organization, WebSite und
 * SoftwareApplication dazu — alle Angaben sind belegbar (keine erfundenen
 * Bewertungen, kein Preis außer 0).
 */
const SITE = "https://sprossa.de";

function strukturDaten() {
  const organisation = {
    "@type": "Organization",
    "@id": `${SITE}/#organisation`,
    name: "Sprossa",
    url: SITE,
    logo: {
      "@type": "ImageObject",
      url: `${SITE}/icon-512.png`,
      width: 512,
      height: 512,
    },
    slogan: "Einmal geplant. Ein Monat versorgt.",
    email: "hallo@sprossa.de",
  };

  return {
    "@context": "https://schema.org",
    "@graph": [
      organisation,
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
          "Familien-Essensplaner für den ganzen Monat: Abendessen für jeden Tag, Rezepte mit Kinder-Tipps, Nährwerte je Portion und eine Einkaufsliste, sortiert nach dem eigenen Supermarkt.",
        offers: {
          "@type": "Offer",
          price: "0",
          priceCurrency: "EUR",
        },
        featureList: FEATURES.map((f) => f.title),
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

export default function HomePage() {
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

      <div className="mx-auto max-w-[1080px] px-6">
        <main id="main">
          {/* ═══ HERO ═══ */}
          <section className="grid grid-cols-1 items-center gap-9 pt-11 pb-16 lg:grid-cols-[1.05fr_.95fr] lg:gap-14">
            <div>
              <span className="mb-5 inline-block rounded-full bg-sprossa-sage px-3 py-1.5 text-xs font-extrabold uppercase tracking-[1.4px] text-sprossa-dark">
                Familien-Essensplaner
              </span>

              <h1 className="mb-5 font-display text-[clamp(32px,4.6vw,52px)] font-semibold leading-[1.08] tracking-[-.5px] text-balance text-sprossa-ink">
                Einmal geplant.
                <br />
                <span className="text-sprossa-green">Ein Monat versorgt.</span>
              </h1>

              <p className="mb-7 max-w-[34em] text-[20px] leading-[1.55] text-sprossa-muted-strong">
                Sprossa ist euer Familien-Essensplaner: Abendessen für jeden Tag
                des Monats, Rezepte mit Kinder-Tipps und eine Einkaufsliste, die
                nach eurem Supermarkt sortiert ist.{" "}
                <strong className="font-bold text-sprossa-ink">
                  In rund 3 Minuten eingerichtet.
                </strong>
              </p>

              <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
                <CtaStart position="hero">
                  Kostenlos starten
                </CtaStart>
                <Link
                  href="/login"
                  className="inline-flex items-center justify-center rounded-[14px] border-[1.5px] border-sprossa-green px-[22px] py-[15px] text-base font-extrabold text-sprossa-green no-underline transition hover:bg-sprossa-sage"
                >
                  Ich habe schon ein Konto
                </Link>
              </div>

              <p className="mt-3 text-[13px] leading-[1.5] text-sprossa-muted-strong">
                Kostenlos · kein Zahlungsmittel · Konto in 3 Minuten
              </p>
              <p className="mt-1 text-[12px] leading-[1.5] text-sprossa-muted">
                512 Rezepte · 14 EU-Allergene geprüft · Server in Deutschland
              </p>
            </div>

            {/* ═══ Beispiel-Woche ═══ */}
            <div
              className="overflow-hidden rounded-[22px] border border-sprossa-ink/12 bg-white shadow-[0_18px_40px_rgba(38,48,43,.08)]"
              aria-label="Beispiel: Wochenplan einer Familie"
            >
              <div className="flex items-center justify-between gap-2.5 border-b border-sprossa-ink/12 px-[22px] py-[18px]">
                <div className="text-[16px] font-extrabold text-sprossa-ink">
                  Beispielwoche
                </div>
                <div className="rounded-full bg-sprossa-sage px-2.5 py-1 text-[13px] font-extrabold whitespace-nowrap text-sprossa-dark">
                  2 Kinder · Flexitarisch
                </div>
              </div>

              {WEEK.map(([tag, dish, chip, min, kcal]) => (
                <div
                  key={tag}
                  className="flex flex-wrap items-baseline gap-x-3 gap-y-1.5 border-b border-dashed border-sprossa-ink/12 px-[22px] py-[15px] last:border-b-0"
                >
                  <span className="w-[34px] shrink-0 text-xs font-extrabold uppercase tracking-[.08em] text-sprossa-dark">
                    {tag}
                  </span>
                  <span className="flex-1 text-[16px] font-bold text-sprossa-ink">
                    {dish}
                  </span>
                  <span className="text-[13px] font-extrabold whitespace-nowrap text-sprossa-terracotta-ink">
                    {chip}
                  </span>
                  <span className="text-[12px] whitespace-nowrap text-sprossa-muted">
                    {min} · {kcal}
                  </span>
                </div>
              ))}

              <div className="flex items-center gap-2 bg-sprossa-sage px-[22px] py-3.5 text-[13px] font-bold leading-[1.4] text-sprossa-dark">
                <IconCart />
                Einkaufsliste fertig – nach dem Weg durch euren Supermarkt sortiert
              </div>
            </div>
          </section>

          {/* ═══ Feature-Grid: was schon drin ist ═══ */}
          <section className="pt-4 pb-16" aria-labelledby="features-titel">
            <div className="mb-7 text-center">
              <div className="text-xs font-extrabold uppercase tracking-[1.4px] text-sprossa-dark">
                Das steckt drin
              </div>
              <h2 id="features-titel" className="mx-auto mt-2.5 mb-0 font-display text-[clamp(26px,3.4vw,34px)] font-semibold leading-[1.15] text-balance text-sprossa-ink">
                Ein Monat, der sich selbst sortiert
              </h2>
              <p className="mt-3 text-[14px] text-sprossa-muted-strong">
                <Link href="/features" className="font-bold text-sprossa-green underline">
                  Alle Funktionen im Detail
                </Link>
              </p>
            </div>
            <div className="grid grid-cols-1 gap-8 sm:grid-cols-2 lg:grid-cols-4">
              {FEATURES.map(({ icon, title, desc }) => (
                <div key={title}>
                  <div className="mb-3.5 grid size-11 place-items-center rounded-xl bg-sprossa-sage">
                    {icon}
                  </div>
                  <h3 className="mb-1.5 font-display text-lg font-semibold text-sprossa-ink">
                    {title}
                  </h3>
                  <p className="text-[15px] leading-[1.6] text-sprossa-muted-strong">{desc}</p>
                </div>
              ))}
            </div>
          </section>

          {/* ═══ Ein Blick hinein: Produkt statt Behauptung ═══ */}
          <section className="pb-16" aria-labelledby="blick-titel">
            <div className="mb-7 text-center">
              <div className="text-xs font-extrabold uppercase tracking-[1.4px] text-sprossa-dark">
                Ein Blick hinein
              </div>
              <h2 id="blick-titel" className="mx-auto mt-2.5 font-display text-[clamp(26px,3.4vw,34px)] font-semibold leading-[1.15] text-balance text-sprossa-ink">
                So sieht euer Monat dann aus
              </h2>
            </div>

            {/* Zwei Zeilen statt drei gleicher Karten: Der Monatsplan ist die
                Hauptaussage und bekommt die breite Spalte, die Liste ergaenzt
                sie, das Rezept steht als breite Zeile darunter. */}
            <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
              {/* Monatsplan */}
              <div className="overflow-hidden rounded-[20px] border border-sprossa-ink/12 bg-white shadow-[0_18px_36px_-18px_rgba(38,48,43,.18)] transition-transform duration-300 ease-out hover:-translate-y-0.5 lg:col-span-7">
                <div className="border-b border-sprossa-ink/10 px-[18px] py-3.5 text-[13px] font-extrabold uppercase tracking-[.08em] text-sprossa-dark">
                  Monatsplan
                </div>
                <div className="p-[18px]">
                  <div className="mb-2.5 flex items-baseline justify-between gap-3">
                    <span className="text-[15px] font-bold text-sprossa-ink">Januar</span>
                    {/* Legende: vorher lag ein 28-Felder-Raster unter der
                        Zeile "31 Abendessen" – Rezensenten lasen das als
                        fehlerhaften Kalender. */}
                    <span className="text-[12px] font-bold text-sprossa-dark">
                      ● Kochtag &nbsp;• Reste &nbsp;○ Abendessen
                    </span>
                  </div>
                  <div className="grid grid-cols-7 gap-1.5" aria-hidden="true">
                    {Array.from({ length: 35 }).map((_, i) => {
                      const tag = i + 1;
                      const frei = tag > 31;
                      const kochtag = [1, 4, 8, 11, 15, 18, 22, 25, 29].includes(tag);
                      const reste = [2, 5, 9, 12, 16, 19, 23, 26, 30].includes(tag);
                      return (
                        <div
                          key={i}
                          className={
                            frei
                              ? "h-[30px] rounded-md border border-dashed border-sprossa-ink/10"
                              : kochtag
                                ? "grid h-[30px] place-items-center rounded-md bg-sprossa-green text-[11px] font-bold text-white"
                                : reste
                                  ? "grid h-[30px] place-items-center rounded-md bg-sprossa-sage text-[11px] font-bold text-sprossa-dark"
                                  : "grid h-[30px] place-items-center rounded-md bg-sprossa-green/10 text-[11px] font-bold text-sprossa-muted"
                          }
                        >
                          {frei ? "" : tag}
                        </div>
                      );
                    })}
                  </div>
                  <p className="mt-3 text-[14px] leading-[1.5] text-sprossa-muted-strong">
                    31 Abendessen · 9 Kochtage mit Reste-Tag am Folgetag
                  </p>
                </div>
              </div>

              {/* Einkaufsliste */}
              <div className="overflow-hidden rounded-[20px] border border-sprossa-ink/12 bg-white shadow-[0_18px_36px_-18px_rgba(38,48,43,.18)] transition-transform duration-300 ease-out hover:-translate-y-0.5 lg:col-span-5">
                <div className="border-b border-sprossa-ink/10 px-[18px] py-3.5 text-[13px] font-extrabold uppercase tracking-[.08em] text-sprossa-dark">
                  Einkaufsliste
                </div>
                <div className="p-[18px]">
                  {/* Echte Posten aus dem Chili-Rezept, nicht erfundene
                      Zähler: So sieht die Liste nach dem Plan aus. */}
                  {[
                    ["Kidneybohnen (Dose)", "480 g"],
                    ["Mais (Dose)", "280 g"],
                    ["Weizentortillas", "8 Stück"],
                    ["Gouda", "200 g"],
                    ["Salsa", "1 Becher"],
                  ].map(([posten, menge]) => (
                    <div key={posten} className="flex items-baseline justify-between gap-3 border-b border-dashed border-sprossa-ink/10 py-2 last:border-b-0">
                      <span className="text-[14px] font-bold text-sprossa-ink">{posten}</span>
                      <span className="text-[13px] text-sprossa-muted">{menge}</span>
                    </div>
                  ))}
                  <p className="mt-3 text-[14px] leading-[1.5] text-sprossa-muted-strong">
                    In der Reihenfolge, in der ihr durch den Markt lauft –
                    Obst, Kühlregal, Vorrat.
                  </p>
                </div>
              </div>

              {/* Rezept */}
              <div className="overflow-hidden rounded-[20px] border border-sprossa-ink/12 bg-white shadow-[0_18px_36px_-18px_rgba(38,48,43,.18)] transition-transform duration-300 ease-out hover:-translate-y-0.5 lg:col-span-12">
                <div className="border-b border-sprossa-ink/10 px-[18px] py-3.5 text-[13px] font-extrabold uppercase tracking-[.08em] text-sprossa-dark">
                  Rezept
                </div>
                <div className="grid grid-cols-1 gap-4 p-[18px] lg:grid-cols-[1.3fr_.7fr] lg:items-start lg:gap-8">
                  <div>
                    <div className="mb-1.5 text-[17px] font-bold leading-snug text-sprossa-ink">
                      Bohnen-Quesadillas mit Paprika und Käse
                    </div>
                    <div className="mt-1 flex flex-wrap gap-1.5">
                      {["30 Min.", "ca. 648 kcal", "27 g Protein"].map((chip) => (
                        <span key={chip} className="rounded-full bg-sprossa-sage px-2.5 py-0.5 text-[12px] font-bold text-sprossa-dark">
                          {chip}
                        </span>
                      ))}
                    </div>
                  </div>
                  <p className="border-l-2 border-sprossa-green/25 pl-4 text-[14px] leading-[1.55] text-sprossa-muted-strong">
                    <span className="mb-1 block text-[11px] font-extrabold uppercase tracking-[.08em] text-sprossa-green">
                      Kinder-Tipp
                    </span>
                    Käse auf die Tortillahälften streuen und mit dem Holzspatel
                    zuklappen – die Pfanne bleibt Sache der Erwachsenen.
                  </p>
                </div>
              </div>
            </div>
          </section>
        </main>
      </div>

      {/* ═══ So funktioniert's ═══ */}
      <section className="border-y border-sprossa-ink/12 bg-white py-16">
        <div className="mx-auto max-w-[1080px] px-6">
          <div className="mb-2.5 text-center">
            <div className="text-xs font-extrabold uppercase tracking-[1.4px] text-sprossa-dark">
              So funktioniert&apos;s
            </div>
            <h2 className="mx-auto mt-2.5 mb-7 font-display text-[clamp(26px,3.4vw,34px)] font-semibold leading-[1.15] text-balance text-sprossa-ink">
              Drei Fragen, dann steht euer Monat
            </h2>
          </div>
          <div className="grid grid-cols-1 gap-[26px] sm:grid-cols-3 sm:gap-10">
            {SCHRITTE.map(({ num, title, desc }, i) => (
              <div key={num} className="relative pt-1.5">
                <div className="mb-1.5 font-display text-[48px] leading-none text-sprossa-green/45">
                  {num}
                </div>
                <h3 className="mb-1.5 text-[20px] font-extrabold text-sprossa-ink">{title}</h3>
                <p className="text-[15px] leading-[1.6] text-sprossa-muted-strong">{desc}</p>
                {i < SCHRITTE.length - 1 && (
                  <div
                    aria-hidden="true"
                    className="absolute right-[-16px] top-[26px] hidden h-px w-[calc(100%-48px)] bg-[repeating-linear-gradient(90deg,rgba(38,48,43,.12)_0_6px,transparent_6px_12px)] sm:block"
                  />
                )}
              </div>
            ))}
          </div>
        </div>
      </section>

      <div className="mx-auto max-w-[1080px] px-6">
        {/* ═══ Abschluss-CTA ═══ */}
        <section className="py-16 text-center">
          <div className="rounded-[22px] bg-sprossa-sage px-5 py-11">
            <h2 className="mx-auto mb-3 max-w-[18em] font-display text-[clamp(26px,3.6vw,36px)] font-semibold leading-[1.15] text-balance text-sprossa-ink">
              Schluss mit der „Was-kochen-wir“-Frage.
            </h2>
            <p className="mx-auto mb-6 max-w-[36em] text-sprossa-muted-strong">
              In rund 3 Minuten eingerichtet – danach steht euer Monat.
            </p>
            <div className="flex flex-col items-center justify-center gap-3 sm:flex-row">
              <CtaStart position="ende">Kostenlos starten</CtaStart>
              <Link
                href="/login"
                className="inline-flex items-center justify-center rounded-[14px] border-[1.5px] border-sprossa-green px-[22px] py-[15px] text-base font-extrabold text-sprossa-green no-underline transition hover:bg-white"
              >
                Anmelden
              </Link>
            </div>
            <p className="mt-3 text-[13px] text-sprossa-muted-strong">
              Kostenlos · kein Zahlungsmittel · jederzeit löschbar
            </p>
          </div>
        </section>

        {/* ═══ Vertrauen ═══ */}
        {/* Kein Kartenkasten um die Vertrauenspunkte: vier Spalten trennen
            sich über eine Haarlinie, das wirkt ruhiger als fünf Boxen
            untereinander. */}
        <section
          className="mt-12 grid gap-x-8 gap-y-6 border-t border-sprossa-ink/12 pb-2 pt-7 sm:grid-cols-2 lg:grid-cols-4"
          aria-label="Warum ihr Sprossa vertrauen könnt"
        >
          {[
            ["Server in Deutschland", "Eure Daten bleiben in der EU. Kein Transfer in Drittländer."],
            ["Kein Tracking, keine Werbung", "Keine Werbenetzwerke, keine Cookies von Dritten, keine Profilbildung."],
            ["Gesundheitsdaten nur mit Einwilligung", "Allergieangaben verarbeiten wir ausschließlich mit ausdrücklicher Zustimmung."],
            ["Export und Löschung jederzeit", "Eigene Daten herunterladen, Konto im Profil löschen – ohne Rückfrage per E-Mail."],
          ].map(([titel, text]) => (
            <div key={titel}>
              <p className="mb-1.5 text-[11px] font-extrabold uppercase tracking-[.12em] text-sprossa-green">
                {titel}
              </p>
              <p className="text-[14px] leading-[1.6] text-sprossa-muted-strong">{text}</p>
            </div>
          ))}
        </section>

        {/* ═══ Ratgeber: interne Verlinkung (SEO) ═══ */}
        <section className="pb-4" aria-labelledby="ratgeber-titel">
          <div className="flex flex-col gap-2 pb-6 sm:flex-row sm:items-baseline sm:justify-between">
            <h2 id="ratgeber-titel" className="font-display text-[22px] font-semibold text-sprossa-ink">
              Weiterlesen: Familienküche ohne Wochenstress
            </h2>
            <Link href="/ratgeber" className="text-[13px] font-bold text-sprossa-green underline">
              Alle Beiträge im Ratgeber
            </Link>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            {[
              {
                href: "/ratgeber/essensplan-familie",
                titel: "Essensplan für die Familie: einmal planen, den Monat entspannen",
                text: "Warum die wöchentliche Planungsrunde Zeit und Geld kostet und wie ein Monatsplan im Alltag aussieht.",
              },
              {
                href: "/ratgeber/essensplaner-vergleich",
                titel: "Essensplaner im Vergleich: die 7 Prüfkriterien",
                text: "Woran man einen guten Familien-Essensplaner erkennt – von Portionen über Allergene bis zum Export.",
              },
            ].map(({ href, titel, text }) => (
              <Link
                key={href}
                href={href}
                className="group rounded-xl border border-sprossa-ink/12 bg-white p-5 no-underline transition-colors hover:border-sprossa-green/40"
              >
                <span className="mb-1.5 block font-display text-[17px] font-semibold leading-snug text-sprossa-ink">
                  {titel}
                </span>
                <span className="block text-[14px] leading-[1.6] text-sprossa-muted-strong">{text}</span>
              </Link>
            ))}
          </div>
        </section>

        {/* ═══ FAQ ═══ */}
        <section className="pb-16" aria-labelledby="faq-titel">
          <h2 id="faq-titel" className="mb-5 font-display text-[28px] font-bold text-sprossa-ink">
            Häufige Fragen
          </h2>
          <div className="space-y-3">
            {FAQ.map(([frage, antwort]) => (
              <details key={frage} className="rounded-xl border border-sprossa-ink/12 bg-white p-4">
                <summary className="cursor-pointer font-bold text-sprossa-ink">{frage}</summary>
                <p className="mt-2 text-[15px] leading-[1.65] text-sprossa-muted-strong">
                  {antwort}
                </p>
              </details>
            ))}
          </div>
        </section>

        {/* ═══ Footer ═══ */}
        <footer className="mt-0 flex flex-col justify-between gap-3 border-t border-sprossa-ink/12 pt-6 pb-9 text-[13px] text-sprossa-muted-strong sm:flex-row sm:flex-wrap">
          <span>Sprossa · einmal geplant, ein Monat versorgt</span>
          <nav className="flex flex-wrap gap-[18px]" aria-label="Rechtliches">
            <a href="/impressum" className="inline-flex min-h-11 items-center font-bold text-sprossa-dark no-underline hover:underline">
              Impressum
            </a>
            <a href="/datenschutz" className="inline-flex min-h-11 items-center font-bold text-sprossa-dark no-underline hover:underline">
              Datenschutz
            </a>
            <a href="/agb" className="inline-flex min-h-11 items-center font-bold text-sprossa-dark no-underline hover:underline">
              AGB
            </a>
            <a href="/bildnachweis" className="inline-flex min-h-11 items-center font-bold text-sprossa-dark no-underline hover:underline">
              Bildnachweis
            </a>
            <a href="/neuigkeiten" className="inline-flex min-h-11 items-center font-bold text-sprossa-dark no-underline hover:underline">
              Neuigkeiten
            </a>
            <a href="/feedback" className="inline-flex min-h-11 items-center font-bold text-sprossa-dark no-underline hover:underline">
              Wunschliste
            </a>
            <a href="mailto:hallo@sprossa.de" className="inline-flex min-h-11 items-center font-bold text-sprossa-dark no-underline hover:underline">
              Kontakt
            </a>
          </nav>
        </footer>
      </div>
    </>
  );
}
