"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import SprossMark from "./SprossMark";
import CtaStart from "./CtaStart";
import { authHeaders, getApiBase } from "./lib/auth";

/**
 * Sprossa – Globaler Header (erscheint auf allen Seiten via Layout).
 * Marke "Sprossa" als Link zurück zur Startseite (/).
 *
 * Kontextabhängiger rechter Link:
 *  - im App-Bereich (/dashboard, /onboarding …) → "Zum Dashboard" bzw. "Zum Plan"
 *  - auf der Landingpage → "Early Access" (springt zur Mail-Eingabe, id "early-access")
 *  - überall sonst: eingeloggt "Zum Dashboard", sonst "Anmelden" + "Starten"
 *
 * SPR-013 (E2E 14.12.2026): Auf /, /feedback und der 404-Seite zeigte der
 * Header eingeloggten Nutzern weiter "Anmelden / Starten" – der Header wusste
 * nichts von der Sitzung. Er fragt jetzt GET /auth/me (httpOnly-Cookie) ab.
 * Solange die Antwort aussteht, rendert die Stelle bewusst NICHTS: sonst
 * blitzt "Anmelden" für einen Sekundenbruchteil auch für eingeloggte Nutzer auf.
 */
export default function SprossaHeader() {
  const pathname = usePathname() ?? "/";
  const inApp = pathname.startsWith("/dashboard") || pathname.startsWith("/onboarding");
  // null = noch unbekannt, true = Sitzung vorhanden, false = Gast
  const [eingeloggt, setEingeloggt] = useState<boolean | null>(null);

  useEffect(() => {
    let abgebrochen = false;
    setEingeloggt(null);
    fetch(`${getApiBase()}/auth/me`, {
      headers: authHeaders(),
      cache: "no-store",
      credentials: "include",
    })
      .then((r) => {
        if (!abgebrochen) setEingeloggt(r.ok);
      })
      .catch(() => {
        if (!abgebrochen) setEingeloggt(false);
      });
    return () => {
      abgebrochen = true;
    };
  }, [pathname]);

  return (
    <header className="sticky top-0 z-30 border-b border-sprossa-ink/10 bg-sprossa-cream">
      {/* Gleiche Breite wie der Inhalt (1240 px): Logo, Ueberschriften und
          Fuss stehen auf einer Linie (Review Runde 2). */}
      <div className="mx-auto flex h-[72px] max-w-[1240px] items-center gap-6 px-6">
          {/* Marke → zurück zur Startseite */}
          <Link
            href="/"
            className="flex items-center gap-[10px] font-bold text-[22px] tracking-tight text-sprossa-ink no-underline"
          >
            <span className="grid size-[34px] place-items-center rounded-[10px] bg-sprossa-green">
              <SprossMark size={20} />
            </span>
            Sprossa
          </Link>

          {/* LP-25: Die Kopfzeile zeigt den Weg durch die Seite, nicht das
              Kleingedruckte. Wunschliste steht im Fuss. */}
          <nav className="ml-auto flex items-center gap-6" aria-label="Hauptmenü">
            <Link
              href="/#probieren"
              className="hidden text-[16px] font-bold text-sprossa-ink no-underline hover:underline sm:inline"
            >
              Ausprobieren
            </Link>
            <Link
              href="/#story"
              className="hidden text-[16px] font-bold text-sprossa-ink no-underline hover:underline sm:inline"
            >
              So funktioniert’s
            </Link>
            <Link
              href="/#fragen"
              className="hidden text-[16px] font-bold text-sprossa-ink no-underline hover:underline sm:inline"
            >
              Fragen
            </Link>
            {eingeloggt === null ? (
              // Sitzung wird geprüft – nichts anzeigen statt "Anmelden" blitzen zu lassen.
              <span className="inline-block h-11 w-24" aria-hidden="true" />
            ) : inApp || eingeloggt ? (
              <Link
                href="/dashboard"
                className="inline-flex min-h-11 items-center font-bold text-[16px] text-sprossa-green no-underline"
              >
                Zum Dashboard
              </Link>
            ) : (
              <>
                <Link
                  href="/login"
                  className="hidden text-[16px] font-bold text-sprossa-ink no-underline hover:text-sprossa-green sm:inline"
                >
                  Anmelden
                </Link>
                <CtaStart position="header" kompakt>
                  Starten
                </CtaStart>
              </>
            )}
          </nav>
      </div>
    </header>
  );
}
