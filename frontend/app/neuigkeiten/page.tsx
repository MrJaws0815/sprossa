import type { Metadata } from "next";
import Link from "next/link";

/**
 * Öffentliche Release-Historie („Neuigkeiten").
 *
 * Regel: Hier stehen **nur erfolgreich deployte** Releases, jeweils mit
 * wenigen Stichpunkten zu den Funktionen, die Nutzerinnen und Nutzer
 * tatsächlich merken. Interne Tickets, Fehlschläge und Repo-Arbeit gehören
 * nicht auf diese Seite (dafür: Obsidian, „Sprossa - Release-Historie").
 *
 * Pflege: neuen Eintrag oben in `RELEASES` einfügen. Datum = Live-Zeitpunkt.
 */

export const metadata: Metadata = {
  title: "Neuigkeiten & Release-Historie",
  description:
    "Was bei Sprossa neu ist: alle veröffentlichten Updates mit den wichtigsten neuen Funktionen im Überblick.",
};

type Release = {
  datum: string; // ISO
  label: string;
  titel: string;
  punkte: string[];
};

const RELEASES: Release[] = [
  {
    datum: "2026-12-23",
    label: "Dezember 2026",
    titel: "Favoriten, aufgeräumter Plan, verlässliches Tauschen",
    punkte: [
      "Rezepte lassen sich mit einem Stern als Favorit markieren — im Rezeptbuch, auf der Rezeptseite und im Monatsplan. Der Filter „Favoriten“ zeigt nur die markierten Gerichte, mit Zähler daneben.",
      "Der Monatsplan nimmt Favoriten bevorzugt auf, aber höchstens zweimal pro Monat — und auch dann, wenn das Gericht im Vormonatsplan stand. Favorit und Bewertung sind getrennt: „mag ich / mag ich nicht“ bleibt eine Bewertung, der Stern ein Lesezeichen.",
      "Der Plan ist aufgeräumt: eine Zeile pro Tag mit festen Spalten, Reste-Tage sind ruhig abgesetzt, und die Portionen stehen als Zusatz hinter dem Gericht. Auf großen Bildschirmen nutzt die Seite jetzt die Breite — nichts bricht mehr um.",
      "Tauschen rechnet richtig: Wird ein Kochtag getauscht, bleiben 7,4 Portionen für den Reste-Tag stehen, und die Einkaufsliste kauft die passende Menge ein.",
      "„Original wiederherstellen“ holt nach dem Neuladen wirklich das ursprüngliche Gericht zurück — inklusive Portionen und Reste-Tag.",
    ],
  },
  {
    datum: "2026-12-22",
    label: "Dezember 2026",
    titel: "Heute kochen wir selbst",
    punkte: [
      "Gerichte lassen sich im Monatsplan überspringen: „Selbst kochen“ entfernt die Zutaten des Gerichts aus der Einkaufsliste — der Tag bleibt im Plan sichtbar und lässt sich mit „Doch kochen“ zurückholen.",
      "Reste-Tage denken mit: Wird ein Kochtag übersprungen, verschwindet der zugehörige Reste-Tag automatisch mit — statt „Reste von Mittwoch“ ohne Zutaten.",
      "Schon abgehakte Artikel bleiben abgehakt. Steigt die Menge durch das Zurückholen (etwa Gouda von 100 auf 350 g), steht der Artikel wieder offen auf der Liste.",
      "Die Einkaufsliste erklärt fehlende Zutaten („2 Gerichte übersprungen“) und verlinkt direkt in die passende Woche des Plans.",
      "Auch von der Startseite aus: Die Tageskarte hat jetzt einen eigenen Knopf zum Überspringen und Zurückholen.",
    ],
  },
  {
    datum: "2026-12-21",
    label: "Dezember 2026",
    titel: "Zwei Ratgeber-Seiten",
    punkte: [
      "„Essensplan für die Familie“: warum ein Monatsplan drei von vier Planungsrunden spart, mit belegten Zahlen zu Lebensmittelabfällen und einer Anleitung für diese Woche.",
      "„Essensplaner im Vergleich“: sieben Prüfkriterien, an denen sich Familien-Planer unterscheiden — inklusive der Punkte, die Apps gern auslassen (Portionen pro Kind, kaufbare Mengen, Export).",
      "Beide Seiten stehen unter /ratgeber und sind in der Sitemap.",
    ],
  },
  {
    datum: "2026-12-20",
    label: "Dezember 2026",
    titel: "Ehrliche Vorschläge, kaufbare Mengen",
    punkte: [
      "Produktvorschläge sortieren jetzt nach Qualitätspunkten — die beste Bewertung steht oben; der Supermarkt aus dem Profil entscheidet bei gleicher Punktzahl.",
      "Eigenmarken-Zuordnung korrigiert: Beste Ernte gehört zu Netto, Bio Sonne zu NORMA, Vitakrone zu Lidl, Wilhelm Brandenburg auch zu Penny. Falsche Zuordnungen hätten passende Produkte aussortiert.",
      "Die Einkaufsliste nennt jetzt auch die kaufbare Menge: „300 g Butter“ wird zu „2 × 250 g“ — gerundet auf gängige Packungsgrößen.",
      "Der Laufweg durch den Markt folgt dem gewählten Supermarkt (Edeka beginnt mit Obst, Aldi/Lidl mit Backwaren).",
    ],
  },
  {
    datum: "2026-12-19",
    label: "Dezember 2026",
    titel: "Einkaufen mit Köpfchen",
    punkte: [
      "Einkaufsmodus: abhaken, Fortschritt sehen, nur was noch fehlt — der Stand ist für alle im Haushalt sichtbar.",
      "Die Liste ist jetzt wirklich nach Supermarkt-Gängen sortiert (Gemüse zuerst, Vorrat zuletzt).",
      "Einkaufsliste in einem Schritt in die Bring!-App übernehmen — über einen Freigabe-Link, den nur ihr kennt.",
      "Rezepte lassen sich ebenfalls in Bring! importieren, mit der richtigen Portionsmenge.",
      "Qualitäts-Tipps zu Zutaten: worauf bei Butter, Eiern, Hackfleisch, Reis oder Honig zu achten ist — jeweils mit Quellenangabe.",
      "„Gute Wahl?“ vergleicht konkrete Produkte mit nachvollziehbaren Kriterien (Nutri-Score, Verarbeitungsgrad, Bio-Siegel, Zutatenliste), Daten von Open Food Facts.",
      "Amtliche Rückruf-Hinweise: passt eine Meldung von lebensmittelwarnung.de zu einem Artikel auf der Liste, erscheint ein Hinweis mit Link zur Behördenmeldung.",
      "Der bevorzugte Supermarkt aus dem Profil bestimmt jetzt den Laufweg durch den Markt und wird bei Produktvorschlägen berücksichtigt.",
      "Neu: diese Seite mit allen Updates.",
    ],
  },
  {
    datum: "2026-12-18",
    label: "Dezember 2026",
    titel: "Zuverlässiger planen, sicherer einkaufen",
    punkte: [
      "Tausch am Koch- und Restetag lässt keine verwaisten Reste mehr übrig.",
      "Einkaufsliste: Zutaten vollständig zusammengefasst, nach Supermarkt-Gängen sortiert, der Einkaufstag weicht Feiertagen aus.",
      "Allergenfilter arbeitet jetzt auf geprüften Allergendaten (14 Allergene inkl. Lupine).",
      "Rezeptsuche läuft auf dem Server und findet auch Rezepte über ihre Zutaten.",
      "Strengere Sicherheitsregeln im Browser gegen eingeschleuste Skripte.",
    ],
  },
  {
    datum: "2026-12-08",
    label: "Dezember 2026",
    titel: "Sauberer Kontowechsel",
    punkte: ["Nach einem Kontowechsel erscheinen keine Daten des vorherigen Kontos mehr."],
  },
  {
    datum: "2026-12-04",
    label: "Dezember 2026",
    titel: "Beta für alle offen",
    punkte: [
      "Registrierung ohne Einladung — kostenlos und ohne Zahlungsdaten.",
      "Onboarding in wenigen Minuten bis zum fertigen Monatsplan.",
    ],
  },
  {
    datum: "2026-12-01",
    label: "Dezember 2026",
    titel: "Neue Startseite und Wunschliste",
    punkte: [
      "Startseite erklärt in Kürze, was Sprossa macht und wie der Monatsplan entsteht.",
      "Wunschliste mit Abstimmung ersetzt das alte Kontaktformular.",
      "Eigene Fehlerseite statt Weiterleitung auf die Startseite.",
      "Automatische Überwachung prüft die App alle 15 Minuten, inklusive Datenbank.",
    ],
  },
  {
    datum: "2026-11-29",
    label: "November 2026",
    titel: "Passendere Pläne",
    punkte: [
      "Küchen-Präferenzen wirken jetzt spürbar — wer italienisch mag, bekommt auch italienisch.",
      "Portionen und Mengen richten sich nach der Haushaltsgröße.",
    ],
  },
  {
    datum: "2026-11-15",
    label: "November 2026",
    titel: "Sprossa geht online",
    punkte: [
      "Die App ist live: Anmeldung, Onboarding, Monatsplan, Rezepte und Einkaufsliste.",
      "477 Rezepte aus fünf Küchenrichtungen zum Start.",
    ],
  },
];

