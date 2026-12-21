import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { headers } from "next/headers";
import BringImport from "../../BringImport";

/**
 * AP-08: Öffentliche, server-gerenderte Einkaufsliste für den Bring!-Import.
 *
 * Zugang nur über den vom Haushalt bewusst erzeugten Slug
 * (`POST /api/v1/grocery-lists/<id>/share` -> `/share/liste/<slug>`).
 * Der Endpunkt liefert ausschließlich Artikel + Wochenangabe, keine
 * Haushalts- oder Nutzerdaten.
 *
 * Bring! parst `schema.org/Recipe` serverseitig; die Zutaten tragen deshalb
 * eine Bring!-freundliche Form ("300 g Rinderhackfleisch").
 */

export const dynamic = "force-dynamic";

const INTERNAL_API =
  process.env.INTERNAL_API_BASE || process.env.NEXT_PUBLIC_API_URL || "http://backend:8000";

type PublicList = {
  slug: string;
  week_number?: number | null;
  is_master_list?: boolean;
  label: string;
  items: { name: string; quantity?: number | null; unit?: string | null }[];
};

async function ladeListe(slug: string): Promise<PublicList | null> {
  try {
    const r = await fetch(`${INTERNAL_API}/api/v1/public/grocery-lists/${slug}`, {
      headers: { Accept: "application/json" },
    });
    if (!r.ok) return null;
    return (await r.json()) as PublicList;
  } catch {
    return null;
  }
}

function mengeText(q?: number | null, unit?: string | null): string {
  const zahl = q != null ? `${q}` : "";
  const einheit = unit ? ` ${unit}` : "";
  return `${zahl}${einheit}`.trim();
}

export async function generateMetadata({ params }: { params: Promise<{ slug: string }> }): Promise<Metadata> {
  const { slug } = await params;
  const liste = await ladeListe(slug);
  return {
    title: liste ? `${liste.label} – Sprossa` : "Einkaufsliste – Sprossa",
    robots: { index: false, follow: false },
  };
}

export default async function ShareListePage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  // Nonce aus der Middleware: nur so darf das Bring!-Script unter
  // 'strict-dynamic' überhaupt laden.
  const h = await headers();
  const nonce = h.get("x-nonce") ?? undefined;
  const host = h.get("host") ?? "sprossa.de";
  const proto = h.get("x-forwarded-proto") ?? (host.startsWith("localhost") || host.startsWith("192.168.") ? "http" : "https");
  const shareUrl = `${proto}://${host}/share/liste/${slug}`;
  const liste = await ladeListe(slug);

  if (!liste) {
    notFound();
  }

  // Bring! liest die Zutaten aus `recipeIngredient`. Eine Einkaufsliste ist
  // formal kein Rezept – für den Import zählt allein die Zutatenliste, deshalb
  // wird sie als „Rezept" mit neutralem Namen ausgeliefert.
  const zutaten = liste.items.map((i) => `${mengeText(i.quantity, i.unit)} ${i.name}`.replace(/\s+/g, " ").trim());
  const jsonLd = {
    "@context": "https://schema.org",
    "@type": "Recipe",
    name: `${liste.label} (Sprossa)`,
    description: "Einkaufsliste aus dem Sprossa-Monatsplan",
    author: { "@type": "Organization", name: "Sprossa" },
    recipeYield: "1 Einkauf",
    recipeIngredient: zutaten,
  };

  return (
    <main className="mx-auto max-w-2xl p-6 pb-16">
      {/* Bring!-Import-Widget: parst diese Seite (JSON-LD + Liste unten). */}
      <script async src="//platform.getbring.com/widgets/import.js" nonce={nonce}></script>
      <script type="application/ld+json">{JSON.stringify(jsonLd)}</script>

      <h1 className="font-display text-3xl font-bold text-sprossa-ink">{liste.label}</h1>
      <p className="mt-1 text-sm text-sprossa-muted">
        {liste.items.length} Artikel · geteilt aus Sprossa
      </p>

      <ul className="mt-4 space-y-1">
        {liste.items.map((i, idx) => (
          <li key={`${i.name}-${idx}`} className="text-sprossa-ink">
            <span className="font-semibold">{mengeText(i.quantity, i.unit)}</span> {i.name}
          </li>
        ))}
      </ul>

      <section className="mt-8 rounded-xl border border-sprossa-ink/10 bg-sprossa-sage/30 p-4">
        <h2 className="font-display text-lg font-bold text-sprossa-ink">In Bring! übernehmen</h2>
        <p className="mt-1 text-sm text-sprossa-muted-strong">
          Der Button übergibt die Liste an die Bring!-App. Auf dem Handy öffnet sich die App,
          am Rechner die Bring!-Webseite (dort ist eine Anmeldung nötig). Ist Bring! nicht
          installiert, führt der Button zur Installation.
        </p>
        <BringImport url={shareUrl} baseQuantity={4} />
        <p className="mt-2 text-xs text-sprossa-muted">
          Tipp: Diese Seite bleibt gültig – ihr könnt den Link auch später noch öffnen.
        </p>
      </section>

      <p className="mt-6 text-sm text-sprossa-muted">
        Nur diese freigegebenen Artikel sind sichtbar – keine Konten, Pläne oder Haushaltsdaten.
        Der Haushalt kann die Freigabe jederzeit entfernen.
      </p>
    </main>
  );
}
