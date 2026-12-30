"use client";

import { useState } from "react";
import Link from "next/link";
import { plate } from "./plates";

/**
 * Probier-Planer (LP-24).
 *
 * Der wichtigste Baustein der neuen Landingpage: drei Angaben ergeben sofort
 * eine Beispielwoche, ohne Konto und ohne E-Mail. Die Gerichte stammen aus
 * dem echten Katalog; die Auswahl wird beim Wechsel zur Registrierung
 * mitgegeben, damit niemand etwas doppelt eingibt.
 */

type Diet = "all" | "flex" | "veg";

/** Kochtag + Reste-Tag als Paar. */
const PAARE: [string, string, number, string, string][] = [
  ["quesadilla", "Bohnen-Quesadillas mit Paprika und Käse", 30, "salad", "Quesadillas-Reste mit Salat"],
  ["chili", "Chili sin Carne mit Kidneybohnen und Mais", 30, "chilirice", "Chili-Reste mit Reis"],
  ["soup", "Tomatensuppe mit Croûtons", 20, "pasta", "Suppenrest als Nudelsauce"],
  ["curry", "Kichererbsen-Curry mit Spinat", 30, "salad", "Curry-Reste im Wrap mit Salat"],
];

/** Einzelgerichte: [Teller, Titel, Minuten, niedrigste Stufe] */
const EINZEL: [string, string, number, number][] = [
  ["bolo", "Linsen-Bolognese mit Spaghetti", 30, 0],
  ["teriyaki", "Chicken Teriyaki mit Reis", 30, 1],
  ["burger", "Beyond Burger (veggie BBQ)", 25, 1],
  ["noodles", "Bami Goreng – Indonesische Bratnudeln", 25, 1],
  ["flamm", "Flammkuchen mit Spinat", 20, 1],
  ["pasta", "Pasta mit Tomate und Basilikum", 20, 2],
  ["curry", "Gemüse-Curry mit Reis", 30, 2],
];

const TAGE = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"] as const;

/** Stufe 0 = vegan, 1 = vegetarisch, 2 = alles. */
const STUFE: Record<Diet, number> = { veg: 0, flex: 1, all: 2 };

function baueWoche(kids: number, diet: Diet, zeit: number) {
  const stufe = STUFE[diet];
  const koch = PAARE.filter((p) => p[2] <= zeit);
  const paare = koch.length >= 2 ? koch.slice(0, 2) : PAARE.slice(0, 2);

  const vorrat = EINZEL.filter((g) => g[3] <= stufe);
  const nimm = (max: number): [string, string, number, number] => {
    const i = vorrat.findIndex((g) => g[2] <= max);
    if (i === -1) return vorrat.length ? vorrat.pop()! : ["pasta", "Pasta mit Tomate", 20, 0];
    return vorrat.splice(i, 1)[0];
  };

  const woche: { plate: string; titel: string; min: number; art: "cook" | "left" | "" }[] = [];
  const paar = (p: [string, string, number, string, string]) => {
    woche.push({ plate: p[0], titel: p[1], min: p[2], art: "cook" });
    woche.push({ plate: p[3], titel: p[4], min: 5, art: "left" });
  };
  paar(paare[0]);
  while (woche.length < 3) {
    const g = nimm(zeit);
    woche.push({ plate: g[0], titel: g[1], min: g[2], art: "" });
  }
  paar(paare[1]);
  while (woche.length < 7) {
    const g = nimm(60);
    woche.push({ plate: g[0], titel: g[1], min: g[2], art: "" });
  }
  return woche;
}