const datumFormat = new Intl.DateTimeFormat("de-DE", {
  day: "2-digit",
  month: "long",
  year: "numeric",
});

export default function NeuigkeitenPage() {
  return (
    <main className="mx-auto max-w-2xl px-5 py-12">
      <nav className="mb-8 text-sm">
        <Link href="/" className="font-bold text-sprossa-dark underline">
          ← Zurück zu Sprossa
        </Link>
      </nav>

      <h1 className="font-display text-3xl font-bold text-sprossa-ink">Neuigkeiten</h1>
      <p className="mt-2 text-sprossa-muted-strong">
        Jedes Update, das live gegangen ist — mit den Funktionen, die im Alltag etwas ändern.
      </p>

      <ol className="mt-8 space-y-8">
        {RELEASES.map((r) => (
          <li key={r.datum} className="border-l-2 border-sprossa-green/40 pl-4">
            <p className="text-xs font-bold uppercase tracking-wide text-sprossa-muted">
              {datumFormat.format(new Date(r.datum))}
            </p>
            <h2 className="mt-1 font-display text-xl font-bold text-sprossa-ink">{r.titel}</h2>
            <ul className="mt-2 space-y-1 text-sprossa-ink">
              {r.punkte.map((p) => (
                <li key={p} className="flex gap-2">
                  <span aria-hidden="true" className="text-sprossa-green">
                    ·
                  </span>
                  <span>{p}</span>
                </li>
              ))}
            </ul>
          </li>
        ))}
      </ol>

      <p className="mt-10 text-sm text-sprossa-muted">
        Diese Seite listet ausschließlich veröffentlichte Updates. Fragen oder Wünsche?
        Über die{" "}
        <Link href="/feedback" className="underline">
          Wunschliste
        </Link>{" "}
        oder per E-Mail an{" "}
        <a href="mailto:hallo@sprossa.de" className="underline">
          hallo@sprossa.de
        </a>
        .
      </p>
    </main>
  );
}
