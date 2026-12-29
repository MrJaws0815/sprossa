"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import SprossMark from "../SprossMark";
import { authHeaders, cacheLeeren, getApiBase } from "../lib/auth";
import { formatPortions } from "../lib/numbers";
import { isoWeek } from "../lib/dates";
import { CalendarDays } from "lucide-react";

export default function DashboardPage() {
  const router = useRouter();
  const [stats, setStats] = useState({ plannedRecipes: 0, weeksPlanned: 0, groceryItems: 0 });
  const [planCount, setPlanCount] = useState(0);
  const [weeklyMeals, setWeeklyMeals] = useState<{ day: string; date?: string | null; meal: string; servings?: number | null; recipe_id?: string | null; multiplier?: number; status?: string; isRepeat?: boolean }[]>([]);
  // F3: Nährwerte der laufenden Woche (je Person und geplanter Mahlzeit).
  const [naehrwerte, setNaehrwerte] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  // F-02/S-01: Das Dashboard beantwortet zuerst "Was kochen wir heute?".
  // Das Gericht kommt aus GET /today und wird ueber das DATUM zugeordnet -
  // vorher verglich das Dashboard Wochentagsnamen und zeigte an Monatsgrenzen
  // das Gericht der falschen Woche.
  const [todaySlot, setTodaySlot] = useState<any>(null);
  const [heuteName, setHeuteName] = useState("");
  // BUG-3/Verbesserung: Ueberspringen auch direkt von der Tageskarte aus
  // moeglich - bisher ging das nur ueber den Plan.
  const [skipBusy, setSkipBusy] = useState(false);

  useEffect(() => {
    loadDashboard();
  }, []);

  /** Holt das Tagesgericht neu - nach dem Skip-Statuswechsel. */
  async function ladeHeute() {
    try {
      const r = await fetch(`${getApiBase()}/today`, { headers: authHeaders() });
      if (r.ok) setTodaySlot((await r.json())?.slot ?? null);
    } catch {
      /* Karte ist optional */
    }
  }

  async function heuteSkip(skip: boolean) {
    if (!todaySlot?.plan_id || !todaySlot?.id) return;
    setSkipBusy(true);
    try {
      const r = await fetch(
        `${getApiBase()}/plans/${todaySlot.plan_id}/slots/${todaySlot.id}/${skip ? "skip" : "unskip"}`,
        { method: "POST", headers: { ...authHeaders() } },
      );
      if (r.ok) {
        await ladeHeute();
        await loadDashboard();
      }
    } finally {
      setSkipBusy(false);
    }
  }

  async function loadDashboard() {
    try {
      const headers = authHeaders();

      // S-01: Tagesgericht ueber das Datum holen (nicht ueber Wochentagsnamen).
      setHeuteName(
        ["Sonntag", "Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag"][
          new Date().getDay()
        ],
      );
      try {
        const todayRes = await fetch(`${getApiBase()}/today`, { headers });
        if (todayRes.ok) {
          const t = await todayRes.json();
          setTodaySlot(t?.slot ?? null);
        }
      } catch {
        /* Tageskarte ist optional - Rest der Seite laedt weiter */
      }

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
                // S-01: Die Vorschau zeigt die Woche, in der HEUTE liegt -
                // nicht blind die erste Woche des Monats. Ein Plan, der im
                // November in KW 44 startet, darf am 30.11. nicht Woche 1
                // zeigen.
                const heute = new Date();
                heute.setHours(0, 0, 0, 0);
                const woche =
                  (weeks as any[]).find((x) => {
                    if (!x?.start_date) return false;
                    const start = new Date(`${x.start_date}T00:00:00`);
                    const ende = new Date(start);
                    ende.setDate(ende.getDate() + 7);
                    return heute >= start && heute < ende;
                  }) ?? weeks[0];
                const dayNames = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"];

                // NUT-014: Am Monatswechsel liegt die laufende Woche in zwei
                // Plaenen — die Naehrwerte zaehlten 1.–3. Januar mit, die
                // Vorschau zeigte fuer diese Tage „Noch kein Plan". Deshalb:
                // Slots aller Plaene sammeln, die in diese Woche fallen.
                const wochenEnde = new Date(heute);
                wochenEnde.setDate(wochenEnde.getDate() + 6);
                const slotsByDate: Record<string, any> = {};
                for (const s of (woche.meal_slots || [])) {
                  if (s.date) slotsByDate[s.date] = s;
                }
                for (const plan of plans) {
                  try {
                    const r = await fetch(`${getApiBase()}/plans/${plan.id}/weeks`, { headers });
                    if (!r.ok) continue;
                    for (const w of await r.json()) {
                      for (const s of (w.meal_slots || [])) {
                        if (!s.date) continue;
                        const d = new Date(`${s.date}T00:00:00`);
                        if (d >= heute && d <= wochenEnde && !slotsByDate[s.date]) {
                          slotsByDate[s.date] = s;
                        }
                      }
                    }
                  } catch {
                    // Ein Plan ohne Wochen ist kein Grund, die Vorschau zu kippen.
                  }
                }
                const slots = Object.keys(slotsByDate)
                  .sort()
                  .map((datum) => slotsByDate[datum]);
                setWeeklyMeals(
                  slots.map((s: any) => ({
                    // Tag aus dem Datum, nicht aus day_of_week: bei
                    // zusammengefuehrten Plaenen (Monatswechsel) zaehlt der Tag.
                    day: s.date
                      ? dayNames[(new Date(`${s.date}T00:00:00`).getDay() + 6) % 7]
                      : dayNames[s.day_of_week - 1] || `Tag ${s.day_of_week}`,
                    date: s.date ?? null,
                    meal: s.recipe_title || "Rezept",
                    // F1: uebersprungene Gerichte auch in der Vorschau kennzeichnen
                    status: s.status ?? "planned",
                    isRepeat: Boolean(s.is_repeat),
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
                    // SPR-005: Der Multiplier muss mit in den Link, sonst
                    // zeigt das Rezept die Basisportionen (4) statt der
                    // Planportionen (6,7).
                    multiplier: Number(s.servings_multiplier ?? 1) || 1,
                  }))
                );
              }
            }
          }
        }
      }

      try {
        const nRes = await fetch(`${getApiBase()}/nutrition/week`, { headers });
        if (nRes.ok) setNaehrwerte(await nRes.json());
      } catch {
        setNaehrwerte(null);
      }

      const groceryRes = await fetch(`${getApiBase()}/grocery-lists`, { headers });
      if (groceryRes.ok) {
        const lists: any[] = await groceryRes.json();
        // F-02: Die Zahl gilt fuer die aktuelle Liste, nicht fuer alle Plaene
        // zusammen (vorher standen dort 506 Artikel aus allen Monaten).
        // U3: Die Liste der laufenden ISO-KW bevorzugen - sonst zaehlt das
        // Dashboard die aelteste Liste (die API sortiert aufsteigend).
        const woche = isoWeek(new Date());
        const aktuell =
          (Array.isArray(lists)
            ? lists.find((l) => Number(l?.cw ?? l?.week_number) === woche)
            : null) ??
          (Array.isArray(lists) && lists.length > 0 ? lists[0] : null);
        // SPR-023: "48 Artikel" zaehlte die "Hast du da"-Artikel (Grundvorrat)
        // und bereits abgehakte mit. Gezaehlt wird, was noch zu kaufen ist.
        const items: any[] = Array.isArray(aktuell?.items) ? aktuell.items : [];
        const offen = items.filter((i) => !i?.is_pantry && !i?.is_checked).length;
        setStats((s) => ({ ...s, groceryItems: offen }));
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
          {/* SPR-015: Profil ist jetzt Teil der persistenten Navigation –
              der zusätzliche Profil-Button hier war ein doppelter Link. */}
          <button
            onClick={() => {
              cacheLeeren();
              fetch(`${getApiBase()}/auth/logout`, { method: "POST", credentials: "include" }).finally(() => { window.location.href = "/login"; });
            }}
            className="min-h-11 rounded-lg border border-sprossa-error px-4 text-sm text-sprossa-error"
          >
            Logout
          </button>
        </div>
      </div>

      {/* F-02: 3-Sekunden-Regel - oben steht, was heute gekocht wird.
          Die alten Kennzahlen-Kacheln (Rezepte im Plan / Monatspläne /
          Einkaufs-Items) hatten keinen Nutzwert und sind ersetzt.
          S-01: Das Gericht kommt aus GET /today (Datum), nicht aus einem
          Namensvergleich - damit stimmt es auch an Monatsgrenzen. */}
      {(() => {
        const m = todaySlot;
        if (!m) return null;
        const minuten =
          (m.prep_time_minutes ?? 0) + (m.cook_time_minutes ?? 0);
        const portionen =
          m.recipe_servings != null
            ? Math.round(Number(m.recipe_servings) * Number(m.servings_multiplier ?? 1) * 10) / 10
            : null;
        return (
          <div className="mb-6 overflow-hidden rounded-2xl border border-sprossa-ink/10 bg-white">
            <div className="flex flex-col sm:flex-row">
              {m.image_url && (
                <img
                  src={m.image_url}
                  alt=""
                  className="h-40 w-full object-cover sm:h-auto sm:w-44"
                />
              )}
              <div className="flex flex-1 flex-col justify-center gap-2 p-5">
                <p className="text-xs font-bold uppercase tracking-wide text-sprossa-green">
                  Heute · {heuteName}
                </p>
                <h2 className={"font-display text-2xl font-bold " + (m.status === "skipped" ? "text-sprossa-muted line-through decoration-sprossa-muted/50" : "text-sprossa-ink")}>
                  {m.is_repeat ? `Reste: ${m.recipe_title}` : m.recipe_title}
                </h2>
                {/* F1: uebersprungenes Gericht - das Dashboard muss das sagen,
                    sonst wirkt der Plan wie nicht gespeichert. BUG-3: Ein
                    Reste-Tag aendert die Einkaufsliste nicht, der Text darf
                    das auch nicht behaupten. */}
                {m.status === "skipped" ? (
                  <p className="text-sm font-medium text-sprossa-ink">
                    {m.is_repeat
                      ? "Reste ausgelassen – die Einkaufsliste bleibt unverändert."
                      : "Heute kochst du selbst – dieses Gericht ist übersprungen. Seine Zutaten stehen nicht auf der Einkaufsliste."}
                  </p>
                ) : (
                  <p className="text-sm text-sprossa-muted-strong">
                    {minuten > 0 ? `${minuten} Minuten` : "Zeit wird geladen …"}
                    {portionen ? ` · ${formatPortions(portionen)} Portionen` : ""}
                  </p>
                )}
                <div className="mt-1 flex flex-wrap items-center gap-2">
                {m.recipe_id && m.status !== "skipped" && (
                  <Link
                    // SPR-005: Multiplier mitgeben – das Rezept zeigte sonst
                    // die Basisportionen (4) statt der Planportionen (6,7).
                    href={`/dashboard/recipes/${m.recipe_id}?multiplier=${Number(m.servings_multiplier ?? 1) || 1}`}
                    className="mt-1 inline-flex min-h-11 w-fit items-center rounded-xl bg-sprossa-green px-5 py-2.5 font-bold text-white hover:bg-sprossa-dark"
                  >
                    Rezept öffnen
                  </Link>
                )}
                {m.plan_id && (
                  <button
                    onClick={() => heuteSkip(m.status !== "skipped")}
                    disabled={skipBusy}
                    title={
                      m.status === "skipped"
                        ? "Gericht wieder einplanen"
                        : m.is_repeat
                          ? "Reste auslassen – die Einkaufsliste bleibt unverändert"
                          : "Selbst kochen – die Zutaten verschwinden aus der Einkaufsliste"
                    }
                    className="inline-flex min-h-11 items-center rounded-xl border border-sprossa-muted/40 px-4 py-2.5 text-sm font-semibold text-sprossa-muted hover:border-sprossa-muted hover:text-sprossa-ink disabled:opacity-50"
                  >
                    {skipBusy ? "…" : m.status === "skipped" ? "Doch kochen" : "Selbst kochen"}
                  </button>
                )}
                </div>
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
      </div>

      {/* F3: Nährwerte der Woche. Bewusst als „je geplanter Mahlzeit" — Sprossa
          plant das Abendessen, eine Tagesbilanz waere eine falsche Aussage. */}
      {naehrwerte && naehrwerte.avg_kcal != null && (
        <section
          aria-labelledby="wochen-naehrwerte"
          className="mb-8 rounded-xl border border-sprossa-ink/10 bg-white p-4"
        >
          <p
            id="wochen-naehrwerte"
            className="text-xs font-semibold uppercase tracking-wide text-sprossa-muted"
          >
            {/* NUT-011: Der Wert ist der Durchschnitt pro Kopf (Kinder
                anteilig), nicht je Portion — die Rezeptseite nennt 560, hier
                standen 412 kcal unter der Überschrift „pro Portion". */}
            Nährwerte je geplanter Mahlzeit · im Schnitt je Person (Kinder anteilig)
          </p>
          <div className="mt-2 flex flex-wrap items-baseline gap-x-6 gap-y-1">
            <span className="font-display text-2xl font-semibold text-sprossa-ink">
              ca. {Math.round((naehrwerte.avg_kcal ?? 0) / 10) * 10} kcal
            </span>
            <span className="text-sm text-sprossa-muted">
              Protein ca. {Math.round(naehrwerte.avg_protein ?? 0)} g · Kohlenhydrate ca.{" "}
              {Math.round(naehrwerte.avg_carbs ?? 0)} g · Fett ca.{" "}
              {Math.round(naehrwerte.avg_fat ?? 0)} g
            </span>
          </div>
          <p className="mt-2 text-xs text-sprossa-muted">
            {naehrwerte.evaluated_meals ?? naehrwerte.planned_meals} von{" "}
            {naehrwerte.planned_meals} geplanten Mahlzeiten ausgewertet, für{" "}
            {naehrwerte.persons} Personen – Kinder zählen mit ihrem
            Portionsfaktor.{" "}
            {naehrwerte.is_estimate
              ? "Schätzung: einzelne Zutaten ohne hinterlegte Werte."
              : "Alle Zutaten mit hinterlegten Werten."}{" "}
            Näherungswerte, keine Nährwertkennzeichnung.
          </p>
        </section>
      )}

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
            const datum = meal?.date
              ? `${meal.date.slice(8, 10)}.${meal.date.slice(5, 7)}.`
              : null;
            return (
              <div key={day} className="border-b border-sprossa-ink/10 last:border-b-0">
                {meal?.recipe_id ? (
                  // SPR-005: Jeder Eintrag der Wochenvorschau öffnet das Rezept
                  // mit dem Plan-Multiplier – vorher war nur der Titel ein
                  // Link ohne Multiplier (Rezept zeigte dadurch 4 statt 6,7).
                  <Link
                    href={`/dashboard/recipes/${meal.recipe_id}?multiplier=${meal.multiplier ?? 1}`}
                    className="flex min-h-11 flex-wrap items-center justify-between gap-2 rounded-lg px-1 py-2 hover:bg-sprossa-sage/60"
                  >
                    <span className="font-medium text-sprossa-ink">
                      {day}
                      {datum && (
                        <span className="ml-1.5 text-xs font-normal text-sprossa-muted">{datum}</span>
                      )}
                    </span>
                    <span className="text-sm text-sprossa-muted">
                      {meal.status === "skipped" ? "🍳 " : "🍽 "}
                      <span className={meal.status === "skipped" ? "line-through decoration-sprossa-muted/50" : undefined}>
                        {meal.meal}
                      </span>
                      {meal.status === "skipped" ? (
                        // BUG-6: Nur das Gericht ist durchgestrichen - der
                        // Zusatz sagt ja, dass stattdessen gekocht wird.
                        <span className="ml-1 text-xs font-semibold text-sprossa-ink">
                          {meal.isRepeat ? "· Reste ausgelassen" : "· selbst kochen"}
                        </span>
                      ) : meal.servings ? (
                        <span className="text-sprossa-muted/70"> · {formatPortions(meal.servings)} Port.</span>
                      ) : null}
                    </span>
                  </Link>
                ) : (
                  <div className="flex min-h-11 flex-wrap items-center justify-between gap-2 px-1 py-2">
                    <span className="font-medium text-sprossa-ink">
                      {day}
                      {datum && (
                        <span className="ml-1.5 text-xs font-normal text-sprossa-muted">{datum}</span>
                      )}
                    </span>
                    <span className="text-sm text-sprossa-muted">
                      {meal ? <>🍽 {meal.meal}</> : "📅 Noch kein Plan"}
                    </span>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>

      {/* SPR-015: Nur noch EIN primärer Abschluss-CTA – die Ziele Einkauf,
          Rezepte und Plan stehen in der persistenten Navigation, der frühere
          zweite Link-Block wiederholte sie. */}
      <div className="flex flex-wrap justify-center gap-4">
        <Link href="/dashboard/plan" className="inline-flex min-h-11 items-center rounded-xl bg-sprossa-green px-6 py-3 font-bold text-white hover:bg-sprossa-dark">
          📅 Monatsplan ansehen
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
