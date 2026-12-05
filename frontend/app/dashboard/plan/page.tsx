"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import SprossMark from "../../SprossMark";
import { authHeaders, getApiBase } from "../../lib/auth";
import { trackEvent } from "../../lib/analytics";
import { germanMonthYear } from "../../lib/dates";
import { CalendarDays } from "lucide-react";
const dayNames = ["Montag","Dienstag","Mittwoch","Donnerstag","Freitag","Samstag","Sonntag"];

/**
 * Backend akzeptiert nur aktuellen und naechsten Monat (sonst 422).
 * Jahresueberlauf: im Dezember ist der naechste Monat Januar des Folgejahres.
 */
function allowedMonths(): { month: number; year: number }[] {
  const now = new Date();
  const next = new Date(now.getFullYear(), now.getMonth() + 1, 1);
  return [
    { month: now.getMonth() + 1, year: now.getFullYear() },
    { month: next.getMonth() + 1, year: next.getFullYear() },
  ];
}

/** Portionsskalierung: total_portions / recipe.servings, deutsches Komma. */
function scaledServingsLabel(slot: any): string {
  const multiplier = Number(slot?.servings_multiplier ?? 1);
  const base = Number(slot?.recipe_servings);
  // Toleranz gegen Float-Rauschen (1.0000000001 soll nicht als Skalierung gelten)
  if (!Number.isFinite(multiplier) || Math.abs(multiplier - 1) < 1e-6) return "";
  if (!Number.isFinite(base)) return "";
  const scaled = base * multiplier;
  if (!Number.isFinite(scaled)) return "";
  return `angepasst: ${scaled.toFixed(1).replace(".", ",")} Portionen`;
}

