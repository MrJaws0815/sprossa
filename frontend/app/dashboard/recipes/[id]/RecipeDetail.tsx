"use client";
import { useEffect, useState } from "react";
import { ThumbsDown, ThumbsUp } from "lucide-react";
import CookMode from "./CookMode";
import SprossMark from "../../../SprossMark";
import Seitentitel from "../../../Seitentitel";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";
import { authHeaders, getApiBase } from "../../../lib/auth";
import { formatQuantity, scaleInstructions } from "../../../lib/format";
import { formatNumber } from "../../../lib/numbers";
import { LEGACY_ALLERGEN_SLUGS, tagAnzeige } from "../../../../lib/recipe-tags";
import { CalendarDays, UtensilsCrossed } from "lucide-react";

const TRIVIAL_TIPS = [
  "mit kindern zusammen kochen.",
  "kinder können helfen.",
  "gemeinsam genießen.",
  "gemeinsam kochen.",
  "kinder können mithelfen.",
];

/**
 * Zerlegt `instructions` robust in einzelne Schritte:
 * - nummeriert ("1. … 2. …", auch ohne Zeilenumbrüche)
 * - durch Leerzeilen getrennt
 * - durch einfache Zeilenumbrüche getrennt
 * - sonst ein einzelner Schritt
 */
function parseInstructions(raw: string | null | undefined): string[] {
  const text = (raw || "").trim();
  if (!text) return [];

  // Nummerierte Variante: mindestens zwei "1." / "2)" / "3." Marker
  const numbered = text
    .split(/(?:^|\s)\d{1,2}[.)]\s+/)
    .map((s) => s.trim())
    .filter((s) => s.length > 0);
  if (numbered.length >= 2) return numbered;

  if (/\n\s*\n/.test(text)) {
    // REZ-002: Der Wizard verspricht „ein Schritt pro Zeile". Vorher wurde
    // zuerst an Leerzeilen getrennt — dadurch wurden zwei Zeilen ohne
    // Leerzeile dazwischen zu EINEM Schritt zusammengelegt.
    const zeilen = text.split(/\n+/).map((s) => s.trim()).filter(Boolean);
    if (zeilen.length > 1) return zeilen;
    return text.split(/\n\s*\n/).map((s) => s.trim()).filter(Boolean);
  }

  const lines = text.split(/\n+/).map((s) => s.trim()).filter(Boolean);
  if (lines.length > 1) return lines;

  // Einzelner nummerierter Schritt: Nummer entfernen, damit sie nicht doppelt erscheint
  const single = text.replace(/^\s*\d{1,2}[.)]\s+/, "").trim();
  return [single || text];
}

/** Zahl mit deutschem Komma über Intl (SPR-016) – „3,7" statt „3.7". */
function formatNumberLocal(value: unknown): string {
  const n = Number(value);
  if (!Number.isFinite(n)) return String(value ?? "");
  return formatNumber(n, 0, 2);
}

const catLabels: Record<string, string> = {
  vegetables: "🥦 Gemüse", fruit: "🍎 Obst", meat: "🥩 Fleisch/Fisch", dairy: "🥛 Milchprodukte",
  grains: "🌾 Getreide", spices: "🧂 Gewürze", canned: "🥫 Konserven", frozen: "❄️ Tiefkühl",
  condiments: "🍯 Öle & Soßen", other: "📦 Sonstiges",
};

