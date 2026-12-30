"use client";

import Link from "next/link";

/**
 * LP-10: Primär-CTA der Landingpage mit cookielosem Event.
 *
 * Warum eigene Komponente: Die Landingpage selbst ist eine Server-Komponente
 * (SEO, kein State noetig). Nur der Klick auf "Kostenlos starten" braucht
 * Client-Logik - Event senden, dann normal weiterleiten. Das Event geht
 * zusaetzlich zum Klick, blockiert die Navigation aber nie (keepalive).
 */
export default function CtaStart({
  position,
  children,
  href = "/register",
  variant = "primary",
  kompakt = false,
  hell = false,
  creme = false,
}: {
  position: "header" | "hero" | "ende" | "faq";
  children: React.ReactNode;
  href?: string;
  variant?: "primary" | "ghost";
  /** Kleine Variante fuer den Header (kein Umbruch auf 390 px). */
  kompakt?: boolean;
  /**
   * LP-24: Auf dunklem Grund braucht der Hauptbutton eine helle Flaeche.
   * Sprossa-Amber mit dunkler Schrift erreicht 6,2:1 — weisse Schrift auf
   * Amber waere nur 2,4:1. Bleibt innerhalb der CI (Amber ist gesetzt).
   */
  hell?: boolean;
  /** Auf Gruen (Abschluss) hebt sich Amber zu wenig ab - dort Creme. */
  creme?: boolean;
}) {
  // LP-22: sichtbarer Fokusring fuer Tastaturnutzer, dazu die physische
  // Rueckmeldung beim Klick (active).
  const basis =
    "inline-flex items-center justify-center rounded-[14px] font-extrabold no-underline transition outline-none focus-visible:ring-2 focus-visible:ring-sprossa-green/60 focus-visible:ring-offset-2 active:translate-y-px";
  const groesse = kompakt
    ? "px-4 py-2 text-sm"
    : "px-[22px] py-[15px] text-base";
  const stil =
    variant === "primary"
      ? hell
        ? `${basis} ${groesse} bg-sprossa-amber text-sprossa-ink hover:brightness-105`
        : creme
          ? `${basis} ${groesse} bg-sprossa-cream text-sprossa-dark hover:bg-white`
          : `${basis} ${groesse} bg-sprossa-green text-white hover:bg-sprossa-dark`
      : `${basis} ${groesse} border-[1.5px] border-sprossa-green text-sprossa-green hover:bg-sprossa-sage`;

  return (
    <Link
      href={href}
      className={stil}
      onClick={() => {
        try {
          void fetch("/api/v1/track/event", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              event: "cta_start_click",
              props: { position },
            }),
            keepalive: true,
          });
        } catch {
          /* Messung ist optional - nie die Navigation blockieren */
        }
      }}
    >
      {children}
    </Link>
  );
}