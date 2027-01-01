"use client";

import { useEffect, useRef, useState } from "react";
import { pot, plate } from "./plates";

/**
 * Geschichte in drei Szenen (LP-25).
 *
 * Links steht ein festes Bild, rechts laufen drei Abschnitte durch. Der
 * aktive Abschnitt steuert per IntersectionObserver, was das Bild zeigt:
 *
 *   Szene 1  Topf, Teller Donnerstag, Schild Donnerstag
 *   Szene 2  Topf kleiner, Teller Freitag kommt dazu, beide Schilder
 *   Szene 3  Topf weg, Teller klein unter der Einkaufsliste
 *
 * Die Einkaufsliste gehört NUR in Szene 3 - in Szene 2 verdeckte sie den
 * Reste-Trick, die eigentliche Aussage (Review Runde 2).
 */

const SZENEN = [
  {
    titel: "Donnerstag kocht ihr einen großen Topf",
    text:
      "30 Minuten Chili sin Carne, gleich für zwei Abende. Alle Portionen sind schon eingerechnet, und das Rezept sagt, wobei kleinere Hände helfen können.",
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

const LISTE: [string, [string, string][]][] = [
  ["Obst und Gemüse", [["Paprika", "3 Stück"]]],
  ["Brot", [["Weizentortillas", "8 Stück"]]],
  ["Kühlregal", [["Gouda", "200 g"]]],
  ["Konserven", [["Kidneybohnen", "480 g"], ["Mais", "280 g"], ["Salsa", "1 Becher"]]],
];

export default function StoryScroll() {
  const [szene, setSzene] = useState(1);
  const artikel = useRef<(HTMLElement | null)[]>([]);

  useEffect(() => {
    const beobachter = new IntersectionObserver(
      (eintraege) => {
        for (const e of eintraege) {
          if (e.isIntersecting) {
            const i = Number((e.target as HTMLElement).dataset.i ?? "1");
            setSzene(i);
          }
        }
      },
      { rootMargin: "-45% 0px -45% 0px" },
    );
    for (const a of artikel.current) if (a) beobachter.observe(a);
    return () => beobachter.disconnect();
  }, []);

  // Szene 3: Topf weg, Teller klein und tiefer (unter der Liste).
  const topf =
    szene === 3 ? "scale-[.5] -translate-y-[30%] opacity-0" : szene === 2 ? "scale-[.86]" : "";
  const teller = szene === 3 ? "translate-y-[34%] scale-[.55]" : "";
  const zweiter = szene < 2 ? "translate-x-[-104%] scale-[.9] opacity-0" : teller;
  const liste = szene < 3 ? "translate-y-[24%] opacity-0" : "";
  const schilder = szene < 3 ? "" : "opacity-0";

  return (
    <section id="story" className="bg-sprossa-sage" aria-label="So funktioniert Sprossa">
      <div className="mx-auto grid max-w-[1240px] gap-8 px-6 lg:grid-cols-[minmax(0,1.1fr)_minmax(0,.9fr)] lg:gap-16">
        {/* Bild – auf grossen Bildschirmen klebt es in der Fensterhöhe,
            mobil oben unter der Kopfzeile (sonst scrollt es weg, bevor die
            Szenen wechseln). */}
        {/* Auf schmalen Bildschirmen klebt das Bild oben (sonst scrollt es
            weg, bevor die Szenen wechseln), der Text laeuft darunter durch. */}
        <div
          className="relative z-10 self-start sticky top-[72px] h-[46vh] -mx-6 bg-sprossa-sage lg:sticky lg:-mx-0 lg:grid lg:h-[min(78vh,720px)] lg:place-items-center"
          aria-hidden="true"
        >
          <div className="relative mx-auto aspect-square w-[min(100%,560px)] max-lg:w-[min(80vw,39vh)]">
            {/* Topf oben, zwei Teller unten - als Raster statt frei schwebend,
                damit sich Teller und Schilder nie überlagern. */}
            <div
              className={`absolute inset-x-0 top-0 grid h-[58%] place-items-center transition-transform duration-700 ${topf}`}
              dangerouslySetInnerHTML={{ __html: pot() }}
            />
            <div className="absolute inset-x-0 bottom-0 grid grid-cols-2 items-center gap-2">
              <div className={`relative aspect-square w-full transition-transform duration-700 ${teller}`}>
                <span
                  className="mx-auto block aspect-square w-[min(100%,190px)]"
                  dangerouslySetInnerHTML={{ __html: plate("chili") }}
                />
                <b
                  className={`absolute bottom-[-6%] left-1/2 -translate-x-1/2 rounded-full bg-white px-3.5 py-1 text-[15px] font-extrabold text-sprossa-ink shadow-[0_4px_0_rgba(15,48,32,.3)] transition-opacity duration-500 ${schilder}`}
                >
                  Donnerstag
                </b>
              </div>
              <div className={`relative aspect-square w-full transition-transform duration-700 ${zweiter}`}>
                <span
                  className="mx-auto block aspect-square w-[min(100%,190px)]"
                  dangerouslySetInnerHTML={{ __html: plate("chilirice") }}
                />
                <b
                  className={`absolute bottom-[-6%] left-1/2 -translate-x-1/2 rounded-full bg-white px-3.5 py-1 text-[15px] font-extrabold text-sprossa-ink shadow-[0_4px_0_rgba(15,48,32,.3)] transition-opacity duration-500 ${schilder}`}
                >
                  Freitag
                </b>
              </div>
            </div>
            <div
              className={`absolute inset-x-[8%] top-[4%] rounded-[18px] bg-white p-5 shadow-[0_14px_0_rgba(44,101,53,.14)] transition-transform duration-500 ${liste}`}
            >
              {LISTE.map(([kopf, posten]) => (
                <div key={kopf}>
                  <p className="mt-2 mb-0.5 text-[14px] font-extrabold text-sprossa-green">{kopf}</p>
                  {posten.map(([name, menge]) => (
                    <div key={name} className="flex justify-between gap-3 py-0.5 text-[15px] text-sprossa-ink">
                      <span>{name}</span>
                      <span className="text-sprossa-muted-strong">{menge}</span>
                    </div>
                  ))}
                </div>
              ))}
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
              className="flex min-h-[46vh] flex-col justify-center py-8 lg:min-h-[min(78vh,720px)]"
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