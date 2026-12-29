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
    <header className="border-b border-sprossa-ink/10 bg-sprossa-cream">
      <div className="mx-auto max-w-[1080px] px-4 sm:px-6">
        <nav className="flex items-center justify-between py-[18px]">
          {/* Marke → zurück zur Startseite */}
          <Link
            href="/"
            className="flex items-center gap-[10px] font-bold text-xl tracking-tight text-sprossa-ink no-underline"
          >
            <span className="grid size-[34px] place-items-center rounded-[10px] bg-sprossa-green">
              <SprossMark size={20} />
            </span>
            Sprossa
            {/* Kein Beta-Tag mehr: Die Seite soll das Produkt zeigen, nicht
                den Entwicklungsstand. Wer neu ist, soll sehen, was Sprossa
                schon kann. */}
            <span className="ml-[6px] hidden text-sm font-normal text-sprossa-muted sm:inline">
              · einmal geplant, ein Monat versorgt
            </span>
          </Link>

          <div className="flex items-center gap-3">
            {/* LP-02: Auf 390 px bleibt nur Logo + Primaer-Button - sonst
                laeuft der Header 2 px ueber und die Seite scrollt waagerecht.
                Der Weg fuer Rueckmeldungen ist ueberall die Wunschliste -
                das fruehere Feedback-Formular gibt es nicht mehr. */}
            <Link
              href="/feedback"
              className="hidden font-bold text-sm text-sprossa-ink no-underline hover:text-sprossa-green sm:inline"
            >
              Wunschliste
            </Link>
            {eingeloggt === null ? (
              // Sitzung wird geprüft – nichts anzeigen statt "Anmelden" blitzen zu lassen.
              <span className="inline-block h-11 w-24" aria-hidden="true" />
            ) : inApp || eingeloggt ? (
              <Link
                href="/dashboard"
                className="inline-flex min-h-11 items-center font-bold text-sm text-sprossa-green no-underline"
              >
                Zum Dashboard
              </Link>
            ) : (
              <>
                <Link
                  href="/login"
                  className="hidden font-bold text-sm text-sprossa-ink no-underline hover:text-sprossa-green sm:inline"
                >
                  Anmelden
                </Link>
                <CtaStart position="header" kompakt>
                  Starten
                </CtaStart>
              </>
            )}
          </div>
        </nav>
      </div>
    </header>
  );
}
