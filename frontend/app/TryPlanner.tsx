"use client";

import { useState } from "react";
import Link from "next/link";
import { plate } from "./plates";
import { baueWoche, TAGE, type Diet } from "./trywoche";

/**
 * Probier-Planer (LP-25).
 *
 * Der wichtigste Baustein der Landingpage: drei Angaben ergeben sofort eine
 * Beispielwoche, ohne Konto und ohne E-Mail. Die Auswahl wird bei jeder
 * Änderung in `sessionStorage` gelegt, damit die Registrierung sie
 * übernehmen kann — nicht erst beim Klick.
 */

const SPEICHER = "sprossa_try";

export default function TryPlanner() {
  const [kids, setKids] = useState(2);
  const [diet, setDiet] = useState<Diet>("flex");
  const [zeit, setZeit] = useState(30);

  const woche = baueWoche(diet, zeit);
  const minuten = woche.reduce((a, w) => a + w.min, 0);

  // Jede Änderung sofort mitschreiben: wer die Seite über den Header-Button
  // verlässt, hat die Auswahl trotzdem dabei.
  const merken = () => {
    try {
      sessionStorage.setItem(SPEICHER, JSON.stringify({ kids, diet, zeit }));
    } catch {
      /* ohne Storage bleibt es bei den Vorbelegungen im Onboarding */
    }
  };

  const setzen = <T,>(setter: (v: T) => void) => (v: T) => {
    setter(v);
    merken();
  };

  const gruppe = (
    label: string,
    werte: [string, { wert: string | number; text: string }][],
    aktiv: string | number,
    setzenWert: (v: string | number) => void,
  ) => (
    <fieldset className="min-w-0">
      <legend className="mb-2 text-[15px] font-extrabold text-sprossa-ink">{label}</legend>
      <div className="inline-flex rounded-[14px] bg-sprossa-sage p-1">
        {werte.map(([key, { wert, text }]) => (
          <button
            key={key}
            type="button"
            aria-pressed={wert === aktiv}
            onClick={() => setzenWert(wert)}
            className={`min-h-[44px] min-w-[46px] rounded-[11px] px-3.5 text-[16px] font-bold transition-colors ${
              wert === aktiv ? "bg-sprossa-green text-white" : "text-sprossa-ink hover:bg-white/60"
            }`}
          >
            {text}
          </button>
        ))}
      </div>
    </fieldset>
  );

  return (
    <section id="probieren" className="bg-sprossa-cream py-16 lg:py-24" aria-labelledby="probier-titel">
      <div className="mx-auto max-w-[1240px] px-6">
        <h2
          id="probier-titel"
          className="font-display text-[clamp(28px,3.6vw,44px)] font-semibold leading-[1.1] text-sprossa-ink"
        >
          Stellt euch eine Woche zusammen
        </h2>
        <p className="mt-2 max-w-[42ch] text-[17px] leading-[1.6] text-sprossa-muted-strong">
          Drei Angaben genügen für einen ersten Blick. Ohne Konto, ohne E-Mail.
        </p>

        <div className="mt-7 mb-6 flex flex-wrap gap-x-11 gap-y-5">
          {gruppe(
            "Kinder am Tisch",
            [0, 1, 2, 3].map((n) => [String(n), { wert: n, text: String(n) }]),
            kids,
            (v) => setzen(setKids)(Number(v)),
          )}
          {gruppe(
            "Was esst ihr?",
            [
              ["all", { wert: "all", text: "Alles" }],
              ["flex", { wert: "flex", text: "Flexitarisch" }],
              ["veg", { wert: "veg", text: "Vegetarisch" }],
            ],
            diet,
            (v) => setzen(setDiet)(v as Diet),
          )}
          {gruppe(
            "Zeit an Werktagen",
            [20, 30].map((n) => [String(n), { wert: n, text: `${n} Min.` }]),
            zeit,
            (v) => setzen(setZeit)(Number(v)),
          )}
        </div>

        {/* Mobil eine Zeile je Tag, ab 1020 px sieben Karten nebeneinander. */}
        <ol className="grid list-none grid-cols-1 gap-2 lg:grid-cols-7 lg:gap-3">
          {woche.map((w) => (
            <li
              key={`${w.tag}-${w.id}`}
              className={`relative rounded-[18px] px-3.5 py-3 lg:min-h-[210px] ${
                w.art === "left" ? "bg-sprossa-sage" : "bg-white"
              }`}
            >
              <div className="grid grid-cols-[30px_72px_minmax(0,1fr)_auto] items-center gap-x-3 lg:flex lg:flex-col lg:gap-2 lg:items-stretch">
                <span className="text-[15px] font-extrabold text-sprossa-dark">{TAGE[w.tag]}</span>
                <span className="block aspect-square w-[64px] lg:mx-auto lg:mt-1 lg:w-[min(100%,104px)]">
                  {plateSvg(w.plate, 104)}
                </span>
                <strong className="hyphens-auto text-[15px] leading-[1.3] text-sprossa-ink lg:text-[16px]">
                  {w.titel}
                </strong>
                <span className="text-[14px] text-sprossa-muted-strong lg:mt-auto lg:text-[15px]">
                  {w.min} Min.
                </span>
              </div>
              {w.art === "cook" && (
                <span
                  aria-hidden="true"
                  className="absolute -bottom-1.5 left-[80px] h-2.5 w-1.5 rounded-sm bg-sprossa-green lg:left-auto lg:-right-3 lg:top-[92px] lg:h-1.5 lg:w-3"
                />
              )}
            </li>
          ))}
        </ol>

        <div className="mt-6 flex flex-wrap items-center justify-between gap-4">
          <p aria-live="polite" className="text-[18px] text-sprossa-ink">
            Für 2 Erwachsene{kids ? ` und ${kids} ${kids === 1 ? "Kind" : "Kinder"}` : ""}: 7
            Abendessen, zusammen {Math.floor(minuten / 60)} Std. {minuten % 60} Min. Kochzeit.
          </p>
          <Link
            href="/register"
            onClick={merken}
            className="inline-flex min-h-[48px] items-center justify-center rounded-[13px] bg-sprossa-green px-5 text-[16px] font-extrabold text-white no-underline transition hover:bg-sprossa-dark focus-visible:ring-2 focus-visible:ring-sprossa-green/60 focus-visible:ring-offset-2"
          >
            Daraus einen Monat machen
          </Link>
        </div>
        <p className="mt-4 text-[14px] text-sprossa-muted-strong">Eine Auswahl aus 512 Rezepten.</p>
      </div>
    </section>
  );
}

/** Teller als inline-SVG; Groesse in px. */
export function plateSvg(key: string, size: number): React.ReactElement {
  return (
    // Groesse steuert der Container (size nur fuer Aufrufer-Lesbarkeit).
    <span
      className="block aspect-square w-full"
      data-groesse={size}
      dangerouslySetInnerHTML={{ __html: plate(key) }}
    />
  );
}
