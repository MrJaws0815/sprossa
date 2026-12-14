import type { Metadata } from "next";

/**
 * SPR-029: eigener Seitentitel je Route.
 *
 * Vorher erbten alle Seiten denselben <title> aus dem Root-Layout – im
 * Browser-Verlauf, in Tabs und in Suchtreffern stand überall
 * "Sprossa – Familien-Essensplaner: Monatsplan & Einkaufsliste".
 */
export const metadata: Metadata = {
  title: { absolute: "Passwort zurücksetzen – Sprossa" },
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