export default function RecipeDetailPage() {
  const params = useParams();
  const router = useRouter();
  const searchParams = useSearchParams();
  const [recipe, setRecipe] = useState<any>(null);
  // REZ-003: Fehlermeldung beim Loeschen (z. B. Rezept steht noch im Plan)
  const [loeschFehler, setLoeschFehler] = useState<string | null>(null);
  // REZ-027: Rueckfrage im App-Design statt window.confirm
  const [loeschDialog, setLoeschDialog] = useState(false);
  const [loading, setLoading] = useState(true);
  // SPR-017: Slug → Klartext aus GET /meta/vocabulary (dieselbe Quelle wie im
  // Katalog) + die Menge der Allergen-Slugs, damit sie nicht als Tag-Chips
  // erscheinen, sondern als „Enthält: …".
  const [tagVokabular, setTagVokabular] = useState<Map<string, string>>(new Map());
  const [allergenSlugs, setAllergenSlugs] = useState<Set<string>>(new Set());
  const [checked, setChecked] = useState<Set<string>>(new Set());
  // D-08: Kochmodus
  const [cookOpen, setCookOpen] = useState(false);
  // L-05: Bewertung (+1 / -1 / 0)
  const [rating, setRating] = useState(0);
  // SPR-027: Sichtbares Feedback nach der Bewertung – vorher passierte im UI
  // nichts, der Daumen färbte sich nur. `null` = noch keine Rückmeldung.
  const [ratingHinweis, setRatingHinweis] = useState<string | null>(null);
  // F4/OPT-1: Favorit direkt auf der Rezeptseite - hier entscheidet man, ob
  // ein Gericht öfter auf den Plan soll. Getrennt von der Bewertung.
  const [favorit, setFavorit] = useState(false);
  const [favoritHinweis, setFavoritHinweis] = useState<string | null>(null);
  const [favoritLaeuft, setFavoritLaeuft] = useState(false);

  async function setFavoritApi() {
    if (favoritLaeuft) return;
    const vorher = favorit;
    const neu = !vorher;
    setFavoritLaeuft(true);
    setFavorit(neu);
    setFavoritHinweis(
      neu
        ? "Als Favorit gespeichert – der Plan nimmt es jetzt bevorzugt auf (max. zweimal im Monat)."
        : "Favorit entfernt.",
    );
    try {
      const r = await fetch(`${getApiBase()}/recipes/${params.id}/favorite`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...authHeaders() },
        body: JSON.stringify({ favorite: neu }),
      });
      if (!r.ok) throw new Error("favorite");
    } catch {
      setFavorit(vorher);
      setFavoritHinweis(
        "Favorit konnte nicht gespeichert werden. Bitte noch einmal versuchen.",
      );
    } finally {
      setFavoritLaeuft(false);
    }
  }

  async function setRatingApi(wert: number) {
    const vorher = rating;
    const neu = rating === wert ? 0 : wert;
    setRating(neu);
    setRatingHinweis(
      neu === 1
        ? "Danke, wir planen es öfter ein."
        : neu === -1
          ? "Danke – wir planen es seltener ein."
          : null,
    );
    try {
      const r = await fetch(`${getApiBase()}/recipes/${params.id}/rating`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...authHeaders() },
        body: JSON.stringify({ rating: neu }),
      });
      // Ohne diese Pruefung blieb der Daumen auch bei 401/404/422/500 gesetzt
      // - die UI behauptete einen Erfolg, den es nicht gab.
      if (!r.ok) {
        setRating(vorher);
        setRatingHinweis(null);
      }
    } catch {
      setRating(vorher); // Netzfehler: zuruecknehmen
      setRatingHinweis(null);
    }
  }

  // Bug 76: Portions-Multiplier aus dem Plan-Link (?multiplier=0.925).
  // Direktaufruf aus der Rezeptliste hat keinen Parameter -> 1.0 (Basiswerte).
  const rawMultiplier = Number(searchParams.get("multiplier") ?? 1);
  const multiplier = Number.isFinite(rawMultiplier) && rawMultiplier >= 0.1 && rawMultiplier <= 20
    ? rawMultiplier
    : 1;
  const isScaled = Math.abs(multiplier - 1) > 1e-6;
  // REZ-016: Der Hinweis „Plan-Portionen" stimmt nur, wenn der Aufruf aus dem
  // Plan kam — ein manuell gesetzter ?multiplier ist keine Plan-Portion.
  const ausPlan = searchParams.get("von") === "plan";

  useEffect(() => {
    fetch(`${getApiBase()}/recipes/${params.id}?multiplier=${multiplier}`, { headers: authHeaders() })
      .then(r => r.ok ? r.json() : null)
      .then(d => { setRecipe(d); setLoading(false); })
      .catch(() => setLoading(false));

    // SPR-017: Vokabelliste (Slug → Klartext + Allergen-Slugs) parallel laden.
    // Fällt sie aus, greift der Fallback in lib/recipe-tags.ts.
    fetch(`${getApiBase()}/meta/vocabulary`, { headers: authHeaders() })
      .then((r) => (r.ok ? r.json() : null))
      .then((v) => {
        if (!v) return;
        const labels = new Map<string, string>();
        for (const t of Array.isArray(v.tags) ? v.tags : []) {
          if (t?.slug && t?.label) labels.set(t.slug, t.label);
        }
        setTagVokabular(labels);
        setAllergenSlugs(
          new Set(
            (Array.isArray(v.allergens) ? v.allergens : [])
              .map((a: any) => a?.slug)
              .filter(Boolean),
          ),
        );
      })
      .catch(() => {});

    // L-05: bestehende Bewertung laden. Nur setzen, solange der Nutzer nicht
    // selbst schon getippt hat - sonst springt die Auswahl zurueck.
    let abgebrochen = false;
    fetch(`${getApiBase()}/recipes/${params.id}/rating`, { headers: authHeaders() })
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        if (abgebrochen || !d || typeof d.rating !== "number") return;
        setRating((aktuell) => (aktuell === 0 ? d.rating : aktuell));
      })
      .catch(() => {});

    // F4: bestehenden Favoriten-Status laden.
    fetch(`${getApiBase()}/recipes/${params.id}/favorite`, { headers: authHeaders() })
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        if (abgebrochen || !d || typeof d.favorite !== "boolean") return;
        setFavorit(d.favorite);
      })
      .catch(() => {});
    return () => { abgebrochen = true; };
  }, [params.id, multiplier]);

  if (loading) return <p className="p-8 text-center text-sprossa-muted">Lade Rezept…</p>;
  // SPR-026: Ungültige Rezept-ID zeigte nur den Satz „Rezept nicht gefunden."
  // ohne Ausweg. Jetzt dasselbe Layout wie die 404-Seite mit einem klaren Weg
  // zurück in den Katalog.
  if (!recipe) {
    return (
      <section className="mx-auto flex min-h-[60vh] max-w-[640px] flex-col items-center justify-center px-2 py-16 text-center">
        <SprossMark size={56} color="#3A7D44" />
        <p className="mt-6 font-display text-5xl font-bold text-sprossa-green">404</p>
        <h1 className="mt-2 font-display text-2xl font-semibold text-sprossa-ink">
          Dieses Rezept gibt es nicht (mehr)
        </h1>
        <p className="mt-3 text-sprossa-muted-strong">
          Vielleicht wurde es aus dem Katalog genommen oder der Link ist
          unvollständig. Im Rezeptkatalog findet ihr alle Gerichte, die gerade
          planbar sind.
        </p>
        <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
          <Link
            href="/dashboard/recipes"
            className="inline-flex min-h-11 items-center rounded-xl bg-sprossa-green px-5 py-2.5 font-bold text-white hover:bg-sprossa-dark"
          >
            Zu den Rezepten
          </Link>
          <Link
            href="/dashboard"
            className="inline-flex min-h-11 items-center rounded-xl border-2 border-sprossa-green px-5 py-2.5 font-bold text-sprossa-green hover:bg-sprossa-sage"
          >
            Zum Dashboard
          </Link>
        </div>
      </section>
    );
  }

  const instructions = parseInstructions(recipe.instructions).map((step) =>
    scaleInstructions(step, multiplier),
  );
  const totalMin = (recipe.prep_time_minutes || 0) + (recipe.cook_time_minutes || 0);
  const kidTip = (recipe.kid_friendly_tip || "").trim();
  const normalizeTip = (s: string) => s.toLowerCase().replace(/[.!?]+$/, "").replace(/\s+/g, " ").trim();
  const showKidTip = kidTip.length > 15 && !TRIVIAL_TIPS.map(normalizeTip).includes(normalizeTip(kidTip));

  // SPR-049: Das Detail liefert `allergens`/`allergen_labels` direkt. Das UI
  // leitet die Liste nicht mehr aus Tags + Vokabular ab: fehlt das Feld,
  // bleibt sie leer (kein Raten). Nur die gelieferten Slugs werden bei
  // fehlenden Labels uebersetzt.
  const rohTags: string[] = Array.isArray(recipe.tags) ? recipe.tags : [];
  const istAllergenTag = (t: string) =>
    allergenSlugs.has(t) || LEGACY_ALLERGEN_SLUGS.includes(t);
  const sichtbareTags = rohTags.filter((t) => !istAllergenTag(t));
  const allergenSlugsAmRezept: string[] = Array.isArray(recipe.allergens)
    ? recipe.allergens
    : [];
  const allergenLabels: string[] =
    Array.isArray(recipe.allergen_labels) &&
    recipe.allergen_labels.length === allergenSlugsAmRezept.length
      ? recipe.allergen_labels
      : allergenSlugsAmRezept.map((s: string) => tagAnzeige(s, tagVokabular));

  return (
    <section className="mx-auto max-w-[820px] py-8">
      {/* SPR-029: eigener Seitentitel – „{Rezeptname} – Sprossa" */}
      <Seitentitel titel={`${recipe.title} – Sprossa`} />
      <div className="mb-4"><Link href="/dashboard/recipes" className="text-sprossa-green text-sm hover:underline">← Alle Rezepte</Link></div>

      {recipe.image_url && (
        // REZ-005: fehlt die Datei (404), bleibt ein Platzhalter statt eines
        // kaputten Bild-Icons.
        <img
          src={recipe.image_url as string}
          alt={recipe.title}
          className="mb-6 h-64 w-full rounded-2xl bg-sprossa-sage object-cover"
          onError={(e) => {
            const el = e.currentTarget as HTMLImageElement;
            el.style.display = "none";
            el.insertAdjacentHTML(
              "afterend",
              `<div class="mb-6 flex h-40 w-full items-center justify-center rounded-2xl bg-sprossa-sage text-sm font-semibold text-sprossa-muted">Bild nicht verfügbar</div>`,
            );
          }}
        />
      )}

      {/* Header */}
      <div className="mb-6">
        <div className="flex flex-wrap items-center gap-3 mb-2">
          <h1 className="font-display text-3xl font-bold text-sprossa-ink">{recipe.title}</h1>
          {recipe.is_own && (
            // REZ-013: eigene Rezepte sind in der Detailansicht erkennbar
            <span className="rounded-full bg-sprossa-terracotta/15 px-3 py-1 text-xs font-bold text-sprossa-terracotta">
              Eigenes Rezept
            </span>
          )}
          {recipe.cook_once_eat_twice && (
            <span className="rounded-full bg-sprossa-sage px-3 py-1 text-xs font-bold text-sprossa-dark">⟲ Cook Once, Eat Twice</span>
          )}
        </div>
        <p className="text-sprossa-muted mb-4">{recipe.description}</p>

        {/* REZ-003: eigene Rezepte bearbeiten und löschen */}
        {recipe.is_own && (
          <div className="mb-4 flex flex-wrap items-center gap-2">
            <Link
              href={`/dashboard/recipes/new?id=${recipe.id}`}
              className="inline-flex min-h-11 items-center gap-2 rounded-full px-4 text-sm font-bold text-sprossa-dark ring-1 ring-sprossa-green hover:bg-sprossa-sage"
            >
              Bearbeiten
            </Link>
            <button
              type="button"
              onClick={() => { setLoeschFehler(null); setLoeschDialog(true); }}
              className="inline-flex min-h-11 items-center gap-2 rounded-full px-4 text-sm font-semibold text-sprossa-error ring-1 ring-sprossa-error/40 hover:bg-sprossa-error/10"
            >
              Löschen
            </button>
          </div>
        )}
        {loeschFehler && (
          <p role="alert" className="mb-4 rounded-xl bg-sprossa-error/10 px-3 py-2 text-sm font-semibold text-sprossa-error">
            {loeschFehler}
          </p>
        )}

        {/* REZ-027: Rueckfrage im Sprossa-Design. Steht das Rezept im Plan,
            erklaert die Antwort (409), was zu tun ist. */}
        {loeschDialog && (
          <div role="dialog" aria-modal="true" aria-labelledby="loesch-titel"
            className="fixed inset-0 z-50 flex items-end justify-center bg-sprossa-ink/40 p-4 sm:items-center">
            <div className="w-full max-w-md rounded-2xl bg-white p-5 shadow-xl">
              <h2 id="loesch-titel" className="font-display text-xl font-semibold text-sprossa-ink">
                Rezept löschen?
              </h2>
              <p className="mt-2 text-sm text-sprossa-muted">
                „{recipe.title}“ wird mit Foto und Zutaten entfernt. Das lässt sich nicht rückgängig machen.
              </p>
              {loeschFehler && (
                <p role="alert" className="mt-3 rounded-xl bg-sprossa-error/10 px-3 py-2 text-sm font-semibold text-sprossa-error">
                  {loeschFehler}
                </p>
              )}
              <div className="mt-4 flex flex-col gap-2 sm:flex-row sm:justify-end">
                <button type="button" onClick={() => setLoeschDialog(false)}
                  className="inline-flex min-h-12 items-center justify-center rounded-full px-5 text-sm font-semibold text-sprossa-muted ring-1 ring-sprossa-muted/30 hover:text-sprossa-ink">
                  Abbrechen
                </button>
                <button type="button"
                  onClick={async () => {
                    const r = await fetch(`${getApiBase()}/recipes/${recipe.id}`, {
                      method: "DELETE",
                      headers: authHeaders(),
                    });
                    if (r.ok) { router.push("/dashboard/recipes"); return; }
                    const d = await r.json().catch(() => ({}));
                    setLoeschFehler(typeof d.detail === "string" ? d.detail : "Löschen fehlgeschlagen.");
                  }}
                  className="inline-flex min-h-12 items-center justify-center rounded-full bg-sprossa-error px-5 text-sm font-bold text-white hover:opacity-90">
                  Endgültig löschen
                </button>
              </div>
            </div>
          </div>
        )}

        {/* Bug 76: Hinweis, wenn aus dem Plan mit angepasster Portionszahl geöffnet */}
        {isScaled && ausPlan && (
          <div className="mb-4 rounded-xl border border-sprossa-green/30 bg-sprossa-sage/40 px-4 py-3 text-sm font-medium text-sprossa-dark">
            📐 Mengen angepasst für {formatNumberLocal(recipe.servings)} Portionen (Plan-Portionen)
          </div>
        )}

        {/* Meta-Infos */}
        <div className="flex flex-wrap gap-4 text-sm">
          <span className="rounded-xl bg-sprossa-sage px-4 py-2 font-semibold text-sprossa-ink"><UtensilsCrossed className="inline size-4 align-[-2px]" aria-hidden="true" /> {formatNumberLocal(recipe.servings)} Portionen</span>
          <span className="rounded-xl bg-sprossa-sage px-4 py-2 font-semibold text-sprossa-ink">⏱ {totalMin} Min.</span>
          <span className="rounded-xl bg-sprossa-sage px-4 py-2 font-semibold text-sprossa-ink">📊 {recipe.difficulty === "easy" ? "Einfach" : recipe.difficulty === "medium" ? "Mittel" : "Fortgeschritten"}</span>
          {recipe.prep_time_minutes > 0 && <span className="rounded-xl bg-sprossa-sage px-4 py-2 font-semibold text-sprossa-ink">🔪 {recipe.prep_time_minutes} Min. Vorbereitung</span>}
          {recipe.cook_time_minutes > 0 && <span className="rounded-xl bg-sprossa-sage px-4 py-2 font-semibold text-sprossa-ink">🍳 {recipe.cook_time_minutes} Min. Kochzeit</span>}
          {/* D-08: Kochmodus - ein Schritt pro Bildschirm, Timer, Bildschirm bleibt an */}
          {parseInstructions(recipe.instructions).length > 1 && (
            <button
              onClick={() => setCookOpen(true)}
              className="inline-flex min-h-11 items-center gap-2 rounded-xl bg-sprossa-green px-4 py-2 font-semibold text-white"
            >
              <UtensilsCrossed className="size-4" aria-hidden="true" />
              Kochmodus
            </button>
          )}
        </div>

        {/* F3: Nährwerte je Portion. Zahlen nur, wenn genug Zutaten belegt
            sind — sonst steht dort „Schätzung" statt einer Scheingenauigkeit. */}
        {recipe.nutrition && (
          <section
            aria-labelledby="naehrwerte-titel"
            className="mt-5 rounded-xl border border-sprossa-ink/10 bg-sprossa-sage/40 p-4"
          >
            <p
              id="naehrwerte-titel"
              className="text-xs font-semibold uppercase tracking-wide text-sprossa-muted"
            >
              Nährwerte je Portion
            </p>
            {/* NUT-003: Unter 80 % Abdeckung keine Zahl. Eine „21,8 kcal" bei
                10 % belegten Zutaten ist keine Angabe, sondern eine Falle. */}
            {recipe.nutrition.kcal_per_serving == null && (
              <p className="mt-2 text-sm text-sprossa-muted">
                Nährwerte noch nicht verfügbar – für dieses Rezept sind erst{" "}
                {Math.round((recipe.nutrition.coverage ?? 0) * 100)} % der
                Zutaten mit hinterlegten Werten hinterlegt.
              </p>
            )}
            {recipe.nutrition.kcal_per_serving != null && (
            <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-2 text-sm sm:grid-cols-4">
              <div>
                <dt className="text-sprossa-muted">Energie</dt>
                <dd className="font-semibold text-sprossa-ink">
                  ca. {formatNumberLocal(Math.round((recipe.nutrition.kcal_per_serving ?? 0) / 10) * 10)} kcal
                </dd>
              </div>
              <div>
                <dt className="text-sprossa-muted">Protein</dt>
                <dd className="font-semibold text-sprossa-ink">
                  ca. {Math.round(recipe.nutrition.protein_per_serving ?? 0)} g
                </dd>
              </div>
              <div>
                <dt className="text-sprossa-muted">Kohlenhydrate</dt>
                <dd className="font-semibold text-sprossa-ink">
                  ca. {Math.round(recipe.nutrition.carbs_per_serving ?? 0)} g
                </dd>
              </div>
              <div>
                <dt className="text-sprossa-muted">Fett</dt>
                <dd className="font-semibold text-sprossa-ink">
                  ca. {Math.round(recipe.nutrition.fat_per_serving ?? 0)} g
                </dd>
              </div>
            </dl>
            )}
            {recipe.nutrition.kcal_per_serving != null && (
            <p className="mt-2 text-xs text-sprossa-muted">
              {/* NUT-022: Grund nennen statt immer „Frittieröl". */}
              {recipe.nutrition.is_estimate
                ? `${(recipe.nutrition.coverage ?? 0) < 0.7
                    ? `Schätzung – nur ${Math.round((recipe.nutrition.coverage ?? 0) * 100)} % der Zutatenmenge sind belegt.`
                    : "Schätzung"}${
                    (recipe.nutrition.estimate_reasons ?? []).includes("frittiert")
                      ? " Frittieröl ist anteilig gerechnet (es wird nicht ganz gegessen)."
                      : (recipe.nutrition.estimate_reasons ?? []).includes("stueckgewicht")
                        ? " Stückangaben sind in Gramm umgerechnet."
                        : ""
                  }`
                : `Berechnet aus ${Math.round((recipe.nutrition.coverage ?? 0) * 100)} % belegten Zutaten.`}
              {" "}Angaben sind Näherungen aus Durchschnittswerten, keine Nährwertkennzeichnung.
            </p>
            )}
          </section>
        )}

        {/* F-06/SPR-017: Allergene in Klartext als „enthält: …",
            nicht als Tag-Chips – sonst stehen `gluten` & Co. zwischen Küchen-Tags. */}
        {/* REZ-021: eigene Zutaten sind nicht allergologisch geprueft. */}
        {recipe.allergens_complete === false && (
          <div className="mt-4 rounded-xl border border-sprossa-amber/40 bg-amber-50 p-3">
            <p className="text-xs font-semibold uppercase tracking-wide text-sprossa-amber">
              Allergene nicht vollständig geprüft
            </p>
            <p className="mt-1 text-sm text-sprossa-muted">
              Dieses Rezept enthält eine selbst angelegte Zutat. Bitte die Verpackung prüfen —
              {allergenLabels.length > 0 ? "bekannt sind: " + allergenLabels.join(", ") : "Angaben fehlen ganz."}
            </p>
          </div>
        )}

        {allergenLabels.length > 0 && (
          <div className="mt-4 rounded-xl border border-sprossa-ink/10 bg-sprossa-sage/40 p-3">
            <p className="text-xs font-semibold uppercase tracking-wide text-sprossa-muted">
              Allergene
            </p>
            <p className="mt-1 text-sm text-sprossa-ink">
              enthält: {allergenLabels.join(", ")}
            </p>
          </div>
        )}

        {/* Tags – SPR-017: Slugs über das Label-Mapping des Katalogs anzeigen. */}
        {sichtbareTags.length > 0 && (
          <div className="flex flex-wrap gap-2 mt-3">
            {sichtbareTags.map((slug: string) => (
              <span key={slug} className="rounded-full bg-sprossa-cream px-3 py-1 text-xs font-medium text-sprossa-muted">
                {tagAnzeige(slug, tagVokabular)}
              </span>
            ))}
          </div>
        )}
      </div>

      <div className="grid gap-8 md:grid-cols-[320px_1fr]">
        {/* Zutaten (links) */}
        <div>
          <div className="rounded-xl border border-sprossa-ink/10 bg-white p-5">
            <h2 className="mb-4 font-display text-xl font-semibold text-sprossa-green">📋 Zutaten</h2>

            {/* Nach Kategorie gruppiert */}
            {Object.entries(
              (recipe.ingredients || []).reduce((acc: any, ing: any) => {
                const cat = ing.category || "other";
                if (!acc[cat]) acc[cat] = [];
                acc[cat].push(ing);
                return acc;
              }, {})
            ).map(([cat, items]: [string, any]) => (
              <div key={cat} className="mb-4">
                <h3 className="mb-2 text-xs font-bold uppercase tracking-wider text-sprossa-muted">{catLabels[cat] || cat}</h3>
                <ul className="space-y-2">
                  {items.map((ing: any, i: number) => {
                    const key = `${cat}-${i}`;
                    const label = ing.name || ing.ingredient_name || "Zutat";
                    return (
                      <li key={key}>
                        {/* Ganze Zeile als Tap-Flaeche - beim Kochen mit einer
                            Hand ist eine 16-px-Box nicht zu treffen. */}
                        <label className="flex min-h-[44px] cursor-pointer items-center gap-3">
                          <input
                            type="checkbox"
                            checked={checked.has(key)}
                            onChange={() => {
                              const s = new Set(checked);
                              s.has(key) ? s.delete(key) : s.add(key);
                              setChecked(s);
                            }}
                            // SPR-028: eigener Name – die Checkbox wurde als „on" vorgelesen.
                            aria-label={`${label} abhaken`}
                            className="h-5 w-5 shrink-0 rounded border-sprossa-muted/30 text-sprossa-green focus:ring-sprossa-green"
                          />
                          <span className={`text-sm ${checked.has(key) ? "line-through text-sprossa-muted" : "text-sprossa-ink"}`}>
                            {formatQuantity(ing.quantity, ing.unit, "rezept")} <strong>{label}</strong>
                            {/* REZ-022: Notiz zur Zutat stand bisher nur in der DB. */}
                            {ing.substitution_note && (
                              <em className="ml-1 text-xs text-sprossa-muted">({ing.substitution_note})</em>
                            )}
                          </span>
                        </label>
                      </li>
                    );
                  })}
                </ul>
              </div>
            ))}
          </div>

          {/* Kinder-Tipp: nur bei echtem, nicht-trivialem Inhalt */}
          {showKidTip && (
            <div className="mt-4 rounded-xl border border-sprossa-amber/30 bg-amber-50 p-4">
              <h3 className="mb-1 font-bold text-sm text-sprossa-amber">👶 Kinder-Tipp</h3>
              <p className="text-sm text-sprossa-muted">{kidTip}</p>
            </div>
          )}
        </div>

        {/* Anleitung (rechts) */}
        <div>
          <div className="rounded-xl border border-sprossa-ink/10 bg-white p-6">
            <h2 className="mb-4 font-display text-xl font-semibold text-sprossa-green">👨‍🍳 Zubereitung</h2>
            {instructions.length > 0 ? (
              <ol className="space-y-4">
                {instructions.map((step: string, i: number) => (
                  <li key={i} className="flex gap-4">
                    <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-sprossa-green text-sm font-bold text-white">{i + 1}</span>
                    <p className="pt-0.5 text-sm leading-relaxed text-sprossa-ink">{step}</p>
                  </li>
                ))}
              </ol>
            ) : (
              <p className="text-sm text-sprossa-muted">Zubereitung folgt.</p>
            )}
          </div>
        </div>
      </div>

      {/* L-05: Bewertung fliesst in kuenftige Plaene ein */}
      <div className="mt-6 flex flex-wrap items-center gap-3 rounded-xl border border-sprossa-ink/10 bg-white p-4">
        <span className="text-sm font-semibold text-sprossa-ink">Hat euch das geschmeckt?</span>
        <button
          onClick={() => setRatingApi(1)}
          aria-pressed={rating === 1}
          className={`inline-flex min-h-11 min-w-11 items-center justify-center rounded-xl border-2 ${
            rating === 1 ? "border-sprossa-green bg-sprossa-green/10 text-sprossa-green" : "border-sprossa-muted/30 text-sprossa-muted"
          }`}
          aria-label="Mag ich"
        >
          <ThumbsUp className="size-5" />
        </button>
        <button
          onClick={() => setRatingApi(-1)}
          aria-pressed={rating === -1}
          className={`inline-flex min-h-11 min-w-11 items-center justify-center rounded-xl border-2 ${
            rating === -1 ? "border-sprossa-error bg-sprossa-error/5 text-sprossa-error" : "border-sprossa-muted/30 text-sprossa-muted"
          }`}
          aria-label="Mag ich nicht"
        >
          <ThumbsDown className="size-5" />
        </button>
        {/* F4/OPT-1 + OPT-2: Favorit ist ein Lesezeichen, keine Bewertung */}
        <span className="ml-2 text-sm font-semibold text-sprossa-ink">Öfter auf den Plan?</span>
        <button
          onClick={() => setFavoritApi()}
          aria-pressed={favorit}
          aria-label={favorit ? "Aus Favoriten entfernen" : "Zu Favoriten hinzufügen"}
          disabled={favoritLaeuft}
          className={`inline-flex min-h-11 min-w-11 items-center justify-center rounded-xl border-2 text-xl disabled:opacity-60 ${
            favorit ? "border-sprossa-green bg-sprossa-green/10 text-sprossa-green" : "border-sprossa-muted/30 text-sprossa-muted"
          }`}
        >
          <span aria-hidden="true">{favorit ? "★" : "☆"}</span>
        </button>
        <p className="basis-full text-xs text-sprossa-muted">
          Favorit = Lesezeichen: das Gericht kommt bevorzugt in den Monatsplan
          (höchstens zweimal im Monat) — auch dann, wenn es im Vormonatsplan
          stand. Die Daumen oben sind die Bewertung und wirken zusätzlich.
        </p>
        {/* SPR-027: sichtbare Rückmeldung, per Live-Region auch für Screenreader */}
        {favoritHinweis && (
          <p
            role="status"
            aria-live="polite"
            className="basis-full text-sm font-semibold text-sprossa-green"
          >
            {favoritHinweis}
          </p>
        )}
        {ratingHinweis && (
          <p
            role="status"
            aria-live="polite"
            className="basis-full text-sm font-semibold text-sprossa-green"
          >
            {ratingHinweis}
          </p>
        )}
      </div>

      {cookOpen && (
        <CookMode
          titel={recipe.title}
          schritte={parseInstructions(recipe.instructions)}
          schrittDaten={Array.isArray(recipe.steps) ? recipe.steps : []}
          zutaten={(recipe.ingredients || []).map((ing: any) => ({
            name: ing.name || ing.ingredient_name || "Zutat",
            menge: formatQuantity(ing.quantity, ing.unit, "rezept"),
          }))}
          onClose={() => setCookOpen(false)}
        />
      )}

      {/* Bottom-Navigation */}
      <div className="mt-8 flex justify-between border-t border-sprossa-ink/10 pt-6">
        <Link href="/dashboard/recipes" className="text-sm font-semibold text-sprossa-green hover:underline">← Alle Rezepte</Link>
        <Link href="/dashboard/plan" className="rounded-xl bg-sprossa-green px-5 py-2 text-sm font-bold text-white hover:bg-sprossa-dark transition-colors"><CalendarDays className="inline size-4 align-[-2px]" aria-hidden="true" /> Zum Wochenplan</Link>
      </div>
    </section>
  );
}

