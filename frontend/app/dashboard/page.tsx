"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import SprossMark from "../SprossMark";
import { authHeaders, getApiBase } from "../lib/auth";
import { CalendarDays } from "lucide-react";

export default function DashboardPage() {
  const router = useRouter();
  const [stats, setStats] = useState({ plannedRecipes: 0, weeksPlanned: 0, groceryItems: 0 });
  const [planCount, setPlanCount] = useState(0);
  const [weeklyMeals, setWeeklyMeals] = useState<{ day: string; meal: string; servings?: number | null; recipe_id?: string | null }[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  // F-02: Das Dashboard beantwortet zuerst "Was kochen wir heute?".
  const [todayRecipe, setTodayRecipe] = useState<any>(null);

  useEffect(() => {
    loadDashboard();
  }, []);

  // F-02: Rezeptdaten (Bild, Zeit) fuer das Tagesgericht nachladen.
  useEffect(() => {
    const heute = ["Sonntag", "Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag"][
      new Date().getDay()
    ];
    const m = weeklyMeals.find((x) => x.day === heute);
    if (!m?.recipe_id) {
      setTodayRecipe(null);
      return;
    }
    let abbruch = false;
    (async () => {
      try {
        const res = await fetch(`${getApiBase()}/recipes/${m.recipe_id}`, { headers: authHeaders() });
        if (res.ok && !abbruch) setTodayRecipe(await res.json());
      } catch {
        /* Bild/Zeit sind Beiwerk - das Gericht selbst steht schon da */
      }
    })();
    return () => {
      abbruch = true;
    };
  }, [weeklyMeals]);

  async function loadDashboard() {
    try {
      const headers = authHeaders();

      // B-08: Ein Konto ohne Haushalt/Profil hat hier nichts zu suchen -
      // sonst sieht der neue Nutzer drei Nullen und findet den Einstieg nicht.
      const hhRes = await fetch(`${getApiBase()}/households`, { headers });
      if (hhRes.ok) {
        const haushalte = await hhRes.json();
        if (!Array.isArray(haushalte) || haushalte.length === 0) {
          router.replace("/onboarding");
          return;
        }
      }

      const recipesRes = await fetch(`${getApiBase()}/recipes?planned_only=true`, { headers });
      if (recipesRes.ok) {
        const planned = await recipesRes.json();
        const plannedList: any[] = Array.isArray(planned)
          ? planned
          : (planned?.items ?? planned?.recipes ?? []);
        const plannedCount =
          !Array.isArray(planned) && typeof planned?.total === "number"
            ? planned.total
            : plannedList.length;
        setStats((s) => ({ ...s, plannedRecipes: plannedCount }));
      }

      const plansRes = await fetch(`${getApiBase()}/plans`, { headers });
      if (plansRes.ok) {
        const plans: any[] = await plansRes.json();
        setPlanCount(plans.length);
        setStats((s) => ({ ...s, weeksPlanned: plans.length * 4 }));

        if (plans.length > 0) {
          // Vorschau: aktuellen Monat bevorzugen, sonst neuester Plan
          const now = new Date();
          const currentMonth = now.getMonth() + 1;
          const currentYear = now.getFullYear();
          const target =
            plans.find((p) => p.month === currentMonth && p.year === currentYear) ??
            [...plans].sort((a, b) => (b.year - a.year) || (b.month - a.month))[0];

          if (target) {
            const weeksRes = await fetch(`${getApiBase()}/plans/${target.id}/weeks`, { headers });
            if (weeksRes.ok) {
              const weeks: any[] = await weeksRes.json();
              if (weeks.length > 0) {
                const slots = weeks[0].meal_slots || [];
                const dayNames = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"];
                setWeeklyMeals(
                  slots.map((s: any) => ({
                    day: dayNames[s.day_of_week - 1] || `Tag ${s.day_of_week}`,
                    meal: s.recipe_title || "Rezept",
                    // B-05: Auch hier skalieren. Vorher stand hier die
                    // Rezeptbasis ohne Multiplier - der Plan zeigte 3.0
                    // Portionen, das Dashboard 4.
                    servings:
                      s.recipe_servings != null
                        ? Math.round(
                            Number(s.recipe_servings) *
                              Number(s.servings_multiplier ?? 1) *
                              10,
                          ) / 10
                        : null,
                    recipe_id: s.recipe_id ?? null,
                  }))
                );
              }
            }
          }
        }
      }

      const groceryRes = await fetch(`${getApiBase()}/grocery-lists`, { headers });
      if (groceryRes.ok) {
        const lists = await groceryRes.json();
        // F-02: Die Zahl gilt fuer die aktuelle Liste, nicht fuer alle Plaene
        // zusammen (vorher standen dort 506 Artikel aus allen Monaten).
        const aktuell = Array.isArray(lists) && lists.length > 0 ? lists[0] : null;
        const total = aktuell?.items?.length ?? 0;
        setStats((s) => ({ ...s, groceryItems: total }));
      }
    } catch (e) {
      setStats({ plannedRecipes: 0, weeksPlanned: 0, groceryItems: 0 });
      setError("Dashboard-Daten konnten nicht geladen werden");
    } finally {
      setLoading(false);
    }
  }

  if (loading) return (
    <section className="py-8">
      <div className="grid gap-4 md:grid-cols-3 p-8">
        {[1, 2, 3].map((i) => (
          <div key={i} className="animate-pulse bg-sprossa-muted/10 rounded-xl h-24" />
        ))}
      </div>
    </section>
  );

  // Error-State (API-Fehler)
  if (error) {
    return (
      <section className="py-8">
        <div className="mx-auto max-w-lg rounded-xl border border-sprossa-error/30 bg-white p-8 text-center">
          <p className="mb-4 text-xl text-sprossa-error font-bold">Dashboard-Daten konnten nicht geladen werden</p>
          <p className="mb-6 text-sm text-sprossa-muted">Bitte ueberpruefe deine Internetverbindung und versuche es erneut.</p>
          <button onClick={() => { setError(""); setLoading(true); loadDashboard(); }}
            className="rounded-xl bg-sprossa-green px-6 py-3 font-bold text-white hover:bg-sprossa-dark">
            Erneut versuchen
          </button>
        </div>
      </section>
    );
  }

  return (
    <section className="py-8">
      <div className="mb-6 flex items-center justify-between">
        <h1 className="flex items-center gap-2 font-display text-3xl font-bold text-sprossa-ink"><SprossMark size={26} color="#3A7D44" /><span>Dashboard</span></h1>
        <div className="flex gap-3">
          <Link href="/dashboard/profile" className="rounded-lg border border-sprossa-green px-4 py-2 text-sm text-sprossa-green">
            👤 Profil
          </Link>
          <button
            onClick={() => { fetch(`${getApiBase()}/auth/logout`, { method: "POST" }).finally(() => router.push("/login")); }}
            className="rounded-lg border border-sprossa-error px-4 py-2 text-sm text-sprossa-error"
          >
            🚪 Logout
          </button>
        </div>
      </div>

      {/* F-02: 3-Sekunden-Regel - oben steht, was heute gekocht wird.
          Die alten Kennzahlen-Kacheln (Rezepte im Plan / Monatspläne /
          Einkaufs-Items) hatten keinen Nutzwert und sind ersetzt. */}
      {(() => {
        const heuteName = ["Sonntag", "Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag"][
          new Date().getDay()
        ];
        const m = weeklyMeals.find((x) => x.day === heuteName);
        if (!m) return null;
        const minuten =
          (todayRecipe?.prep_time_minutes ?? 0) + (todayRecipe?.cook_time_minutes ?? 0);
        return (
          <div className="mb-6 overflow-hidden rounded-2xl border border-sprossa-ink/10 bg-white">
            <div className="flex flex-col sm:flex-row">
              {todayRecipe?.image_url && (
                <img
                  src={todayRecipe.image_url}
                  alt=""
                  className="h-40 w-full object-cover sm:h-auto sm:w-44"
                />
              )}
              <div className="flex flex-1 flex-col justify-center gap-2 p-5">
                <p className="text-xs font-bold uppercase tracking-wide text-sprossa-green">
                  Heute · {heuteName}
                </p>
                <h2 className="font-display text-2xl font-bold text-sprossa-ink">{m.meal}</h2>
                <p className="text-sm text-sprossa-muted-strong">
                  {minuten > 0 ? `${minuten} Minuten` : "Zeit wird geladen …"}
                  {m.servings ? ` · ${m.servings} Portionen` : ""}
                </p>
                {m.recipe_id && (
                  <Link
                    href={`/dashboard/recipes/${m.recipe_id}`}
                    className="mt-1 w-fit rounded-xl bg-sprossa-green px-5 py-2.5 font-bold text-white hover:bg-sprossa-dark"
                  >
                    Rezept öffnen
                  </Link>
                )}
              </div>
            </div>
          </div>
        );
      })()}

      <div className="mb-8 flex flex-wrap gap-3 text-sm">
        <Link
          href="/dashboard/grocery"
          className="rounded-xl border border-sprossa-ink/10 bg-white px-4 py-3 font-medium text-sprossa-ink hover:border-sprossa-green/40"
        >
          🛒 Einkaufsliste{" "}
          <span className="text-sprossa-muted">
            · {stats.groceryItems > 0 ? `${stats.groceryItems} Artikel` : "ansehen"}
          </span>
        </Link>
        <Link
          href="/dashboard/plan"
          className="rounded-xl border border-sprossa-ink/10 bg-white px-4 py-3 font-medium text-sprossa-ink hover:border-sprossa-green/40"
        >
          📅 Wochenplan
        </Link>
        <Link
          href="/dashboard/recipes"
          className="rounded-xl border border-sprossa-ink/10 bg-white px-4 py-3 font-medium text-sprossa-ink hover:border-sprossa-green/40"
        >
          📖 Rezepte
        </Link>
      </div>

      {/* Empty-State: noch kein Monatsplan */}
      {planCount === 0 && (
        <div className="mb-8 rounded-xl border border-sprossa-ink/10 bg-sprossa-sage p-8 text-center">
          <CalendarDays className="mx-auto mb-3 size-8 text-sprossa-green" aria-hidden="true" />
          <p className="font-display text-lg font-semibold text-sprossa-ink">
            Noch kein Monatsplan
          </p>
          <p className="mx-auto mt-1 mb-4 max-w-sm text-sm text-sprossa-muted">
            In zwei Minuten steht dein erster Monat – mit Rezepten und
            Einkaufsliste, passend zu euren Zeiten.
          </p>
          <a
            href="/dashboard/plan"
            className="inline-flex min-h-11 items-center rounded-xl bg-sprossa-green px-6 font-bold text-white hover:bg-sprossa-dark"
          >
            Ersten Plan erstellen
          </a>
        </div>
      )}

      <div className="mb-8 rounded-xl border border-sprossa-ink/10 bg-white p-6">
        <h2 className="mb-4 font-display text-xl font-semibold text-sprossa-ink"><CalendarDays className="inline size-4 align-[-2px]" aria-hidden="true" /> Wochenvorschau</h2>
        <div className="grid gap-3">
          {["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"].map((day) => {
            const meal = weeklyMeals.find((m) => m.day === day);
            return (
              <div key={day} className="flex items-center justify-between border-b border-sprossa-ink/10 pb-2">
                <span className="font-medium text-sprossa-ink">{day}</span>
                <span className="text-sm text-sprossa-muted">
                  {meal ? (
                    <>
                      🍽 {meal.recipe_id ? (
                        <Link href={`/dashboard/recipes/${meal.recipe_id}`} className="hover:underline">
                          {meal.meal}
                        </Link>
                      ) : (
                        meal.meal
                      )}
                      {meal.servings ? <span className="text-sprossa-muted/70"> · {meal.servings} Port.</span> : null}
                    </>
                  ) : "📅 Noch kein Plan"}
                </span>
              </div>
            );
          })}
        </div>
      </div>

      <div className="flex flex-wrap justify-center gap-4">
        <Link href="/dashboard/plan" className="rounded-xl bg-sprossa-green px-6 py-3 font-bold text-white hover:bg-sprossa-dark">
          📅 Monatsplan ansehen
        </Link>
        <Link href="/dashboard/grocery" className="rounded-xl border border-sprossa-green px-6 py-3 font-bold text-sprossa-green hover:bg-sprossa-sage">
          🛒 Einkaufsliste
        </Link>
        <Link href="/dashboard/recipes" className="rounded-xl border border-sprossa-muted/30 px-6 py-3 font-bold text-sprossa-ink hover:bg-sprossa-sage">
          📖 Rezepte
        </Link>
      </div>
    </section>
  );
}

function KpiCard({ label, value, icon }: { label: string; value: number; icon: string }) {
  return (
    <div className="rounded-xl border border-sprossa-ink/10 bg-white p-5 text-center">
      <div className="mb-1 text-3xl">{icon}</div>
      <div className="mb-1 font-display text-2xl font-bold text-sprossa-ink">{value}</div>
      <div className="text-sm text-sprossa-muted">{label}</div>
    </div>
  );
}
