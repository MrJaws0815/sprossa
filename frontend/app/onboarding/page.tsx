"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { authHeaders, getApiBase } from "../lib/auth";
import { trackEvent } from "../lib/analytics";


// ─── Member interface ────────────────────────────────────────────────────────

interface MemberInput {
  name: string;
  age: number | null;
}

// ─── Steps ───────────────────────────────────────────────────────────────────

// F-08: Progressive Profiling. Erst das, was der Plan BRAUCHT
// (Mitglieder, Ernaehrung, Zeit) - dann entsteht der Plan -, und erst DANACH
// die Feinarbeit (Markt, Budget, Einkaufsrhythmus). Vorher musste man
// Haushaltsname, Budget und Einkaufstage angeben, bevor man irgendetwas
// Sinnvolles zu sehen bekam.
// Reihenfolge der Ansichten: Mitglieder -> Ernaehrung -> Zeit -> Einkauf -> Fertig
const ORDER = [1, 2, 4, 3, 5] as const;
const TOTAL_STEPS = ORDER.length;

type DietType = "fleisch" | "fisch" | "vegetarisch" | "vegan";
type Allergy = "gluten" | "laktose" | "nüsse" | "ei" | "soja";
type Cuisine = "deutsch" | "italienisch" | "asiatisch" | "orientalisch" | "mexikanisch";
type TimeBudget = "under_15" | "15_30" | "30_45" | "over_45";
type Supermarket = "aldi" | "rewe" | "edeka" | "lidl" | "anderer";
type ShoppingFrequency = "1x_woche" | "2x_woche" | "mehrmals_woche" | "nach_bedarf";
type BudgetRange = "under_200" | "200_400" | "400_600" | "600_800" | "over_800";

interface DietaryProfile {
  diet_types: DietType[];
  allergies: Allergy[];
  disliked_ingredients: string;
  preferred_cuisines: Cuisine[];
  time_budget: TimeBudget | null;
  preferred_supermarket: Supermarket | null;
  monthly_budget_range: BudgetRange | null;
  shopping_frequency: ShoppingFrequency | null;
  shopping_days: number[];
}

const DIET_LABELS: Record<DietType, string> = {
  fleisch: "🥩 Fleisch",
  fisch: "🐟 Fisch",
  vegetarisch: "🥦 Vegetarisch",
  vegan: "🌱 Vegan",
};

const ALLERGY_LABELS: Record<Allergy, string> = {
  gluten: "🌾 Gluten",
  laktose: "🥛 Laktose",
  nüsse: "🥜 Nüsse",
  ei: "🥚 Ei",
  soja: "🫘 Soja",
};

const CUISINE_LABELS: Record<Cuisine, string> = {
  deutsch: "🇩🇪 Deutsch",
  italienisch: "🍝 Italienisch",
  asiatisch: "🥟 Asiatisch",
  orientalisch: "🧆 Orientalisch",
  mexikanisch: "🌮 Mexikanisch",
};

const TIME_OPTIONS: { value: TimeBudget; label: string; desc: string }[] = [
  { value: "under_15", label: "< 15 Min", desc: "Schnell – abends wenig Zeit" },
  { value: "15_30", label: "15–30 Min", desc: "Normale Abende" },
  { value: "30_45", label: "30–45 Min", desc: "Etwas aufwändiger" },
  { value: "over_45", label: "> 45 Min", desc: "Auch am Wochenende" },
];

const SUPERMARKET_OPTIONS: { value: Supermarket; label: string }[] = [
  { value: "aldi", label: "Aldi" },
  { value: "rewe", label: "Rewe" },
  { value: "edeka", label: "Edeka" },
  { value: "lidl", label: "Lidl" },
  { value: "anderer", label: "Anderer" },
];

const BUDGET_OPTIONS: { value: BudgetRange; label: string }[] = [
  { value: "under_200", label: "< 200 €" },
  { value: "200_400", label: "200–400 €" },
  { value: "400_600", label: "400–600 €" },
  { value: "600_800", label: "600–800 €" },
  { value: "over_800", label: "800+ €" },
];

const FREQUENCY_OPTIONS: { value: ShoppingFrequency; label: string }[] = [
  { value: "1x_woche", label: "1×/Woche" },
  { value: "2x_woche", label: "2×/Woche" },
  { value: "mehrmals_woche", label: "Mehrmals/Woche" },
  { value: "nach_bedarf", label: "Nach Bedarf" },
];

// ─── Page ──────────────────────────────────────────────────────────────────