export default function PlanPage() {
  const router = useRouter();
  const [plans, setPlans] = useState<any[]>([]);
  const [activePlanId, setActivePlanId] = useState<string | null>(null);
  const [activePlanLabel, setActivePlanLabel] = useState("–");
  const [weeks, setWeeks] = useState<any[]>([]);
  const [selectedWeek, setSelectedWeek] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [swappingSlotId, setSwappingSlotId] = useState<string | null>(null);
  const [swapError, setSwapError] = useState("");
  // F-11: Die Generierung dauert ~10 s. Ohne Rueckmeldung wirkt das wie ein
  // Haenger - besonders auf dem Handy, wo kein Fortschrittsbalken des
  // Browsers erscheint.
  const [genPhase, setGenPhase] = useState<string | null>(null);
  // B-17: eigener Dialog statt window.confirm - der native Dialog blockiert
  // den Tab (auf dem Handy wirkt das wie ein Systemfehler).
  const [confirmReq, setConfirmReq] = useState<
    { text: string; hint?: string; resolve: (v: boolean) => void } | null
  >(null);
  const askConfirm = (text: string, hint?: string) =>
    new Promise<boolean>((resolve) => setConfirmReq({ text, hint, resolve }));
  const answerConfirm = (value: boolean) => {
    confirmReq?.resolve(value);
    setConfirmReq(null);
  };
  const monthOptions = allowedMonths();
  const [genMonth, setGenMonth] = useState(monthOptions[0].month);
  const [genYear, setGenYear] = useState(monthOptions[0].year);

  useEffect(() => {
    loadData();
  }, []);

  async function loadData(preferred?: { month: number; year: number }) {
    try {
      const r = await fetch(`${getApiBase()}/plans`, { headers: authHeaders() });
      if (!r.ok) { setLoading(false); return; }
      const data: any[] = await r.json();
      setPlans(data);

      // Bevorzugt: explizit angeforderter Plan (z. B. gerade generiert),
      // dann aktueller Monat, sonst der erste Plan.
      const now = new Date();
      const currentMonth = now.getMonth() + 1;
      const currentYear = now.getFullYear();
      let target = preferred
        ? data.find(p => p.month === preferred.month && p.year === preferred.year)
        : undefined;
      if (!target) target = data.find(p => p.month === currentMonth && p.year === currentYear);
      if (!target && data.length > 0) target = data[0];
      if (target) await selectPlan(target);
    } catch(e) { setError("Fehler beim Laden der Pläne"); }
    setLoading(false);
  }

  async function selectPlan(p: any) {
    setActivePlanId(p.id);
    setActivePlanLabel(germanMonthYear(p.month, p.year));
    try {
      const r = await fetch(`${getApiBase()}/plans/${p.id}/weeks`, { headers: authHeaders() });
      const w = r.ok ? await r.json() : [];
      setWeeks(w);
      // F-01: Standard ist die WOCHE, in der wir gerade sind - nicht die erste
      // des Monats. Ein Plan, der im November in der Kalenderwoche 44 aufschlaegt,
      // obwohl heute KW 48 ist, wirkt wie ein Fehler.
      const heute = new Date();
      heute.setHours(0, 0, 0, 0);
      const aktuell = (w as any[]).findIndex((x) => {
        if (!x?.start_date) return false;
        const start = new Date(`${x.start_date}T00:00:00`);
        const ende = new Date(start);
        ende.setDate(ende.getDate() + 7);
        return heute >= start && heute < ende;
      });
      setSelectedWeek(aktuell >= 0 ? aktuell : 0);
    } catch(e) { setError("Fehler beim Laden der Pläne"); }
  }

  async function generatePlan() {
    // Prüfe ob schon ein Plan für die Auswahl existiert (Backend macht Upsert)
    const existing = plans.find(p => p.month === genMonth && p.year === genYear);
    const label = germanMonthYear(genMonth, genYear);
    const action = existing ? "aktualisiert" : "generiert";
    if (existing) {
      const ok = await askConfirm(
        `Für ${label} existiert bereits ein Plan.`,
        "Beim Fortfahren wird er aktualisiert: bereits getauschte Gerichte und Häkchen auf der Einkaufsliste gehen verloren.",
      );
      if (!ok) return;
    } else {
      const ok = await askConfirm(`Neuen Plan für ${label} generieren?`);
      if (!ok) return;
    }

    setLoading(true);
    setError("");
    const phasen = [
      "Passende Gerichte auswählen …",
      "Auf die Woche verteilen …",
      "Einkaufsliste zusammenstellen …",
      "Fast fertig …",
    ];
    let phaseIdx = 0;
    setGenPhase(phasen[0]);
    const phaseTimer = setInterval(() => {
      phaseIdx = Math.min(phaseIdx + 1, phasen.length - 1);
      setGenPhase(phasen[phaseIdx]);
    }, 2600);
    try {
      const res = await fetch(`${getApiBase()}/plans/generate`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...authHeaders() },
        // Beim Aktualisieren neu mischen: ohne "reshuffle" liefert der
        // deterministische Seed exakt denselben Plan ("Gerichte ändern sich nicht").
        body: JSON.stringify({ month: genMonth, year: genYear, reshuffle: Boolean(existing) }),
      });
      if (!res.ok) {
        // 422 (Monats-Scope) / 400 (keine saisonal passenden Rezepte):
        // detail-Text der API direkt anzeigen statt generischem Fehler.
        const err = await res.json().catch(() => ({} as any));
        const detail = Array.isArray(err?.detail)
          ? err.detail.map((d: any) => d?.msg ?? String(d)).join("; ")
          : err?.detail;
        setError(
          detail
            ? `Plan für ${label} konnte nicht ${action} werden: ${detail}`
            : `Plan für ${label} konnte nicht ${action} werden.`
        );
        clearInterval(phaseTimer);
        setGenPhase(null);
        setLoading(false);
        return;
      }
      trackEvent("plan_generated", { month: genMonth, year: genYear, action });
      await loadData({ month: genMonth, year: genYear });
    } catch(e) { setError("Fehler beim Laden der Pläne"); }
    clearInterval(phaseTimer);
    setGenPhase(null);
    setLoading(false);
  }

  // F-04: Erst auswaehlen, dann tauschen - und rueckgaengig machen koennen.
  const [swapSheet, setSwapSheet] = useState<{
    slotId: string; loading: boolean; options: any[]; error: string;
  } | null>(null);
  const [undoInfo, setUndoInfo] = useState<
    { slotId: string; recipeId: string; title: string } | null
  >(null);

  async function openSwapSheet(slotId: string) {
    if (!activePlanId) return;
    setSwapSheet({ slotId, loading: true, options: [], error: "" });
    try {
      const r = await fetch(
        `${getApiBase()}/plans/${activePlanId}/slots/${slotId}/alternatives?limit=3`,
        { headers: authHeaders() },
      );
      if (!r.ok) throw new Error("load");
      const options = await r.json();
      setSwapSheet({
        slotId,
        loading: false,
        options: Array.isArray(options) ? options : [],
        error: !options || options.length === 0 ? "Für diesen Tag gibt es gerade keine passende Alternative." : "",
      });
    } catch {
      setSwapSheet({
        slotId, loading: false, options: [],
        error: "Alternativen konnten nicht geladen werden.",
      });
    }
  }

  async function handleSwap(slotId: string, recipeId?: string, still = false) {
    if (!activePlanId) return;
    const alteSlot = weeks.flatMap((w: any) => w.meal_slots || []).find((s: any) => s.id === slotId);
    setSwappingSlotId(slotId);
    setSwapError("");
    try {
      const r = await fetch(`${getApiBase()}/plans/${activePlanId}/slots/${slotId}/swap`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...authHeaders() },
        body: JSON.stringify(recipeId ? { recipe_id: recipeId } : {}),
      });
      if (!r.ok) {
        const err = await r.json().catch(() => ({}));
        setSwapError(err.detail || "Tauschen fehlgeschlagen. Bitte erneut versuchen.");
        return;
      }
      const updated = await r.json();
      setWeeks(prev => prev.map(w => ({
        ...w,
        meal_slots: (w.meal_slots || []).map((s: any) =>
          s.id === updated.id
            ? {
                ...s,
                recipe_id: updated.recipe?.id ?? updated.recipe_id ?? s.recipe_id,
                recipe_title: updated.recipe?.title ?? updated.recipe_title ?? s.recipe_title,
                // Die API liefert recipe.servings und portions - vorher wurden
                // hier zwei nicht existierende Felder gelesen, wodurch nach
                // dem Tausch die Portionsangabe des alten Gerichts stehenblieb.
                servings_multiplier: updated.portions ?? s.servings_multiplier,
                recipe_servings: updated.recipe?.servings ?? s.recipe_servings,
              }
            : s
        ),
      })));
      if (alteSlot && !still) {
        // Beim Rueckgaengigmachen keinen neuen Toast aufziehen - sonst
        // liesse sich endlos hin- und herschalten.
        setUndoInfo({ slotId, recipeId: alteSlot.recipe_id, title: alteSlot.recipe_title });
        trackEvent("meal_swapped", { von: alteSlot.recipe_title });
      }
      setSwapSheet(null);
    } catch (e) {
      setSwapError("Netzwerkfehler beim Tauschen.");
    } finally {
      setSwappingSlotId(null);
    }
  }

  // Der Toast verschwindet von selbst - vorher blieb er bis zur naechsten
  // Aktion stehen und verdeckte auf dem Handy die Tab-Leiste.
  useEffect(() => {
    if (!undoInfo) return;
    const timer = setTimeout(() => setUndoInfo(null), 6000);
    return () => clearTimeout(timer);
  }, [undoInfo]);

  async function undoSwap() {
    if (!undoInfo) return;
    const info = undoInfo;
    setUndoInfo(null);
    await handleSwap(info.slotId, info.recipeId, true);
  }

  function currentCW() { const d=new Date(); const s=d.getTime(); const y=d.getFullYear(); const jan1=new Date(y,0,1); const days=Math.floor((s-jan1.getTime())/86400000); return Math.ceil((days+jan1.getDay()+1)/7); }

  // F-11: Waehrend der Generierung den Fortschritt zeigen statt eines
  // leeren Skeletons - der Vorgang dauert rund zehn Sekunden.
  if (loading && genPhase) return (
    <section className="py-8">
      <div className="mx-auto max-w-md rounded-2xl border border-sprossa-ink/10 bg-white p-8 text-center">
        <div className="mx-auto mb-5 size-10 animate-spin rounded-full border-4 border-sprossa-green/20 border-t-sprossa-green" />
        <p className="font-display text-lg font-semibold text-sprossa-ink">{genPhase}</p>
        <p className="mt-2 text-sm text-sprossa-muted">
          Das dauert ein paar Sekunden. Bitte nicht schließen.
        </p>
        <div className="mt-6 space-y-2">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="h-8 animate-pulse rounded-lg bg-sprossa-muted/10" />
          ))}
        </div>
      </div>
    </section>
  );

  if (loading) return (
    <section className="py-8">
      <div className="p-8 space-y-4">
        {[1, 2, 3].map((i) => (
          <div key={i} className="animate-pulse bg-sprossa-muted/10 rounded-xl h-24" />
        ))}
      </div>
    </section>
  );

  return (
    <section className="py-8">
      <div className="mb-4"><Link href="/dashboard" className="inline-flex min-h-[44px] items-center text-sprossa-green text-sm">← Dashboard</Link></div>

      <div className="mb-6 flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
        <h1 className="flex items-center gap-2 font-display text-3xl font-bold text-sprossa-ink"><SprossMark size={26} color="#3A7D44" /><span>{activePlanLabel}</span></h1>
        <div className="flex flex-wrap items-center gap-2">
          <label className="flex items-center gap-1 text-sm text-sprossa-muted">
            <span className="sr-only">Monat</span>
            <select
              value={`${genYear}-${String(genMonth).padStart(2, "0")}`}
              onChange={(e) => {
                const [year, month] = e.target.value.split("-").map(Number);
                setGenYear(year);
                setGenMonth(month);
              }}
              className="rounded-xl border border-sprossa-muted/20 bg-white px-3 py-2 text-sm text-sprossa-ink"
            >
              {monthOptions.map((o) => (
                <option
                  key={`${o.year}-${o.month}`}
                  value={`${o.year}-${String(o.month).padStart(2, "0")}`}
                >
                  {germanMonthYear(o.month, o.year)}
                </option>
              ))}
            </select>
          </label>
          <button onClick={generatePlan} className="rounded-xl bg-sprossa-green px-4 py-2 font-bold text-white hover:bg-sprossa-dark">
            {plans.some(p => p.month === genMonth && p.year === genYear)
              ? `${germanMonthYear(genMonth, genYear)} aktualisieren`
              : `Plan für ${germanMonthYear(genMonth, genYear)} generieren`}
          </button>
        </div>
      </div>
      {plans.some(p => p.month === genMonth && p.year === genYear) && (
        <p className="mb-4 text-sm text-sprossa-muted">
          Für {germanMonthYear(genMonth, genYear)} existiert bereits ein Plan – er wird aktualisiert.
        </p>
      )}

      {error && (
        <div className="mb-4 rounded-lg bg-sprossa-error/10 border border-sprossa-error p-3 text-sm text-sprossa-error font-medium">
          {error}
        </div>
      )}

      {/* Archiv: Letzte 12 Pläne */}
      {plans.length > 0 && (
        <div className="mb-4 flex flex-wrap gap-2">
          {plans.filter((_, i) => i < 12).map(p => {
            const label = germanMonthYear(p.month, p.year);
            const now = new Date();
            const isCurrent = p.month === now.getMonth() + 1 && p.year === now.getFullYear();
            return (
              <button key={p.id} onClick={() => selectPlan(p)}
                className={`min-h-[44px] rounded-lg px-3 text-sm font-bold ${activePlanId===p.id ? "bg-sprossa-green text-white" : isCurrent ? "bg-sprossa-dark text-white" : "border border-sprossa-muted/30 text-sprossa-ink"}`}>
                {label}{isCurrent ? " ★" : ""}
              </button>
            );
          })}
        </div>
      )}

      {/* Keine Pläne */}
      {plans.length === 0 && (
        <div className="rounded-xl border border-sprossa-ink/10 bg-white p-8 text-center">
          <CalendarDays className="mx-auto mb-3 size-8 text-sprossa-green" aria-hidden="true" />
          <p className="font-display text-lg font-semibold text-sprossa-ink">Noch keine Pläne</p>
          <p className="mx-auto mt-1 mb-4 max-w-sm text-sm text-sprossa-muted">
            Wähle einen Monat – die Gerichte richten sich nach euren Küchen,
            eurem Zeitbudget und den Allergien im Haushalt.
          </p>
          <button onClick={generatePlan} className="rounded-xl bg-sprossa-green px-6 py-2 font-bold text-white"><CalendarDays className="inline size-4 align-[-2px]" aria-hidden="true" /> Ersten Plan generieren</button>
        </div>
      )}

      {/* Wochen */}
      {weeks.length > 0 && (
        <div className="mb-4 flex flex-wrap gap-2">
          {weeks.map((w,i) => (
            <button key={i} onClick={()=>setSelectedWeek(i)}
              // min-h 44px: Wochen-Chips sind die Hauptnavigation auf dem Handy
              className={`min-h-[44px] rounded-lg px-4 text-sm ${selectedWeek===i?"bg-sprossa-green text-white":"border border-sprossa-muted/30 text-sprossa-ink"}`}>
              Woche {w.week_number}
            </button>
          ))}
        </div>
      )}

      {/* Slots */}
      {swapError && (
        <div className="mb-3 rounded-lg bg-sprossa-error/10 border border-sprossa-error p-3 text-sm text-sprossa-error font-medium">
          {swapError}
        </div>
      )}
      {weeks.length > selectedWeek && weeks[selectedWeek] && (
        <div className="rounded-xl border border-sprossa-ink/10 bg-white p-4">
          {(weeks[selectedWeek].meal_slots||[])
            .slice()
            .sort((a: any, b: any) => a.day_of_week - b.day_of_week)
            .map((s:any) => {
            const scaled = scaledServingsLabel(s);
            return (
              <div key={s.id} className="flex justify-between items-center border-b border-sprossa-ink/10 py-2">
                <span className="font-medium text-sprossa-ink">
                  {(() => {
                    // S-01: Wochentag aus dem echten Datum ableiten
                    // (Fallback: day_of_week).
                    if (s.date) {
                      const d = new Date(`${s.date}T00:00:00`);
                      if (!Number.isNaN(d.getTime())) return dayNames[(d.getDay() + 6) % 7];
                    }
                    return dayNames[s.day_of_week - 1] || s.day_of_week;
                  })()}
                  {(() => {
                    // F-03/S-01: Das echte Datum statt nur des Wochentags -
                    // sonst steht "Montag" ueber einem Dienstag, wenn der
                    // Monat nicht an einem Montag beginnt.
                    let d: Date | null = null;
                    if (s.date) {
                      d = new Date(`${s.date}T00:00:00`);
                    } else {
                      const ws = weeks[selectedWeek]?.start_date;
                      if (ws) {
                        d = new Date(`${ws}T00:00:00`);
                        d.setDate(d.getDate() + (s.day_of_week - 1));
                      }
                    }
                    if (!d || Number.isNaN(d.getTime())) return null;
                    const planMonat = plans.find((p: any) => p.id === activePlanId)?.month;
                    const fremderMonat = planMonat != null && d.getMonth() + 1 !== planMonat;
                    return (
                      <span className="ml-1.5 text-xs font-normal text-sprossa-muted">
                        {String(d.getDate()).padStart(2, "0")}.
                        {String(d.getMonth() + 1).padStart(2, "0")}.
                        {fremderMonat ? " (anderer Monat)" : ""}
                      </span>
                    );
                  })()}
                </span>
                <div className="flex flex-wrap items-center justify-end gap-2">
                  <a href={"/dashboard/recipes/"+s.recipe_id+"?multiplier="+(s.servings_multiplier ?? 1)} className="text-sm font-medium text-sprossa-green hover:underline hover:text-sprossa-dark transition-colors">
                    {s.is_repeat ? "🔄 " : "🍽 "}{s.recipe_title || "Rezept wird geladen…"}
                  </a>
                  {scaled && (
                    <span className="rounded-md bg-sprossa-sage px-2 py-0.5 text-xs font-medium text-sprossa-dark">
                      {scaled}
                    </span>
                  )}
                  <button
                    onClick={() => openSwapSheet(s.id)}
                    disabled={swappingSlotId === s.id}
                    // min-h 44px: mit dem Wagen in der Hand trifft niemand 26 px
                    className="min-h-[44px] rounded-lg border border-sprossa-green px-3 text-xs font-bold text-sprossa-green hover:bg-sprossa-green hover:text-white disabled:opacity-50 transition-colors"
                  >
                    {swappingSlotId === s.id ? "…" : "Tauschen"}
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}
      {/* F-04: Auswahl-Sheet statt sofortigem Zufallstausch */}
      {swapSheet && (
        <div
          className="fixed inset-0 z-50 flex items-end justify-center bg-sprossa-ink/40 sm:items-center"
          role="dialog"
          aria-modal="true"
          onClick={() => setSwapSheet(null)}
        >
          <div
            className="w-full max-w-lg rounded-t-2xl bg-white p-5 shadow-xl sm:rounded-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <h2 className="font-display text-xl font-bold text-sprossa-ink">
              Anderes Gericht wählen
            </h2>
            {swapSheet.loading && (
              <p className="mt-3 text-sm text-sprossa-muted">Alternativen werden geladen …</p>
            )}
            {swapSheet.error && (
              <p className="mt-3 text-sm text-sprossa-error">{swapSheet.error}</p>
            )}
            <div className="mt-3 space-y-2">
              {swapSheet.options.map((o: any) => (
                <button
                  key={o.recipe_id}
                  onClick={() => handleSwap(swapSheet.slotId, o.recipe_id)}
                  disabled={swappingSlotId === swapSheet.slotId}
                  className="flex w-full items-center gap-3 rounded-xl border border-sprossa-ink/10 p-3 text-left hover:border-sprossa-green disabled:opacity-50"
                >
                  {o.image_url && (
                    <img src={o.image_url} alt="" className="size-14 shrink-0 rounded-lg object-cover" />
                  )}
                  <span className="flex-1">
                    <span className="block font-medium text-sprossa-ink">{o.title}</span>
                    <span className="text-xs text-sprossa-muted">
                      {o.minutes > 0 ? `${o.minutes} Minuten` : "Zeit unbekannt"}
                      {o.cook_once ? " · Cook-Once" : ""}
                    </span>
                  </span>
                </button>
              ))}
            </div>
            <button
              onClick={() => setSwapSheet(null)}
              className="mt-4 w-full rounded-xl border-2 border-sprossa-muted/30 px-4 py-3 font-semibold text-sprossa-ink"
            >
              Abbrechen
            </button>
          </div>
        </div>
      )}

      {/* F-04: Rueckgaengig nach dem Tausch */}
      {undoInfo && (
        <div
          role="status"
          aria-live="polite"
          className="fixed inset-x-4 bottom-24 z-40 mx-auto flex max-w-md items-center justify-between gap-3 rounded-xl bg-sprossa-ink px-4 py-3 text-white shadow-lg sm:bottom-6"
        >
          <span className="text-sm">„{undoInfo.title}" ersetzt</span>
          <button
            onClick={undoSwap}
            className="shrink-0 rounded-lg bg-white/15 px-3 py-1.5 text-sm font-bold hover:bg-white/25"
          >
            Rückgängig
          </button>
        </div>
      )}

      {confirmReq && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-sprossa-ink/40 px-4"
          role="dialog"
          aria-modal="true"
          aria-labelledby="confirm-title"
        >
          <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl">
            <h2 id="confirm-title" className="font-display text-xl font-bold text-sprossa-ink">
              {confirmReq.text}
            </h2>
            {confirmReq.hint && (
              <p className="mt-3 text-sm leading-relaxed text-sprossa-muted-strong">
                {confirmReq.hint}
              </p>
            )}
            <div className="mt-6 flex gap-3">
              <button
                onClick={() => answerConfirm(false)}
                className="flex-1 rounded-xl border-2 border-sprossa-muted/30 px-4 py-3 font-semibold text-sprossa-ink"
              >
                Abbrechen
              </button>
              <button
                onClick={() => answerConfirm(true)}
                className="flex-1 rounded-xl bg-sprossa-green px-4 py-3 font-bold text-white hover:bg-sprossa-dark"
              >
                Fortfahren
              </button>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
