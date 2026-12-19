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

const WEEK = [
  ["Mo", "Linsen-Curry mit Kokos", "Cook once"],
  ["Di", "Curry-Reis-Bowl (Reste von Montag)", "Eat twice"],
  ["Mi", "Nudelauflauf mit Zucchini", "Schnell"],
  ["Do", "Lachs-Bowl mit Süßkartoffel", "Cook once"],
  ["Fr", "Bowl-Reste mit Ei", "Eat twice"],
  ["Sa", "Pizza-Pfanne, Familien-Favorit", "Genuss"],
  ["So", "Kürbissuppe mit Brot", "Sonntag"],
] as const;

const NUTZEN = [
  {
    icon: <IconClock />,
    title: "Werktags in 30 Minuten",
    desc: "Ihr sagt uns, wie viel Zeit am Abend bleibt – werktags landen nur Gerichte im Plan, die in euer Budget passen.",
  },
  {
    icon: <IconRepeat />,
    title: "Einmal kochen, zweimal essen",
    desc: "Cook once, eat twice: ein Kochtag, ein Reste-Tag direkt am Folgetag. Das spart Zeit und Geld.",
  },
  {
    icon: <IconFamily />,
    title: "Kinder-Tipps in jedem Rezept",
    desc: "Jedes Gericht kommt mit einem Hinweis, wie es auch den Kleinen schmeckt – ohne Extra-Gericht.",
  },
  {
    icon: <IconBasket />,
    title: "Allergien zuverlässig gefiltert",
    desc: "Alle 14 EU-Allergene sind pro Rezept hinterlegt. Was ihr ausschließt, taucht im Plan nicht auf.",
  },
];

const SCHRITTE = [
  {
    num: "1",
    title: "Sagt uns, wer mitisst",
    desc: "Personen, Ess-Typ, Allergien, Küchen-Vorlieben und euer Zeitbudget am Abend. In 3 Minuten erledigt.",
  },
  {
    num: "2",
    title: "Sprossa plant euren Monat",
    desc: "Rezepte für jeden Tag, mit Cook-once-Paaren, Reste-Tagen und passenden Portionen für eure Familie.",
  },
  {
    num: "3",
    title: "Einmal einkaufen, sortiert",
    desc: "Eine Einkaufsliste nach dem Weg durch euren Supermarkt – Rewe, Edeka, Aldi oder Lidl.",
  },
];

const FAQ: [string, string][] = [
  [
    "Für wen ist Sprossa gedacht?",
    "Für Familien und Paare, die abends nicht jede Woche neu überlegen wollen, was gekocht wird. Sprossa plant einen ganzen Monat und passt Portionen, Zeitbudget und Vorlieben an.",
  ],
  [
    "Was kostet Sprossa?",
    "In der offenen Beta ist alles kostenlos – einfach ausprobieren. Danach bleibt ein Monatsplan pro Monat dauerhaft frei; mehr Pläne und Extras gibt es in einem optionalen Abo. Nichts wird automatisch kostenpflichtig.",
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
    "Können wir Gerichte tauschen?",
    "Ja. Jedes Gericht lässt sich tauschen – ihr bekommt Vorschläge in derselben Zeitklasse und könnt den Tausch rückgängig machen.",
  ],
  [
    "Was passiert mit unseren Daten?",
    "Sie liegen auf Servern in Deutschland, es gibt kein Tracking durch Werbenetzwerke. Ihr könnt eure Daten exportieren und das Konto jederzeit löschen.",
  ],
];

