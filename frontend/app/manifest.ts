import type { MetadataRoute } from "next";

/**
 * T-08: Web-Manifest für die App.
 *
 * Die Landingpage hatte bereits eines, die App-Seiten lieferten 404. Ohne
 * Manifest lässt sich Sprossa auf dem Handy nicht zum Startbildschirm
 * hinzufügen - für eine Einkaufsliste, die im Laden benutzt wird, ist das
 * der wichtigste Installationsweg.
 */
export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "Sprossa – Monatspläne für Familien",
    short_name: "Sprossa",
    description:
      "Monatliche Ernährungspläne mit Rezepten und Einkaufslisten – einmal geplant, ein Monat versorgt.",
    start_url: "/dashboard",
    scope: "/",
    display: "standalone",
    background_color: "#FBFAF6",
    theme_color: "#3F6B4A",
    lang: "de",
    orientation: "portrait",
    icons: [
      {
        src: "/favicon.svg",
        sizes: "any",
        type: "image/svg+xml",
        purpose: "any",
      },
    ],
    shortcuts: [
      { name: "Heute kochen", url: "/dashboard" },
      { name: "Einkaufsliste", url: "/dashboard/grocery" },
      { name: "Rezepte", url: "/dashboard/recipes" },
    ],
  };
}