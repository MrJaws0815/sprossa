/**
 * D-02: Einheitliche Inhaltsbreite.
 *
 * Die App-Seiten liefen randlos ueber die volle Fensterbreite (bis 2560 px),
 * waehrend der Header zentriert war. Auf dem Desktop lagen dadurch riesige
 * Leerflaechen zwischen Tagesname und Gericht. Hier wird die Breite einmal
 * zentral begrenzt, statt in jeder Seite.
 */
export default function DashboardLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <div className="mx-auto w-full max-w-[960px] px-4">
      {children}
    </div>
  );
}
