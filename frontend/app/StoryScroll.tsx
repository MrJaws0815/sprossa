"use client";

import { useEffect, useRef, useState } from "react";
import { pot, plate } from "./plates";

/** Teller als inline-SVG (kein Netzwerk, kein Layout-Sprung). */
function Teller({ gericht, size }: { gericht: string; size: number }) {
  return (
    <div
      style={{ width: size, height: size }}
      dangerouslySetInnerHTML={{ __html: plate(gericht) }}
    />
  );
}

/**
 * Geschichte in drei Szenen (LP-24).
 *
 * Links steht ein festes Bild (Topf, zwei Teller, Einkaufsliste), rechts
 * laufen drei Abschnitte durch. Der aktive Abschnitt steuert per
 * IntersectionObserver, was das Bild zeigt — ohne Scroll-Listener, damit
 * nichts bei jedem Pixel neu rechnet.
 */

const SZENEN = [
  {
    titel: "Donnerstag kocht ihr einen großen Topf",
    text:
      "30 Minuten Chili sin Carne, gleich für zwei Abende. Kinderportionen sind schon eingerechnet, und das Rezept sagt, wobei die Kleinen helfen können.",
  },
  {
    titel: "Freitag ist das Essen in 5 Minuten fertig",
    text:
      "Aus dem Rest wird Chili mit Reis. Der Plan setzt den Reste-Tag von selbst auf den Tag danach.",
  },
  {
    titel: "Die Einkaufsliste läuft mit euch durch den Markt",
    text:
      "Erst Gemüse, dann Brot, Kühlregal, Konserven. Sortiert für Rewe, Edeka, Aldi oder Lidl, damit niemand zweimal zum Käse muss.",
  },
];

export default function StoryScroll() {
  const [szene, setSzene] = useState(0);
  const artikel = useRef<(HTMLElement | null)[]>([]);

  useEffect(() => {
    const beobachter = new IntersectionObserver(
      (eintraege) => {
        for (const e of eintraege) {
          if (e.isIntersecting) {
            const i = Number((e.target as HTMLElement).dataset.i ?? "1");
            setSzene(i - 1);
          }
        }
      },
      { rootMargin: "-45% 0px -45% 0px" },
    );
    for (const a of artikel.current) if (a) beobachter.observe(a);
    return () => beobachter.disconnect();
  }, []);

  const topf = szene === 2 ? "scale-[.5] -translate-y-[30%] opacity-0" : szene === 1 ? "scale-[.86]" : "";
  const teller = szene === 2 ? "translate-y-[34%] scale-[.55]" : "";
  const zweiter = szene === 0 ? "translate-x-[-104%] scale-[.9] opacity-0" : teller;
  const liste = szene === 0 ? "translate-y-[24%] opacity-0" : "";

  return (
    <section id="story" className="bg-sprossa-sage" aria-label="So funktioniert Sprossa">
      <div className="mx-auto grid max-w-[1240px] gap-8 px-6 lg:grid-cols-[1.1fr_.9fr] lg:gap-16">
        {/* Bild */}
        <div className="relative self-start lg:sticky lg:top-[72px]" aria-hidden="true">
          <div className="relative mx-auto aspect-square w-[min(100%,560px)]">
            <div
              className={`absolute left-[17%] top-[2%] w-[66%] transition-transform duration-700 ${topf}`}
              dangerouslySetInnerHTML={{ __html: pot() }}
            />
            <div className={`absolute left-[2%] top-1/2 w-[46%] transition-transform duration-700 ${teller}`}>
              <Teller gericht="chili" size={220} />
            </div>
            <div className={`absolute right-[2%] top-1/2 w-[46%] transition-transform duration-700 ${zweiter}`}>
              <Teller gericht="chilirice" size={220} />
            </div>
            <span
              className={`absolute left-[10%] top-[96%] rounded-full bg-white px-3.5 py-1 text-[15px] font-extrabold text-sprossa-ink transition-opacity ${
                szene === 2 ? "opacity-0" : ""
              }`}
            >
              Donnerstag
            </span>
            <span
              className={`absolute right-[10%] top-[96%] rounded-full bg-white px-3.5 py-1 text-[15px] font-extrabold text-sprossa-ink transition-opacity ${
                szene === 0 || szene === 2 ? "opacity-0" : ""
              }`}
            >
              Freitag
            </span>
            <div
              className={`absolute inset-x-[12%] top-[8%] rounded-[18px] bg-white p-5 shadow-[0_14px_0_rgba(44,101,53,.14)] transition-transform duration-500 ${liste}`}
            >
              {[
                ["Obst und Gemüse", ["Paprika", "3 Stück"]],
                ["Brot", ["Weizentortillas", "8 Stück"]],
                ["Kühlregal", ["Gouda", "200 g"]],
                ["Konserven", ["Kidneybohnen", "480 g"], ["Mais", "280 g"], ["Salsa", "1 Becher"]],
              ].map((zeile) => {
                const [kopf, ...posten] = zeile as [string, ...[string, string][]];
                return (
                  <div key={kopf}>
                    <h4 className="mt-2.5 mb-0.5 text-[14px] font-extrabold text-sprossa-dark">{kopf}</h4>
                    {posten.map(([name, menge]) => (
                      <div key={name} className="flex justify-between gap-3 py-0.5 text-[15px] text-sprossa-ink">
                        <span>{name}</span>
                        <span className="text-sprossa-muted">{menge}</span>
                      </div>
                    ))}
                  </div>
                );
              })}
            </div>
          </div>
        </div>

        {/* Text */}
        <div>
          {SZENEN.map(({ titel, text }, i) => (
            <article
              key={titel}
              data-i={i + 1}
              ref={(el) => {
                artikel.current[i] = el;
              }}
              className="flex min-h-[46vh] flex-col justify-center py-6 lg:min-h-[78vh]"
            >
              <h2 className="font-display text-[clamp(28px,3.4vw,44px)] font-semibold leading-[1.12] text-balance text-sprossa-ink">
                {titel}
              </h2>
              <p className="mt-4 max-w-[46ch] text-[18px] leading-[1.65] text-sprossa-muted-strong">{text}</p>
            </article>
          ))}
        </div>
      </div>
    </section>
  );
}
