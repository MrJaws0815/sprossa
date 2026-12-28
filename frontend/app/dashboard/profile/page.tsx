"use client";
import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import SprossMark from "../../SprossMark";
import { authHeaders, getApiBase } from "../../lib/auth";
import { formatMultiplier, formatNumber } from "../../lib/numbers";
import { Check, Flag, ShoppingCart } from "lucide-react";

type DietType = "fleisch" | "fisch" | "vegetarisch" | "vegan";
type Allergy = "gluten" | "laktose" | "nüsse" | "ei" | "soja";
type Cuisine = "deutsch" | "italienisch" | "asiatisch" | "orientalisch" | "mexikanisch";
type Supermarket = "aldi" | "rewe" | "edeka" | "lidl" | "anderer";
type ShoppingFrequency = "1x_woche" | "2x_woche" | "mehrmals_woche" | "nach_bedarf";
type BudgetRange = "under_200" | "200_400" | "400_600" | "600_800" | "over_800";
type TimeBudget = "under_15" | "15_30" | "30_45" | "over_45";

const DIET_LABELS: Record<string, string> = {
  fleisch: "🥩 Fleisch",
  fisch: "🐟 Fisch",
  vegetarisch: "🥦 Vegetarisch",
  vegan: "🌱 Vegan",
};
// F-06: Die 14 EU-Hauptallergene (LMIV Anhang II)
const ALLERGY_LABELS: Record<string, string> = {
  gluten: "🌾 Gluten",
  krebstiere: "🦐 Krebstiere",
  ei: "🥚 Eier",
  fisch: "🐟 Fisch",
  erdnuss: "🥜 Erdnüsse",
  soja: "🫘 Soja",
  milch: "🥛 Milch",
  schalenfruechte: "🌰 Schalenfrüchte",
  sellerie: "🥬 Sellerie",
  senf: "🟡 Senf",
  sesam: "⚪ Sesam",
  sulfite: "🍷 Sulfite",
  lupinen: "🌱 Lupinen",
  weichtiere: "🦑 Weichtiere",
};
const CUISINE_LABELS: Record<string, string> = {
  // SPR-025: Die 🇩🇪-Flagge wird unter Windows als „DE" gerendert – hier steht
  // nur noch Text, das Icon liefert die Chip-Komponente.
  deutsch: "Deutsch",
  italienisch: "🍝 Italienisch",
  asiatisch: "🥟 Asiatisch",
  orientalisch: "🧆 Orientalisch",
  mexikanisch: "🌮 Mexikanisch",
};
const SUPERMARKET_LABELS: Record<string, string> = {
  aldi: "Aldi", rewe: "Rewe", edeka: "Edeka", lidl: "Lidl", anderer: "Anderer",
};
const BUDGET_LABELS: Record<string, string> = {
  under_200: "< 200 €", "200_400": "200–400 €", "400_600": "400–600 €",
  "600_800": "600–800 €", over_800: "800+ €",
};
const FREQUENCY_LABELS: Record<string, string> = {
  "1x_woche": "1×/Woche", "2x_woche": "2×/Woche",
  mehrmals_woche: "Mehrmals/Woche", nach_bedarf: "Nach Bedarf",
};

/**
 * SPR-025: EINE Chip-Semantik für alle Auswahlgruppen.
 *
 * Vorher waren die Chips `<button type="submit">` ohne `aria-pressed` – ob
 * etwas gewählt war, ließ sich nur an der Farbe erkennen, und die
 * Budget-Gruppe nutzte als einzige Terrakotta. Jetzt: `type="button"`,
 * `aria-pressed`, überall Grün + Häkchen.
 */
function AuswahlChip({
  aktiv,
  onClick,
  children,
}: {
  aktiv: boolean;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={aktiv}
      className={`inline-flex min-h-11 items-center gap-1.5 rounded-xl border-2 px-3 py-2 text-sm font-bold transition-all ${
        aktiv
          ? "border-sprossa-green bg-sprossa-green/10 text-sprossa-green"
          : "border-sprossa-muted/20 bg-white text-sprossa-muted hover:border-sprossa-green/40"
      }`}
    >
      {children}
      {aktiv && <Check className="size-4" aria-hidden="true" />}
    </button>
  );
}

/** SPR-025: Vergleichsstand für den Dirty-State (ungespeicherte Änderungen). */
type ProfilStand = {
  name: string;
  diet: string[];
  allergies: string[];
  cuisines: string[];
  dislikes: string;
  supermarket: string | null;
  budget: string | null;
  freq: string | null;
  time: string | null;
  nutrition: { calorie_level: string; protein_level: string; carb_level: string };
  cookOnce: boolean;
  days: number[];
  consent: boolean;
  pf: Record<string, number>;
};

function standString(x: ProfilStand): string {
  return JSON.stringify(x);
}

