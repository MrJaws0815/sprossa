"use client";
import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { authHeaders, getApiBase } from "../../lib/auth";
import { formatNumber, formatPortions } from "../../lib/numbers";
import { filtereRezepte, sucheToken } from "../../../lib/recipe-filter";
import { BookOpen, Plus, UtensilsCrossed } from "lucide-react";

/**
 * SPR-018 (Filter) + SPR-019 (Suche) + SPR-029 (Titel).
 *
 * Vorher: ein einziges <select> mit ~130 vermischten Tags (Küche, Ernährung,
 * Saison, Gerichtstyp, Allergene, teils ohne Wert) – unbrauchbar als Filter.
 * Die Suche ging als ein String ans Backend (`ILIKE '%käse spätzle%'`) und
 * fand deshalb nichts, obwohl „Käsespätzle" im Katalog steht.
 *
 * Jetzt: gruppierte Chips mit Mehrfachauswahl, Allergene als eigener
 * „ohne …"-Filter, token-basierte Suche mit ä/ae-Normalisierung. Gefiltert
 * wird clientseitig über den einmal geladenen Katalog (545 Rezepte) – das
 * Backend kennt nur einen `tag` und eine Stringsuche.
 */

const difficultyLabels: Record<string, string> = {
  easy: "Einfach",
  medium: "Mittel",
  hard: "Fortgeschritten",
};

/** Gruppen der Tag-Chips: Slug-Gruppe des Backends → Überschrift. */
const GRUPPEN: { key: string; titel: string; offen: boolean }[] = [
  { key: "kueche", titel: "Küche", offen: false },
  { key: "diaet", titel: "Ernährung", offen: true },
  { key: "saison", titel: "Saison", offen: true },
  { key: "gericht", titel: "Gang", offen: false },
];

function normalizeList(payload: any): any[] {
  if (Array.isArray(payload)) return payload;
  if (Array.isArray(payload?.items)) return payload.items;
  if (Array.isArray(payload?.recipes)) return payload.recipes;
  return [];
}

