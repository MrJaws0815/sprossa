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
    // UX 23.12.: Die Plan-Zeile enthielt sieben Elemente und brach bei 960 px
    // um (Restetage 96 px statt 44 px hoch), obwohl auf einem 2061-px-Monitor
    // ~1100 px ungenutzt blieben. Ab lg waechst die Inhaltsbreite gestuft mit;
    // gemessen bricht bei 1334 px Zeilenbreite keine Zeile mehr um.
    <div className="mx-auto w-full max-w-[960px] px-4 lg:max-w-[1120px] xl:max-w-[1240px]">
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
