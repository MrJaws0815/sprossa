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
    // Design-Tokens, nicht Naeherungswerte - sonst gibt es beim Start aus dem
    // Homescreen einen sichtbaren Farbwechsel.
    background_color: "#FAF6EF",
    theme_color: "#3A7D44",
    lang: "de",
    orientation: "portrait",
    icons: [
      {
        src: "/favicon.svg",
        sizes: "any",
        type: "image/svg+xml",
        purpose: "any",
      },
      // Android verlangt fuer die Installation zusaetzlich Rastergroessen -
      // ohne sie bietet Chrome "Zum Startbildschirm" nicht verlaesslich an.
      { src: "/icon-192.png", sizes: "192x192", type: "image/png", purpose: "maskable" },
      { src: "/icon-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
    shortcuts: [
      { name: "Heute kochen", url: "/dashboard" },
      { name: "Einkaufsliste", url: "/dashboard/grocery" },
      { name: "Rezepte", url: "/dashboard/recipes" },
    ],
  };
}