export default function RecipesPage() {
  const [recipes, setRecipes] = useState<any[]>([]);
  // Slug -> Anzeigename (Filterwert bleibt der Slug)
  const [tagLabels, setTagLabels] = useState<Map<string, string>>(new Map());
  const [vocab, setVocab] = useState<{ slug: string; label: string; gruppe: string }[]>([]);
  const [allergene, setAllergene] = useState<{ slug: string; label: string }[]>([]);
  const [plannedIds, setPlannedIds] = useState<Set<string>>(new Set());
  const [search, setSearch] = useState("");
  const [difficulty, setDifficulty] = useState("");
  const [maxTime, setMaxTime] = useState("");
  const [tags, setTags] = useState<string[]>([]);
  const [ohne, setOhne] = useState<string[]>([]);
  const [filterPlanned, setFilterPlanned] = useState(false);
  // NUT-016: „proteinreich" — bewusst lokal und ohne Serverfilter, damit sie
  // zusammen mit Suche und Tags funktioniert. Schwelle 20 g je Portion.
  const [nurProteinreich, setNurProteinreich] = useState(false);
  // REZ-013: Filter „Meine Rezepte" (eigene, haushaltsbezogene Rezepte)
  const [nurEigene, setNurEigene] = useState(false);
  // F4: Favoriten - haushaltsweit, unabhaengig von der Bewertung.
  const [favoriten, setFavoriten] = useState<Set<string>>(new Set());
  const [nurFavoriten, setNurFavoriten] = useState(false);
  // F4/BUG-4: sichtbare Meldung, wenn das Speichern scheitert.
  const [favoritFehler, setFavoritFehler] = useState("");
  // F4/OPT-8: Rezepte, deren Favorit gerade gespeichert wird.
  const [favoritLaeuft, setFavoritLaeuft] = useState<Set<string>>(new Set());
  // SPR-018: Ergebnisse der serverseitigen Suche. `null` = keine Serverabfrage
  // aktiv, dann wird wie bisher der einmal geladene Katalog lokal gefiltert.
  const [serverRecipes, setServerRecipes] = useState<any[] | null>(null);
  const [serverLaedt, setServerLaedt] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [visibleCount, setVisibleCount] = useState(12);
  const ausUrlGelesen = useRef(false);

  // SPR-018: Filter und Suche stehen in der URL (?q=&tag=&ohne=&time=&geplant=1).
  // Gelesen wird direkt aus window.location – kein useSearchParams, damit die
  // Seite nicht in ein Suspense-Boundary muss.
  useEffect(() => {
    if (ausUrlGelesen.current) return;
    ausUrlGelesen.current = true;
    const p = new URLSearchParams(window.location.search);
    if (p.get("q")) setSearch(p.get("q") ?? "");
    if (p.get("difficulty")) setDifficulty(p.get("difficulty") ?? "");
    if (p.get("time")) setMaxTime(p.get("time") ?? "");
    if (p.get("tag")) setTags((p.get("tag") ?? "").split(",").filter(Boolean));
    if (p.get("ohne")) setOhne((p.get("ohne") ?? "").split(",").filter(Boolean));
    if (p.get("geplant") === "1") setFilterPlanned(true);
    // F4/BUG-5: Favoriten-Filter stand nicht in der URL - nach "zurueck"
    // war er weg, waehrend die Suche erhalten blieb.
    if (p.get("fav") === "1") setNurFavoriten(true);
  }, []);

  useEffect(() => {
    if (!ausUrlGelesen.current) return;
    const p = new URLSearchParams();
    if (search.trim()) p.set("q", search.trim());
    if (difficulty) p.set("difficulty", difficulty);
    if (maxTime) p.set("time", maxTime);
    if (tags.length > 0) p.set("tag", tags.join(","));
    if (ohne.length > 0) p.set("ohne", ohne.join(","));
    if (filterPlanned) p.set("geplant", "1");
    if (nurFavoriten) p.set("fav", "1");
    const ziel = `/dashboard/recipes${p.toString() ? `?${p.toString()}` : ""}`;
    if (`${window.location.pathname}${window.location.search}` !== ziel) {
      window.history.replaceState(null, "", ziel);
    }
  }, [search, difficulty, maxTime, tags, ohne, filterPlanned, nurFavoriten]);

  // Einmalig: Katalog, Vokabular, geplante Rezept-IDs
  useEffect(() => {
    (async () => {
      try {
        const [r, v] = await Promise.all([
          fetch(`${getApiBase()}/recipes`, { headers: authHeaders() }),
          fetch(`${getApiBase()}/meta/vocabulary`, { headers: authHeaders() }),
        ]);
        const all = r.ok ? normalizeList(await r.json()) : [];
        setRecipes(all);
        // F4/BUG-1: gespeicherte Favoriten aus dem Serverstand uebernehmen.
        // Vorher startete der lokale Zustand leer und wurde nie befuellt -
        // nach jedem Laden waren alle Sterne leer, der Zaehler stand auf 0
        // und der Filter lief ins Nichts.
        setFavoriten(
          new Set(
            all.filter((rec: any) => rec.is_favorite).map((rec: any) => rec.id)
          )
        );
        if (v.ok) {
          const vocabData = await v.json();
          setVocab(Array.isArray(vocabData?.tags) ? vocabData.tags : []);
          setAllergene(Array.isArray(vocabData?.allergens) ? vocabData.allergens : []);
        }
        // Fallback, falls /meta/vocabulary nicht antwortet: Slugs aus den Rezepten.
        const labelMap = new Map<string, string>();
        for (const rec of all) {
          (rec.tags || []).forEach((t: string, i: number) => {
            if (t) labelMap.set(t, (rec.tag_labels || [])[i] || t);
          });
        }
        setTagLabels(labelMap);
        setLoading(false);
      } catch (e) {
        setError("Fehler beim Laden der Rezepte");
        setLoading(false);
      }

      try {
        const p = await fetch(`${getApiBase()}/plans`, { headers: authHeaders() });
        if (p.ok) {
          const plans = normalizeList(await p.json());
          const ids = new Set<string>();
          for (const plan of plans) {
            try {
              const w = await fetch(`${getApiBase()}/plans/${plan.id}/weeks`, { headers: authHeaders() });
              if (w.ok) {
                for (const week of normalizeList(await w.json())) {
                  for (const slot of week.meal_slots || []) {
                    if (slot.recipe_id) ids.add(slot.recipe_id);
                  }
                }
              }
            } catch (e) {
              setError("Fehler beim Laden der Rezepte");
            }
          }
          setPlannedIds(ids);
        }
      } catch (e) {
        setError("Fehler beim Laden der Rezepte");
      }
    })();
  }, []);

  const tagLabel = (slug: string) => tagLabels.get(slug) || slug;

  const tokens = useMemo(() => sucheToken(search), [search]);

  /**
   * SPR-018: Suche und Tag-Filter laufen zusätzlich auf dem Server.
   *
   * Der Katalog wird weiterhin einmal komplett geladen (für die lokalen
   * Filter „Schwierigkeit", „Zeit", „nur Geplante" und die URL-Parameter).
   * Sobald aber ein Suchbegriff (≥ 2 Zeichen) oder ein Tag gesetzt ist, holt
   * diese Abfrage die Treffermenge vom Server (`GET /recipes?q=&tags=`) –
   * inklusive Treffer über Zutaten, die der lokale Textvergleich nicht kennt.
   * Die lokalen Filter laufen danach auf der Servermenge weiter.
   */
  useEffect(() => {
    const q = search.trim();
    const brauchtServer = q.length >= 2 || tags.length > 0;
    if (!brauchtServer) {
      setServerRecipes(null);
      setServerLaedt(false);
      return;
    }
    const controller = new AbortController();
    const timer = window.setTimeout(async () => {
      setServerLaedt(true);
      try {
        const params = new URLSearchParams();
        if (q) params.set("q", q);
        if (tags.length) params.set("tags", tags.join(","));
        const r = await fetch(`${getApiBase()}/recipes?${params.toString()}`, {
          headers: authHeaders(),
          signal: controller.signal,
        });
        if (r.ok) setServerRecipes(normalizeList(await r.json()));
      } catch (e: any) {
        if (e?.name !== "AbortError") {
          // Server nicht erreichbar: lokale Filterung bleibt als Rückfallebene.
          setServerRecipes(null);
        }
      } finally {
        setServerLaedt(false);
      }
    }, 300);
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [search, tags]);

  const gefiltert = useMemo(
    () =>
      filtereRezepte(serverRecipes ?? recipes, {
        // Liegen Serverergebnisse vor, hat der Server Suche und Tags bereits
        // angewendet (`q`, `tags`). Der lokale Textvergleich würde Treffer über
        // Zutaten sonst wieder herauswerfen – deshalb hier leer lassen.
        tokens: serverRecipes ? [] : tokens,
        tags: serverRecipes ? [] : tags,
        ohne,
        difficulty,
        maxTime,
        nurGeplante: filterPlanned,
        nurProteinreich,
        geplanteIds: plannedIds,
        tagLabel,
      })
        .filter((r: any) => (nurFavoriten ? favoriten.has(r.id) : true))
        .filter((r: any) => (nurEigene ? Boolean(r.is_own) : true)),
    [recipes, serverRecipes, difficulty, maxTime, filterPlanned, tags, ohne, tokens, plannedIds, nurFavoriten, favoriten, nurEigene, nurProteinreich],
  );

  useEffect(() => {
    setVisibleCount(12);
  }, [difficulty, maxTime, filterPlanned, tags, ohne, tokens, nurEigene]);

  /** F4: Favorit umschalten - optimistisch, bei Fehler zurueck + Meldung. */
  async function toggleFavorit(id: string) {
    // BUG-8/OPT-8: waehrend des Speicherns keine zweiten Klicks annehmen -
    // sonst gingen zwei widersprechende Anfragen raus.
    if (favoritLaeuft.has(id)) return;
    const war = favoriten.has(id);
    setFavoritLaeuft((prev) => new Set(prev).add(id));
    setFavoritFehler("");
    setFavoriten((prev) => {
      const next = new Set(prev);
      if (war) next.delete(id); else next.add(id);
      return next;
    });
    try {
      const r = await fetch(`${getApiBase()}/recipes/${id}/favorite`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...authHeaders() },
        body: JSON.stringify({ favorite: !war }),
      });
      if (!r.ok) throw new Error("favorite");
    } catch {
      setFavoriten((prev) => {
        const next = new Set(prev);
        if (war) next.add(id); else next.delete(id);
        return next;
      });
      // BUG-4: vorher sprang der Stern still zurueck - der Nutzer sah nicht,
      // dass nichts gespeichert wurde.
      setFavoritFehler(
        war
          ? "Favorit konnte nicht entfernt werden. Bitte noch einmal versuchen."
          : "Favorit konnte nicht gespeichert werden. Bitte noch einmal versuchen."
      );
    } finally {
      setFavoritLaeuft((prev) => {
        const next = new Set(prev);
        next.delete(id);
        return next;
      });
    }
  }

  const hasFilters = Boolean(search || difficulty || maxTime || tags.length || ohne.length || filterPlanned || nurFavoriten || nurEigene);

  function resetFilters() {
    setNurFavoriten(false);
    setSearch("");
    setDifficulty("");
    setMaxTime("");
    setTags([]);
    setOhne([]);
    setFilterPlanned(false);
  }

  function toggle(liste: string[], setter: (v: string[]) => void, wert: string) {
    setter(liste.includes(wert) ? liste.filter((x) => x !== wert) : [...liste, wert]);
  }

  if (loading && recipes.length === 0) return (
    <section className="py-8">
      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3 p-8">
        {[1, 2, 3].map((i) => (
          <div key={i} className="animate-pulse bg-sprossa-muted/10 rounded-xl h-24" />
        ))}
      </div>
    </section>
  );

  return (
    <section className="py-8">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h1 className="font-display text-3xl font-bold text-sprossa-ink"><BookOpen className="inline size-4 align-[-2px]" aria-hidden="true" /> Rezepte ({gefiltert.length})</h1>
        {/* F2: eigener Weg ins Rezeptbuch — vorher gab es keinen Einstieg. */}
        <Link
          href="/dashboard/recipes/new"
          className="inline-flex min-h-11 items-center gap-2 rounded-full bg-sprossa-green px-4 text-sm font-bold text-white hover:bg-sprossa-green-dark"
        >
          <Plus size={16} aria-hidden="true" /> Eigenes Rezept
        </Link>
      </div>

      {/* Suche + Basis-Filter */}
      <div className="mb-4 space-y-3">
        <input type="search" placeholder={"🔍 Rezept suchen – z. B. „käse spätzle“"}
          value={search} onChange={(e) => setSearch(e.target.value)}
          aria-label="Rezepte durchsuchen"
          className="w-full rounded-xl border-2 border-sprossa-muted/20 bg-white px-4 py-3 text-sprossa-ink" />
        {serverLaedt && (
          <p className="text-xs text-sprossa-muted" role="status" aria-live="polite">
            Suche läuft …
          </p>
        )}

        <div className="flex flex-wrap items-end gap-3">
          <label className="flex flex-col gap-1 text-xs font-semibold text-sprossa-muted">
            Schwierigkeit
            <select value={difficulty} onChange={(e) => setDifficulty(e.target.value)}
              className="min-h-11 rounded-xl border-2 border-sprossa-muted/20 bg-white px-3 py-2 text-sm font-normal text-sprossa-ink">
              <option value="">Alle</option>
              <option value="easy">Einfach</option>
              <option value="medium">Mittel</option>
              <option value="hard">Fortgeschritten</option>
            </select>
          </label>

          <label className="flex flex-col gap-1 text-xs font-semibold text-sprossa-muted">
            Max. Zeit
            <select value={maxTime} onChange={(e) => setMaxTime(e.target.value)}
              className="min-h-11 rounded-xl border-2 border-sprossa-muted/20 bg-white px-3 py-2 text-sm font-normal text-sprossa-ink">
              <option value="">Alle</option>
              <option value="15">≤ 15 Min</option>
              <option value="30">≤ 30 Min</option>
              <option value="45">≤ 45 Min</option>
              <option value="60">≤ 60 Min</option>
            </select>
          </label>

          <label className="flex min-h-11 cursor-pointer items-center gap-2 text-sm text-sprossa-muted">
            <label className="inline-flex items-center gap-2 text-sm text-sprossa-ink">
              <input
                type="checkbox"
                checked={nurProteinreich}
                onChange={(e) => setNurProteinreich(e.target.checked)}
                className="h-4 w-4 accent-sprossa-green"
              />
              Proteinreich (≥ 20 g)
            </label>
            <input type="checkbox" checked={filterPlanned} onChange={(e) => setFilterPlanned(e.target.checked)}
              className="h-5 w-5 rounded border-sprossa-muted/30 text-sprossa-green" />
            Nur geplante Rezepte
          </label>

          {/* REZ-013: eigene Rezepte gezielt anzeigen */}
          <label className="flex min-h-11 cursor-pointer items-center gap-2 text-sm text-sprossa-muted">
            <input type="checkbox" checked={nurEigene} onChange={(e) => setNurEigene(e.target.checked)}
              className="h-5 w-5 rounded border-sprossa-muted/30 text-sprossa-green" />
            Meine Rezepte
          </label>

          {/* F4: Favoriten-Filter mit Zaehler - zeigt auch, wie viele es gibt */}
          <button
            type="button"
            onClick={() => setNurFavoriten((v) => !v)}
            aria-pressed={nurFavoriten}
            className={`inline-flex min-h-11 items-center gap-2 rounded-full border-2 px-3 text-sm font-semibold transition-colors ${
              nurFavoriten
                ? "border-sprossa-green bg-sprossa-green text-white"
                : "border-sprossa-muted/25 bg-white text-sprossa-ink hover:border-sprossa-green/50"
            }`}
          >
            <span aria-hidden="true">{nurFavoriten ? "★" : "☆"}</span>
            Favoriten
            <span className={nurFavoriten ? "text-white/80" : "text-sprossa-muted"}>({favoriten.size})</span>
          </button>
          {/* F4/OPT-2: der Unterschied zur Bewertung war nirgends erklaert */}
          <p className="w-full text-xs text-sprossa-muted">
            <span aria-hidden="true">★</span> Favorit = Lesezeichen für Gerichte, die es
            öfter geben soll. „Mag ich / mag ich nicht“ auf der Rezeptseite ist die
            Bewertung — sie fließt zusätzlich in die Planung ein. Der Plan nimmt
            Favoriten bevorzugt (höchstens zweimal im Monat), auch wenn sie im
            Vormonatsplan standen; ob ein Favorit in einem bestimmten Monat vorkommt,
            hängt zusätzlich von Zeitbudget, Ernährungsprofil und Abwechslung ab.
          </p>

          {hasFilters && (
            <button onClick={resetFilters} className="min-h-11 rounded-lg border-2 border-sprossa-muted/30 px-3 text-sm font-bold text-sprossa-ink hover:bg-sprossa-sage">
              Filter zurücksetzen
            </button>
          )}
        </div>
      </div>

      {/* SPR-018: gruppierte Filter-Chips */}
      <div className="mb-6 space-y-2">
        {GRUPPEN.map((g) => {
          const eintraege = vocab.filter((v) => v.gruppe === g.key);
          if (eintraege.length === 0) return null;
          const gewaehlt = tags.filter((t) => eintraege.some((v) => v.slug === t)).length;
          return (
            <details key={g.key} open={g.offen || gewaehlt > 0} className="rounded-xl border border-sprossa-ink/10 bg-white/70 p-3">
              <summary className="flex min-h-11 cursor-pointer items-center gap-2 text-sm font-bold text-sprossa-ink">
                {g.titel}
                {gewaehlt > 0 && (
                  <span className="rounded-full bg-sprossa-green px-2 py-0.5 text-[11px] font-extrabold text-white">
                    {gewaehlt}
                  </span>
                )}
                <span className="ml-auto text-xs font-normal text-sprossa-muted">{eintraege.length}</span>
              </summary>
              <div className="mt-2 flex flex-wrap gap-2">
                {eintraege.map((v) => {
                  const an = tags.includes(v.slug);
                  return (
                    <button
                      key={v.slug}
                      type="button"
                      onClick={() => toggle(tags, setTags, v.slug)}
                      aria-pressed={an}
                      className={`inline-flex min-h-11 items-center gap-1 rounded-full border-2 px-3 text-sm ${
                        an
                          ? "border-sprossa-green bg-sprossa-green text-white"
                          : "border-sprossa-muted/25 bg-white text-sprossa-ink hover:border-sprossa-green/50"
                      }`}
                    >
                      {an && <span aria-hidden="true">✓</span>}
                      {v.label}
                    </button>
                  );
                })}
              </div>
            </details>
          );
        })}

        {/* Allergene als eigener „ohne …"-Filter */}
        {allergene.length > 0 && (
          <details open={ohne.length > 0} className="rounded-xl border border-sprossa-ink/10 bg-white/70 p-3">
            <summary className="flex min-h-11 cursor-pointer items-center gap-2 text-sm font-bold text-sprossa-ink">
              Allergene
              {ohne.length > 0 && (
                <span className="rounded-full bg-sprossa-green px-2 py-0.5 text-[11px] font-extrabold text-white">
                  {ohne.length}
                </span>
              )}
              <span className="ml-auto text-xs font-normal text-sprossa-muted">ohne …</span>
            </summary>
            <div className="mt-2 flex flex-wrap gap-2">
              {allergene.map((a) => {
                const an = ohne.includes(a.slug);
                return (
                  <button
                    key={a.slug}
                    type="button"
                    onClick={() => toggle(ohne, setOhne, a.slug)}
                    aria-pressed={an}
                    className={`inline-flex min-h-11 items-center gap-1 rounded-full border-2 px-3 text-sm ${
                      an
                        ? "border-sprossa-green bg-sprossa-green text-white"
                        : "border-sprossa-muted/25 bg-white text-sprossa-ink hover:border-sprossa-green/50"
                    }`}
                  >
                    {an ? <span aria-hidden="true">✓</span> : <span aria-hidden="true">⊘</span>}
                    ohne {a.label}
                  </button>
                );
              })}
            </div>
          </details>
        )}
      </div>

      {error && (
        <div className="mb-4 rounded-lg bg-sprossa-error/10 border border-sprossa-error p-3 text-sm text-sprossa-error font-medium">
          {error}
        </div>
      )}

      {/* F4/BUG-4: Rueckmeldung, wenn der Favorit nicht gespeichert wurde */}
      {favoritFehler && (
        <div
          role="status"
          className="mb-4 rounded-lg bg-sprossa-error/10 border border-sprossa-error p-3 text-sm text-sprossa-error font-medium"
        >
          {favoritFehler}
        </div>
      )}

      {/* Recipe Grid */}
      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
        {gefiltert.length > 0 ? gefiltert.slice(0, visibleCount).map((r) => (
          // F4/OPT-7: Karte in ein <div> gefasst, damit der Stern-Button ein
          // Geschwister des Links ist - ein <button> in einem <a> ist
          // ungueltiges HTML und stoert Tastatur und Screenreader.
          <div key={r.id} className="relative">
          <Link href={`/dashboard/recipes/${r.id}`}
            className="group block overflow-hidden rounded-xl border border-sprossa-ink/10 bg-white transition-all hover:shadow-md hover:border-sprossa-green/40 hover:-translate-y-0.5">
            <div className="relative">
              {r.image_url ? (
                <img
                  src={r.image_url}
                  alt={r.title}
                  loading="lazy"
                  className="h-40 w-full object-cover"
                />
              ) : (
                <div className="flex h-40 w-full items-center justify-center bg-sprossa-sage text-4xl" aria-hidden="true">
                  🍲
                </div>
              )}
            </div>
            <div className="p-4">
            <div className="mb-2 flex items-center justify-between gap-2">
              <h3 className="font-semibold text-lg text-sprossa-ink group-hover:text-sprossa-green">{r.title}</h3>
              <span className="flex shrink-0 gap-1">
                {/* REZ-013: eigene Rezepte sind in der Liste erkennbar */}
                {r.is_own && (
                  <span className="rounded bg-sprossa-terracotta/15 px-2 py-0.5 text-xs font-bold text-sprossa-terracotta">Eigenes</span>
                )}
                {r.cook_once_eat_twice && <span className="rounded bg-sprossa-sage px-2 py-0.5 text-xs text-sprossa-dark">⟲ Cook Once</span>}
              </span>
            </div>
            <div className="mb-2 flex gap-2 text-xs text-sprossa-muted flex-wrap">
              <span><UtensilsCrossed className="inline size-4 align-[-2px]" aria-hidden="true" /> {formatPortions(r.servings)} Port.</span>
              <span>⏱ {formatNumber((r.prep_time_minutes||0)+(r.cook_time_minutes||0), 0, 0)} Min</span>
              <span>📊 {difficultyLabels[r.difficulty] || "Fortgeschritten"}</span>
              {/* NUT-016: Naehrwerte nur, wenn belastbar (>= 80 % Abdeckung). */}
              {r.kcal_per_serving != null && (
                <span>
                  🔥 ca. {formatNumber(Math.round(r.kcal_per_serving / 10) * 10, 0, 0)} kcal
                  {r.protein_per_serving != null
                    ? ` · ${formatNumber(Math.round(r.protein_per_serving), 0, 0)} g Protein`
                    : ""}
                </span>
              )}
              {plannedIds.has(r.id) && <span className="text-sprossa-green">✅ im Plan</span>}
            </div>
            <p className="mb-2 text-sm text-sprossa-muted line-clamp-2">{r.description || ""}</p>
            <div className="flex flex-wrap gap-1">{(r.tag_labels || r.tags || []).map((t: string) => (
              <span key={t} className="rounded bg-sprossa-sage px-2 py-0.5 text-xs text-sprossa-dark">{t}</span>
            ))}</div>
            </div>
          </Link>
          {/* F4: Favorit als Geschwister des Links - Klick oeffnet das Rezept nicht */}
          <button
            type="button"
            onClick={() => void toggleFavorit(r.id)}
            aria-pressed={favoriten.has(r.id)}
            aria-label={favoriten.has(r.id) ? `${r.title} aus Favoriten entfernen` : `${r.title} zu Favoriten hinzufügen`}
            title={favoriten.has(r.id) ? "Favorit entfernen" : "Zu Favoriten"}
            disabled={favoritLaeuft.has(r.id)}
            className={`absolute right-2 top-2 flex h-11 w-11 items-center justify-center rounded-full text-xl shadow-sm transition-colors disabled:opacity-60 ${
              favoriten.has(r.id)
                ? "bg-sprossa-green text-white"
                : "bg-white/90 text-sprossa-muted hover:text-sprossa-green"
            }`}
          >
            {favoriten.has(r.id) ? "★" : "☆"}
          </button>
          </div>
        )) : (
          <div className="col-span-full rounded-xl border border-sprossa-ink/10 bg-white p-8 text-center">
            <p className="text-sprossa-muted">
              {nurFavoriten && favoriten.size === 0
                ? "Noch keine Favoriten. Tippe auf den Stern bei einem Rezept, das öfter auf den Plan soll."
                : hasFilters
                  ? "Keine Rezepte für die gewählten Filter gefunden."
                  : "Keine Rezepte gefunden."}
            </p>
            {hasFilters && (
              <button onClick={resetFilters} className="mt-3 min-h-11 rounded-xl border-2 border-sprossa-green px-4 text-sm font-bold text-sprossa-green hover:bg-sprossa-sage">
                Filter zurücksetzen
              </button>
            )}
          </div>
        )}
      </div>

      {/* Pagination */}
      {gefiltert.length > visibleCount && (
        <div className="mt-6 text-center">
          <p className="mb-2 text-sm text-sprossa-muted">
            Zeige {Math.min(visibleCount, gefiltert.length)} von {gefiltert.length} Rezepten
          </p>
          <button onClick={() => setVisibleCount(visibleCount + 12)}
            className="rounded-xl bg-sprossa-green px-6 py-3 font-bold text-white hover:bg-sprossa-dark">
            Weitere laden …
          </button>
        </div>
      )}
    </section>
  );
}