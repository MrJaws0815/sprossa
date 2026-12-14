/**
 * D-02: Einheitliche Inhaltsbreite.
 *
 * Die App-Seiten liefen randlos ueber die volle Fensterbreite (bis 2560 px),
 * waehrend der Header zentriert war. Auf dem Desktop lagen dadurch riesige
 * Leerflaechen zwischen Tagesname und Gericht. Hier wird die Breite einmal
 * zentral begrenzt, statt in jeder Seite.
 *
 * SPR-015: Auf dem Desktop traegt jetzt eine Top-Nav die fuenf App-Ziele
 * (Handy: unveraendert die TabBar unten). Die frueheren „← Dashboard"-Links
 * auf jeder Seite entfallen damit.
 */
import type { Metadata } from "next";
import AuthGuard from "../../components/AuthGuard";
import TabBar from "./TabBar";
import TopNav from "./TopNav";

/** SPR-029: eigener Seitentitel für das Dashboard. */
export const metadata: Metadata = {
  title: { absolute: "Dashboard – Sprossa" },
};

export default function DashboardLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <div className="mx-auto w-full max-w-[960px] px-4">
      {/* Ohne gueltige Sitzung zur Anmeldung statt leere Seite (Handy-Befund) */}
      <AuthGuard>
        {/* SPR-015: persistente Navigation – Desktop oben, Handy unten */}
        <TopNav />
        {/* Platz fuer die feste Tab-Leiste auf dem Handy */}
        <div className="pb-20 sm:pb-0">{children}</div>
      </AuthGuard>
      <TabBar />
    </div>
  );
}
