import type { Metadata } from "next";

/**
 * SPR-029: eigener Seitentitel je Route.
 *
 * Vorher erbten alle Seiten denselben <title> aus dem Root-Layout – im
 * Browser-Verlauf, in Tabs und in Suchtreffern stand überall
 * "Sprossa – Familien-Essensplaner: Monatsplan & Einkaufsliste".
 *
 * SPR-030: Canonical je Seite. Vorher erbt jede Unterseite `canonical: "/"`
 * aus dem Root-Layout und meldete sich damit selbst als Startseite.
 * Schreibweise ohne Trailing Slash – identisch mit Sitemap und internen Links.
 */
export const metadata: Metadata = {
  title: { absolute: "Bildnachweis – Sprossa" },
  alternates: { canonical: "/bildnachweis" },
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
