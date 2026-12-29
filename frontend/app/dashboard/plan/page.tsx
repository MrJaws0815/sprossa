"use client";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import SprossMark from "../../SprossMark";
import { authHeaders, getApiBase } from "../../lib/auth";
import { trackEvent } from "../../lib/analytics";
import { germanMonthYear, kwRange } from "../../lib/dates";
import { istAktuellerMonat, monatAuswahl, monatsSchluessel, sortierePlaene } from "../../../lib/plans";
import { formatNumber, formatPortions } from "../../lib/numbers";
import { ArrowLeftRight, CalendarDays, CircleSlash, RotateCcw } from "lucide-react";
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
  return `angepasst: ${formatPortions(scaled)} Portionen`;
}

/** SPR-024: Wochen-Chips heissen überall „KW 51 · 14.–20.12.". */
function weekLabel(w: any): string {
  if (w?.start_date) {
    const start = new Date(`${w.start_date}T00:00:00`);
    if (!Number.isNaN(start.getTime())) return kwRange(start);
  }
  return `KW ${w?.cw ?? w?.week_number}`;
}

/** Das laufende Kalenderdatum (ohne Uhrzeit) – für „liegt heute in dieser Woche?". */
function heute0(): Date {
  const d = new Date();
  d.setHours(0, 0, 0, 0);
  return d;
}

function wocheEnthaeltHeute(w: any): boolean {
  if (!w?.start_date) return false;
  const start = new Date(`${w.start_date}T00:00:00`);
  if (Number.isNaN(start.getTime())) return false;
  const ende = new Date(start);
  ende.setDate(ende.getDate() + 7);
  const heute = heute0();
  return heute >= start && heute < ende;
}

/**
 * SPR-008: Ein Reste-Slot ist die Mahlzeit vom Vortag. Der Text nennt den
 * Quelltag („Reste von Montag") statt nur eines 🔄-Icons – die Logik bleibt
 * unverändert, nur die Beschreibung ist eindeutig.
 */
function resteVonLabel(s: any): string {
  let d: Date | null = null;
  if (s?.date) d = new Date(`${s.date}T00:00:00`);
  if (!d || Number.isNaN(d.getTime())) return "Reste vom Vortag";
  d.setDate(d.getDate() - 1);
  return `Reste von ${dayNames[(d.getDay() + 6) % 7]}`;
}

/** SPR-008: Legende für die Slot-Zeile – „🔄 = Reste vom Vortag". */
function ResteLegende() {
  return (
    <p className="mb-2 text-xs text-sprossa-muted">
      <span className="rounded bg-sprossa-sage px-1.5 py-0.5 text-sprossa-dark">Reste von …</span>{" "}
      = Gericht vom Vortag, wird erneut serviert.
    </p>
  );
}

