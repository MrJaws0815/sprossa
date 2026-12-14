"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { APP_ZIELE, istAktiv } from "../../lib/app-nav";

/**
 * SPR-015: persistente Top-Navigation für den Desktop.
 *
 * Vorher hatte der eingeloggte Bereich auf Desktop keine Navigation – nur
 * „Wunschliste" und „Zum Dashboard" im Header plus einen eigenen
 * „← Dashboard"-Link je Seite. Die TabBar gab es nur unter `sm` (Handy).
 * Jetzt tragen beide Geräteklassen dieselben fünf Ziele; der aktive Zustand
 * ist grün hinterlegt und per `aria-current="page"` markiert.
 */
export default function TopNav() {
  const pfad = usePathname() || "";

  return (
    <nav
      aria-label="Hauptnavigation"
      className="hidden border-b border-sprossa-ink/10 sm:block"
    >
      <ul className="-mb-px flex flex-wrap gap-1">
        {APP_ZIELE.map(({ href, label, Icon }) => {
          const aktiv = istAktiv(href, pfad);
          return (
            <li key={href}>
              <Link
                href={href}
                aria-current={aktiv ? "page" : undefined}
                className={`inline-flex min-h-[44px] items-center gap-2 border-b-2 px-3 text-sm font-bold transition-colors ${
                  aktiv
                    ? "border-sprossa-green text-sprossa-green"
                    : "border-transparent text-sprossa-muted hover:text-sprossa-ink"
                }`}
              >
                <Icon className="size-4" aria-hidden="true" />
                {label}
                {aktiv && <span aria-hidden="true">✓</span>}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