export default function ProfilePage() {
  const router = useRouter();
  const [householdId, setHouseholdId] = useState<string | null>(null);
  const [householdName, setHouseholdName] = useState("Mein Haushalt");
  const [members, setMembers] = useState<any[]>([]);
  const [newName, setNewName] = useState("");
  const [newAge, setNewAge] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [saveMsg, setSaveMsg] = useState("");
  const [error, setError] = useState("");

  // Dietary profile fields
  let dietaryProfile: any = {};
  const [dietTypes, setDietTypes] = useState<string[]>([]);
  const [allergies, setAllergies] = useState<string[]>([]);
  // B-13: Allergien sind Gesundheitsdaten - ohne Einwilligung nicht speicherbar.
  const [healthConsent, setHealthConsent] = useState(false);
  // L-01: Berechtigung fuer die Einkaufstag-Erinnerung
  const [erinnerung, setErinnerung] = useState<string>("unbekannt");
  const [healthConsentAt, setHealthConsentAt] = useState<string | null>(null);
  // B-14: Konto-Verwaltung (Art. 15-20)
  const [pwCurrent, setPwCurrent] = useState("");
  const [pwNew, setPwNew] = useState("");
  const [pwMsg, setPwMsg] = useState("");
  const [deleteStep, setDeleteStep] = useState(0); // 0 = zu, 1 = Rueckfrage
  const [cuisines, setCuisines] = useState<string[]>([]);
  const [dislikedIngredients, setDislikedIngredients] = useState("");
  const [supermarket, setSupermarket] = useState<string | null>(null);
  const [budgetRange, setBudgetRange] = useState<string | null>(null);
  const [shoppingFrequency, setShoppingFrequency] = useState<string | null>(null);
  const [timeBudget, setTimeBudget] = useState<string | null>(null);
  // F3: grobes Nährwert-Band je Haushalt. Kein Personenbezug, keine
  // Gesundheitsdaten — nur die Frage "eher leichter oder kräftiger kochen?".
  const [nutritionPrefs, setNutritionPrefs] = useState<{ calorie_level: string; protein_level: string; carb_level: string }>({
    calorie_level: "mittel",
    protein_level: "mittel",
    carb_level: "mittel",
  });
  const [cookOnceEnabled, setCookOnceEnabled] = useState<boolean>(true);
  const [shoppingDays, setShoppingDays] = useState<number[]>([]);

  // Member portion factors
  const [portionFactors, setPortionFactors] = useState<Record<string, number>>({});
  // SPR-009: Welche Faktoren hat der Nutzer selbst gesetzt? Nur so lässt sich
  // „gleiches Alter, anderer Faktor" erklären (gespeichertes Override).
  const [manuelleFaktoren, setManuelleFaktoren] = useState<Record<string, boolean>>({});
  // SPR-025: Sticky-Save braucht einen Vergleichsstand vom letzten Laden/Speichern.
  const [basisStand, setBasisStand] = useState("");
  // SPR-025: Rückfrage vor dem Entfernen eines Mitglieds.
  const [entfernenReq, setEntfernenReq] = useState<{ id: string; name: string } | null>(null);

  // SPR-025: Dirty-State – jede Änderung an einer Einstellung macht die
  // Sticky-Leiste sichtbar, statt dass ein Speichern-Button am Seitenende
  // übersehen wird.
  const aktuellerStand = useMemo(
    () =>
      standString({
        name: householdName,
        diet: dietTypes,
        allergies,
        cuisines,
        dislikes: dislikedIngredients,
        supermarket,
        budget: budgetRange,
        freq: shoppingFrequency,
        time: timeBudget,
        nutrition: nutritionPrefs,
        cookOnce: cookOnceEnabled,
        days: shoppingDays,
        consent: healthConsent,
        pf: portionFactors,
      }),
    [
      householdName, dietTypes, allergies, cuisines, dislikedIngredients,
      supermarket, budgetRange, shoppingFrequency, timeBudget, nutritionPrefs,
      cookOnceEnabled, shoppingDays, healthConsent, portionFactors,
    ],
  );
  const geaendert = basisStand !== "" && aktuellerStand !== basisStand;

  useEffect(() => {
    loadHousehold();
  }, []);

  /**
   * S-05: Altersgewichtung fuer Portionen.
   *
   * Diese Werte MUESSEN mit `calculate_total_portions` in
   * backend/app/services/plan_generator.py uebereinstimmen. Vorher hatte das
   * Frontend eine eigene Staffelung (<10 Jahre = 0.85), das Backend eine
   * andere (<10 = 0.7). Ergebnis: Das Profil zeigte 3,70 Portionen, der Plan
   * rechnete mit 3,20 - und niemand konnte sagen, welcher Wert gilt.
   */
  function ageBasedPortionFactor(age: number | null): number {
    if (age === null || age === undefined) return 1.0;
    if (age < 4) return 0.3;
    if (age <= 7) return 0.5;
    if (age <= 12) return 0.7;
    return 1.0;
  }

  async function loadHousehold() {
    try {
      const hhRes = await fetch(`${getApiBase()}/households`, { headers: authHeaders() });
      if (!hhRes.ok) { setLoading(false); return; }
      const hhList = await hhRes.json();
      if (hhList.length > 0) {
        const hh = hhList[0];
        setHouseholdId(hh.id);
        setHouseholdName(hh.name);
        const dp = hh.dietary_profile || {};
        dietaryProfile = dp;
        setDietTypes(dp.diet_types || []);
        setAllergies(dp.allergies || []);
        setHealthConsentAt(hh.health_data_consent_at ?? null);
        setHealthConsent(Boolean(hh.health_data_consent_at));
        setCuisines(dp.preferred_cuisines || []);
        setDislikedIngredients(dp.disliked_ingredients || "");
        setSupermarket(dp.preferred_supermarket || null);
        setBudgetRange(dp.monthly_budget_range || null);
        setShoppingFrequency(dp.shopping_frequency || null);
        setTimeBudget(dp.time_budget || null);
        setNutritionPrefs({
          calorie_level: dp.nutrition_prefs?.calorie_level || "mittel",
          protein_level: dp.nutrition_prefs?.protein_level || "mittel",
          carb_level: dp.nutrition_prefs?.carb_level || "mittel",
        });
        setCookOnceEnabled(dp.cook_once_enabled ?? true);
        setShoppingDays(dp.shopping_days || []);

        const mRes = await fetch(`${getApiBase()}/households/${hh.id}/members`, { headers: authHeaders() });
        let pfStand: Record<string, number> = {};
        if (mRes.ok) {
          const mList = await mRes.json();
          setMembers(mList);
          // Initialize portion factors: gespeicherten Wert bevorzugen,
          // sonst Altersschätzung (bis der Nutzer den Regler bewegt).
          const pf: Record<string, number> = {};
          const manuell: Record<string, boolean> = {};
          for (const m of mList) {
            const gespeichert = m?.dietary_goals?.portion_factor;
            const vorschlag = ageBasedPortionFactor(m.age);
            const hatWert = typeof gespeichert === "number" && gespeichert >= 0;
            pf[m.id] = hatWert ? gespeichert : vorschlag;
            // Abweichung vom Altersvorschlag = bewusst überschrieben.
            manuell[m.id] = hatWert && Math.abs(gespeichert - vorschlag) > 0.005;
          }
          setPortionFactors(pf);
          setManuelleFaktoren(manuell);
          pfStand = pf;
        }

        // SPR-025: Ausgangsstand für den Dirty-State merken.
        setBasisStand(
          standString({
            name: hh.name ?? "",
            diet: dp.diet_types || [],
            allergies: dp.allergies || [],
            cuisines: dp.preferred_cuisines || [],
            dislikes: dp.disliked_ingredients || "",
            supermarket: dp.preferred_supermarket || null,
            budget: dp.monthly_budget_range || null,
            freq: dp.shopping_frequency || null,
            time: dp.time_budget || null,
            nutrition: {
              calorie_level: dp.nutrition_prefs?.calorie_level || "mittel",
              protein_level: dp.nutrition_prefs?.protein_level || "mittel",
              carb_level: dp.nutrition_prefs?.carb_level || "mittel",
            },
            cookOnce: dp.cook_once_enabled ?? true,
            days: dp.shopping_days || [],
            consent: Boolean(hh.health_data_consent_at),
            pf: pfStand,
          }),
        );
      }
    } catch (e: any) {
      setError(e.message || "Fehler beim Laden des Profils");
    }
    setLoading(false);
  }

  async function changePassword() {
    setPwMsg("");
    if (pwNew.length < 10) {
      setPwMsg("❌ Das neue Passwort braucht mindestens 10 Zeichen.");
      return;
    }
    try {
      const res = await fetch(`${getApiBase()}/auth/change-password`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...authHeaders() },
        body: JSON.stringify({ current_password: pwCurrent, new_password: pwNew }),
      });
      const d = await res.json().catch(() => ({}));
      if (!res.ok) {
        setPwMsg("❌ " + ((d as any).detail || "Passwort konnte nicht geändert werden."));
        return;
      }
      setPwMsg("✅ Passwort geändert.");
      setPwCurrent(""); setPwNew("");
    } catch {
      setPwMsg("❌ Verbindung fehlgeschlagen.");
    }
  }

  function exportData() {
    // Cookie-basierte Session: der Browser schickt den httpOnly-Cookie mit.
    window.location.href = `${getApiBase()}/auth/export`;
  }

  async function deleteAccount() {
    try {
      const res = await fetch(`${getApiBase()}/auth/me`, { method: "DELETE", headers: authHeaders() });
      if (res.ok || res.status === 401) {
        window.location.href = "/";
        return;
      }
      setError("Konto konnte nicht gelöscht werden.");
    } catch {
      setError("Verbindung fehlgeschlagen.");
    }
    setDeleteStep(0);
  }

  /**
   * Portions-Faktoren der Mitglieder speichern (nur geänderte).
   *
   * Danach wird gegengelesen: erst wenn der Server den Wert zurückgibt, gilt
   * er als gespeichert. Das behebt den Eindruck "erst nach mehrmaligem
   * Speichern richtig" - vorher zeigte die Seite nach dem Speichern noch den
   * alten Stand aus dem React-State.
   */
  async function savePortionFactors(): Promise<boolean> {
    if (!householdId) return true;
    let alleOk = true;
    for (const m of members) {
      const wert = portionFactors[m.id];
      if (typeof wert !== "number") continue;
      const gespeichert =
        typeof m?.dietary_goals?.portion_factor === "number"
          ? (m.dietary_goals.portion_factor as number)
          : null;
      const automatisch = ageBasedPortionFactor(m.age);
      // Nichts geändert? Dann bleibt es bei "automatisch" bzw. beim alten Wert.
      const unveraendert =
        gespeichert === null
          ? Math.abs(wert - automatisch) < 0.005
          : Math.abs(wert - gespeichert) < 0.005;
      if (unveraendert) continue;
      try {
        const res = await fetch(
          `${getApiBase()}/households/${householdId}/members/${m.id}`,
          {
            method: "PATCH",
            headers: { "Content-Type": "application/json", ...authHeaders() },
            body: JSON.stringify({ dietary_goals: { portion_factor: wert } }),
          },
        );
        if (!res.ok) {
          alleOk = false;
          continue;
        }
        // Gegenlesen: der Server ist die Wahrheit, nicht der React-State.
        const nach = await res.json().catch(() => null);
        const bestaetigt = nach?.dietary_goals?.portion_factor;
        if (typeof bestaetigt !== "number" || Math.abs(bestaetigt - wert) > 0.005) {
          alleOk = false;
        }
      } catch {
        alleOk = false;
      }
    }
    return alleOk;
  }

  async function saveHousehold() {
    if (!householdId) return;
    setSaveMsg("");
    setError("");
    // Muss zur Regel im Backend passen (`_validate_shopping_days`): ohne
    // Einkaufsrhythmus gilt die Master-Liste, dann ist kein Tag nötig. Vorher
    // blockierte die Prüfung jeden Haushalt mit leerem Rhythmus — ein Profil
    // ohne Einkaufsfrequenz liess sich gar nicht speichern.
    const istMasterListe = !shoppingFrequency || shoppingFrequency === "nach_bedarf";
    if (!istMasterListe && shoppingDays.length === 0) {
      setError("Bitte mindestens einen Einkaufstag auswählen.");
      return;
    }
    if (allergies.length > 0 && !healthConsent) {
      setError(
        "Allergien sind Gesundheitsdaten. Bitte bestätige die Einwilligung (Art. 9 DSGVO), bevor du sie speicherst.",
      );
      return;
    }
    setSaving(true);
    try {
      const dp: any = {
        diet_types: dietTypes,
        allergies: allergies,
        preferred_cuisines: cuisines,
        disliked_ingredients: dislikedIngredients,
        preferred_supermarket: supermarket,
        monthly_budget_range: budgetRange,
        shopping_frequency: shoppingFrequency,
        time_budget: timeBudget,
        nutrition_prefs: nutritionPrefs,
        cook_once_enabled: cookOnceEnabled,
        shopping_days: shoppingDays,
      };
      const res = await fetch(`${getApiBase()}/households/${householdId}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json", ...authHeaders() },
        body: JSON.stringify({
          name: householdName,
          dietary_profile: dp,
          health_data_consent: healthConsent,
        }),
      });
      if (res.ok) {
        // Portions-Faktoren je Mitglied speichern (Befund 01.12.2026: der
        // Regler wurde nie persistiert und sprang beim Neuladen zurück).
        const alleFaktorenOk = await savePortionFactors();
        if (alleFaktorenOk) {
          setSaveMsg("✅ Gespeichert!");
        } else {
          setSaveMsg("⚠️ Profil gespeichert, Portionen konnten nicht gespeichert werden");
        }
        setTimeout(() => setSaveMsg(""), 4000);
        await loadHousehold();
      } else {
        setSaveMsg("❌ Fehler beim Speichern");
      }
    } catch (e: any) {
      setError(e.message || "Fehler beim Speichern des Profils");
    }
    setSaving(false);
  }

  async function addMember() {
    if (!householdId || !newName) return;
    setError("");
    try {
      await fetch(`${getApiBase()}/households/${householdId}/members`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...authHeaders() },
        body: JSON.stringify({ name: newName, age: newAge }),
      });
      setNewName(""); setNewAge(null);
      await loadHousehold();
    } catch (e: any) {
      setError(e.message || "Fehler beim Hinzufügen des Mitglieds");
    }
  }

  async function removeMember(mid: string) {
    if (!householdId) return;
    setError("");
    try {
      await fetch(`${getApiBase()}/households/${householdId}/members/${mid}`, {
        method: "DELETE", headers: authHeaders(),
      });
      await loadHousehold();
    } catch (e: any) {
      setError(e.message || "Fehler beim Entfernen des Mitglieds");
    }
  }

  // ─── Toggle helpers ──────────────────────────────────────────────────────

  // Funktional updaten (siehe Onboarding): mit dem Render-Wert gingen
  // schnelle Klicks verloren.
  function toggleArray(
    _arr: string[],
    val: string,
    setter: React.Dispatch<React.SetStateAction<string[]>>,
  ) {
    setter((prev) => (prev.includes(val) ? prev.filter((x) => x !== val) : [...prev, val]));
  }

  function handleFrequencyChange(f: string) {
    setShoppingFrequency(f);
    // Bei Wechsel auf einen Modus mit festen Einkaufstagen: nie leer lassen.
    if (f !== "nach_bedarf" && shoppingDays.length === 0) {
      setShoppingDays([1]); // Montag als Default
    }
  }

  function toggleShoppingDay(day: number) {
    setShoppingDays((prev) => {
      if (prev.includes(day)) {
        if (prev.length <= 1) return prev; // Mindestens 1 Tag
        return prev.filter((d) => d !== day);
      }
      return [...prev, day].sort((a, b) => a - b);
    });
  }

  if (loading) return (
    <section className="py-8">
      <div className="space-y-6 p-8">
        {[1, 2, 3].map((i) => (
          <div key={i} className="animate-pulse bg-sprossa-muted/10 rounded-xl h-24" />
        ))}
      </div>
    </section>
  );

  return (
    <section className="py-8">
      <h1 className="mb-6 flex items-center gap-2 font-display text-3xl font-bold text-sprossa-ink"><SprossMark size={26} color="#3A7D44" /><span>Profil – {householdName}</span></h1>

      {/* ═══ Sektion 1: Haushalt & Mitglieder ═══ */}
      <div className="mb-8 rounded-xl border border-sprossa-ink/10 bg-white p-6">
        <h2 className="mb-4 font-display text-xl font-semibold text-sprossa-ink">🏠 Haushalt & Mitglieder</h2>
        <div className="space-y-3">
          {/* SPR-028: benanntes Feld statt eines anonymen Textinputs. */}
          <label htmlFor="haushaltsname" className="block text-sm font-semibold text-sprossa-ink">
            Name des Haushalts
          </label>
          <input id="haushaltsname" type="text" name="household_name" autoComplete="organization"
            className="w-full rounded-xl border-2 border-sprossa-muted/20 px-4 py-3 text-sprossa-ink"
            value={householdName} onChange={(e) => setHouseholdName(e.target.value)} />
        </div>

        <ul className="mt-4 mb-4 space-y-2">
          {members.map((m) => (
            <li key={m.id} className="flex items-center justify-between gap-2 border-b border-sprossa-ink/10 pb-2">
              <span className="text-sprossa-ink">{m.name}{m.age ? ` (${m.age} J.)` : ""}</span>
              {/* SPR-025: Entfernen ist destruktiv (Plan + Portionen hängen
                  daran) – deshalb Rückfrage statt sofortigem Löschen. */}
              <button
                type="button"
                onClick={() => setEntfernenReq({ id: m.id, name: m.name })}
                className="inline-flex min-h-11 items-center rounded-lg border border-sprossa-error px-3 text-xs font-semibold text-sprossa-error hover:bg-sprossa-error/10"
              >
                Entfernen
              </button>
            </li>
          ))}
        </ul>
        {/* SPR-025: echtes Formular – Enter im Namensfeld fügt das Mitglied hinzu. */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void addMember();
          }}
          className="flex flex-col gap-2 sm:flex-row sm:items-end"
        >
          <div className="w-full sm:w-auto">
            <label htmlFor="mitglied-name" className="mb-1 block text-sm font-semibold text-sprossa-ink">Name</label>
            <input id="mitglied-name" type="text" name="member_name" autoComplete="off"
              className="w-full rounded-xl border-2 border-sprossa-muted/20 px-4 py-2 text-sprossa-ink"
              value={newName} onChange={(e) => setNewName(e.target.value)} />
          </div>
          <div className="w-full sm:w-24">
            <label htmlFor="mitglied-alter" className="mb-1 block text-sm font-semibold text-sprossa-ink">Alter</label>
            <input id="mitglied-alter" type="number" name="member_age" inputMode="numeric" min="0" max="120"
              className="w-full rounded-xl border-2 border-sprossa-muted/20 px-4 py-2 text-sprossa-ink"
              value={newAge ?? ""} onChange={(e) => setNewAge(parseInt(e.target.value) || null)} />
          </div>
          <button type="submit" disabled={!newName.trim()}
            className="min-h-11 w-full rounded-xl bg-sprossa-green px-4 py-2 font-bold text-white hover:bg-sprossa-dark disabled:opacity-50 sm:w-auto">
            Hinzufügen
          </button>
        </form>
      </div>

      {/* ═══ Sektion 2: Ernährungsprofil ═══ */}
      <div className="mb-8 rounded-xl border border-sprossa-ink/10 bg-white p-6">
        <h2 className="mb-4 font-display text-xl font-semibold text-sprossa-ink">🥗 Ernährungsprofil</h2>

        {/* Ess-Typ */}
        <div className="mb-4">
          <h3 className="mb-2 font-display text-lg font-semibold text-sprossa-ink">Esst ihr…</h3>
          <div className="flex flex-wrap gap-2">
            {(["fleisch", "fisch", "vegetarisch", "vegan"] as string[]).map((t) => (
              <AuswahlChip key={t} aktiv={dietTypes.includes(t)} onClick={() => toggleArray(dietTypes, t, setDietTypes)}>
                {DIET_LABELS[t]}
              </AuswahlChip>
            ))}
          </div>
        </div>

        {/* Allergien */}
        <div className="mb-4">
          <h3 className="mb-2 font-display text-lg font-semibold text-sprossa-ink">Allergien & Unverträglichkeiten</h3>
          <div className="flex flex-wrap gap-2">
            {(Object.keys(ALLERGY_LABELS) as string[]).map((a) => (
              <AuswahlChip key={a} aktiv={allergies.includes(a)} onClick={() => toggleArray(allergies, a, setAllergies)}>
                {ALLERGY_LABELS[a]}
              </AuswahlChip>
            ))}
          </div>

          {/* B-13: Einwilligung nach Art. 9 DSGVO - Allergien sind
              Gesundheitsdaten. Ohne Haken wird nicht gespeichert. */}
          <div className="mt-3 rounded-xl border border-sprossa-ink/10 bg-sprossa-sage/50 p-4">
            <label className="flex items-start gap-3 text-sm text-sprossa-ink">
              <input
                type="checkbox"
                checked={healthConsent}
                onChange={(e) => setHealthConsent(e.target.checked)}
                className="mt-0.5 size-4 shrink-0"
              />
              <span>
                Ich willige ein, dass Allergien und Unverträglichkeiten als
                Gesundheitsdaten gespeichert und zur Rezeptauswahl verwendet werden.
                Diese Einwilligung kann ich jederzeit widerrufen; dann werden die
                Angaben gelöscht (Art. 9 DSGVO).
              </span>
            </label>
            <p className="mt-2 text-xs text-sprossa-muted">
              {healthConsentAt
                ? `Einwilligung erteilt am ${new Date(healthConsentAt).toLocaleDateString("de-DE")}.`
                : "Noch keine Einwilligung erteilt."}
            </p>
          </div>
        </div>

        {/* L-01: Erinnerung an den Einkaufstag */}
        <div className="mb-4">
          <h3 className="mb-2 font-display text-lg font-semibold text-sprossa-ink">
            Erinnerung an den Einkaufstag
          </h3>
          <button
            type="button"
            disabled={erinnerung === "granted"}
            onClick={async () => {
              if (!("Notification" in window)) {
                setErinnerung("nicht-unterstuetzt");
                return;
              }
              const ergebnis = await Notification.requestPermission();
              setErinnerung(ergebnis);
            }}
            className="inline-flex min-h-11 items-center rounded-xl border-2 border-sprossa-green px-4 font-bold text-sprossa-green disabled:border-sprossa-muted/30 disabled:text-sprossa-muted"
          >
            {erinnerung === "granted"
              ? "Erinnerung aktiv"
              : erinnerung === "denied"
                ? "Im Browser blockiert"
                : erinnerung === "nicht-unterstuetzt"
                  ? "Nicht unterstützt"
                  : "Erinnerung aktivieren"}
          </button>
          <p className="mt-1 text-[13px] text-sprossa-muted">
            Wir melden uns am Abend vor eurem Einkaufstag – nur dann, nie
            zwischendurch.
          </p>
        </div>

        {/* Küchen-Präferenzen */}
        <div className="mb-4">
          <h3 className="mb-2 font-display text-lg font-semibold text-sprossa-ink">Küchen-Präferenzen</h3>
          <div className="flex flex-wrap gap-2">
            {(["deutsch", "italienisch", "asiatisch", "orientalisch", "mexikanisch"] as string[]).map((c) => (
              <AuswahlChip key={c} aktiv={cuisines.includes(c)} onClick={() => toggleArray(cuisines, c, setCuisines)}>
                {c === "deutsch" && <Flag className="size-4" aria-hidden="true" />}
                {CUISINE_LABELS[c]}
              </AuswahlChip>
            ))}
          </div>
        </div>

        {/* Abneigungen */}
        <div className="mb-4">
          <h3 className="mb-2 font-display text-lg font-semibold text-sprossa-ink">Abneigungen</h3>
          <p className="mb-1 text-xs text-sprossa-muted">Kommasepariert, z.B. „Pilze, Innereien, Rote Bete"</p>
          <input type="text" name="dislikes" autoComplete="off" spellCheck={false}
            className="w-full rounded-xl border border-sprossa-muted/20 px-4 py-2 text-sprossa-ink"
            value={dislikedIngredients} onChange={(e) => setDislikedIngredients(e.target.value)}
            placeholder="Pilze, Innereien, Rote Bete" />
        </div>
      </div>

      {/* ═══ Sektion 3: Einkaufsdaten & Portionen ═══ */}
      <div className="mb-8 rounded-xl border border-sprossa-ink/10 bg-white p-6">
        <h2 className="mb-4 font-display text-xl font-semibold text-sprossa-ink"><ShoppingCart className="inline size-4 align-[-2px]" aria-hidden="true" /> Einkaufsdaten & Portionen</h2>

        {/* Supermarkt */}
        <div className="mb-4">
          <h3 className="mb-2 font-display text-lg font-semibold text-sprossa-ink">Wo kauft ihr ein?</h3>
          <div className="flex flex-wrap gap-2">
            {(["aldi", "rewe", "edeka", "lidl", "anderer"] as string[]).map((s) => (
              <AuswahlChip key={s} aktiv={supermarket === s} onClick={() => setSupermarket(s)}>
                {SUPERMARKET_LABELS[s]}
              </AuswahlChip>
            ))}
          </div>
        </div>

        {/* Budget */}
        <div className="mb-4">
          <h3 className="mb-2 font-display text-lg font-semibold text-sprossa-ink">Monatliches Budget</h3>
          <div className="flex flex-wrap gap-2">
            {(["under_200", "200_400", "400_600", "600_800", "over_800"] as string[]).map((b) => (
              <AuswahlChip key={b} aktiv={budgetRange === b} onClick={() => setBudgetRange(b)}>
                {BUDGET_LABELS[b]}
              </AuswahlChip>
            ))}
          </div>
        </div>

        {/* Shopping frequency */}
        <div className="mb-4">
          <h3 className="mb-2 font-display text-lg font-semibold text-sprossa-ink">Wie oft kauft ihr ein?</h3>
          <div className="flex flex-wrap gap-2">
            {([ "1x_woche", "2x_woche", "mehrmals_woche", "nach_bedarf" ] as string[]).map((f) => (
              <AuswahlChip key={f} aktiv={shoppingFrequency === f} onClick={() => handleFrequencyChange(f)}>
                {FREQUENCY_LABELS[f]}
              </AuswahlChip>
            ))}
          </div>
        </div>

        {/* Cook once - eat twice */}
        <div className="mb-4">
          <h3 className="mb-2 font-display text-lg font-semibold text-sprossa-ink">Cook once – eat twice</h3>
          <p className="mb-2 text-sm text-sprossa-muted">
            Gerichte werden doppelt gekocht und am nächsten Tag als Reste erneut serviert – das spart Zeit und Geld.
          </p>
          <label className="flex items-center gap-3 cursor-pointer">
            <input
              type="checkbox"
              checked={cookOnceEnabled}
              onChange={(e) => setCookOnceEnabled(e.target.checked)}
              className="h-5 w-5 accent-sprossa-green"
            />
            <span className="text-sm text-sprossa-ink">{cookOnceEnabled ? "Aktiviert" : "Deaktiviert"}</span>
          </label>
        </div>

        {/* Einkaufstage */}
        {shoppingFrequency !== "nach_bedarf" && (
          <div className="mb-4">
            <h3 className="mb-2 font-display text-lg font-semibold text-sprossa-ink">Einkaufstage</h3>
            <p className="mb-2 text-sm text-sprossa-muted">
              Die Einkaufsliste wird nach deinen Einkaufstagen aufgeteilt.
            </p>
            <div className="flex flex-wrap gap-2">
              {[1, 2, 3, 4, 5, 6, 7].map((d) => (
                <AuswahlChip
                  key={d}
                  aktiv={shoppingDays.includes(d)}
                  onClick={() => toggleShoppingDay(d)}
                >
                  {["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"][d - 1]}
                </AuswahlChip>
              ))}
            </div>
          </div>
        )}

        {/* Portions-Faktoren – SPR-009: Altersvorschlag einheitlich, manuelle
            Überschreibungen sind sichtbar markiert und zurücksetzbar. */}
        <div className="mb-4">
          <h3 className="mb-2 font-display text-lg font-semibold text-sprossa-ink">Portions-Faktoren</h3>
          <p className="mb-1 text-xs text-sprossa-muted">
            Altersbasierter Vorschlag, manuell überschreibbar. Gleiches Alter
            ergibt denselben Vorschlag.
          </p>
          <div className="space-y-3">
            {members.map((m) => {
              const vorschlag = ageBasedPortionFactor(m.age);
              const manuell = Boolean(manuelleFaktoren[m.id]);
              return (
                <div key={m.id} className="rounded-xl border border-sprossa-ink/10 p-3">
                  <div className="flex flex-wrap items-center gap-3">
                    <span className="text-sm text-sprossa-ink w-32">{m.name}{m.age ? ` (${m.age} J.)` : ""}</span>
                    <input type="range" min="0.25" max="2.0" step="0.05"
                      // SPR-028: der Slider hatte kein Label – Screenreader lasen nur „Schieberegler".
                      aria-label={`Portionsfaktor für ${m.name}`}
                      value={portionFactors[m.id] || 1.0}
                      onChange={(e) => {
                        const pf = {...portionFactors};
                        pf[m.id] = parseFloat(e.target.value);
                        setPortionFactors(pf);
                        // SPR-009: Regler bewegt = bewusste Entscheidung.
                        setManuelleFaktoren((prev) => ({ ...prev, [m.id]: true }));
                      }}
                      className="flex-1 accent-sprossa-green" />
                    <span className="text-sm font-bold text-sprossa-ink">{formatMultiplier(portionFactors[m.id] ?? 1)}</span>
                  </div>
                  <p className="mt-1 flex flex-wrap items-center gap-2 text-xs text-sprossa-muted">
                    <span>Vorschlag: {formatMultiplier(vorschlag)}</span>
                    {manuell ? (
                      <>
                        <span className="rounded-full bg-sprossa-amber/15 px-2 py-0.5 font-semibold text-sprossa-amber">
                          manuell angepasst
                        </span>
                        <button
                          type="button"
                          onClick={() => {
                            setPortionFactors((prev) => ({ ...prev, [m.id]: vorschlag }));
                            setManuelleFaktoren((prev) => ({ ...prev, [m.id]: false }));
                          }}
                          className="min-h-11 rounded-lg border border-sprossa-green px-3 font-semibold text-sprossa-green hover:bg-sprossa-sage"
                        >
                          Zurücksetzen
                        </button>
                      </>
                    ) : (
                      <span className="rounded-full bg-sprossa-sage px-2 py-0.5 font-semibold text-sprossa-dark">
                        automatisch
                      </span>
                    )}
                  </p>
                </div>
              );
            })}
          </div>
          {members.length > 0 && (
            <p className="mt-2 text-xs text-sprossa-muted">
              Gesamtfaktor: {formatNumber(members.reduce((sum, m) => sum + (portionFactors[m.id] || 1.0), 0.0), 2, 2)}
            </p>
          )}
        </div>

        {/* Zeitbudget */}
        <div className="mb-4">
          <h3 className="mb-2 font-display text-lg font-semibold text-sprossa-ink">Zeitbudget</h3>
          <div className="flex flex-wrap gap-2">
            {["under_15", "15_30", "30_45", "over_45"].map((t) => (
              <AuswahlChip key={t} aktiv={timeBudget === t} onClick={() => setTimeBudget(t)}>
                {t === "under_15" ? "< 15 Min" : t === "15_30" ? "15–30 Min" : t === "30_45" ? "30–45 Min" : "> 45 Min"}
              </AuswahlChip>
            ))}
          </div>
        </div>

        {/* F3: Nährwert-Vorlieben. Bewusst als grobes Band ("eher leicht /
            mittel / kräftig") — keine Kalorienziele, kein Personenbezug.
            Sie steuern, welche Rezepte der Wochenplan bevorzugt. */}
        <div className="mb-4">
          <h3 className="mb-2 font-display text-lg font-semibold text-sprossa-ink">
            Nährwerte
          </h3>
          <p className="mb-2 text-xs text-sprossa-muted">
            Grobe Richtung fürs Kochen — keine Zielwerte, gilt für den ganzen
            Haushalt. Die Wochenplanung bevorzugt passende Rezepte.
          </p>
          <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-sprossa-muted">
            Energie
          </p>
          <div className="flex flex-wrap gap-2">
            {(["wenig", "mittel", "viel", "egal"] as const).map((stufe) => (
              <AuswahlChip
                key={stufe}
                aktiv={nutritionPrefs.calorie_level === stufe}
                onClick={() =>
                  setNutritionPrefs({ ...nutritionPrefs, calorie_level: stufe })
                }
              >
                {stufe === "wenig"
                  ? "Eher leicht"
                  : stufe === "mittel"
                    ? "Mittel"
                    : stufe === "viel"
                      ? "Eher kräftig"
                      : "Egal"}
              </AuswahlChip>
            ))}
          </div>
          <p className="mb-2 mt-3 text-xs font-semibold uppercase tracking-wide text-sprossa-muted">
            Protein
          </p>
          <div className="flex flex-wrap gap-2">
            {(["wenig", "mittel", "viel", "egal"] as const).map((stufe) => (
              <AuswahlChip
                key={`p-${stufe}`}
                aktiv={nutritionPrefs.protein_level === stufe}
                onClick={() =>
                  setNutritionPrefs({ ...nutritionPrefs, protein_level: stufe })
                }
              >
                {stufe === "wenig" ? "Wenig" : stufe === "mittel" ? "Mittel" : stufe === "viel" ? "Viel" : "Egal"}
              </AuswahlChip>
            ))}
          </div>
          {/* NUT-013: Eine Einstellung ändert keinen bestehenden Plan. Wer das
              nicht weiss, sucht den Fehler in der App. */}
          <p className="mt-3 text-xs text-sprossa-muted">
            Wirkt ab dem nächsten erzeugten Plan.{" "}
            {householdId && (
              <button
                type="button"
                onClick={() => {
                  window.location.href = "/dashboard/plan";
                }}
                className="underline"
              >
                Plan ab morgen anpassen
              </button>
            )}
          </p>
        </div>
      </div>

      {/* SPR-025: Sticky-Save statt eines Buttons am Seitenende. Er erscheint,
          sobald etwas ungespeichert ist, und bleibt beim Scrollen sichtbar
          (auf dem Handy oberhalb der Tab-Leiste). */}
      {(geaendert || saving) && (
        <div className="fixed inset-x-0 bottom-16 z-40 border-t border-sprossa-ink/10 bg-white/95 px-4 py-3 shadow-lg backdrop-blur sm:bottom-0">
          <div className="mx-auto flex max-w-[960px] flex-wrap items-center justify-between gap-3">
            <span className="text-sm font-semibold text-sprossa-ink" role="status" aria-live="polite">
              {saving ? "Wird gespeichert …" : "Ungespeicherte Änderungen"}
            </span>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => { void loadHousehold(); }}
                disabled={saving}
                className="inline-flex min-h-11 items-center rounded-xl border-2 border-sprossa-muted/30 px-4 font-semibold text-sprossa-ink hover:bg-sprossa-sage disabled:opacity-50"
              >
                Verwerfen
              </button>
              <button
                type="button"
                onClick={() => { void saveHousehold(); }}
                disabled={saving}
                className="inline-flex min-h-11 items-center rounded-xl bg-sprossa-green px-5 font-bold text-white hover:bg-sprossa-dark disabled:opacity-60"
              >
                Speichern
              </button>
            </div>
          </div>
        </div>
      )}
      {saveMsg && !geaendert && (
        <p className="mb-8 text-sm font-medium text-sprossa-ink" role="status">{saveMsg}</p>
      )}

      {error && (
        <div className="mb-4 rounded-lg bg-sprossa-error/10 border border-sprossa-error p-3 text-sm text-sprossa-error font-medium">
          {error}
        </div>
      )}

      {/* B-14: Konto & Daten (Art. 15-20 DSGVO). AGB und Datenschutz sagen
          diese Funktionen im Profil zu - vorher gab es sie nicht.
          Der Hinweis "Session laeuft ueber httpOnly-Cookie" war eine
          Entwickler-Notiz und ist hier fehl am Platz (D-07). */}
      <div className="rounded-xl border border-sprossa-ink/10 bg-white p-6">
        <h2 className="mb-1 font-display text-xl font-semibold text-sprossa-ink">
          👤 Konto &amp; Daten
        </h2>
        <p className="mb-5 text-sm text-sprossa-muted">
          Passwort ändern, Daten herunterladen oder das Konto löschen.
        </p>

        <h3 className="mb-2 font-semibold text-sprossa-ink">Passwort ändern</h3>
        {/* SPR-001: Chrome-Autofill braucht einen Benutzernamen-Anker im
            selben Formular. Ohne ihn fuellt der Browser das naechstgelegene
            Textfeld – das war "Abneigungen". */}
        <form
          onSubmit={(e) => { e.preventDefault(); changePassword(); }}
          autoComplete="on"
        >
          <input
            type="email"
            name="username"
            autoComplete="username"
            readOnly
            hidden
            value=""
          />
          <div className="grid gap-3 sm:grid-cols-2">
          <input
            type="password"
            autoComplete="current-password"
            value={pwCurrent}
            onChange={(e) => setPwCurrent(e.target.value)}
            placeholder="Aktuelles Passwort"
            className="w-full rounded-xl border border-sprossa-muted/20 px-4 py-2 text-sprossa-ink"
          />
          <input
            type="password"
            autoComplete="new-password"
            value={pwNew}
            onChange={(e) => setPwNew(e.target.value)}
            placeholder="Neues Passwort (min. 10 Zeichen)"
            className="w-full rounded-xl border border-sprossa-muted/20 px-4 py-2 text-sprossa-ink"
          />
          </div>
          <button
            type="submit"
            className="mt-3 rounded-xl border-2 border-sprossa-green px-5 py-2.5 font-bold text-sprossa-green hover:bg-sprossa-green hover:text-white"
          >
            Passwort ändern
          </button>
        </form>
        {pwMsg && <p className="mt-2 text-sm font-medium text-sprossa-ink">{pwMsg}</p>}

        <div className="mt-6 border-t border-sprossa-ink/10 pt-5">
          <h3 className="mb-1 font-semibold text-sprossa-ink">Meine Daten</h3>
          <p className="mb-3 text-sm text-sprossa-muted">
            Alle gespeicherten Angaben (Konto, Haushalt, Profile, Pläne, Einkaufslisten)
            als JSON-Datei — zum Mitnehmen und Aufbewahren.
          </p>
          <button
            onClick={exportData}
            className="rounded-xl border-2 border-sprossa-ink/20 px-5 py-2.5 font-semibold text-sprossa-ink hover:border-sprossa-green hover:text-sprossa-green"
          >
            ⬇️ Datenexport (JSON)
          </button>
        </div>

        <div className="mt-6 rounded-xl border border-sprossa-error/30 bg-sprossa-error/5 p-4">
          <h3 className="mb-1 font-semibold text-sprossa-error">Konto löschen</h3>
          <p className="mb-3 text-sm text-sprossa-muted-strong">
            Löscht Konto, Haushalt, Profile, Pläne und Einkaufslisten endgültig.
            Der Rezeptkatalog bleibt erhalten. Das lässt sich nicht rückgängig machen —
            lade vorher den Datenexport herunter, wenn du deine Daten behalten willst.
          </p>
          <button
            onClick={() => setDeleteStep(1)}
            className="rounded-xl bg-sprossa-error px-5 py-2.5 font-bold text-white hover:opacity-90"
          >
            Konto löschen
          </button>
        </div>
      </div>

      {/* SPR-025: Bestätigung beim Entfernen eines Mitglieds (kein window.confirm). */}
      {entfernenReq && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-sprossa-ink/40 px-4"
          role="dialog"
          aria-modal="true"
          aria-labelledby="entfernen-title"
          onClick={() => setEntfernenReq(null)}
        >
          <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl" onClick={(e) => e.stopPropagation()}>
            <h2 id="entfernen-title" className="font-display text-xl font-bold text-sprossa-ink">
              {entfernenReq.name} entfernen?
            </h2>
            <p className="mt-3 text-sm leading-relaxed text-sprossa-muted-strong">
              Die Person verschwindet aus dem Haushalt und zählt bei neuen
              Plänen nicht mehr mit. Bereits erzeugte Pläne bleiben, bis ihr
              sie aktualisiert.
            </p>
            <div className="mt-6 flex gap-3">
              <button
                type="button"
                onClick={() => setEntfernenReq(null)}
                className="min-h-11 flex-1 rounded-xl border-2 border-sprossa-muted/30 px-4 py-3 font-semibold text-sprossa-ink"
              >
                Abbrechen
              </button>
              <button
                type="button"
                onClick={() => {
                  const id = entfernenReq.id;
                  setEntfernenReq(null);
                  void removeMember(id);
                }}
                className="min-h-11 flex-1 rounded-xl bg-sprossa-error px-4 py-3 font-bold text-white hover:opacity-90"
              >
                Entfernen
              </button>
            </div>
          </div>
        </div>
      )}

      {deleteStep === 1 && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-sprossa-ink/40 px-4"
          role="dialog"
          aria-modal="true"
        >
          <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl">
            <h2 className="font-display text-xl font-bold text-sprossa-ink">
              Konto wirklich löschen?
            </h2>
            <p className="mt-3 text-sm leading-relaxed text-sprossa-muted-strong">
              Alle Daten werden sofort und endgültig gelöscht. Diese Aktion kann
              nicht rückgängig gemacht werden.
            </p>
            <div className="mt-6 flex gap-3">
              <button
                onClick={() => setDeleteStep(0)}
                className="flex-1 rounded-xl border-2 border-sprossa-muted/30 px-4 py-3 font-semibold text-sprossa-ink"
              >
                Abbrechen
              </button>
              <button
                onClick={deleteAccount}
                className="flex-1 rounded-xl bg-sprossa-error px-4 py-3 font-bold text-white"
              >
                Endgültig löschen
              </button>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