export default function PlanPage() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const [plans, setPlans] = useState<any[]>([]);
  const [activePlanId, setActivePlanId] = useState<string | null>(null);
  const [activePlanLabel, setActivePlanLabel] = useState("–");
  const [weeks, setWeeks] = useState<any[]>([]);
  const [selectedWeek, setSelectedWeek] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [swappingSlotId, setSwappingSlotId] = useState<string | null>(null);
  // F1: Gericht ueberspringen ("heute kochen wir selbst")
  const [skippingSlotId, setSkippingSlotId] = useState<string | null>(null);
  // BUG-1: Wenn der Restetag mit uebersprungen wurde, muss das sichtbar sein.
  const [skipHinweis, setSkipHinweis] = useState("");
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
  // SPR-010: EIN Steuerelement. Monat und Jahr leben nur noch in diesem
  // Zustand; der frühere <select> daneben war die zweite, nur einseitig
  // gekoppelte Quelle.
  const [genMonth, setGenMonth] = useState(monthOptions[0].month);
  const [genYear, setGenYear] = useState(monthOptions[0].year);

  // SPR-011: eigener Neuplanungs-Dialog mit konkreten Zahlen und Optionen.
  const [regen, setRegen] = useState<null | {
    planId: string;
    label: string;
    dishes: number | null;
    checked: number | null;
    counting: boolean;
    nurAbMorgen: boolean;
    swapsBehalten: boolean;
    laufenderMonat: boolean;
  }>(null);
  // SPR-011: Toast nach der Neuplanung ("Dezember 2026 neu geplant").
  const [regenToast, setRegenToast] = useState<string | null>(null);
  // F4/BUG-4: Meldung, wenn der Favorit nicht gespeichert werden konnte.
  const [favoritFehler, setFavoritFehler] = useState("");
  // F4/OPT-8: Rezepte, deren Favorit gerade gespeichert wird.
  const [favoritLaeuft, setFavoritLaeuft] = useState<Set<string>>(new Set());

  useEffect(() => {
    loadData();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function loadData(preferred?: { month: number; year: number }) {
    try {
      const r = await fetch(`${getApiBase()}/plans`, { headers: authHeaders() });
      if (!r.ok) { setLoading(false); return; }
      const data: any[] = await r.json();
      // SPR-010: Die API liefert Jan, Nov, Dez (Sortierung nach Monat ohne
      // Jahr). Hier chronologisch nach Jahr, dann Monat.
      const sortiert = sortierePlaene(data);
      setPlans(sortiert);

      // Bevorzugt: URL-Parameter ?month=2026-12, dann explizit angeforderter
      // Plan (z. B. gerade generiert), dann aktueller Monat, sonst der erste.
      const now = new Date();
      const currentMonth = now.getMonth() + 1;
      const currentYear = now.getFullYear();
      const ausUrl = searchParams.get("month");
      const [urlYear, urlMonth] = (ausUrl ?? "").split("-").map(Number);
      let target = Number.isFinite(urlMonth)
        ? sortiert.find((p) => p.month === urlMonth && p.year === urlYear)
        : undefined;
      if (!target && preferred) {
        target = sortiert.find((p) => p.month === preferred.month && p.year === preferred.year);
      }
      if (!target) target = sortiert.find((p) => p.month === currentMonth && p.year === currentYear);
      if (!target && sortiert.length > 0) target = sortiert[sortiert.length - 1];
      if (target) {
        await selectPlan(target, Number(searchParams.get("week")) || undefined);
      } else if (Number.isFinite(urlMonth)) {
        setGenMonth(urlMonth);
        setGenYear(urlYear);
        setActivePlanLabel(germanMonthYear(urlMonth, urlYear));
      }
    } catch (e) { setError("Fehler beim Laden der Pläne"); }
    setLoading(false);
  }

  async function selectPlan(p: any, weekNr?: number) {
    setActivePlanId(p.id);
    setActivePlanLabel(germanMonthYear(p.month, p.year));
    setGenMonth(p.month);
    setGenYear(p.year);
    try {
      const r = await fetch(`${getApiBase()}/plans/${p.id}/weeks`, { headers: authHeaders() });
      const w: any[] = r.ok ? await r.json() : [];
      setWeeks(w);
      // F-01: Standard ist die WOCHE, in der wir gerade sind - nicht die erste
      // des Monats. Ein Plan, der im November in der Kalenderwoche 44 aufschlaegt,
      // obwohl heute KW 48 ist, wirkt wie ein Fehler.
      // SPR-010: ?week=3 aus der URL hat Vorrang.
      // BUG-5: Die Einkaufsliste kennt nur die ISO-Kalenderwoche (z. B. 53),
      // der Plan seine interne Nummer (1..5). Beide akzeptieren.
      const ausUrl =
        weekNr != null
          ? (w as any[]).findIndex(
              (x) => Number(x?.week_number) === weekNr || Number(x?.cw) === weekNr,
            )
          : -1;
      const aktuell = (w as any[]).findIndex((x) => wocheEnthaeltHeute(x));
      setSelectedWeek(ausUrl >= 0 ? ausUrl : aktuell >= 0 ? aktuell : 0);
    } catch (e) { setError("Fehler beim Laden der Pläne"); }
  }

  /** Monat ohne bestehenden Plan auswählen (dann kann er generiert werden). */
  function selectMonatOhnePlan(month: number, year: number) {
    setGenMonth(month);
    setGenYear(year);
    setActivePlanId(null);
    setActivePlanLabel(germanMonthYear(month, year));
    setWeeks([]);
    setSelectedWeek(0);
  }

  // SPR-010: Monat/Woche in der URL spiegeln (?month=2026-12&week=3), damit
  // Zurück-Button und geteilte Links denselben Stand zeigen. history.replaceState
  // statt router.replace: kein zusätzlicher Navigations-Zyklus, kein Rerender.
  useEffect(() => {
    if (typeof window === "undefined") return;
    const params = new URLSearchParams(searchParams.toString());
    params.set("month", monatsSchluessel(genMonth, genYear));
    const wn = weeks[selectedWeek]?.week_number;
    if (wn != null) params.set("week", String(wn));
    else params.delete("week");
    const ziel = `/dashboard/plan?${params.toString()}`;
    if (`${window.location.pathname}${window.location.search}` !== ziel) {
      window.history.replaceState(null, "", ziel);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [genMonth, genYear, selectedWeek, weeks]);

  /**
   * SPR-011: konkrete Zahlen für den Bestätigungsdialog.
   * „Gerichte" = Anzahl Mahlzeiten im Zielmonat, „abgehakte Artikel" = Häkchen
   * auf den Einkaufslisten der Wochen dieses Plans. Beides wird gemessen, nicht
   * geschätzt – der Dialog nennt echte Zahlen statt „es geht etwas verloren".
   */
  async function zaehleVerluste(plan: any): Promise<{ dishes: number | null; checked: number | null }> {
    // „Gerichte" = die tatsächlich geplanten Mahlzeiten (Slots). recipe_count
    // der Planliste zählt nur unterschiedliche Rezepte – für den Dialog ist
    // die Zahl der Plätze relevant, die neu gewürfelt werden.
    let dishes: number | null =
      typeof plan?.recipe_count === "number" ? plan.recipe_count : null;
    let checked = 0;
    try {
      const w = await fetch(`${getApiBase()}/plans/${plan.id}/weeks`, { headers: authHeaders() });
      const weeksOfPlan: any[] = w.ok ? await w.json() : [];
      const slots = weeksOfPlan.reduce((n, x) => n + (x?.meal_slots?.length ?? 0), 0);
      if (slots > 0) dishes = slots;
      const cws = new Set(weeksOfPlan.map((x) => Number(x?.cw)).filter((n) => Number.isFinite(n)));
      const gl = await fetch(`${getApiBase()}/grocery-lists`, { headers: authHeaders() });
      const lists: any[] = gl.ok ? await gl.json() : [];
      const passend = (lists || []).filter((l) => cws.has(Number(l?.cw ?? l?.week_number)));
      for (const l of passend) {
        const d = await fetch(`${getApiBase()}/grocery-lists/${l.id}`, { headers: authHeaders() });
        if (!d.ok) continue;
        const full = await d.json();
        checked += (full?.items || []).filter((i: any) => i?.is_checked).length;
      }
    } catch {
      /* Zahlen sind eine Zusatzinfo – der Dialog funktioniert auch ohne */
    }
    return { dishes, checked };
  }

  async function oeffneRegenDialog() {
    const existing = plans.find((p) => p.month === genMonth && p.year === genYear);
    const label = germanMonthYear(genMonth, genYear);
    if (!existing) {
      const ok = await askConfirm(`Neuen Plan für ${label} generieren?`);
      if (!ok) return;
      await generatePlan(label, false);
      return;
    }
    const laufenderMonat =
      existing.month === new Date().getMonth() + 1 && existing.year === new Date().getFullYear();
    setRegen({
      planId: existing.id,
      label,
      dishes: typeof existing.recipe_count === "number" ? existing.recipe_count : null,
      checked: null,
      counting: true,
      nurAbMorgen: laufenderMonat,
      swapsBehalten: false,
      laufenderMonat,
    });
    const zahlen = await zaehleVerluste(existing);
    setRegen((prev) => (prev ? { ...prev, ...zahlen, counting: false } : prev));
  }

  async function generatePlan(label: string, existing: boolean) {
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
        // SPR-011: only_from_tomorrow / keep_swaps sind die beiden Optionen aus
        // dem Dialog (Backend-Unterstützung siehe docs/e2e-fixstatus-w1-frontend.md).
        body: JSON.stringify({
          month: genMonth,
          year: genYear,
          reshuffle: Boolean(existing),
          only_from_tomorrow: Boolean(regen?.nurAbMorgen),
          keep_swaps: Boolean(regen?.swapsBehalten),
        }),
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
            ? `Plan für ${label} konnte nicht ${existing ? "aktualisiert" : "generiert"} werden: ${detail}`
            : `Plan für ${label} konnte nicht ${existing ? "aktualisiert" : "generiert"} werden.`
        );
        clearInterval(phaseTimer);
        setGenPhase(null);
        setLoading(false);
        return;
      }
      trackEvent("plan_generated", { month: genMonth, year: genYear, action: existing ? "aktualisiert" : "generiert" });
      await loadData({ month: genMonth, year: genYear });
      if (existing) {
        // SPR-011: Toast statt stillem Neuaufbau.
        setRegenToast(`${label} neu geplant`);
      }
    } catch (e) { setError("Fehler beim Laden der Pläne"); }
    clearInterval(phaseTimer);
    setGenPhase(null);
    setLoading(false);
  }

  async function regenBestaetigen() {
    if (!regen) return;
    const { label } = regen;
    setRegen(null);
    await generatePlan(label, true);
  }

  useEffect(() => {
    if (!regenToast) return;
    const t = setTimeout(() => setRegenToast(null), 10000);
    return () => clearTimeout(t);
  }, [regenToast]);

  // F-04: Erst auswaehlen, dann tauschen - und rueckgaengig machen koennen.
  const [swapSheet, setSwapSheet] = useState<{
    slotId: string; loading: boolean; options: any[]; error: string;
  } | null>(null);
  // SPR-022: Fokus beim Öffnen in den Dialog, beim Schließen zurück auf den
  // „Tauschen"-Button. Escape und Klick aufs Overlay schließen (der Kochmodus
  // konnte das längst, der Tausch-Dialog nicht).
  const swapDialogRef = useRef<HTMLDivElement | null>(null);
  const swapTriggerRef = useRef<HTMLElement | null>(null);
  const swapOffen = swapSheet !== null;

  function schliesseSwapSheet() {
    setSwapSheet(null);
    // SPR-039: Der Undo-Toast verschwindet mit der nächsten Aktion.
    setUndoInfo(null);
  }

  useEffect(() => {
    if (!swapOffen) {
      // Fokus zurück auf den Button, der den Dialog geöffnet hat.
      const zurueck = swapTriggerRef.current;
      swapTriggerRef.current = null;
      zurueck?.focus?.();
      return;
    }
    swapDialogRef.current?.focus?.();
    const beiTaste = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        setSwapSheet(null);
      }
    };
    window.addEventListener("keydown", beiTaste);
    return () => window.removeEventListener("keydown", beiTaste);
  }, [swapOffen]);
  const [undoInfo, setUndoInfo] = useState<
    { slotId: string; swapId: string | null; recipeId: string; title: string } | null
  >(null);
  // SPR-039/SPR-050: Verlauf je Slot („Zuletzt getauscht"). Bis 21.12. lebte er
  // nur in der Sitzung – ein Reload verlor ihn. Jetzt kommt er zusätzlich aus
  // `GET /plans/<id>/swaps` und wird beim Laden des Plans gemischt.
  const [verlauf, setVerlauf] = useState<
    {
      slotId: string;
      swapId: string | null;
      vonId: string | null;
      vonTitel: string;
      nachTitel: string;
      undoable: boolean;
    }[]
  >([]);

  /**
   * Verlauf frisch vom Server holen. Liefert die Liste zurueck, damit der
   * Aufrufer direkt den passenden Eintrag (mit swapId) weiterverwenden kann.
   * BUG-11: Vorher fehlte die Original-Rezept-ID im Server-Verlauf; nach einem
   * Reload konnte „Original wiederherstellen" deshalb nur raten.
   */
  const ladeVerlauf = useCallback(async (pid: string) => {
    try {
      const r = await fetch(`${getApiBase()}/plans/${pid}/swaps?limit=30`, {
        headers: authHeaders(),
      });
      if (!r.ok) return [];
      const d = await r.json();
      const vomServer = (d.eintraege || [])
        .filter((e: any) => e.to_recipe)
        .map((e: any) => ({
          slotId: String(e.slot_id),
          swapId: e.id ? String(e.id) : null,
          vonId: e.from_recipe_id ? String(e.from_recipe_id) : null,
          vonTitel: e.from_recipe || "?",
          nachTitel: e.to_recipe || "?",
          undoable: Boolean(e.undoable),
        }));
      setVerlauf(vomServer);
      return vomServer as {
        slotId: string;
        swapId: string | null;
        vonId: string | null;
        vonTitel: string;
        nachTitel: string;
        undoable: boolean;
      }[];
    } catch {
      /* Verlauf ist Beiwerk – Fehler bleiben still. */
      return [];
    }
  }, []);

  useEffect(() => {
    if (!activePlanId) return;
    void ladeVerlauf(activePlanId);
  }, [activePlanId, ladeVerlauf]);

  async function openSwapSheet(slotId: string) {
    if (!activePlanId) return;
    // Fokus-Rückweg merken (SPR-022) – der aktive Button ist der „Tauschen"-
    // Knopf der Zeile.
    swapTriggerRef.current =
      (document.activeElement as HTMLElement | null) ?? null;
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
      // BUG-8: Nach einem Tausch aendern sich Nachbarzeile und Reste-Kennzeichen
      // mit (Kochtag <-> Restetag, Mengen beider Tage). Deshalb die Woche
      // frisch vom Server holen statt nur den geklickten Slot zu patchen -
      // sonst zeigte der Plan bis zum Neuladen einen Zwischenstand.
      const wRes = await fetch(`${getApiBase()}/plans/${activePlanId}/weeks`, {
        headers: { ...authHeaders() },
      });
      if (wRes.ok) setWeeks(await wRes.json());

      // Verlauf neu laden: der frische Eintrag traegt die swapId, mit der sich
      // der Tausch exakt rueckgaengig machen laesst (BUG-11).
      const frisch = await ladeVerlauf(activePlanId);
      if (alteSlot && !still) {
        const eintrag = frisch.find((v) => v.slotId === slotId);
        // Beim Rueckgaengigmachen keinen neuen Toast aufziehen - sonst
        // liesse sich endlos hin- und herschalten.
        setUndoInfo({
          slotId,
          swapId: eintrag?.swapId ?? null,
          recipeId: alteSlot.recipe_id,
          title: alteSlot.recipe_title,
        });
        trackEvent("meal_swapped", { von: alteSlot.recipe_title });
      }
      setSwapSheet(null);
    } catch (e) {
      setSwapError("Netzwerkfehler beim Tauschen.");
    } finally {
      setSwappingSlotId(null);
    }
  }

  /** F1: Slot ueberspringen bzw. rueckgaengig machen. */
  async function handleSkip(slotId: string, skip: boolean) {
    if (!activePlanId) return;
    setSkippingSlotId(slotId);
    setSwapError("");
    try {
      const r = await fetch(
        `${getApiBase()}/plans/${activePlanId}/slots/${slotId}/${skip ? "skip" : "unskip"}`,
        { method: "POST", headers: { ...authHeaders() } },
      );
      if (!r.ok) {
        const err = await r.json().catch(() => ({}));
        setSwapError(err.detail || "Überspringen fehlgeschlagen. Bitte erneut versuchen.");
        return;
      }
      const updated = await r.json();

      // Der Server kann einen zweiten Slot mitgenommen haben (Restetag).
      // Deshalb die Woche frisch holen statt nur den einen Slot zu patchen.
      const wRes = await fetch(`${getApiBase()}/plans/${activePlanId}/weeks`, {
        headers: { ...authHeaders() },
      });
      if (wRes.ok) setWeeks(await wRes.json());

      const kaskade = (updated.cascaded || []) as any[];
      if (skip && kaskade.length > 0) {
        const tage = kaskade
          .map((c) => {
            if (!c.date) return "";
            const d = new Date(`${c.date}T00:00:00`);
            if (Number.isNaN(d.getTime())) return "";
            return `${dayNames[(d.getDay() + 6) % 7]} ${String(d.getDate()).padStart(2, "0")}.${String(d.getMonth() + 1).padStart(2, "0")}.`;
          })
          .filter(Boolean)
          .join(", ");
        setSkipHinweis(
          `Der Restetag${tage ? ` (${tage})` : ""} wurde mit übersprungen – sonst bliebe dort „Reste“ ohne Zutaten stehen.`
        );
      } else if (!skip && (updated.restored || []).length > 0) {
        setSkipHinweis("Der Restetag ist wieder eingeplant.");
      } else {
        setSkipHinweis("");
      }
      trackEvent(skip ? "meal_skipped" : "meal_unskipped", {});
    } catch {
      setSwapError("Netzwerkfehler beim Überspringen.");
    } finally {
      setSkippingSlotId(null);
    }
  }

  /** F4: Favorit direkt aus dem Plan setzen - ohne die Seite zu verlassen. */
  async function toggleFavorit(recipeId: string, recipeTitel?: string) {
    // OPT-8: waehrend des Speicherns keine zweiten Klicks annehmen.
    if (favoritLaeuft.has(recipeId)) return;
    const istFavorit = weeks.some((w: any) =>
      (w.meal_slots || []).some((s: any) => s.recipe_id === recipeId && s.is_favorite)
    );
    const setzen = !istFavorit;
    setFavoritLaeuft((prev) => new Set(prev).add(recipeId));
    setFavoritFehler("");
    setWeeks((prev) =>
      prev.map((w: any) => ({
        ...w,
        meal_slots: (w.meal_slots || []).map((s: any) =>
          s.recipe_id === recipeId ? { ...s, is_favorite: setzen } : s
        ),
      }))
    );
    try {
      const r = await fetch(`${getApiBase()}/recipes/${recipeId}/favorite`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...authHeaders() },
        body: JSON.stringify({ favorite: setzen }),
      });
      if (!r.ok) throw new Error("favorite");
    } catch {
      // zuruecknehmen, damit der Stern nicht luegt
      setWeeks((prev) =>
        prev.map((w: any) => ({
          ...w,
          meal_slots: (w.meal_slots || []).map((s: any) =>
            s.recipe_id === recipeId ? { ...s, is_favorite: istFavorit } : s
          ),
        }))
      );
      // BUG-4: vorher sprang der Stern still zurueck - ohne Hinweis merkt
      // niemand, dass nichts gespeichert wurde.
      setFavoritFehler(
        `Favorit${recipeTitel ? ` „${recipeTitel}“` : ""} konnte nicht gespeichert werden. Bitte noch einmal versuchen.`
      );
    } finally {
      setFavoritLaeuft((prev) => {
        const next = new Set(prev);
        next.delete(recipeId);
        return next;
      });
    }
  }

  // SPR-039: Der Toast bleibt mindestens 12 s (vorher 6 s – im Test war er
  // weg, bevor man reagieren konnte) und pausiert, solange Maus/Fokus darauf
  // liegen. Jede neue Aktion (Tausch-Dialog, neuer Tausch) räumt ihn ab.
  const [toastPausiert, setToastPausiert] = useState(false);
  const toastRest = useRef(12000);
  const toastStart = useRef<number | null>(null);

  useEffect(() => {
    if (!undoInfo) {
      toastRest.current = 12000;
      toastStart.current = null;
      setToastPausiert(false);
      return;
    }
    if (toastPausiert) {
      if (toastStart.current != null) {
        toastRest.current -= Date.now() - toastStart.current;
        toastStart.current = null;
      }
      return;
    }
    toastStart.current = Date.now();
    const timer = setTimeout(() => {
      toastStart.current = null;
      setUndoInfo(null);
    }, Math.max(500, toastRest.current));
    return () => {
      clearTimeout(timer);
      if (toastStart.current != null) {
        toastRest.current -= Date.now() - toastStart.current;
        toastStart.current = null;
      }
    };
  }, [undoInfo, toastPausiert]);

  /** BUG-11: Tausch exakt zuruecknehmen ueber den gesicherten Zustand. */
  async function postUndo(swapId: string) {
    if (!activePlanId) return;
    setSwapError("");
    try {
      const r = await fetch(
        `${getApiBase()}/plans/${activePlanId}/swaps/${swapId}/undo`,
        { method: "POST", headers: { ...authHeaders() } },
      );
      if (!r.ok) {
        const err = await r.json().catch(() => ({}));
        setSwapError(err.detail || "Rückgängig fehlgeschlagen. Bitte erneut versuchen.");
        return;
      }
      const wRes = await fetch(`${getApiBase()}/plans/${activePlanId}/weeks`, {
        headers: { ...authHeaders() },
      });
      if (wRes.ok) setWeeks(await wRes.json());
      await ladeVerlauf(activePlanId);
      // OPT-15: der alte Toast hat sich erledigt.
      setUndoInfo(null);
    } catch {
      setSwapError("Netzwerkfehler beim Rückgängigmachen.");
    }
  }

  async function undoSwap() {
    if (!undoInfo) return;
    const info = undoInfo;
    setUndoInfo(null);
    if (info.swapId) {
      await postUndo(info.swapId);
      return;
    }
    await handleSwap(info.slotId, info.recipeId, true);
  }

  // SPR-010: Ein Steuerelement – alle Monate mit Plan plus die zwei planbaren
  // Monate, chronologisch sortiert, mit dem laufenden Monat als "aktuell".
  const monatChips = useMemo(() => monatAuswahl(plans, allowedMonths()), [plans]);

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

  const zielLabel = germanMonthYear(genMonth, genYear);
  const zielHatPlan = plans.some((p) => p.month === genMonth && p.year === genYear);

  return (
    // SPR-039: unten Platz, damit der Undo-Toast nicht die letzte Tageszeile
    // (Sonntag) überdeckt.
    <section className="pt-8 pb-32 sm:pb-24">
      <div className="mb-4 flex flex-col gap-2 md:flex-row md:items-center md:justify-between">
        <h1 className="flex items-center gap-2 font-display text-3xl font-bold text-sprossa-ink"><SprossMark size={26} color="#3A7D44" /><span>{activePlanLabel}</span></h1>
        <button
          onClick={oeffneRegenDialog}
          // SPR-011: Der Seiten-Button ist sekundär – die destruktive Aktion
          // sitzt im Dialog und ist dort rot. Vorher war beides dasselbe Grün.
          className="inline-flex min-h-[44px] items-center rounded-xl border-2 border-sprossa-green px-4 text-sm font-bold text-sprossa-green hover:bg-sprossa-sage"
        >
          {zielHatPlan ? `${zielLabel} aktualisieren` : `Plan für ${zielLabel} generieren`}
        </button>
      </div>

      {/* SPR-010: EIN Steuerelement (Monat-Chips) statt Chips + Dropdown. */}
      <div className="mb-3 flex flex-wrap gap-2">
        {monatChips.map((m) => {
          const aktiv = m.month === genMonth && m.year === genYear;
          const aktuell = istAktuellerMonat(m.month, m.year);
          return (
            <button
              key={monatsSchluessel(m.month, m.year)}
              onClick={() => {
                const p = plans.find((x) => x.month === m.month && x.year === m.year);
                if (p) void selectPlan(p);
                else selectMonatOhnePlan(m.month, m.year);
              }}
              aria-pressed={aktiv}
              className={`inline-flex min-h-[44px] items-center gap-2 rounded-lg px-3 text-sm font-bold ${
                aktiv
                  ? "bg-sprossa-green text-white"
                  : m.hasPlan
                    ? "border border-sprossa-muted/30 text-sprossa-ink"
                    : "border border-dashed border-sprossa-muted/40 text-sprossa-muted"
              }`}
            >
              {germanMonthYear(m.month, m.year)}
              {aktiv && <span aria-hidden="true">✓</span>}
              {aktuell && (
                <span className={`rounded-full px-2 py-0.5 text-[11px] font-extrabold uppercase tracking-wide ${aktiv ? "bg-white/20" : "bg-sprossa-sage text-sprossa-dark"}`}>
                  aktuell
                </span>
              )}
              {!m.hasPlan && <span className="text-[11px] font-normal">· noch kein Plan</span>}
            </button>
          );
        })}
      </div>

      {zielHatPlan && (
        <p className="mb-4 text-sm text-sprossa-muted">
          Für {zielLabel} existiert bereits ein Plan – „aktualisieren" würfelt ihn neu.
        </p>
      )}

      {error && (
        <div className="mb-4 rounded-lg bg-sprossa-error/10 border border-sprossa-error p-3 text-sm text-sprossa-error font-medium">
          {error}
        </div>
      )}

      {/* Kein Plan für die Auswahl */}
      {plans.length === 0 && (
        <div className="rounded-xl border border-sprossa-ink/10 bg-white p-8 text-center">
          <CalendarDays className="mx-auto mb-3 size-8 text-sprossa-green" aria-hidden="true" />
          <p className="font-display text-lg font-semibold text-sprossa-ink">Noch keine Pläne</p>
          <p className="mx-auto mt-1 mb-4 max-w-sm text-sm text-sprossa-muted">
            Wähle einen Monat – die Gerichte richten sich nach euren Küchen,
            eurem Zeitbudget und den Allergien im Haushalt.
          </p>
          <button onClick={oeffneRegenDialog} className="inline-flex min-h-[44px] items-center rounded-xl bg-sprossa-green px-6 font-bold text-white"><CalendarDays className="inline size-4 align-[-2px]" aria-hidden="true" /> Ersten Plan generieren</button>
        </div>
      )}

      {plans.length > 0 && !zielHatPlan && (
        <div className="rounded-xl border border-sprossa-ink/10 bg-white p-8 text-center">
          <p className="font-display text-lg font-semibold text-sprossa-ink">Noch kein Plan für {zielLabel}</p>
          <p className="mx-auto mt-1 mb-4 max-w-sm text-sm text-sprossa-muted">
            Der Monat ist planbar – ein Klick erzeugt Gerichte und Einkaufsliste.
          </p>
          <button onClick={oeffneRegenDialog} className="inline-flex min-h-[44px] items-center rounded-xl bg-sprossa-green px-6 font-bold text-white">Plan generieren</button>
        </div>
      )}

      {/* Wochen – SPR-024: einheitlich „KW 51 · 14.–20.12." */}
      {weeks.length > 0 && (
        <div className="mb-4 flex flex-wrap gap-2">
          {weeks.map((w, i) => (
            <button key={i} onClick={() => setSelectedWeek(i)}
              aria-pressed={selectedWeek === i}
              // min-h 44px: Wochen-Chips sind die Hauptnavigation auf dem Handy
              className={`inline-flex min-h-[44px] items-center rounded-lg px-4 text-sm ${selectedWeek === i ? "bg-sprossa-green text-white" : "border border-sprossa-muted/30 text-sprossa-ink"}`}>
              {weekLabel(w)}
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
      {skipHinweis && (
        <div className="mb-3 flex items-start justify-between gap-3 rounded-lg bg-sprossa-sage/60 p-3 text-sm text-sprossa-ink no-print">
          <span>{skipHinweis}</span>
          <button
            onClick={() => setSkipHinweis("")}
            className="shrink-0 text-sprossa-muted hover:text-sprossa-ink"
            aria-label="Hinweis schließen"
          >
            ✕
          </button>
        </div>
      )}
      {weeks.length > selectedWeek && weeks[selectedWeek] && (
        <div className="rounded-xl border border-sprossa-ink/10 bg-white p-4">
          <ResteLegende />
          {(weeks[selectedWeek].meal_slots||[])
            .slice()
            .sort((a: any, b: any) => a.day_of_week - b.day_of_week)
            .map((s:any) => {
            const scaled = scaledServingsLabel(s);
            return (
              <div
                key={s.id}
                // Restetage leicht abgesetzt: sie sind eine Folge des Kochtags,
                // keine eigenstaendige Mahlzeit (ruhigeres Bild, klarere Ordnung).
                className={`border-b border-sprossa-ink/10 ${s.is_repeat ? "-mx-2 rounded-lg bg-sprossa-sage/25 px-2" : ""}`}
              >
                {/* UX 23.12.: festes Zeilenraster statt einer Flex-Reihe mit bis
                    zu sieben Elementen. Spalten: Tag | Stern | Inhalt | Aktionen.
                    Auf kleinen Screens rutschen Inhalt und Aktionen bewusst in
                    eigene Zeilen (order), statt zufaellig umzubrechen. */}
                <div className="grid grid-cols-[1fr_auto_auto] items-center gap-x-2 gap-y-1 py-2.5 lg:grid-cols-[6.5rem_2.75rem_minmax(0,1fr)_auto] lg:gap-x-3">
                <span className="order-1 text-sm font-medium text-sprossa-ink">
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
                {/* F4: Favorit toggeln, ohne die Seite zu verlassen */}
                <button
                  type="button"
                  onClick={() => toggleFavorit(s.recipe_id, s.recipe_title)}
                  aria-pressed={!!s.is_favorite}
                  aria-label={
                    s.is_favorite
                      ? `${s.recipe_title || "Dieses Gericht"} aus Favoriten entfernen`
                      : `${s.recipe_title || "Dieses Gericht"} zu Favoriten hinzufügen`
                  }
                  title={s.is_favorite ? "Favorit entfernen" : "Zu Favoriten"}
                  disabled={favoritLaeuft.has(s.recipe_id)}
                  className={`order-2 flex h-11 w-11 shrink-0 items-center justify-center rounded-lg text-lg transition-colors disabled:opacity-60 ${
                    s.is_favorite
                      ? "text-sprossa-green"
                      : "text-sprossa-muted/50 hover:text-sprossa-green"
                  }`}
                >
                  {s.is_favorite ? "★" : "☆"}
                </button>
                {/* Inhalt: Herkunft (Reste), Gerichtname, Portionen */}
                <div className="order-4 col-span-3 min-w-0 lg:order-3 lg:col-span-1">
                  <div className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1">
                    {/* SPR-008: Reste-Slots nennen den Quelltag im Klartext. */}
                    {s.is_repeat && (
                      <span className="rounded-md bg-sprossa-sage px-2 py-0.5 text-xs font-semibold text-sprossa-dark">
                        {resteVonLabel(s)}
                      </span>
                    )}
                    <a
                      href={"/dashboard/recipes/" + s.recipe_id + "?multiplier=" + (s.servings_multiplier ?? 1) + "&von=plan"}
                      className={
                        "min-w-0 text-sm font-medium hover:underline transition-colors " +
                        (s.status === "skipped"
                          ? "text-sprossa-muted"
                          : "text-sprossa-green hover:text-sprossa-dark")
                      }
                    >
                      {/* BUG-6: nur der Gerichtname wird durchgestrichen */}
                      <span className={s.status === "skipped" ? "line-through decoration-sprossa-muted/50" : ""}>
                        {s.recipe_title || "Rezept wird geladen…"}
                      </span>
                    </a>
                    {s.status === "skipped" && (
                      <span className="rounded-md bg-sprossa-muted/15 px-2 py-0.5 text-xs font-semibold text-sprossa-muted">
                        {s.is_repeat ? "Reste ausgelassen" : "übersprungen"}
                      </span>
                    )}
                    {/* Portionen als ruhiger Zusatz hinter dem Titel statt als
                        gruenes Badge in der Aktionszone - und ohne eigene Zeile,
                        damit alle sieben Tage gleich hoch bleiben. */}
                    {scaled && (
                      <span className="text-xs text-sprossa-muted">
                        · {scaled.replace("angepasst: ", "")}
                      </span>
                    )}
                    {/* NUT-016: Naehrwerte je Portion, nur wenn belastbar. */}
                    {(s as any).kcal_per_serving != null && (
                      <span className="text-xs text-sprossa-muted">
                        · ca. {Math.round(Number((s as any).kcal_per_serving) / 10) * 10} kcal
                        {(s as any).protein_per_serving != null
                          ? ` · ${Math.round(Number((s as any).protein_per_serving))} g Protein`
                          : ""}
                      </span>
                    )}
                  </div>
                </div>
                <div className="order-3 flex items-center justify-end gap-1.5 lg:order-4">
                  {s.status === "skipped" ? (
                    <button
                      onClick={() => handleSkip(s.id, false)}
                      disabled={skippingSlotId === s.id}
                      className="inline-flex min-h-[44px] items-center gap-1.5 rounded-lg border border-sprossa-green px-2.5 text-xs font-bold text-sprossa-green hover:bg-sprossa-green hover:text-white disabled:opacity-50 transition-colors"
                    >
                      <RotateCcw className="size-4 shrink-0" aria-hidden="true" />
                      <span className="sr-only md:not-sr-only">
                        {skippingSlotId === s.id ? "…" : "Doch kochen"}
                      </span>
                    </button>
                  ) : (
                    <>
                      <button
                        onClick={() => openSwapSheet(s.id)}
                        disabled={swappingSlotId === s.id}
                        // min-h 44px: mit dem Wagen in der Hand trifft niemand 26 px
                        title="Anderes Gericht für diesen Tag wählen"
                        className="inline-flex min-h-[44px] items-center gap-1.5 rounded-lg border border-sprossa-green px-2.5 text-xs font-bold text-sprossa-green hover:bg-sprossa-green hover:text-white disabled:opacity-50 transition-colors"
                      >
                        <ArrowLeftRight className="size-4 shrink-0" aria-hidden="true" />
                        <span className="sr-only md:not-sr-only">
                          {swappingSlotId === s.id ? "…" : "Tauschen"}
                        </span>
                      </button>
                      <button
                        onClick={() => handleSkip(s.id, true)}
                        disabled={skippingSlotId === s.id}
                        // BUG-3: Ein Reste-Tag aendert die Einkaufsliste nicht -
                        // der Tooltip darf nichts anderes behaupten.
                        title={
                          s.is_repeat
                            ? "Reste auslassen – die Einkaufsliste bleibt unverändert"
                            : "Selbst kochen – die Zutaten dieses Gerichts verschwinden aus der Einkaufsliste"
                        }
                        className="inline-flex min-h-[44px] items-center gap-1.5 rounded-lg border border-sprossa-muted/40 px-2.5 text-xs font-semibold text-sprossa-muted hover:border-sprossa-muted hover:text-sprossa-ink disabled:opacity-50 transition-colors"
                      >
                        <CircleSlash className="size-4 shrink-0" aria-hidden="true" />
                        <span className="sr-only md:not-sr-only">
                          {skippingSlotId === s.id
                            ? "…"
                            : s.is_repeat
                              ? "Reste auslassen"
                              : "Selbst kochen"}
                        </span>
                      </button>
                    </>
                  )}
                </div>
                </div>
                {/* SPR-039: „Zuletzt getauscht"-Verlauf direkt am Slot, mit
                    einem Klick zurück auf das Originalgericht. */}
                {(() => {
                  const letzte = verlauf.find((v) => v.slotId === s.id);
                  if (!letzte) return null;
                  // BUG-11: Ohne gesicherten Zustand (Altbestand) und ohne
                  // bekannte Original-ID gibt es nichts wiederherzustellen -
                  // dann lieber kein Knopf als ein falsches Gericht.
                  const moeglich = Boolean(letzte.swapId) || Boolean(letzte.vonId);
                  return (
                    <p className="mt-1 flex flex-wrap items-center gap-2 text-xs text-sprossa-muted">
                      <span>
                        Zuletzt getauscht: <span className="text-sprossa-ink">{letzte.nachTitel}</span>{" "}
                        statt {letzte.vonTitel}
                      </span>
                      {moeglich && (
                        <button
                          type="button"
                          onClick={() => {
                            if (letzte.swapId) {
                              void postUndo(letzte.swapId);
                            } else {
                              void handleSwap(letzte.slotId, letzte.vonId ?? undefined, true);
                            }
                          }}
                          className="inline-flex min-h-11 items-center rounded-lg border border-sprossa-muted/30 px-3 font-semibold text-sprossa-green hover:bg-sprossa-sage"
                        >
                          Original wiederherstellen
                        </button>
                      )}
                    </p>
                  );
                })()}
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
          aria-labelledby="swap-title"
          onClick={() => schliesseSwapSheet()}
        >
          <div
            ref={swapDialogRef}
            tabIndex={-1}
            className="w-full max-w-lg rounded-t-2xl bg-white p-5 shadow-xl outline-none sm:rounded-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <h2 id="swap-title" className="font-display text-xl font-bold text-sprossa-ink">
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
                  // SPR-028: zugänglicher Name inkl. Zeit – der Button bestand
                  // nur aus Bild + Textfragmenten ohne Zusammenhang.
                  aria-label={`${o.title} wählen${o.minutes > 0 ? `, ${o.minutes} Minuten` : ""}`}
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
                      {/* NUT-007: Nährwerte im Tauschdialog — die API liefert
                          sie längst, angezeigt wurden nur die Minuten. */}
                      {o.kcal_per_serving != null
                        ? ` · ca. ${Math.round(Number(o.kcal_per_serving) / 10) * 10} kcal`
                        : ""}
                      {o.protein_per_serving != null
                        ? ` · ${Math.round(Number(o.protein_per_serving))} g Protein`
                        : ""}
                    </span>
                  </span>
                </button>
              ))}
            </div>
            <button
              onClick={() => schliesseSwapSheet()}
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
          onMouseEnter={() => setToastPausiert(true)}
          onMouseLeave={() => setToastPausiert(false)}
          onFocus={() => setToastPausiert(true)}
          onBlur={() => setToastPausiert(false)}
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

      {/* SPR-011: Toast nach der Neuplanung */}
      {regenToast && (
        <div
          role="status"
          aria-live="polite"
          className="fixed inset-x-4 bottom-24 z-40 mx-auto flex max-w-md items-center justify-between gap-3 rounded-xl bg-sprossa-ink px-4 py-3 text-white shadow-lg sm:bottom-6"
        >
          <span className="text-sm">✓ {regenToast}</span>
          <button
            onClick={() => setRegenToast(null)}
            className="shrink-0 rounded-lg bg-white/15 px-3 py-1.5 text-sm font-bold hover:bg-white/25"
          >
            Schließen
          </button>
        </div>
      )}

      {/* F4/BUG-4: Rueckmeldung, wenn der Favorit nicht gespeichert wurde */}
      {favoritFehler && (
        <div
          role="status"
          aria-live="polite"
          className="fixed inset-x-4 bottom-24 z-40 mx-auto flex max-w-md items-center justify-between gap-3 rounded-xl bg-sprossa-error px-4 py-3 text-white shadow-lg sm:bottom-6"
        >
          <span className="text-sm">{favoritFehler}</span>
          <button
            onClick={() => setFavoritFehler("")}
            className="shrink-0 rounded-lg bg-white/15 px-3 py-1.5 text-sm font-bold hover:bg-white/25"
          >
            Schließen
          </button>
        </div>
      )}

      {/* SPR-011: Neuplanung – konkrete Zahlen, destruktive Aktion getrennt */}
      {regen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-sprossa-ink/40 px-4"
          role="dialog"
          aria-modal="true"
          aria-labelledby="regen-title"
          onClick={() => setRegen(null)}
        >
          <div
            className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl"
            onClick={(e) => e.stopPropagation()}
          >
            <h2 id="regen-title" className="font-display text-xl font-bold text-sprossa-ink">
              {regen.label} aktualisieren?
            </h2>
            <p className="mt-3 text-sm leading-relaxed text-sprossa-muted-strong">
              {regen.counting ? (
                <>Verluste werden gezählt …</>
              ) : (
                <>
                  Beim Fortfahren werden{" "}
                  <strong className="text-sprossa-ink">
                    alle {formatNumber(regen.dishes ?? 0, 0, 0)} Mahlzeiten
                  </strong>{" "}
                  neu gewählt
                  {regen.checked != null && regen.checked > 0 ? (
                    <>
                      {" "}und{" "}
                      <strong className="text-sprossa-ink">
                        {formatNumber(regen.checked, 0, 0)} abgehakte Artikel
                      </strong>{" "}
                      auf der Einkaufsliste gehen verloren
                    </>
                  ) : (
                    <> – abgehakte Artikel auf der Einkaufsliste bleiben unberührt</>
                  )}
                  .
                </>
              )}
            </p>

            <div className="mt-4 space-y-2">
              {regen.laufenderMonat && (
                <label className="flex min-h-[44px] cursor-pointer items-center gap-3 rounded-xl border-2 border-sprossa-muted/20 px-3 text-sm text-sprossa-ink">
                  <input
                    type="checkbox"
                    checked={regen.nurAbMorgen}
                    onChange={(e) => setRegen((p) => (p ? { ...p, nurAbMorgen: e.target.checked } : p))}
                    className="h-5 w-5 rounded border-sprossa-muted/30 text-sprossa-green"
                  />
                  Nur ab morgen neu planen – vergangene Tage bleiben stehen
                </label>
              )}
              <label className="flex min-h-[44px] cursor-pointer items-center gap-3 rounded-xl border-2 border-sprossa-muted/20 px-3 text-sm text-sprossa-ink">
                <input
                  type="checkbox"
                  checked={regen.swapsBehalten}
                  onChange={(e) => setRegen((p) => (p ? { ...p, swapsBehalten: e.target.checked } : p))}
                  className="h-5 w-5 rounded border-sprossa-muted/30 text-sprossa-green"
                />
                Getauschte Gerichte behalten
              </label>
            </div>

            <div className="mt-6 flex gap-3 border-t-2 border-sprossa-muted/15 pt-4">
              <button
                onClick={() => setRegen(null)}
                className="flex-1 rounded-xl border-2 border-sprossa-muted/30 px-4 py-3 font-semibold text-sprossa-ink"
              >
                Abbrechen
              </button>
              <button
                onClick={regenBestaetigen}
                // Rot, nicht Sprossa-Grün: die Aktion löscht Gerichte und Häkchen.
                className="flex-1 rounded-xl bg-sprossa-error px-4 py-3 font-bold text-white hover:bg-sprossa-terracotta-ink"
              >
                Fortfahren
              </button>
            </div>
          </div>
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