export default function TryPlanner() {
  const [kids, setKids] = useState(2);
  const [diet, setDiet] = useState<Diet>("flex");
  const [zeit, setZeit] = useState(30);

  const woche = baueWoche(kids, diet, zeit);
  const minuten = woche.reduce((a, w) => a + w.min, 0);

  /** Auswahl fuer die Registrierung mitnehmen (kein Doppeleingeben). */
  const uebernehmen = () => {
    try {
      sessionStorage.setItem(
        "sprossa_try",
        JSON.stringify({ kids, diet, zeit }),
      );
    } catch {
      /* ohne Storage bleibt es bei den Vorbelegungen im Onboarding */
    }
  };

  const gruppe = (
    label: string,
    werte: [string, { wert: string | number; text: string }][],
    aktiv: string | number,
    setzen: (v: string | number) => void,
  ) => (
    <fieldset className="min-w-0">
      <legend className="mb-2 text-[15px] font-extrabold text-sprossa-ink">{label}</legend>
      <div className="inline-flex rounded-[14px] bg-sprossa-sage p-1">
        {werte.map(([key, { wert, text }]) => (
          <button
            key={key}
            type="button"
            aria-pressed={wert === aktiv}
            onClick={() => setzen(wert)}
            className={`min-h-[44px] min-w-[46px] rounded-[11px] px-3.5 text-[16px] font-bold transition-colors ${
              wert === aktiv
                ? "bg-sprossa-green text-white"
                : "text-sprossa-ink hover:bg-white/60"
            }`}
          >
            {text}
          </button>
        ))}
      </div>
    </fieldset>
  );

  return (
    <section id="probieren" className="bg-sprossa-cream pb-16" aria-labelledby="probier-titel">
      <div className="mx-auto max-w-[1240px] px-6">
        <h2 id="probier-titel" className="font-display text-[clamp(28px,3.6vw,44px)] font-semibold leading-[1.1] text-sprossa-ink">
          Stellt euch eine Woche zusammen
        </h2>
        <p className="mt-2 max-w-[42ch] text-[17px] leading-[1.6] text-sprossa-muted-strong">
          Drei Angaben genügen für einen ersten Blick. Ohne Konto, ohne E-Mail.
        </p>

        <div className="flex flex-wrap gap-x-11 gap-y-5 mt-7 mb-6">
          {gruppe(
            "Kinder am Tisch",
            [0, 1, 2, 3].map((n) => [String(n), { wert: n, text: String(n) }]),
            kids,
            (v) => setKids(Number(v)),
          )}
          {gruppe(
            "Was esst ihr?",
            [
              ["all", { wert: "all", text: "Alles" }],
              ["flex", { wert: "flex", text: "Flexitarisch" }],
              ["veg", { wert: "veg", text: "Vegetarisch" }],
            ],
            diet,
            (v) => setDiet(v as Diet),
          )}
          {gruppe(
            "Zeit an Werktagen",
            [20, 30].map((n) => [String(n), { wert: n, text: `${n} Min.` }]),
            zeit,
            (v) => setZeit(Number(v)),
          )}
        </div>

        <ol className="grid list-none grid-cols-1 gap-2 lg:grid-cols-7 lg:gap-3">
          {woche.map((w, i) => (
            <li
              key={`${w.plate}-${i}`}
              className={`relative flex flex-col gap-2 rounded-[18px] px-3 py-3.5 lg:min-h-[210px] ${
                w.art === "left" ? "bg-sprossa-sage" : "bg-white"
              }`}
            >
              <span className="text-[15px] font-extrabold text-sprossa-dark">{TAGE[i]}</span>
              <span className="mx-auto block w-[min(100%,104px)]">{plateSvg(w.plate, 104)}</span>
              <strong className="hyphens-auto text-[16px] leading-[1.3] text-sprossa-ink">{w.titel}</strong>
              <span className="mt-auto text-[15px] text-sprossa-muted">{w.min} Min.</span>
              {w.art === "cook" && (
                <span aria-hidden="true" className="hidden lg:block absolute -right-3 top-[92px] h-[6px] w-3 bg-sprossa-green" />
              )}
            </li>
          ))}
        </ol>

        <div className="mt-6 flex flex-wrap items-center justify-between gap-4">
          <p aria-live="polite" className="text-[18px] text-sprossa-ink">
            Für 2 Erwachsene{kids ? ` und ${kids} ${kids === 1 ? "Kind" : "Kinder"}` : ""}: 7 Abendessen,
            zusammen {Math.floor(minuten / 60)} Std. {minuten % 60} Min. Kochzeit.
          </p>
          <Link
            href="/register"
            onClick={uebernehmen}
            className="inline-flex min-h-[48px] items-center justify-center rounded-[13px] bg-sprossa-green px-5 text-[16px] font-extrabold text-white no-underline transition hover:bg-sprossa-dark focus-visible:ring-2 focus-visible:ring-sprossa-green/60 focus-visible:ring-offset-2"
          >
            Daraus einen Monat machen
          </Link>
        </div>
        <p className="mt-4 text-[14px] text-sprossa-muted">
          Beispielgerichte aus 512 Rezepten. In der App kommen sie aus dem echten Katalog.
        </p>
      </div>
    </section>
  );
}

/** Teller als inline-SVG; Groesse in px. */
export function plateSvg(key: string, size: number): React.ReactElement {
  return (
    <span
      className="block"
      style={{ width: size, height: size }}
      dangerouslySetInnerHTML={{ __html: plate(key) }}
    />
  );
}
