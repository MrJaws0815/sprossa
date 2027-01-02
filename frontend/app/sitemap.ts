import type { MetadataRoute } from "next";

/**
 * SPR-030: eine einzige Schreibweise für öffentliche URLs.
 *
 * Vorher lag die Sitemap als Handdatei unter `public/sitemap.xml` und listete
 * nur vier Routen mit Trailing Slash (`/impressum/`) – die App selbst
 * arbeitet aber ohne Trailing Slash (`trailingSlash` ist nicht gesetzt, also
 * `false`). Jeder Treffer aus der Sitemap lief damit über eine 308-Weiterleitung
 * auf die kanonische URL. Zusätzlich fehlten `/feedback`, `/bildnachweis` und
 * `/features`.
 *
 * Diese Route erzeugt die Sitemap jetzt aus einer Liste, damit Sitemap,
 * Canonical-Tags und interne Links dieselbe Schreibweise benutzen: ohne
 * Trailing Slash. `public/sitemap.xml` wurde entfernt, sonst hätte die
 * statische Datei diese Route verdeckt.
 */
const SITE_URL = "https://sprossa.de";

type PublicRoute = {
  path: string;
  changeFrequency: MetadataRoute.Sitemap[number]["changeFrequency"];
  priority: number;
  lastModified?: string;
};

/** Alle indexierbaren Seiten (alles, was robots.txt nicht aussperrt). */
const PUBLIC_ROUTES: PublicRoute[] = [
  { path: "/", changeFrequency: "weekly", priority: 1.0, lastModified: "2026-12-29" },
  { path: "/features", changeFrequency: "monthly", priority: 0.6 },
  { path: "/feedback", changeFrequency: "weekly", priority: 0.5 },
  { path: "/neuigkeiten", changeFrequency: "weekly", priority: 0.4 },
  { path: "/ratgeber", changeFrequency: "monthly", priority: 0.6 },
  {
    path: "/ratgeber/essensplan-familie",
    changeFrequency: "monthly",
    priority: 0.7,
    lastModified: "2026-12-20",
  },
  {
    // LP-25: Januar-Artikel, passt zur Saison (Vorsätze, Budget nach den Feiertagen).
    path: "/ratgeber/essensplan-januar",
    changeFrequency: "monthly",
    priority: 0.6,
  },
  {
    path: "/ratgeber/essensplaner-vergleich",
    changeFrequency: "monthly",
    priority: 0.7,
    lastModified: "2026-12-20",
  },
  { path: "/impressum", changeFrequency: "yearly", priority: 0.2, lastModified: "2026-11-01" },
  { path: "/datenschutz", changeFrequency: "yearly", priority: 0.2, lastModified: "2026-11-01" },
  { path: "/agb", changeFrequency: "yearly", priority: 0.2, lastModified: "2026-11-01" },
  { path: "/bildnachweis", changeFrequency: "yearly", priority: 0.2, lastModified: "2026-11-01" },
];

export default function sitemap(): MetadataRoute.Sitemap {
  return PUBLIC_ROUTES.map((route) => {
    const url = `${SITE_URL}${route.path}`;
    return {
      url,
      changeFrequency: route.changeFrequency,
      priority: route.priority,
      ...(route.lastModified ? { lastModified: route.lastModified } : {}),
    };
  });
}
