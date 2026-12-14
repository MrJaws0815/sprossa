import type { Metadata } from "next";
import Link from "next/link";
import { cookies } from "next/headers";
import SprossMark from "./SprossMark";

/** SPR-029: eigener Titel für 404 (greift, wenn Next metadata hier zulässt). */
export const metadata: Metadata = {
  title: { absolute: "Seite nicht gefunden – Sprossa" },
  robots: { index: false, follow: false },
};

/**
 * S-11: Echte 404-Seite für unbekannte Routen und `notFound()`-Aufrufe.
 * Next.js antwortet hier mit HTTP 404 (kein Soft-404 mit Status 200).
 *
 * SPR-013: Auch hier stand "Anmelden" im Call-to-Action, obwohl eine Sitzung
 * bestand. Das httpOnly-Cookie ist serverseitig lesbar – daran entscheidet
 * sich, ob "Anmelden" oder "Zum Dashboard" erscheint.
 * SPR-029: Eigener Seitentitel statt des globalen.
 */
export default async function NotFound() {
  const eingeloggt = Boolean((await cookies()).get("sprossa_token")?.value);

  return (
    <main className="mx-auto flex min-h-[70vh] max-w-[640px] flex-col items-center justify-center px-6 py-16 text-center">
      <SprossMark size={64} color="#3A7D44" />
      <p className="mt-6 font-display text-5xl font-bold text-sprossa-green">404</p>
      <h1 className="mt-2 font-display text-2xl font-semibold text-sprossa-ink">
        Diese Seite ist noch nicht gesprossen
      </h1>
      <p className="mt-3 text-sprossa-muted-strong">
        Die Adresse gibt es nicht (mehr). Vielleicht hat sich ein Tippfehler
        eingeschlichen — oder der Link stammt aus einer alten Version.
      </p>
      <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
        <Link
          href="/"
          className="rounded-xl bg-sprossa-green px-5 py-2.5 font-bold text-white hover:opacity-90"
        >
          Zur Startseite
        </Link>
        {eingeloggt ? (
          <Link
            href="/dashboard"
            className="rounded-xl border border-sprossa-green px-5 py-2.5 font-bold text-sprossa-green hover:bg-sprossa-sage"
          >
            Zum Dashboard
          </Link>
        ) : (
          <Link
            href="/login"
            className="rounded-xl border border-sprossa-green px-5 py-2.5 font-bold text-sprossa-green hover:bg-sprossa-sage"
          >
            Anmelden
          </Link>
        )}
      </div>
      <p className="mt-10 text-sm text-sprossa-muted">
        Etwas kaputt? Schreib uns:{" "}
        <a href="mailto:hallo@sprossa.de" className="font-semibold underline">
          hallo@sprossa.de
        </a>
      </p>
    </main>
  );
}