/** LP-06: FAQPage-Schema für Suchmaschinen. */
function faqSchema() {
  return {
    "@context": "https://schema.org",
    "@type": "FAQPage",
    mainEntity: FAQ.map(([frage, antwort]) => ({
      "@type": "Question",
      name: frage,
      acceptedAnswer: { "@type": "Answer", text: antwort },
    })),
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
        dangerouslySetInnerHTML={{ __html: JSON.stringify(faqSchema()) }}
      />

      <div className="mx-auto max-w-[1080px] px-6">
        <main id="main">
          {/* ═══ HERO ═══ */}
          <section className="grid grid-cols-1 items-center gap-9 pt-11 pb-16 lg:grid-cols-[1.05fr_.95fr] lg:gap-14">
            <div>
              <span className="mb-5 inline-block rounded-full bg-sprossa-sage px-3 py-1.5 text-xs font-extrabold uppercase tracking-[1.4px] text-sprossa-dark">
                Offene Beta · kostenlos
              </span>

              <h1 className="mb-5 font-display text-[clamp(34px,5.2vw,56px)] font-semibold leading-[1.06] tracking-[-1px] text-balance text-sprossa-ink">
                Einmal geplant.
                <br />
                <span className="text-sprossa-green">Ein Monat versorgt.</span>
              </h1>

              <p className="mb-7 max-w-[34em] text-[20px] leading-[1.55] text-sprossa-muted-strong">
                Sprossa plant euren Familien-Monat: Abendessen für jeden Tag,
                Rezepte mit Kinder-Tipps und eine sortierte Einkaufsliste.{" "}
                <strong className="font-bold text-sprossa-ink">
                  In 3 Minuten eingerichtet.
                </strong>
              </p>

              <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
                <CtaStart position="hero">
                  Jetzt kostenlos in der Beta starten
                </CtaStart>
                <Link
                  href="/login"
                  className="inline-flex items-center justify-center rounded-[14px] border-[1.5px] border-sprossa-green px-[22px] py-[15px] text-base font-extrabold text-sprossa-green no-underline transition hover:bg-sprossa-sage"
                >
                  Ich habe schon ein Konto
                </Link>
              </div>

              <p className="mt-3 text-[13px] leading-[1.5] text-sprossa-muted-strong">
                Offene Beta · kostenlos · jederzeit löschbar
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

              {WEEK.map(([tag, dish, chip]) => (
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
                </div>
              ))}

              <div className="flex items-center gap-2 bg-sprossa-sage px-[22px] py-3.5 text-[13px] font-bold leading-[1.4] text-sprossa-dark">
                <IconCart />
                Einkaufsliste fertig – nach dem Weg durch euren Supermarkt sortiert
              </div>
            </div>
          </section>

          {/* ═══ Nutzen ═══ */}
          <section className="grid grid-cols-1 gap-8 pb-16 sm:grid-cols-2 lg:grid-cols-4">
            {NUTZEN.map(({ icon, title, desc }) => (
              <div key={title}>
                <div className="mb-3.5 grid size-11 place-items-center rounded-xl bg-sprossa-sage">
                  {icon}
                </div>
                <h2 className="mb-1.5 font-display text-lg font-semibold text-sprossa-ink">
                  {title}
                </h2>
                <p className="text-[15px] leading-[1.6] text-sprossa-muted-strong">{desc}</p>
              </div>
            ))}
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
              Drei Schritte zu mehr Ruhe in der Küche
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
        {/* ═══ Beta ehrlich erklärt ═══ */}
        <section className="pt-16" aria-labelledby="beta-titel">
          <div className="rounded-[22px] border border-sprossa-green/25 bg-sprossa-sage/60 p-6 sm:p-8">
            <h2 id="beta-titel" className="mb-3 font-display text-[clamp(22px,3vw,28px)] font-semibold text-sprossa-ink">
              Sprossa ist in der offenen Beta
            </h2>
            <p className="max-w-[46em] text-[16px] leading-[1.65] text-sprossa-muted-strong">
              In der offenen Beta ist alles kostenlos – ihr könnt sie einfach
              ausprobieren. Später gibt es eine dauerhaft kostenlose Version und ein
              optionales Abo; wir sagen euch rechtzeitig Bescheid, nichts wird
              automatisch kostenpflichtig. Wünsche und Kritik könnt ihr jederzeit auf
              der{" "}
              <a href="/feedback" className="font-bold text-sprossa-green underline">
                Wunschliste
              </a>{" "}
              loswerden, euer Konto jederzeit löschen.
            </p>
          </div>
        </section>

        {/* ═══ Vertrauen ═══ */}
        <section
          className="mt-10 grid gap-4 rounded-[22px] border border-sprossa-ink/12 bg-white p-6 sm:grid-cols-2 lg:grid-cols-4"
          aria-label="Warum ihr Sprossa vertrauen könnt"
        >
          {[
            ["Server in Deutschland", "Eure Daten bleiben in der EU. Kein Transfer in Drittländer."],
            ["Kein Tracking, keine Werbung", "Keine Werbenetzwerke, keine Cookies von Dritten, keine Profilbildung."],
            ["Gesundheitsdaten nur mit Einwilligung", "Allergieangaben verarbeiten wir ausschließlich mit ausdrücklicher Zustimmung."],
            ["Export und Löschung jederzeit", "Eigene Daten herunterladen, Konto im Profil löschen – ohne Rückfrage per E-Mail."],
          ].map(([titel, text]) => (
            <div key={titel}>
              <p className="mb-1 text-[13px] font-extrabold uppercase tracking-wide text-sprossa-green">
                {titel}
              </p>
              <p className="text-[14px] leading-[1.6] text-sprossa-muted-strong">{text}</p>
            </div>
          ))}
        </section>

        {/* ═══ Abschluss-CTA ═══ */}
        <section className="py-16 text-center">
          <div className="rounded-[22px] bg-sprossa-sage px-5 py-11">
            <h2 className="mx-auto mb-3 max-w-[18em] font-display text-[clamp(26px,3.6vw,36px)] font-semibold leading-[1.15] text-balance text-sprossa-ink">
              Schluss mit der „Was-kochen-wir“-Frage.
            </h2>
            <p className="mx-auto mb-6 max-w-[36em] text-sprossa-muted-strong">
              In 3 Minuten eingerichtet – danach steht euer Monat.
            </p>
            <CtaStart position="ende">Kostenlos in der Beta starten</CtaStart>
            <p className="mt-3 text-[13px] text-sprossa-muted-strong">
              Offene Beta · kostenlos · jederzeit löschbar
            </p>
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