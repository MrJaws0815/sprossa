/**
 * D-02: Einheitliche Inhaltsbreite.
 *
 * Die App-Seiten liefen randlos ueber die volle Fensterbreite (bis 2560 px),
 * waehrend der Header zentriert war. Auf dem Desktop lagen dadurch riesige
 * Leerflaechen zwischen Tagesname und Gericht. Hier wird die Breite einmal
 * zentral begrenzt, statt in jeder Seite.
 */
import TabBar from "./TabBar";

export default function DashboardLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <div className="mx-auto w-full max-w-[960px] px-4">
      {/* Platz fuer die feste Tab-Leiste auf dem Handy */}
      <div className="pb-20 sm:pb-0">{children}</div>
      <TabBar />
    </div>
  );
}
