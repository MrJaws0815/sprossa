import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { headers } from "next/headers";
import BringImport from "../../BringImport";

/**
 * AP-08: Öffentliche, server-gerenderte Rezeptseite für den Bring!-Import.
 *
 * Warum eine eigene Seite: Der Bring!-Parser holt die Seite serverseitig ohne
 * Session-Cookie. `/dashboard/recipes/<id>` lädt seine Daten per JS – dort
 * injiziertes Markup sieht der Parser nie. Hier steht deshalb alles im
 * ersten HTML: `schema.org/Recipe` als JSON-LD, eine lesbare Zutatenliste
 * und der offizielle Bring!-Import-Widget-Anker.
 *
 * Datenquelle: `/api/v1/public/recipes/<id>` (ohne Auth, nur Katalogdaten).
 */

export const dynamic = "force-dynamic";

const INTERNAL_API =
  process.env.INTERNAL_API_BASE || process.env.NEXT_PUBLIC_API_URL || "http://backend:8000";

type PublicRecipe = {
  id: string;
  title: string;
  description?: string | null;
  image_url?: string | null;
  servings: number;
  base_servings: number;
  prep_time_minutes?: number | null;
  cook_time_minutes?: number | null;
  difficulty?: string | null;
  tags?: string[];
  ingredients: { name: string; quantity?: number | null; unit?: string | null; is_optional?: boolean }[];
};

async function ladeRezept(rid: string): Promise<PublicRecipe | null> {
  try {
    const r = await fetch(`${INTERNAL_API}/api/v1/public/recipes/${rid}`, {
      headers: { Accept: "application/json" },
    });
    if (!r.ok) return null;
    return (await r.json()) as PublicRecipe;
  } catch {
    return null;
  }
}

/** Zutat als eine Zeile, wie sie in der Einkaufsliste landet ("600 g Hähnchenbrustfilets"). */
function zutatZeile(z: PublicRecipe["ingredients"][number]): string {
  const menge = z.quantity != null ? `${z.quantity}` : "";
  const einheit = z.unit ? ` ${z.unit}` : "";
  return `${menge}${einheit} ${z.name}`.replace(/\s+/g, " ").trim();
}

function isoDauer(minuten: number | null | undefined): string | null {
  if (!minuten || minuten <= 0) return null;
  return `PT${Math.round(minuten)}M`;
}

export async function generateMetadata({ params }: { params: Promise<{ rid: string }> }): Promise<Metadata> {
  const { rid } = await params;
  const rezept = await ladeRezept(rid);
  return {
    title: rezept ? `${rezept.title} – Sprossa` : "Rezept – Sprossa",
    robots: { index: false, follow: true }, // Dublette zur App-Seite, kein SEO-Wettbewerb
  };
}

export default async function ShareRezeptPage({ params }: { params: Promise<{ rid: string }> }) {
  const { rid } = await params;
  // Nonce aus der Middleware für das Bring!-Widget (strict-dynamic).
  const h = await headers();
  const nonce = h.get("x-nonce") ?? undefined;
  const host = h.get("host") ?? "sprossa.de";
  const proto = h.get("x-forwarded-proto") ?? (host.startsWith("localhost") || host.startsWith("192.168.") ? "http" : "https");
  const shareUrl = `${proto}://${host}/share/rezept/${rid}`;
  const rezept = await ladeRezept(rid);

  if (!rezept) {
    notFound();
  }

  const zutaten = rezept.ingredients.map(zutatZeile);
  const jsonLd = {
    "@context": "https://schema.org",
    "@type": "Recipe",
    name: rezept.title,
    description: rezept.description || undefined,
    image: rezept.image_url || undefined,
    author: { "@type": "Organization", name: "Sprossa" },
    recipeCategory: rezept.tags?.[0] || undefined,
    recipeYield: `${rezept.servings} Portionen`,
    prepTime: isoDauer(rezept.prep_time_minutes) || undefined,
    cookTime: isoDauer(rezept.cook_time_minutes) || undefined,
    recipeIngredient: zutaten,
  };

  return (
    <main className="mx-auto max-w-2xl p-6 pb-16">
      {/* Bring!-Import-Widget: liest die Seite (JSON-LD + Zutatenliste unten).
          data-bring-base-quantity = Basisportionen, damit Bring! die Mengen
          korrekt umrechnen kann. */}
      <script async src="//platform.getbring.com/widgets/import.js" nonce={nonce}></script>
      <script type="application/ld+json">{JSON.stringify(jsonLd)}</script>

      <h1 className="font-display text-3xl font-bold text-sprossa-ink">{rezept.title}</h1>
      <p className="mt-1 text-sm text-sprossa-muted">
        {rezept.servings} Portionen
        {rezept.prep_time_minutes ? ` · ${rezept.prep_time_minutes} Min Vorbereitung` : ""}
        {rezept.cook_time_minutes ? ` · ${rezept.cook_time_minutes} Min Kochzeit` : ""}
      </p>

      {rezept.image_url && (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={rezept.image_url} alt={rezept.title} className="mt-4 w-full rounded-xl" />
      )}

      <h2 className="mt-6 font-display text-xl font-bold text-sprossa-ink">Zutaten</h2>
      <ul className="mt-2 space-y-1">
        {zutaten.map((z, i) => (
          <li key={`${z}-${i}`} className="text-sprossa-ink">{z}</li>
        ))}
      </ul>

      <section className="mt-8 rounded-xl border border-sprossa-ink/10 bg-sprossa-sage/30 p-4">
        <h2 className="font-display text-lg font-bold text-sprossa-ink">In Bring! übernehmen</h2>
        <p className="mt-1 text-sm text-sprossa-muted-strong">
          Der Button übergibt das Rezept mit den passenden Mengen an die Bring!-App. Am Rechner
          öffnet sich die Bring!-Webseite (Anmeldung nötig), auf dem Handy die App.
        </p>
        <BringImport url={shareUrl} baseQuantity={rezept.base_servings} />
      </section>

      <p className="mt-6 text-sm text-sprossa-muted">
        Diese Seite ist für den Import in die Bring!-Einkaufsliste gedacht. Alle Rezepte und der
        Monatsplan liegen in der <Link href="/" className="underline">Sprossa-App</Link>.
      </p>
    </main>
  );
}
