"use client";

import { useEffect, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, Timer, X } from "lucide-react";

/**
 * D-08: Kochmodus fürs Handy.
 *
 * Beim Kochen hat man eine Hand am Topf und die andere am Gerät. Deshalb:
 * - ein Schritt pro Bildschirm, gross lesbar
 * - Bildschirm bleibt an (Wake Lock), solange der Modus offen ist
 * - Timer direkt aus dem Schritt („20 Minuten köcheln") per Knopfdruck
 * - Zurück/Weiter als grosse Flächen am unteren Rand
 */
export default function CookMode({
  titel,
  schritte,
  schrittDaten = [],
  zutaten = [],
  onClose,
}: {
  titel: string;
  schritte: string[];
  /** REZ-018: strukturierte Schritte mit serverseitig erkanntem Timer. */
  schrittDaten?: { index: number; text: string; timer_minutes: number | null }[];
  /** SPR-027: Zutaten (bereits skaliert) – der aktuelle Schritt blendet seine ein. */
  zutaten?: { name: string; menge: string }[];
  onClose: () => void;
}) {
  const [index, setIndex] = useState(0);
  const [timerRest, setTimerRest] = useState<number | null>(null);
  const [timerLaeuft, setTimerLaeuft] = useState(false);
  const wakeLock = useRef<any>(null);

  // Bildschirm anhalten - der Browser gibt die Sperre beim Tab-Wechsel selbst frei.
  useEffect(() => {
    let aktiv = true;
    async function sperren() {
      try {
        const sentinel = await (navigator as any).wakeLock?.request("screen");
        if (aktiv) {
          wakeLock.current = sentinel;
        } else {
          // Der Modus wurde waehrend des Requests geschlossen - sonst bliebe
          // der Bildschirm fuer den Rest der Sitzung an.
          sentinel?.release?.().catch?.(() => {});
        }
      } catch {
        /* Geraet unterstuetzt es nicht - kein Grund, den Modus zu blockieren */
      }
    }
    sperren();
    // Der Browser gibt die Sperre beim Tab-Wechsel selbst frei; ohne erneutes
    // Anfordern schlaeft der Bildschirm mitten im Kochen ein.
    const beiSichtbar = () => {
      if (document.visibilityState === "visible" && aktiv) sperren();
    };
    document.addEventListener("visibilitychange", beiSichtbar);
    return () => {
      aktiv = false;
      document.removeEventListener("visibilitychange", beiSichtbar);
      wakeLock.current?.release?.().catch?.(() => {});
      wakeLock.current = null;
    };
  }, []);

  // Escape schliesst den Kochmodus - wie bei jedem Dialog erwartet
  useEffect(() => {
    const beiTaste = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", beiTaste);
    return () => window.removeEventListener("keydown", beiTaste);
  }, [onClose]);

  // Timer
  useEffect(() => {
    if (!timerLaeuft || timerRest === null) return;
    if (timerRest <= 0) {
      setTimerLaeuft(false);
      try {
        // Kurzer Ton, damit man es auch ohne Blick aufs Display merkt
        const ctx = new (window.AudioContext || (window as any).webkitAudioContext)();
        const osz = ctx.createOscillator();
        osz.connect(ctx.destination);
        osz.frequency.value = 880;
        osz.start();
        osz.stop(ctx.currentTime + 0.4);
      } catch {
        /* still */
      }
      return;
    }
    const t = setTimeout(() => setTimerRest((r) => (r === null ? null : r - 1)), 1000);
    return () => clearTimeout(t);
  }, [timerLaeuft, timerRest]);

  const schritt = schritte[index] || "";
  // REZ-018: Die Zeit steht serverseitig schon am Schritt (steps[].timer_minutes).
  // Der Regex bleibt als Rueckfallebene fuer alte Rezepte ohne `steps`.
  const ausDaten = schrittDaten[index]?.timer_minutes ?? null;
  const treffer = schritt.match(/(\d{1,3})\s*(?:-|bis\s*)?(\d{0,3})?\s*(?:min|minuten)/i);
  const minuten = ausDaten ?? (treffer ? Number(treffer[1]) : null);

  // SPR-027: Zutaten des aktuellen Schritts einblenden. Ein Schritt nennt die
  // Zutat selten exakt („Zwiebeln" vs. „Zwiebel") – deshalb reicht ein
  // Wortstamm-Treffer; passt gar nichts, lässt sich die ganze Liste aufklappen.
  const schrittKlein = schritt.toLowerCase();
  const zutatenImSchritt = zutaten.filter((z) =>
    z.name
      .toLowerCase()
      .replace(/\(.*?\)/g, " ")
      .split(/[^a-zäöüß]+/)
      .some((w) => w.length >= 4 && schrittKlein.includes(w.slice(0, Math.max(4, w.length - 2)))),
  );

  function starteTimer() {
    if (!minuten) return;
    setTimerRest(minuten * 60);
    setTimerLaeuft(true);
  }

  function formatiere(sekunden: number) {
    const m = Math.floor(sekunden / 60);
    const s = sekunden % 60;
    return `${m}:${String(s).padStart(2, "0")}`;
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Kochmodus"
      className="fixed inset-0 z-50 flex flex-col bg-sprossa-cream"
    >
      <header className="flex items-center justify-between border-b border-sprossa-ink/10 px-4 py-3">
        <span className="text-sm font-semibold text-sprossa-muted">
          Schritt {index + 1} von {schritte.length}
        </span>
        <button
          onClick={onClose}
          className="inline-flex min-h-11 min-w-11 items-center justify-center rounded-xl text-sprossa-muted hover:bg-sprossa-ink/5"
          aria-label="Kochmodus beenden"
        >
          <X className="size-6" />
        </button>
      </header>

      <main className="flex flex-1 flex-col justify-center overflow-y-auto px-5 py-6">
        <p className="mb-4 text-sm font-semibold uppercase tracking-wide text-sprossa-green">
          {titel}
        </p>
        <p className="text-[22px] leading-relaxed text-sprossa-ink">{schritt}</p>

        {/* SPR-027: Zutaten des aktuellen Schritts – man muss nicht zurückblättern. */}
        {zutaten.length > 0 && (
          <div className="mt-5 rounded-xl border border-sprossa-ink/10 bg-white p-4">
            {zutatenImSchritt.length > 0 ? (
              <>
                <p className="text-xs font-bold uppercase tracking-wide text-sprossa-muted">
                  Zutaten für diesen Schritt
                </p>
                <ul className="mt-2 space-y-1">
                  {zutatenImSchritt.map((z, i) => (
                    <li key={`${z.name}-${i}`} className="text-sm text-sprossa-ink">
                      <strong>{z.menge}</strong> {z.name}
                    </li>
                  ))}
                </ul>
              </>
            ) : (
              <details>
                <summary className="min-h-[44px] cursor-pointer text-sm font-semibold text-sprossa-green">
                  Alle Zutaten ({zutaten.length})
                </summary>
                <ul className="mt-2 space-y-1">
                  {zutaten.map((z, i) => (
                    <li key={`${z.name}-${i}`} className="text-sm text-sprossa-ink">
                      <strong>{z.menge}</strong> {z.name}
                    </li>
                  ))}
                </ul>
              </details>
            )}
          </div>
        )}

        {minuten !== null && (
          <button
            onClick={starteTimer}
            className="mt-6 inline-flex min-h-12 items-center justify-center gap-2 self-start rounded-xl border-2 border-sprossa-green px-4 font-bold text-sprossa-green"
          >
            <Timer className="size-5" />
            {timerLaeuft ? formatiere(timerRest ?? 0) : `Timer ${minuten} Min`}
          </button>
        )}
        {timerLaeuft && timerRest !== null && (
          <button
            onClick={() => setTimerLaeuft(false)}
            className="mt-2 self-start text-sm font-semibold text-sprossa-muted underline"
          >
            Timer anhalten
          </button>
        )}
      </main>

      <footer className="grid grid-cols-2 gap-3 border-t border-sprossa-ink/10 p-4">
        <button
          onClick={() => setIndex((i) => Math.max(0, i - 1))}
          disabled={index === 0}
          className="inline-flex min-h-14 items-center justify-center gap-1 rounded-xl border-2 border-sprossa-muted/30 font-bold text-sprossa-ink disabled:opacity-40"
        >
          <ChevronLeft className="size-5" /> Zurück
        </button>
        <button
          onClick={() => {
            // REZ-016: Im letzten Schritt war „Weiter" nur ausgegraut — jetzt
            // beendet der Knopf den Kochmodus.
            if (index >= schritte.length - 1) {
              if (typeof onClose === "function") onClose();
              return;
            }
            setIndex((i) => Math.min(schritte.length - 1, i + 1));
          }}
          className="inline-flex min-h-14 items-center justify-center gap-1 rounded-xl bg-sprossa-green font-bold text-white"
        >
          {index >= schritte.length - 1 ? <>Fertig 🎉</> : <>Weiter <ChevronRight className="size-5" /></>}
        </button>
      </footer>
    </div>
  );
}