export default function OnboardingPage() {
  const router = useRouter();

  // Step
  const [step, setStep] = useState(0);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  // Step 0 – Household name
  // F-08: Der Haushaltsname wird nicht mehr abgefragt - er ist fuer den Plan
  // ohne Bedeutung. Wer ihn aendern will, tut das spaeter im Profil.
  const [householdName, setHouseholdName] = useState("Unser Haushalt");
  const [householdId, setHouseholdId] = useState<string | null>(null);

  // Step 1 – Members
  // F-08: Statt jede Person einzeln anzulegen, zählen zwei Stepper die
  // Haushaltsgröße. Namen sind für den Plan irrelevant (Portionen hängen am
  // Alter); das Backend bekommt automatisch "Erwachsener 1", "Kind 1" usw.
  // Start: 2 Erwachsene - die häufigste Familie, ohne eine einzige Eingabe.
  const [members, setMembers] = useState<MemberInput[]>([
    { name: "", age: 35 },
    { name: "", age: 35 },
  ]);

  // Step 2 – Diet type, allergies, cuisines, dislikes
  const [dietTypes, setDietTypes] = useState<DietType[]>([]);
  const [allergies, setAllergies] = useState<Allergy[]>([]);
  // Art. 9 DSGVO: Allergien sind Gesundheitsdaten – Einwilligung ist Pflicht,
  // sobald Allergien ausgewaehlt sind. Wird an das Backend uebergeben.
  const [healthDataConsent, setHealthDataConsent] = useState(false);
  const [cuisines, setCuisines] = useState<Cuisine[]>([]);
  const [dislikedIngredients, setDislikedIngredients] = useState("");

  // Step 3 – Shopping habits
  const [supermarket, setSupermarket] = useState<Supermarket | null>(null);
  const [budgetRange, setBudgetRange] = useState<BudgetRange | null>(null);
  const [shoppingFrequency, setShoppingFrequency] = useState<ShoppingFrequency | null>(null);
  // Einkaufstage (1=Mo .. 7=So). Ohne Tage kann die Einkaufsliste nicht in
  // Segmente geteilt werden - dann wirkt auch die Frequenz nicht.
  const [shoppingDays, setShoppingDays] = useState<number[]>([]);

  // Step 4 – Time budget
  const [timeBudget, setTimeBudget] = useState<TimeBudget | null>(null);

  // Step 5 – Summary (final)
  const [planGenerated, setPlanGenerated] = useState(false);
  const [planResult, setPlanResult] = useState<string | null>(null);

  useEffect(() => {
    // Auth-Check erfolgt ueber httpOnly-Cookie – bei 401 wird zum Login weitergeleitet

    // LP-25: Wer auf der Landingpage schon eine Woche zusammengestellt hat,
    // findet seine drei Angaben hier vor - einmal lesen, dann verwerfen.
    try {
      const roh = sessionStorage.getItem("sprossa_try");
      if (!roh) return;
      const { kids, diet, zeit } = JSON.parse(roh) as { kids?: number; diet?: string; zeit?: number };
      const kinder = Math.max(0, Math.min(3, Number(kids ?? 0)));
      setMembers(
        Array.from({ length: 2 + kinder }, (_, i) => ({ name: "", age: i < 2 ? 35 : 8 })),
      );
      if (diet === "veg") setDietTypes(["vegetarisch"]);
      else if (diet === "flex") setDietTypes(["fisch", "vegetarisch"]);
      setTimeBudget(zeit === 20 ? "15_30" : "30_45");
      sessionStorage.removeItem("sprossa_try");
    } catch {
      /* ohne Storage bleibt es bei den Vorbelegungen */
    }
  }, []);

  // ─── Helpers ────────────────────────────────────────────────────────────

  // Die Ansicht, die der aktuelle Schritt zeigt (siehe ORDER oben).
  const view = ORDER[step] ?? 5;

  function stepTitle(): string {
    switch (view) {
      case 1: return "👨‍👩‍👧‍👦 Wer isst mit?";
      case 2: return "🥗 Was esst ihr?";
      case 4: return "⏰ Wie viel Zeit habt ihr?";
      case 3: return "🛒 Einkaufsgewohnheiten";
      case 5: return "🎉 Euer Plan steht!";
      default: return "";
    }
  }

  function progressPercent(): number {
    return ((step + 1) / TOTAL_STEPS) * 100;
  }

  async function createHousehold(): Promise<string | null> {
    const res = await fetch(`${getApiBase()}/households`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify({ name: householdName, dietary_profile: {} }),
    });
    if (!res.ok) {
      const msg = await res.json().catch(() => ({}));
      throw new Error((msg as any).detail || "Haushalt konnte nicht erstellt werden");
    }
    const data = await res.json();
    return data.id;
  }

  async function addMembers(hid: string): Promise<void> {
    // F-08: Der Name ist optional - fuer die Portionen zaehlt das Alter.
    // Ohne Default-Namen wuerde ein namenloser Eintrag stillschweigend
    // uebersprungen und der Plan mit falschen Portionen gerechnet.
    for (const [idx, m] of members.entries()) {
      const kind = m.age !== null && m.age < 14;
      const fallback = `${kind ? "Kind" : "Erwachsener"} ${idx + 1}`;
      const name = m.name.trim() || fallback;
      const res = await fetch(`${getApiBase()}/households/${hid}/members`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...authHeaders() },
        body: JSON.stringify({ name, age: m.age }),
      });
      if (!res.ok) {
        const msg = await res.json().catch(() => ({}));
        throw new Error((msg as any).detail || `Mitglied "${m.name}" konnte nicht hinzugefügt werden`);
      }
    }
  }

  async function saveDietaryProfile(hid: string): Promise<void> {
    const dietaryProfile: DietaryProfile = {
      diet_types: dietTypes,
      allergies: allergies,
      disliked_ingredients: dislikedIngredients,
      preferred_cuisines: cuisines,
      time_budget: timeBudget,
      preferred_supermarket: supermarket,
      monthly_budget_range: budgetRange,
      shopping_frequency: shoppingFrequency,
      shopping_days: shoppingDays,
    };
    const res = await fetch(`${getApiBase()}/households/${hid}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify({
        dietary_profile: dietaryProfile,
        health_data_consent: healthDataConsent,
      }),
    });
    if (!res.ok) {
      // S-08: Die Ursache des Backends anzeigen statt einer generischen
      // Meldung. Pydantic liefert bei 422 eine Liste mit `msg`.
      let meldung = "Ernährungsprofil konnte nicht gespeichert werden";
      try {
        const body = await res.json();
        const detail = body?.detail;
        if (typeof detail === "string") {
          meldung = detail;
        } else if (Array.isArray(detail) && detail.length > 0) {
          const texte = detail
            .map((d: any) => String(d?.msg ?? "").replace(/^Value error,\s*/i, ""))
            .filter(Boolean);
          if (texte.length > 0) meldung = texte.join(" · ");
        }
      } catch {
        // kein JSON-Körper - generische Meldung behalten
      }
      throw new Error(meldung);
    }
  }

  async function generatePlan(): Promise<void> {
    const now = new Date();
    const res = await fetch(`${getApiBase()}/plans/generate`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify({ month: now.getMonth() + 1, year: now.getFullYear() }),
    });
    if (!res.ok) {
      // Non-fatal – user can generate later from dashboard.
      // 422 = fehlende Art.-9-Einwilligung: Grund anzeigen statt generischer Meldung.
      const msg = await res.json().catch(() => ({}));
      const detail = (msg as any).detail;
      setPlanResult(
        typeof detail === "string"
          ? `⚠️ ${detail}`
          : "⚠️ Plan konnte nicht automatisch erstellt werden. Du kannst ihn später im Dashboard generieren."
      );
      return;
    }
    const data = await res.json();
    setPlanResult(`✅ Plan für ${data.month}/${data.year} mit ${data.weeks} Wochen erstellt.`);
  }

  // ─── Step navigation ────────────────────────────────────────────────────

  function canProceed(): boolean {
    switch (view) {
      // View 1 = Mitglieder. Namen sind optional (Stepper reicht), es muss
      // mindestens eine Person mitessen.
      case 1: return members.length >= 1 && members.length <= 8;
      // View 2 = Ernaehrung. Ess-Typ ist Pflicht; Allergien optional, aber
      // sobald welche gewaehlt sind, ist die Art.-9-Einwilligung zwingend.
      case 2: return dietTypes.length > 0 && (allergies.length === 0 || healthDataConsent);
      // View 4 = Zeitbudget (der Plan braucht es).
      case 4: return timeBudget !== null;
      // View 3 = Einkaufsgewohnheiten: kommt NACH dem Plan und ist optional.
      case 3: return true;
      case 5: return true;
      default: return false;
    }
  }

  function nextStepLabel(): string {
    if (step === TOTAL_STEPS - 1) return "📊 Zum Dashboard";
    return "Weiter →";
  }

  async function handleNext() {
    setError("");

    if (step === 0) {
      // Create household
      setLoading(true);
      try {
        const hid = await createHousehold();
        if (hid) {
          setHouseholdId(hid);
          await addMembers(hid);
          setStep(1);
        }
      } catch (err: any) {
        setError(err.message);
      } finally {
        setLoading(false);
      }
      return;
    }

    if (step === 1 && householdId) {
      // Ernaehrungsform, Kuechen, Allergien
      setLoading(true);
      try {
        await saveDietaryProfile(householdId);
        setStep(2);
      } catch (err: any) {
        setError(err.message);
      } finally {
        setLoading(false);
      }
      return;
    }

    if (step === 2 && householdId) {
      // Zeitbudget speichern und DEN PLAN ERZEUGEN. An dieser Stelle hat die
      // Engine alles Noetige (Mitglieder, Ernaehrung, Zeit) - ab hier sieht
      // der Nutzer zum ersten Mal ein Ergebnis.
      setLoading(true);
      setPlanResult("⏳ Wir planen euren Monat – das dauert ein paar Sekunden …");
      try {
        await saveDietaryProfile(householdId);
        await generatePlan();
        setPlanGenerated(true);
        trackEvent("onboarding_done", { schritte: 3 });
        setStep(3);
      } catch (err: any) {
        setError(err.message);
      } finally {
        setLoading(false);
      }
      return;
    }

    if (step === 3 && householdId) {
      // Save shopping habits
      setLoading(true);
      try {
        await saveDietaryProfile(householdId);
        setStep(4);
      } catch (err: any) {
        setError(err.message);
      } finally {
        setLoading(false);
      }
      return;
    }

    if (step === 4) {
      // B-07: Das Onboarding endet mit einem fertigen Plan - der entstand
      // bereits nach dem Zeit-Schritt.
      setLoading(true);
      try {
        if (!planGenerated && householdId) {
          await generatePlan();
          setPlanGenerated(true);
        }
        router.push("/dashboard/plan");
      } catch {
        router.push("/dashboard/plan");
      } finally {
        setLoading(false);
      }
      return;
    }

    setStep(step + 1);
  }

  // ─── Member helpers ────────────────────────────────────────────────────

  // ─── Haushaltsgröße über Stepper ──────────────────────────────────────
  const erwachsene = members.filter((m) => (m.age ?? 35) >= 14);
  const kinder = members.filter((m) => (m.age ?? 35) < 14);

  function setErwachseneAnzahl(n: number) {
    const anzahl = Math.min(6, Math.max(1, n));
    if (anzahl + kinder.length > 8) return;
    setMembers([
      ...Array.from({ length: anzahl }, () => ({ name: "", age: 35 })),
      ...kinder,
    ]);
  }

  function setKinderAnzahl(n: number) {
    const anzahl = Math.min(6, Math.max(0, n));
    if (anzahl + erwachsene.length > 8) return;
    // Bestehende Altersstufen beibehalten, neue Kinder als Schulkind (9).
    const neue = Array.from({ length: anzahl }, (_, i) => ({
      name: "",
      age: kinder[i]?.age ?? 9,
    }));
    setMembers([...erwachsene, ...neue]);
  }

  function setKindAlter(idx: number, alter: number) {
    // Kinder stehen immer hinter den Erwachsenen (siehe setErwachseneAnzahl).
    const pos = erwachsene.length + idx;
    setMembers(members.map((m, i) => (i === pos ? { ...m, age: alter } : m)));
  }

  function updateMember(idx: number, field: "name" | "age", value: string) {
    const updated = [...members];
    if (field === "name") {
      updated[idx].name = value;
    } else {
      updated[idx].age = value ? parseInt(value) : null;
    }
    setMembers(updated);
  }

  // ─── Dietary helpers ────────────────────────────────────────────────────

  // Alle Umschalter arbeiten FUNKTIONAL (prev => ...). Mit dem Wert aus dem
  // Render-Zyklus gingen bei schnellen Klicks Auswahlen verloren: React
  // rendert nicht zwischen zwei Klicks, also ueberschrieb jeder Klick den
  // vorherigen. Ergebnis im Test: von fuenf gewaehlten Optionen blieb eine.
  function toggleDietType(t: DietType) {
    setDietTypes((prev) => (prev.includes(t) ? prev.filter((d) => d !== t) : [...prev, t]));
  }

  function toggleAllergy(a: Allergy) {
    setAllergies((prev) => (prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a]));
  }

  function toggleCuisine(c: Cuisine) {
    setCuisines((prev) => (prev.includes(c) ? prev.filter((x) => x !== c) : [...prev, c]));
  }

  function selectedDietSummary(): string {
    if (dietTypes.length === 0) return "Nicht ausgewählt";
    return dietTypes.map((d) => DIET_LABELS[d]).join(", ");
  }

  function selectedAllergySummary(): string {
    if (allergies.length === 0) return "Keine";
    return allergies.map((a) => ALLERGY_LABELS[a]).join(", ");
  }

  function selectedCuisineSummary(): string {
    if (cuisines.length === 0) return "Keine Präferenz";
    return cuisines.map((c) => CUISINE_LABELS[c]).join(", ");
  }

  function memberSummary(): string {
    // F-08: Es gibt keine Namen mehr - die Zusammenfassung zaehlt Personen
    // ("3 Personen (2 Erwachsene, 1 Kind)"), statt eine leere Liste zu zeigen.
    const gesamt = erwachsene.length + kinder.length;
    const teile: string[] = [];
    if (erwachsene.length) teile.push(`${erwachsene.length} ${erwachsene.length === 1 ? "Erwachsener" : "Erwachsene"}`);
    if (kinder.length) teile.push(`${kinder.length} ${kinder.length === 1 ? "Kind" : "Kinder"}`);
    return `${gesamt} ${gesamt === 1 ? "Person" : "Personen"}${teile.length ? ` (${teile.join(", ")})` : ""}`;
  }

  // ─── Render ────────────────────────────────────────────────────────────

  return (
    <section className="mx-auto max-w-[720px] px-6 py-12">
      {/* Progress bar */}
      <div className="mb-6 flex items-center gap-3">
        <span className="text-xs font-bold text-sprossa-green">Schritt {step + 1} von {TOTAL_STEPS}</span>
        <div className="h-2 flex-1 rounded-full bg-sprossa-muted/20 overflow-hidden">
          <div
            className="h-full rounded-full bg-sprossa-green transition-all duration-300"
            style={{ width: `${progressPercent()}%` }}
          />
        </div>
      </div>

      <h1 className="mb-6 font-display text-[28px] text-sprossa-ink">{stepTitle()}</h1>

      {/* ═══ Ansicht 1: Wer isst mit? ═══ */}
      {view === 1 && (
        <div className="space-y-4">
          <p className="mb-4 text-sprossa-muted">
            Zähl kurz, wie viele bei euch mitessen – Namen brauchen wir nicht.
            Die Portionen richten sich nach dem Alter.
          </p>

          <div className="space-y-4">
            <div className="flex items-center justify-between rounded-xl border border-sprossa-ink/10 bg-white p-4">
              <div>
                <div className="font-bold text-sprossa-ink">Erwachsene</div>
                <div className="text-xs text-sprossa-muted">ab 14 Jahren</div>
              </div>
              <div className="flex items-center gap-3">
                <button
                  type="button"
                  onClick={() => setErwachseneAnzahl(erwachsene.length - 1)}
                  disabled={erwachsene.length <= 1}
                  aria-label="Weniger Erwachsene"
                  className="size-11 rounded-full border border-sprossa-ink/15 text-lg font-bold text-sprossa-ink disabled:opacity-30"
                >
                  −
                </button>
                <span className="w-6 text-center text-lg font-bold text-sprossa-ink" aria-live="polite">
                  {erwachsene.length}
                </span>
                <button
                  type="button"
                  onClick={() => setErwachseneAnzahl(erwachsene.length + 1)}
                  disabled={erwachsene.length + kinder.length >= 8}
                  aria-label="Mehr Erwachsene"
                  className="size-11 rounded-full border border-sprossa-ink/15 text-lg font-bold text-sprossa-ink disabled:opacity-30"
                >
                  +
                </button>
              </div>
            </div>

            <div className="rounded-xl border border-sprossa-ink/10 bg-white p-4">
              <div className="flex items-center justify-between">
                <div>
                  <div className="font-bold text-sprossa-ink">Kinder</div>
                  <div className="text-xs text-sprossa-muted">unter 14 Jahren</div>
                </div>
                <div className="flex items-center gap-3">
                  <button
                    type="button"
                    onClick={() => setKinderAnzahl(kinder.length - 1)}
                    disabled={kinder.length <= 0}
                    aria-label="Weniger Kinder"
                    className="size-11 rounded-full border border-sprossa-ink/15 text-lg font-bold text-sprossa-ink disabled:opacity-30"
                  >
                    −
                  </button>
                  <span className="w-6 text-center text-lg font-bold text-sprossa-ink" aria-live="polite">
                    {kinder.length}
                  </span>
                  <button
                    type="button"
                    onClick={() => setKinderAnzahl(kinder.length + 1)}
                    disabled={erwachsene.length + kinder.length >= 8}
                    aria-label="Mehr Kinder"
                    className="size-11 rounded-full border border-sprossa-ink/15 text-lg font-bold text-sprossa-ink disabled:opacity-30"
                  >
                    +
                  </button>
                </div>
              </div>

              {kinder.length > 0 && (
                <div className="mt-4 space-y-2 border-t border-sprossa-ink/10 pt-4">
                  <p className="text-xs text-sprossa-muted">Alter der Kinder (bestimmt die Portionsgröße):</p>
                  {kinder.map((k, idx) => (
                    <div key={`kind-${idx}`} className="flex items-center gap-2">
                      <span className="w-16 text-sm text-sprossa-muted">Kind {idx + 1}</span>
                      {[
                        { label: "Klein (1–5)", wert: 4 },
                        { label: "Schulkind (6–13)", wert: 9 },
                        { label: "Teenager (14–17)", wert: 15 },
                      ].map((opt) => (
                        <button
                          key={opt.wert}
                          type="button"
                          onClick={() => setKindAlter(idx, opt.wert)}
                          aria-pressed={(k.age ?? 9) === opt.wert}
                          className={`rounded-full px-3 py-1.5 text-xs font-bold transition-colors ${
                            (k.age ?? 9) === opt.wert
                              ? "bg-sprossa-green text-white"
                              : "border border-sprossa-ink/15 text-sprossa-ink hover:bg-sprossa-sage"
                          }`}
                        >
                          {opt.label}
                        </button>
                      ))}
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          <p className="text-xs text-sprossa-muted">
            {erwachsene.length + kinder.length}/8 Personen · Namen kannst du später im Profil ergänzen.
          </p>
        </div>
      )}

      {/* ═══ Ansicht 2: Diet + Allergies + Cuisines + Dislikes ═══ */}
      {view === 2 && (
        <div className="space-y-6">
          <div>
            <h2 className="mb-2 font-display text-lg font-semibold text-sprossa-ink">Esst ihr…</h2>
            <p className="mb-3 text-sm text-sprossa-muted">Alles zutreffende auswählen.</p>
            <div className="flex flex-wrap gap-3">
              {(["fleisch", "fisch", "vegetarisch", "vegan"] as DietType[]).map((t) => (
                <button
                  key={t}
                  onClick={() => toggleDietType(t)}
                  className={`rounded-xl border-2 px-4 py-3 font-bold text-sm transition-all ${
                    dietTypes.includes(t)
                      ? "border-sprossa-green bg-sprossa-green/10 text-sprossa-green"
                      : "border-sprossa-muted/20 bg-white text-sprossa-muted"
                  }`}
                >
                  {DIET_LABELS[t]}
                </button>
              ))}
            </div>
          </div>

          <div>
            <h2 className="mb-2 font-display text-lg font-semibold text-sprossa-ink">Allergien & Unverträglichkeiten</h2>
            <p className="mb-3 text-sm text-sprossa-muted">Falls vorhanden – alles gut, wenn nicht.</p>
            <div className="flex flex-wrap gap-3">
              {(["gluten", "laktose", "nüsse", "ei", "soja"] as Allergy[]).map((a) => (
                <button
                  key={a}
                  onClick={() => toggleAllergy(a)}
                  className={`rounded-xl border-2 px-4 py-3 font-bold text-sm transition-all ${
                    allergies.includes(a)
                      // D-04: Auswahl = Sprossa-Gruen. Terracotta (orange/rot)
                      // liest sich als Fehler, nicht als Auswahl.
                      ? "border-sprossa-green bg-sprossa-green/10 text-sprossa-dark"
                      : "border-sprossa-muted/20 bg-white text-sprossa-muted"
                  }`}
                >
                  {ALLERGY_LABELS[a]}
                </button>
              ))}
            </div>
          </div>

          {allergies.length > 0 && (
            <div className="rounded-xl border border-sprossa-terracotta/40 bg-sprossa-terracotta/5 p-4">
              <label className="flex items-start gap-3 cursor-pointer">
                <input
                  type="checkbox"
                  checked={healthDataConsent}
                  onChange={(e) => setHealthDataConsent(e.target.checked)}
                  className="mt-0.5 size-5 shrink-0 accent-sprossa-terracotta"
                />
                <span className="text-sm text-sprossa-ink">
                  Ich willige ausdrücklich ein, dass meine Allergie- und
                  Unverträglichkeitsangaben (Gesundheitsdaten nach Art. 9 DSGVO) zur
                  Erstellung meines Ernährungsplans verarbeitet werden. Diese
                  Einwilligung kann ich jederzeit im Profil widerrufen.{" "}
                  <a
                    href="/datenschutz"
                    target="_blank"
                    rel="noopener noreferrer"
                    className="font-semibold underline"
                  >
                    Datenschutzerklärung
                  </a>
                </span>
              </label>
              {!healthDataConsent && (
                <p className="mt-2 text-xs font-semibold text-sprossa-terracotta">
                  Ohne Einwilligung können wir keine Allergien berücksichtigen –
                  bitte bestätigen oder Allergien abwählen.
                </p>
              )}
            </div>
          )}

          <div>
            <h2 className="mb-2 font-display text-lg font-semibold text-sprossa-ink">🍳 Küchen-Präferenzen</h2>
            <p className="mb-3 text-sm text-sprossa-muted">Welche Küchenrichtungen mögt ihr? (Mehrfachauswahl)</p>
            <div className="flex flex-wrap gap-3">
              {(["deutsch", "italienisch", "asiatisch", "orientalisch", "mexikanisch"] as Cuisine[]).map((c) => (
                <button
                  key={c}
                  onClick={() => toggleCuisine(c)}
                  className={`rounded-xl border-2 px-4 py-3 font-bold text-sm transition-all ${
                    cuisines.includes(c)
                      ? "border-sprossa-green bg-sprossa-green/10 text-sprossa-green"
                      : "border-sprossa-muted/20 bg-white text-sprossa-muted"
                  }`}
                >
                  {CUISINE_LABELS[c]}
                </button>
              ))}
            </div>
          </div>

          <div>
            <h2 className="mb-2 font-display text-lg font-semibold text-sprossa-ink">🚫 Was isst du nicht?</h2>
            <p className="mb-3 text-sm text-sprossa-muted">Kommasepariert, z.B. „Pilze, Innereien, Rote Bete"</p>
            <input
              type="text"
              value={dislikedIngredients}
              onChange={(e) => setDislikedIngredients(e.target.value)}
              className="w-full rounded-xl border border-sprossa-muted/20 px-4 py-3 text-sprossa-ink"
              placeholder="Pilze, Innereien, Rote Bete"
            />
          </div>
        </div>
      )}

      {/* ═══ Step 3: Shopping habits ═══ */}
      {view === 3 && (
        <div className="space-y-6">
          <div>
            <h2 className="mb-2 font-display text-lg font-semibold text-sprossa-ink">🏪 Wo kauft ihr ein?</h2>
            <div className="space-y-3">
              {SUPERMARKET_OPTIONS.map((opt) => (
                <label
                  key={opt.value}
                  className={`flex items-center gap-4 rounded-xl border-2 p-4 cursor-pointer transition-all ${
                    supermarket === opt.value
                      ? "border-sprossa-green bg-sprossa-green/5"
                      : "border-sprossa-muted/20 bg-white"
                  }`}
                >
                  <input
                    type="radio"
                    name="supermarket"
                    value={opt.value}
                    checked={supermarket === opt.value}
                    onChange={() => setSupermarket(opt.value)}
                    className="size-5 accent-sprossa-green"
                  />
                  <span className="font-bold text-sprossa-ink">{opt.label}</span>
                </label>
              ))}
            </div>
          </div>

          <div>
            <h2 className="mb-2 font-display text-lg font-semibold text-sprossa-ink">💰 Monatliches Budget</h2>
            <p className="mb-3 text-sm text-sprossa-muted">Was gebt ihr monatlich für Lebensmittel aus?</p>
            <div className="space-y-3">
              {BUDGET_OPTIONS.map((opt) => (
                <label
                  key={opt.value}
                  className={`flex items-center gap-4 rounded-xl border-2 p-4 cursor-pointer transition-all ${
                    budgetRange === opt.value
                      ? "border-sprossa-green bg-sprossa-green/5"
                      : "border-sprossa-muted/20 bg-white"
                  }`}
                >
                  <input
                    type="radio"
                    name="budgetRange"
                    value={opt.value}
                    checked={budgetRange === opt.value}
                    onChange={() => setBudgetRange(opt.value)}
                    className="size-5 accent-sprossa-green"
                  />
                  <span className="font-bold text-sprossa-ink">{opt.label}</span>
                </label>
              ))}
            </div>
          </div>

          <div>
            <h2 className="mb-2 font-display text-lg font-semibold text-sprossa-ink">🛍️ Wie oft kauft ihr ein?</h2>
            <div className="space-y-3">
              {FREQUENCY_OPTIONS.map((opt) => (
                <label
                  key={opt.value}
                  className={`flex items-center gap-4 rounded-xl border-2 p-4 cursor-pointer transition-all ${
                    shoppingFrequency === opt.value
                      ? "border-sprossa-green bg-sprossa-green/5"
                      : "border-sprossa-muted/20 bg-white"
                  }`}
                >
                  <input
                    type="radio"
                    name="shoppingFrequency"
                    value={opt.value}
                    checked={shoppingFrequency === opt.value}
                    onChange={() => {
                      const value = opt.value;
                      setShoppingFrequency(value);
                      // Das Backend verlangt bei jedem Rhythmus ausser
                      // "nach Bedarf" mindestens einen Einkaufstag. Ohne
                      // Vorauswahl blieb der Schritt mit einer generischen
                      // Fehlermeldung stehen (Befund S-08, 422 auf
                      // PUT /households). Samstag ist der Standard-Einkaufstag.
                      if (value !== "nach_bedarf" && shoppingDays.length === 0) {
                        setShoppingDays([6]);
                      }
                    }}
                    className="size-5 accent-sprossa-green"
                  />
                  <span className="font-bold text-sprossa-ink">{opt.label}</span>
                </label>
              ))}
            </div>

            {shoppingFrequency && shoppingFrequency !== "nach_bedarf" && (
              <div className="mt-7 rounded-xl border border-sprossa-ink/10 bg-white p-4">
                <h3 className="mb-1 font-display text-lg font-semibold text-sprossa-ink">
                  An welchen Tagen kauft ihr ein?
                </h3>
                <p className="mb-3 text-sm text-sprossa-muted">
                  Die Einkaufsliste wird danach aufgeteilt – ein Einkauf, ein
                  Einkaufstag. Ohne Tage bleibt es eine Liste für den ganzen Monat.
                </p>
                <div className="flex flex-wrap gap-2">
                  {["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"].map((label, i) => {
                    const day = i + 1;
                    const aktiv = shoppingDays.includes(day);
                    return (
                      <button
                        key={day}
                        type="button"
                        onClick={() =>
                          setShoppingDays((prev) =>
                            prev.includes(day) ? prev.filter((d) => d !== day) : [...prev, day].sort((a, b) => a - b)
                          )
                        }
                        className={`rounded-full border-2 px-4 py-2 text-sm font-bold transition-all ${
                          aktiv
                            ? "border-sprossa-green bg-sprossa-green text-white"
                            : "border-sprossa-muted/25 bg-white text-sprossa-ink"
                        }`}
                        aria-pressed={aktiv}
                      >
                        {label}
                      </button>
                    );
                  })}
                </div>
                {shoppingFrequency === "1x_woche" && shoppingDays.length > 1 && (
                  <p className="mt-2 text-sm text-sprossa-terracotta-ink">
                    Ihr habt „1× pro Woche" gewählt – ein Tag genügt.
                  </p>
                )}
                {shoppingFrequency !== null &&
                  String(shoppingFrequency) !== "nach_bedarf" &&
                  shoppingDays.length === 0 && (
                    <p className="mt-2 text-sm text-sprossa-terracotta-ink">
                      Bitte mindestens einen Einkaufstag auswählen.
                    </p>
                  )}
              </div>
            )}
          </div>
        </div>
      )}

      {/* ═══ Step 4: Time budget ═══ */}
      {view === 4 && (
        <div>
          <p className="mb-6 text-sprossa-muted">
            Wie viel Zeit habt ihr abends zum Kochen? Das hilft uns, passende Rezepte auszuwählen.
          </p>
          <div className="space-y-3">
            {TIME_OPTIONS.map((opt) => (
              <label
                key={opt.value}
                className={`flex items-center gap-4 rounded-xl border-2 p-4 cursor-pointer transition-all ${
                  timeBudget === opt.value
                    ? "border-sprossa-green bg-sprossa-green/5"
                    : "border-sprossa-muted/20 bg-white"
                }`}
              >
                <input
                  type="radio"
                  name="timeBudget"
                  value={opt.value}
                  checked={timeBudget === opt.value}
                  onChange={() => setTimeBudget(opt.value)}
                  className="size-5 accent-sprossa-green"
                />
                <div className="flex-1">
                  <span className="font-bold text-sprossa-ink">{opt.label}</span>
                  <p className="text-sm text-sprossa-muted">{opt.desc}</p>
                </div>
              </label>
            ))}
          </div>
        </div>
      )}

      {/* ═══ Step 5: Done! ═══ */}
      {view === 5 && (
        <div className="text-center">
          <div className="mb-6 text-6xl">🎉</div>
          <h2 className="mb-4 font-display text-2xl font-bold text-sprossa-green">
            Fertig! Euer Sprossa-Konto ist bereit.
          </h2>
          <p className="mb-8 text-sprossa-muted">
            Hier ist eine Zusammenfassung – ihr könnt alles später im Profil anpassen.
          </p>

          <div className="mb-8 rounded-xl border border-sprossa-ink/10 bg-white p-6 text-left">
            <table className="w-full text-sm">
              <tbody>
                <tr className="border-b border-sprossa-ink/10">
                  <td className="py-2 font-semibold text-sprossa-muted">Haushalt</td>
                  <td className="py-2 text-sprossa-ink">{householdName}</td>
                </tr>
                <tr className="border-b border-sprossa-ink/10">
                  <td className="py-2 font-semibold text-sprossa-muted">Mitglieder</td>
                  <td className="py-2 text-sprossa-ink">{memberSummary()}</td>
                </tr>
                <tr className="border-b border-sprossa-ink/10">
                  <td className="py-2 font-semibold text-sprossa-muted">Ess-Typ</td>
                  <td className="py-2 text-sprossa-ink">{selectedDietSummary()}</td>
                </tr>
                <tr className="border-b border-sprossa-ink/10">
                  <td className="py-2 font-semibold text-sprossa-muted">Allergien</td>
                  <td className="py-2 text-sprossa-ink">{selectedAllergySummary()}</td>
                </tr>
                <tr className="border-b border-sprossa-ink/10">
                  <td className="py-2 font-semibold text-sprossa-muted">Küchen-Präferenzen</td>
                  <td className="py-2 text-sprossa-ink">{selectedCuisineSummary()}</td>
                </tr>
                <tr className="border-b border-sprossa-ink/10">
                  <td className="py-2 font-semibold text-sprossa-muted">Abneigungen</td>
                  <td className="py-2 text-sprossa-ink">{dislikedIngredients || "Keine"}</td>
                </tr>
                <tr className="border-b border-sprossa-ink/10">
                  <td className="py-2 font-semibold text-sprossa-muted">Supermarkt</td>
                  <td className="py-2 text-sprossa-ink">
                    {(() => { const o = SUPERMARKET_OPTIONS.find((o) => o.value === supermarket); return o ? o.label : "–"; })()}
                  </td>
                </tr>
                <tr className="border-b border-sprossa-ink/10">
                  <td className="py-2 font-semibold text-sprossa-muted">Monatsbudget</td>
                  <td className="py-2 text-sprossa-ink">
                    {(() => { const o = BUDGET_OPTIONS.find((o) => o.value === budgetRange); return o ? o.label : "–"; })()}
                  </td>
                </tr>
                <tr className="border-b border-sprossa-ink/10">
                  <td className="py-2 font-semibold text-sprossa-muted">Einkaufs-Rhythmus</td>
                  <td className="py-2 text-sprossa-ink">
                    {(() => { const o = FREQUENCY_OPTIONS.find((o) => o.value === shoppingFrequency); return o ? o.label : "–"; })()}
                  </td>
                </tr>
                <tr>
                  <td className="py-2 font-semibold text-sprossa-muted">Zeitbudget</td>
                  <td className="py-2 text-sprossa-ink">
                    {(() => { const o = TIME_OPTIONS.find((o) => o.value === timeBudget); return o ? o.label : "–"; })()}
                  </td>
                </tr>
              </tbody>
            </table>

            {planResult && (
              <div className="mt-4 rounded-lg bg-sprossa-sage p-3 text-sm font-medium text-sprossa-dark">
                {planResult}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Error */}
      {error && (
        <div className="mt-4 rounded-lg bg-sprossa-error/10 border border-sprossa-error p-3 text-sm text-sprossa-error font-medium">
          {error}
        </div>
      )}

      {/* Navigation */}
      <div className="mt-8 flex items-center justify-between gap-4">
        <button
          onClick={() => setStep(Math.max(0, step - 1))}
          disabled={step === 0}
          className="rounded-xl border border-sprossa-muted/30 px-5 py-3 text-sprossa-ink font-bold disabled:opacity-40"
        >
          ← Zurück
        </button>

        <button
          onClick={handleNext}
          disabled={loading || !canProceed()}
          className="rounded-xl bg-sprossa-green px-6 py-3 font-bold text-white hover:bg-sprossa-dark disabled:opacity-60"
        >
          {loading ? "Wird gespeichert…" : nextStepLabel()}
        </button>
      </div>
    </section>
  );
}
