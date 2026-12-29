import type { Metadata } from "next";
import "./globals.css";
import SprossaHeader from "./Header";
import Tracker from "./Tracker";
import ServiceWorker from "./ServiceWorker";
import EinkaufErinnerung from "./EinkaufErinnerung";

const SITE_URL = "https://sprossa.de";
// LP-09: Titel und Beschreibung nennen den Nutzen - vorher fehlten beide im
// Snippet. Ohne Beta-Hinweis: das Snippet soll das Produkt verkaufen, nicht
// den Entwicklungsstand erklären.
const DESCRIPTION =
  "Familien-Essensplaner für den ganzen Monat: Abendessen für jeden Tag, 512 Rezepte mit Kinder-Tipps, Nährwerte je Portion und eine Einkaufsliste, sortiert nach eurem Supermarkt. In rund 3 Minuten eingerichtet.";

export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL),
  title: {
    default: "Sprossa – Familien-Essensplaner: Monatsplan & Einkaufsliste",
    template: "%s · Sprossa",
  },
  description: DESCRIPTION,
  applicationName: "Sprossa",
  alternates: {
    // SPR-030: Startseite. Next normalisiert die Wurzel zu "https://sprossa.de"
    // (ohne Slash) – identisch zur <loc> in sitemap.ts, da der leere Pfad
    // per RFC 3986 äquivalent zu "/" ist.
    canonical: "/",
  },
  robots: {
    index: true,
    follow: true,
  },
  openGraph: {
    type: "website",
    locale: "de_DE",
    url: SITE_URL,
    siteName: "Sprossa",
    title: "Einmal geplant, ein Monat versorgt – Sprossa",
    description: DESCRIPTION,
    images: [
      {
        url: "/og-image.png",
        width: 1200,
        height: 630,
        alt: "Sprossa – Monatsplan für Familien mit Rezepten und Einkaufsliste",
      },
    ],
  },
  twitter: {
    card: "summary_large_image",
    title: "Einmal geplant, ein Monat versorgt – Sprossa",
    description: DESCRIPTION,
    images: ["/og-image.png"],
  },
  icons: {
    icon: "/favicon.svg",
    // iOS wertet Manifest-Icons nicht aus
    apple: "/icon-192.png",
  },
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="de">
      <head>
        {/* Schriften liegen lokal in /public/fonts (kein Google-Request
            zur Laufzeit – die IP der Nutzer geht nicht an Google). */}
        <link
          rel="preload"
          href="/fonts/fraunces-600-normal-latin.woff2"
          as="font"
          type="font/woff2"
          crossOrigin=""
        />
        <link
          rel="preload"
          href="/fonts/nunito-400-normal-latin.woff2"
          as="font"
          type="font/woff2"
          crossOrigin=""
        />
      </head>
      <body className="antialiased bg-sprossa-cream text-sprossa-ink">
        <ServiceWorker />
        <EinkaufErinnerung />
        <Tracker />
        <SprossaHeader />
        {children}
      </body>
    </html>
  );
}
