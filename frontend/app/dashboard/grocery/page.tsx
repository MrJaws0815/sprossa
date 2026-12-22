"use client";
import { useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import SprossMark from "../../SprossMark";
import Seitentitel from "../../Seitentitel";
import { authHeaders, getApiBase } from "../../lib/auth";
import { isoWeek, kwRange, mondayOfIsoWeek } from "../../lib/dates";
import { formatQuantity } from "../../lib/format";
import { Link2, Printer, ShoppingCart } from "lucide-react";

const frequencyLabels: Record<string, string> = {
  "1x_woche": "1×/Woche",
  "2x_woche": "2×/Woche",
  "mehrmals_woche": "Mehrmals/Woche",
  "nach_bedarf": "Nach Bedarf",
};

const categoryLabels: Record<string, string> = {
  "Gemüse": "🥦 Gemüse", "Obst": "🍎 Obst", "Fleisch/Fisch": "🥩 Fleisch/Fisch",
  "Milchprodukte/Eier": "🥛 Milchprodukte/Eier", "Backwaren": "🍞 Backwaren",
  "Tiefkühl": "❄️ Tiefkühl", "Getränke": "🥤 Getränke",
  "Vorrat/Konserven": "🥫 Vorrat/Konserven", "Gewürze": "🧂 Gewürze",
  "Sonstiges": "📦 Sonstiges",
};

// Supermarkt-Gang-Reihenfolge – muss der Backend-Konstante
// `SUPERMARKET_GANG_ORDER` (backend/app/services/grocery_engine.py) entsprechen.
// Die API liefert `category` als kanonisches deutsches Gang-Label ("Gemüse");
// historische Listen tragen englische Slugs ("vegetables"). Beide werden über
// `gangAliases` auf das Gang-Label normalisiert – vorher sortierte das Frontend
// mit englischen Slugs gegen deutsche Werte, wodurch `gangIndex` immer -1 ergab
// und die Sortierung nach Laufweg faktisch ausfiel.
const gangOrder = [
  "Gemüse", "Obst", "Fleisch/Fisch", "Milchprodukte/Eier", "Backwaren",
  "Tiefkühl", "Getränke", "Vorrat/Konserven", "Gewürze", "Sonstiges",
];

// Ketten-spezifische Laufwege – Spiegel der Backend-Konstante
// SUPERMARKET_GANG_ORDERS (grocery_engine.py). Der bevorzugte Markt steht im
// Haushaltsprofil und kommt als `supermarket` an der Liste mit.
const MARKT_ORDNUNGEN: Record<string, string[]> = {
  aldi: ["Backwaren", "Gemüse", "Obst", "Milchprodukte/Eier", "Fleisch/Fisch", "Tiefkühl", "Vorrat/Konserven", "Getränke", "Gewürze", "Sonstiges"],
  edeka: ["Obst", "Gemüse", "Fleisch/Fisch", "Milchprodukte/Eier", "Backwaren", "Tiefkühl", "Getränke", "Vorrat/Konserven", "Gewürze", "Sonstiges"],
  lidl: ["Backwaren", "Obst", "Gemüse", "Fleisch/Fisch", "Milchprodukte/Eier", "Tiefkühl", "Vorrat/Konserven", "Getränke", "Gewürze", "Sonstiges"],
};

const MARKT_LABEL: Record<string, string> = {
  rewe: "Rewe", aldi: "Aldi", edeka: "Edeka", lidl: "Lidl",
  kaufland: "Kaufland", penny: "Penny", netto: "Netto", dm: "dm", rossmann: "Rossmann",
};

const gangAliases: Record<string, string> = {
  "gemüse": "Gemüse", "gemuese": "Gemüse", "vegetables": "Gemüse",
  "gemüse & kräuter": "Gemüse", "kräuter": "Gemüse", "algen": "Gemüse",
  "obst": "Obst", "fruit": "Obst", "fruits": "Obst", "beeren": "Obst",
  "fleisch": "Fleisch/Fisch", "meat": "Fleisch/Fisch", "geflügel": "Fleisch/Fisch",
  "wurst": "Fleisch/Fisch", "fleisch & fisch": "Fleisch/Fisch",
  "fisch": "Fleisch/Fisch", "fish": "Fleisch/Fisch",
  "fisch & meeresfrüchte": "Fleisch/Fisch", "meeresfrüchte": "Fleisch/Fisch",
  "seafood": "Fleisch/Fisch",
  "milchprodukte": "Milchprodukte/Eier", "milchprodukte & eier": "Milchprodukte/Eier",
  "dairy": "Milchprodukte/Eier", "dairy & eggs": "Milchprodukte/Eier",
  "eier": "Milchprodukte/Eier", "eggs": "Milchprodukte/Eier", "käse": "Milchprodukte/Eier",
  "backwaren": "Backwaren", "bread": "Backwaren", "bakery": "Backwaren",
  "backzutaten": "Backwaren", "baking": "Backwaren", "grains": "Backwaren",
  "tiefkühl": "Tiefkühl", "tiefkuehl": "Tiefkühl", "frozen": "Tiefkühl",
  "tk & fertigprodukte": "Tiefkühl",
  "getränke": "Getränke", "getraenke": "Getränke", "beverages": "Getränke", "drinks": "Getränke",
  "vorrat": "Vorrat/Konserven", "vorrat & konserven": "Vorrat/Konserven",
  "konserven": "Vorrat/Konserven", "canned": "Vorrat/Konserven",
  "condiments": "Vorrat/Konserven", "pantry": "Vorrat/Konserven",
  "getreide": "Vorrat/Konserven", "reis & getreide": "Vorrat/Konserven",
  "nudeln": "Vorrat/Konserven", "hülsenfrüchte": "Vorrat/Konserven",
  "nüsse": "Vorrat/Konserven", "soßen & öle": "Vorrat/Konserven",
  "soßen & oele": "Vorrat/Konserven", "sauces": "Vorrat/Konserven", "oils": "Vorrat/Konserven",
  "gewürze": "Gewürze", "gewuerze": "Gewürze", "spices": "Gewürze",
  "gewürze & brühen": "Gewürze", "brühen": "Gewürze",
  "other": "Sonstiges", "sonstiges": "Sonstiges", "misc": "Sonstiges",
  "küchenbedarf": "Sonstiges", "kuechenbedarf": "Sonstiges",
  "hilfsmittel": "Sonstiges", "tofu": "Sonstiges",
};

/** Kategorie-Wert (DE-Label oder historischer Slug) -> kanonischer Gang. */
function gangLabel(cat: string): string {
  const key = String(cat || "").trim().toLowerCase();
  return gangAliases[key] ?? (gangOrder.includes(cat) ? cat : "Sonstiges");
}

function gangIndex(cat: string, ordnung: string[] = gangOrder): number {
  const i = ordnung.indexOf(gangLabel(cat));
  return i === -1 ? ordnung.length : i;
}

/** ISO-KW des Listen-Objekts; `cw` hat Vorrang vor dem Altfeld `week_number`. */
function listWeek(l: any): number | null {
  const cw = l?.cw ?? l?.week_number;
  return typeof cw === "number" ? cw : null;
}

/** ISO-8601-KW von heute (nicht die einfache „Tage/7"-Rechnung). */
function currentISOWeek(): number {
  return isoWeek(new Date());
}

/**
 * U3: Pro (ISO-Jahr, KW, Einkaufstag-Segment) genau ein Eintrag.
 *
 * Vorher standen 13 Chips unsortiert im UI (Dubletten aus mehrfachem
 * Neugenerieren). Einkaufstag-Segmente ("Einkauf 1/2") bleiben erhalten –
 * sie sind keine Dubletten, sondern verschiedene Einkaeufe derselben Woche.
 */
function dedupeGroceryLists(lists: any[]): any[] {
  const byKey = new Map<string, any>();
  for (const l of lists) {
    const week = listWeek(l);
    const year = l?.iso_year ?? l?.year ?? "";
    const segment = l?.segment_label ?? (l?.is_master_list ? "master" : "");
    const key = `${year}|${week ?? "null"}|${segment}`;
    const prev = byKey.get(key);
    const newer =
      !prev ||
      new Date(l?.generated_at ?? 0).getTime() > new Date(prev?.generated_at ?? 0).getTime();
    if (newer) byKey.set(key, l);
  }
  return Array.from(byKey.values()).sort((a, b) => {
    // S-06(a): chronologisch aufsteigend – die kommende Woche steht links,
    // aeltere Wochen wandern ins Archiv. Vorher war es absteigend (KW 53
    // links, KW 49 rechts), was beim Einkaufen gegen den Kalender lief.
    const wa = listWeek(a);
    const wb = listWeek(b);
    if (wa == null && wb == null) return 0;
    if (wa == null) return -1;
    if (wb == null) return 1;
    if (wa !== wb) return wa - wb;
    // Innerhalb einer KW: Einkauf 1/3 vor 2/3 vor 3/3
    const seg = (l: any) => Number(/(\d+)\//.exec(l?.segment_label ?? "")?.[1] ?? 9);
    return seg(a) - seg(b);
  });
}

const WOCHENTAG_KURZ = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"];

/**
 * S-06(b): Kopfzeile wie "Einkauf Sa 05.12. – für Sa–Fr".
 * Einkaufstag kommt aus dem Haushaltsprofil (1 = Mo … 7 = So), bei
 * mehreren Einkaeufen aus dem Listen-Segment ("Einkauf 2/3" -> 2. Tag).
 */
function einkaufsZeitraum(list: any, shoppingDays: number[]): string {
  const kw = listWeek(list);
  if (kw == null) return "";
  const jahr = Number(list?.iso_year ?? new Date().getUTCFullYear());
  const segIdx = Number(/(\d+)\//.exec(list?.segment_label ?? "")?.[1] ?? 1) - 1;
  const tag = shoppingDays[segIdx] ?? shoppingDays[0] ?? 6; // 6 = Samstag
  const montag = mondayOfIsoWeek(kw, jahr);
  const datum = new Date(montag);
  datum.setUTCDate(montag.getUTCDate() + (Math.min(Math.max(tag, 1), 7) - 1));
  const ende = new Date(datum);
  ende.setUTCDate(datum.getUTCDate() + 6);
  const fmt = (d: Date) =>
    `${String(d.getUTCDate()).padStart(2, "0")}.${String(d.getUTCMonth() + 1).padStart(2, "0")}.`;
  const vonTag = WOCHENTAG_KURZ[(datum.getUTCDay() + 6) % 7];
  const bisTag = WOCHENTAG_KURZ[(ende.getUTCDay() + 6) % 7];
  return `Einkauf ${vonTag} ${fmt(datum)} – für ${vonTag}–${bisTag}`;
}

/**
 * Chip-Beschriftung: SPR-024 einheitlich „KW 51 · 14.–20.12.".
 * Vorher stand hier nur „KW 46" – im Plan hiess dieselbe Woche „Woche 3".
 */
function groceryListLabel(l: any): string {
  if (l?.is_master_list && listWeek(l) == null) return "Monatseinkauf";
  const week = listWeek(l);
  if (week == null) return "Liste";
  const jahr = Number(l?.iso_year ?? new Date().getUTCFullYear());
  const montag = mondayOfIsoWeek(week, jahr);
  const ende = new Date(montag.getTime() + 6 * 86400000);
  const base = kwRange(montag, ende, true);
  return l?.segment_label ? `${base} · ${l.segment_label}` : base;
}

export default function GroceryPage() {
  const router = useRouter();
  const searchParams = useSearchParams();
  // SPR-023: Die gewählte Woche steht in der URL (?week=51) – Zurück-Button
  // und geteilte Links zeigen denselben Stand.
  const wochenParam = Number(searchParams.get("week")) || null;
  // AP-07: Store-Modus aus der URL (?modus=einkauf) – Lesezeichen auf dem Handy.
  useEffect(() => {
    if (searchParams.get("modus") === "einkauf") setStoreMode(true);
  }, [searchParams]);
  const [lists, setLists] = useState<any[]>([]);
  const [selectedList, setSelectedList] = useState<any>(null);
  const [grouped, setGrouped] = useState<Record<string, any[]>>({});
  // U5: Grundvorrat (Salz, Pfeffer, Oel …) – eigene, eingeklappte Sektion.
  const [pantryItems, setPantryItems] = useState<any[]>([]);
  const [checked, setChecked] = useState<Record<string, boolean>>({});
  // L-03: Zutaten, die laut Vorrat noch da sind
  const [vorrat, setVorrat] = useState<Set<string>>(new Set());
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [frequency, setFrequency] = useState<string | null>(null);
  // S-06(b): Einkaufstage aus dem Haushaltsprofil (1 = Mo … 7 = So)
  const [shoppingDays, setShoppingDays] = useState<number[]>([]);
  // AP-07 Store-Modus: abhak-orientierte Ansicht für den Laden (nur offene
  // Artikel, große Tap-Flächen, Fortschritt). Wird über ?modus=einkauf auch
  // aus der URL gesetzt, damit man sie auf dem Handy als Lesezeichen öffnen kann.
  const [storeMode, setStoreMode] = useState(false);
  // AP-09: redaktionelle Qualitätshinweise (Zutat- und Gang-Ebene).
  const [hints, setHints] = useState<{ gang: Record<string, any>; zutat: Record<string, any> }>({
    gang: {},
    zutat: {},
  });
  const cw = currentISOWeek();
  // Nur die neueste Liste der aktuellen ISO-KW als „aktuell" markieren.
  const currentListId = lists.find((l) => listWeek(l) === cw)?.id ?? null;

  useEffect(() => {
    loadGrocery();
  }, []);

  // AP-09: Qualitätshinweise einmalig laden und nach Zutat/Gang indizieren.
  useEffect(() => {
    (async () => {
      try {
        const r = await fetch(`${getApiBase()}/quality-hints`, { headers: authHeaders() });
        if (!r.ok) return;
        const liste = await r.json();
        const gang: Record<string, any> = {};
        const zutat: Record<string, any> = {};
        for (const h of Array.isArray(liste) ? liste : []) {
          if (h.match_type === "gang") gang[h.match_value] = h;
          else if (h.match_type === "ingredient") zutat[String(h.match_value).toLowerCase()] = h;
        }
        setHints({ gang, zutat });
      } catch {
        /* Hinweise sind Beiwerk – Fehler bleiben still. */
      }
    })();
  }, []);

  // L-02: Live-Sync der gemeinsamen Liste. EventSource ueberträgt das
  // httpOnly-Session-Cookie automatisch - kein Token im Query-String.
  useEffect(() => {
    const listId = selectedList?.id;
    if (!listId) return;
    let quelle: EventSource | null = null;
    try {
      quelle = new EventSource(`${getApiBase()}/grocery-lists/${listId}/stream`);
      quelle.onmessage = (ev) => {
        try {
          const d = JSON.parse(ev.data);
          if (d?.art === "artikel" && d.id) {
            setChecked((prev) => {
              const s = { ...prev };
              if (d.is_checked) s[d.id] = true;
              else delete s[d.id];
              return s;
            });
          }
        } catch {
          /* unvollstaendige Nachricht ignorieren */
        }
      };
      // Nach einem Abbruch verbindet EventSource selbst neu; ein Fehler beim
      // ersten Aufbau soll die Liste aber nicht stoeren.
      quelle.onerror = () => {};
    } catch {
      /* kein EventSource (alte Browser) - Liste funktioniert weiter */
    }
    return () => quelle?.close();
  }, [selectedList?.id]);

  // L-03: Vorrat laden, um Zutaten zu markieren, die schon im Schrank stehen
  useEffect(() => {
    fetch(`${getApiBase()}/pantry`, { headers: authHeaders() })
      .then((r) => (r.ok ? r.json() : []))
      .then((d) =>
        setVorrat(new Set(((d as any[]) || []).map((i) => String(i.name).toLowerCase()))),
      )
      .catch(() => {});
  }, []);

  useEffect(() => {
    async function fetchFrequency() {
      try {
        const r = await fetch(`${getApiBase()}/households`, { headers: authHeaders() });
        if (!r.ok) return;
        const data = await r.json();
        if (Array.isArray(data) && data.length > 0) {
          const dp = data[0]?.dietary_profile || {};
          if (dp.shopping_frequency) setFrequency(dp.shopping_frequency);
          if (Array.isArray(dp.shopping_days)) {
            setShoppingDays(dp.shopping_days.map(Number).filter((d: number) => d >= 1 && d <= 7));
          }
        }
      } catch {
        /* Frequenz ist optional – kein Fehlerzustand nötig */
      }
    }
    fetchFrequency();
  }, []);

  async function loadGrocery() {
    try {
      const r = await fetch(`${getApiBase()}/grocery-lists`, { headers: authHeaders() });
      if (!r.ok) { setLoading(false); return; }
      const data = await r.json();
      const deduped = dedupeGroceryLists(data);
      setLists(deduped);
      if (deduped.length > 0) {
        // U3: die in der URL gewählte Woche, sonst die aktuelle KW,
        // sonst die neueste Liste.
        const preferred =
          (wochenParam != null ? deduped.find((l: any) => listWeek(l) === wochenParam) : null) ??
          deduped.find((l: any) => listWeek(l) === cw) ??
          deduped[0];
        await selectList(preferred.id);
      } else {
        // Automatisch generieren wenn leer
        await fetch(`${getApiBase()}/grocery-lists/generate`, { method: "POST", headers: authHeaders() });
        const r2 = await fetch(`${getApiBase()}/grocery-lists`, { headers: authHeaders() });
        if (r2.ok) {
          const d2 = dedupeGroceryLists(await r2.json());
          setLists(d2);
          if (d2.length > 0) {
            const preferred2 = d2.find((l: any) => listWeek(l) === cw) ?? d2[0];
            await selectList(preferred2.id);
          }
        }
      }
    } catch (e: any) {
      setError(e.message || "Fehler beim Laden der Einkaufsliste");
    }
    setLoading(false);
  }

  async function selectList(id: string) {
    setError("");
    try {
      const list = lists.find((l) => l.id === id) || { id };
      setSelectedList(list);
      const r = await fetch(`${getApiBase()}/grocery-lists/${id}`, { headers: authHeaders() });
      if (!r.ok) return;
      const full = await r.json();
      // Detail-Antwort enthält cw/week_number – für Kopfzeile/Share übernehmen
      setSelectedList((prev: any) => ({ ...prev, ...full, id: full.id ?? id }));
      const g: Record<string, any[]> = {};
      const pantry: any[] = [];
      for (const item of full.items || []) {
        // U5: Vorratsartikel wandern in eine eigene Sektion, nicht in die
        // Einkaufs-Gaenge (sonst "Zucker 0,9 TL" zwischen dem Gemuese).
        if (item.is_pantry) {
          pantry.push(item);
          continue;
        }
        const cat = gangLabel(item.category || "");
        if (!g[cat]) g[cat] = [];
        g[cat].push(item);
      }
      setGrouped(g);
      setPantryItems(pantry);
      // Checkbox-Status aus localStorage laden
      const ck: Record<string, boolean> = {};
      for (const it of full.items || []) {
        // L-02: Der Serverwert gilt (gemeinsame Liste). localStorage bleibt
        // als Offline-Fallback: ohne Netz ist der letzte lokale Stand besser
        // als ein leerer Haken. Nur "1" zaehlt - "0" ist truthy.
        if (it.is_checked || localStorage.getItem("grocery_checked_" + it.id) === "1") {
          ck[it.id] = true;
        }
      }
      setChecked(ck);
      // SPR-023: Woche in die URL spiegeln (?week=51).
      const wahl = listWeek(full) ?? listWeek(list);
      if (wahl != null && typeof window !== "undefined") {
        const params = new URLSearchParams(window.location.search);
        if (params.get("week") !== String(wahl)) {
          params.set("week", String(wahl));
          window.history.replaceState(null, "", `/dashboard/grocery?${params.toString()}`);
        }
      }
    } catch (e: any) {
      setError(e.message || "Fehler beim Laden der Liste");
    }
  }

  async function generateGrocery() {
    setError("");
    try {
      await fetch(`${getApiBase()}/grocery-lists/generate`, { method: "POST", headers: authHeaders() });
      await loadGrocery();
    } catch (e: any) {
      setError(e.message || "Fehler beim Generieren der Liste");
    }
  }

  const [shareStatus, setShareStatus] = useState("");

  function buildShareText(): string {
    const lines: string[] = [];
    if (selectedList?.is_master_list) {
      lines.push("🛒 Einkaufsliste (Monatseinkauf)");
    } else {
      const week = listWeek(selectedList);
      lines.push(week != null ? `🛒 Einkaufsliste KW ${week}` : "🛒 Einkaufsliste");
    }
    for (const [cat, items] of Object.entries(grouped)) {
      lines.push("");
      lines.push(categoryLabels[cat] || cat);
      for (const item of items as any[]) {
        lines.push(`- ${item.ingredient_name || "Zutat"} (${formatQuantity(item.quantity_total, item.unit)})`);
      }
    }
    return lines.join("\n").trim();
  }

  async function handleShare() {
    const text = buildShareText();
    if (!text) return;
    try {
      if (typeof navigator !== "undefined" && navigator.share) {
        await navigator.share({ title: "Sprossa Einkaufsliste", text });
        setShareStatus("Geteilt!");
      } else if (typeof navigator !== "undefined" && navigator.clipboard) {
        await navigator.clipboard.writeText(text);
        setShareStatus("In Zwischenablage kopiert!");
      } else {
        setShareStatus("Teilen wird von diesem Browser nicht unterstützt.");
      }
    } catch (e: any) {
      if (e?.name !== "AbortError") setShareStatus("Teilen fehlgeschlagen.");
    }
    setTimeout(() => setShareStatus(""), 3000);
  }

  /**
   * AP-08: Liste für den Bring!-Import freigeben.
   *
   * Erzeugt serverseitig einen opaken Slug (einmalig) und teilt den Link
   * `/share/liste/<slug>`. Diese Seite ist server-gerendert und trägt
   * `schema.org`-Markup, damit der Bring!-Parser sie lesen kann – die
   * App-Ansicht selbst ist für den Parser unsichtbar (JS-only).
   */
  async function handleBringShare() {
    if (!selectedList?.id) return;
    try {
      const r = await fetch(`${getApiBase()}/grocery-lists/${selectedList.id}/share`, {
        method: "POST",
        headers: authHeaders(),
      });
      if (!r.ok) throw new Error("Freigabe fehlgeschlagen");
      const { path } = await r.json();
      const link = `${window.location.origin}${path}`;
      // Vorher wurde hier nur ein Link kopiert – sichtbar passierte nichts, was
      // wie ein Fehler aussah. Jetzt öffnet sich die Freigabeseite mit dem
      // Bring!-Button; der Link wird zusätzlich kopiert, damit man ihn teilen kann.
      try {
        if (typeof navigator !== "undefined" && navigator.clipboard) {
          await navigator.clipboard.writeText(link);
        }
      } catch {
        /* Kopieren ist Kür – die Seite öffnet trotzdem. */
      }
      // window.open liefert mit "noopener" je nach Browser null – deshalb keine
      // Erfolgsprüfung über den Rückgabewert.
      window.open(link, "_blank", "noopener,noreferrer");
      setShareStatus(
        "Bring!-Seite geöffnet – dort auf „In Bring! übernehmen“ tippen. Link ist kopiert.",
      );
    } catch (e: any) {
      if (e?.name !== "AbortError") setShareStatus("Bring!-Freigabe fehlgeschlagen.");
    }
    setTimeout(() => setShareStatus(""), 5000);
  }

  // AP-10: Rückruf-Hinweise zu den Artikeln dieser Liste (amtliche Meldungen).
  const [warnungen, setWarnungen] = useState<Record<string, any>>({});
  // AP-20: Produktvorschläge je Zutat (Open Food Facts, eigene Kriterien).
  const [gutewahl, setGutewahl] = useState<Record<string, { laedt?: boolean; daten?: any; fehler?: string }>>({});

  // AP-10: Rückruf-Hinweise laden, sobald eine Liste gewählt ist.
  useEffect(() => {
    const listId = selectedList?.id;
    if (!listId) return;
    (async () => {
      try {
        const r = await fetch(`${getApiBase()}/warnings/matches?list_id=${listId}`, {
          headers: authHeaders(),
        });
        if (!r.ok) return;
        const d = await r.json();
        const map: Record<string, any> = {};
        for (const t of d.treffer || []) map[t.item_id] = t.warning;
        setWarnungen(map);
      } catch {
        /* Hinweise sind Zusatzinfo – Fehler bleiben still. */
      }
    })();
  }, [selectedList?.id]);

  async function ladeGuteWahl(zutat: string) {
    const key = zutat.toLowerCase();
    if (gutewahl[key]?.daten || gutewahl[key]?.laedt) return;
    setGutewahl((s) => ({ ...s, [key]: { laedt: true } }));
    try {
      const r = await fetch(
        `${getApiBase()}/product-suggestions?q=${encodeURIComponent(zutat)}&limit=4${markt ? `&supermarket=${encodeURIComponent(markt)}` : ""}`,
        { headers: authHeaders() },
      );
      const daten = r.ok ? await r.json() : null;
      setGutewahl((s) => ({ ...s, [key]: { daten } }));
    } catch {
      setGutewahl((s) => ({ ...s, [key]: { fehler: "Vorschläge nicht erreichbar." } }));
    }
  }

  function handlePrint() {
    window.print();
  }

  if (loading) return (
    <section className="py-8">
      <div className="space-y-4 p-8">
        {[1, 2, 3].map((i) => (
          <div key={i} className="animate-pulse bg-sprossa-muted/10 rounded-xl h-24" />
        ))}
      </div>
    </section>
  );

  // SPR-029: eigener Seitentitel („Einkaufsliste KW 51 – Sprossa").
  const seitentitel = selectedList?.is_master_list
    ? "Monatseinkauf – Sprossa"
    : listWeek(selectedList) != null
      ? `Einkaufsliste KW ${listWeek(selectedList)} – Sprossa`
      : "Einkaufsliste – Sprossa";

  // Bevorzugter Markt aus dem Profil (kommt an der Liste mit) steuert den
  // Laufweg und die Produktvorschläge.
  const markt = String(selectedList?.supermarket || "").toLowerCase();
  const marktLabel = MARKT_LABEL[markt] || (markt ? markt : "");
  const ordnung = MARKT_ORDNUNGEN[markt] ?? gangOrder;

  // AP-07: Fortschritt für den Einkaufsmodus (nur echte Einkaufsartikel,
  // Vorratsartikel zählen nicht mit).
  const alleArtikel: any[] = Object.values(grouped).flat();
  const erledigtAnzahl = alleArtikel.filter((i) => !!checked[i.id]).length;
  const offenAnzahl = alleArtikel.length - erledigtAnzahl;
  const fortschritt = alleArtikel.length > 0 ? Math.round((erledigtAnzahl / alleArtikel.length) * 100) : 0;

  // BUG-5: Link in den Plan mit Monat und Woche der angezeigten Liste.
  const planLink = (() => {
    const params = new URLSearchParams();
    const von = selectedList?.covers_from;
    if (von) {
      const d = new Date(`${String(von).slice(0, 10)}T00:00:00`);
      if (!Number.isNaN(d.getTime())) {
        params.set("month", `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`);
      }
    }
    const woche = listWeek(selectedList);
    if (woche != null) params.set("week", String(woche));
    const query = params.toString();
    return query ? `/dashboard/plan?${query}` : "/dashboard/plan";
  })();

  return (
    <section className="py-8">
      <Seitentitel titel={seitentitel} />
      <style>{`
        @media print {
          header, nav, .no-print { display: none !important; }
          body { background: #fff !important; color: #000 !important; }
          .print-area { margin: 0; padding: 0; }
          .print-area .rounded-xl { break-inside: avoid; border-color: #ccc !important; }
        }
        /* Hinweise: Richtungspfeil zeigt, dass sich der Tipp wieder einklappen laesst */
        .hint-details > summary::-webkit-details-marker { display: none; }
        .hint-details > summary::after { content: " \\25BE"; font-size: 0.9em; }
        .hint-details[open] > summary::after { content: " \\25B4"; }
      `}</style>
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="flex items-center gap-2 font-display text-3xl font-bold text-sprossa-ink">
            <SprossMark size={26} color="#3A7D44" />
            <span>Einkaufsliste{selectedList?.is_master_list ? " – Monatseinkauf" : (listWeek(selectedList) != null ? ` – ${groceryListLabel(selectedList)}` : "")}</span>
          </h1>
          {listWeek(selectedList) != null && einkaufsZeitraum(selectedList, shoppingDays) && (
            <p className="mt-1 text-sm text-sprossa-muted">{einkaufsZeitraum(selectedList, shoppingDays)}</p>
          )}
          {frequency && (
            <p className="text-sm text-sprossa-muted mt-1">
              Einkaufsfrequenz: {frequencyLabels[frequency] ?? frequency}
              {marktLabel ? ` · Laufweg für ${marktLabel}` : ""}
            </p>
          )}
          {/* F1: erklaert fehlende Zutaten - stiller Schwund waere ein Vertrauensproblem */}
          {(selectedList?.skipped_slots ?? 0) > 0 && (
            <p className="mt-2 inline-flex flex-wrap items-center gap-2 rounded-lg bg-sprossa-sage/60 px-3 py-1.5 text-sm text-sprossa-ink no-print">
              <span aria-hidden="true">🍳</span>
              <span>
                {selectedList.skipped_slots === 1
                  ? "1 Gericht übersprungen – seine Zutaten stehen deshalb nicht auf der Liste."
                  : `${selectedList.skipped_slots} Gerichte übersprungen – ihre Zutaten stehen deshalb nicht auf der Liste.`}
              </span>
              {/* BUG-5: Die Woche mitgeben - sonst landet man in der
                  aktuellen Woche statt in der, aus der man kommt. */}
              <a href={planLink} className="font-semibold text-sprossa-green underline">
                Im Plan ansehen
              </a>
            </p>
          )}
        </div>
        <div className="flex flex-wrap gap-2 no-print">
          <button onClick={handlePrint} className="inline-flex min-h-[44px] items-center rounded-xl border border-sprossa-green px-4 font-bold text-sprossa-green hover:bg-sprossa-sage"><Printer className="inline size-4 align-[-2px]" aria-hidden="true" /> Drucken</button>
          <a href={selectedList ? `${getApiBase()}/grocery-lists/${selectedList.id}/export?format=csv` : "#"} className="inline-flex min-h-[44px] items-center rounded-xl border border-sprossa-green px-4 font-bold text-sprossa-green hover:bg-sprossa-sage">⬇️ Als CSV herunterladen</a>
          <button onClick={handleShare} className="inline-flex min-h-[44px] items-center rounded-xl border border-sprossa-green px-4 font-bold text-sprossa-green hover:bg-sprossa-sage"><Link2 className="inline size-4 align-[-2px]" aria-hidden="true" /> Teilen</button>
          {/* AP-08: Freigabe-Link für den Bring!-Import */}
          <button onClick={handleBringShare} className="inline-flex min-h-[44px] items-center rounded-xl border border-sprossa-green px-4 font-bold text-sprossa-green hover:bg-sprossa-sage">
            In Bring! importieren
          </button>
          {/* AP-07: Einkaufsmodus – nur offene Artikel, große Zeilen, Fortschritt */}
          <button
            onClick={() => setStoreMode((v) => !v)}
            aria-pressed={storeMode}
            className={`inline-flex min-h-[44px] items-center rounded-xl px-4 font-bold ${storeMode ? "bg-sprossa-green text-white" : "border border-sprossa-green text-sprossa-green hover:bg-sprossa-sage"}`}
          >
            <ShoppingCart className="inline size-4 align-[-2px]" aria-hidden="true" />
            {storeMode ? "Einkaufsmodus beenden" : "Einkaufsmodus"}
          </button>
          <button onClick={generateGrocery} className="rounded-xl bg-sprossa-green px-4 py-2 font-bold text-white hover:bg-sprossa-dark">+ Neue Liste</button>
        </div>
      </div>

      {shareStatus && (
        <div className="mb-4 rounded-lg bg-sprossa-sage border border-sprossa-green p-3 text-sm text-sprossa-dark font-medium no-print">
          {shareStatus}
        </div>
      )}

      {error && (
        <div className="mb-4 rounded-lg bg-sprossa-error/10 border border-sprossa-error p-3 text-sm text-sprossa-error font-medium">
          {error}
        </div>
      )}

      {/* U3: Listen-Auswahl – aktuelle KW oben, aeltere im Archiv */}
      {lists.length > 0 && (
        <div className="mb-4 no-print">
          <div className="flex flex-wrap gap-2">
            {lists
              .filter((l) => {
                const w = listWeek(l);
                return w == null || w >= cw;
              })
              .map((l) => {
                const isCurrent = currentListId != null && l.id === currentListId;
                return (
                  <button key={l.id} onClick={() => selectList(l.id)}
                    className={`rounded-lg px-3 py-1 text-sm font-bold ${selectedList?.id === l.id ? "bg-sprossa-green text-white" : isCurrent ? "bg-sprossa-dark text-white ring-2 ring-sprossa-amber" : "border border-sprossa-muted/30 text-sprossa-ink"}`}>
                    {groceryListLabel(l)}{isCurrent ? " ◀ aktuell" : ""}
                  </button>
                );
              })}
          </div>
          {lists.some((l) => {
            const w = listWeek(l);
            return w != null && w < cw;
          }) && (
            <details className="mt-2">
              <summary className="cursor-pointer text-xs font-semibold text-sprossa-muted">
                Archiv ({lists.filter((l) => { const w = listWeek(l); return w != null && w < cw; }).length} ältere Wochen)
              </summary>
              <div className="mt-2 flex flex-wrap gap-2">
                {lists
                  .filter((l) => {
                    const w = listWeek(l);
                    return w != null && w < cw;
                  })
                  .map((l) => (
                    <button key={l.id} onClick={() => selectList(l.id)}
                      className={`rounded-lg px-3 py-1 text-sm font-bold ${selectedList?.id === l.id ? "bg-sprossa-green text-white" : "border border-sprossa-muted/30 text-sprossa-muted"}`}>
                      {groceryListLabel(l)}
                    </button>
                  ))}
              </div>
            </details>
          )}
        </div>
      )}

      {/* Items – nach Supermarkt-Gängen sortiert */}
      {storeMode && alleArtikel.length > 0 && (
        <div className="mb-4 rounded-xl border border-sprossa-green/40 bg-sprossa-sage/60 p-4">
          <div className="flex items-baseline justify-between gap-3">
            <p className="font-display text-lg font-bold text-sprossa-dark">
              {erledigtAnzahl} von {alleArtikel.length} im Wagen
            </p>
            <p className="text-sm font-semibold text-sprossa-dark">
              {offenAnzahl === 0 ? "Liste komplett 🎉" : `${offenAnzahl} offen`}
            </p>
          </div>
          <div className="mt-2 h-2 overflow-hidden rounded-full bg-white">
            <div
              className="h-2 rounded-full bg-sprossa-green transition-[width] duration-300"
              style={{ width: `${fortschritt}%` }}
              aria-hidden="true"
            />
          </div>
          <p className="mt-2 text-xs text-sprossa-muted">
            Einkaufsmodus: erledigte Artikel verschwinden, der Stand bleibt für alle im Haushalt sichtbar.
          </p>
        </div>
      )}
      {Object.keys(grouped).length > 0 ? (
        <div className="print-area">
          {Object.entries(grouped)
            .sort(([a], [b]) => gangIndex(a, ordnung) - gangIndex(b, ordnung))
            .map(([cat, items]) => {
              // F-12/SPR-023: Offene Artikel stehen oben, Erledigte wandern in
              // ein einklappbares „Erledigt (n)" – vorher liefen sie nur am
              // Ende der Liste mit und waren kaum zu unterscheiden.
              const sortiert = (items as any[]).slice().sort(
                (a: any, b: any) => Number(!!checked[a.id]) - Number(!!checked[b.id]),
              );
              const offen = sortiert.filter((i: any) => !checked[i.id]);
              const fertig = sortiert.filter((i: any) => !!checked[i.id]);

              const zeile = (item: any) => {
                const erledigt = !!checked[item.id];
                // AP-09: Hinweis auf Zutat-Ebene (z. B. Butter, Eier, Reis).
                const hinweis = hints.zutat[String(item.ingredient_name || "").toLowerCase()];
                const toggle = () => {
                  const s = { ...checked };
                  const neu = !s[item.id];
                  if (neu) s[item.id] = true;
                  else delete s[item.id];
                  setChecked(s);
                  localStorage.setItem("grocery_checked_" + item.id, neu ? "1" : "0");
                  // L-02: auch serverseitig, damit die zweite Person im
                  // Laden denselben Stand sieht. Fehler bleiben still -
                  // der lokale Haken stimmt in jedem Fall.
                  fetch(`${getApiBase()}/grocery-items/${item.id}`, {
                    method: "PATCH",
                    headers: { "Content-Type": "application/json", ...authHeaders() },
                    body: JSON.stringify({ is_checked: neu }),
                  }).catch(() => {});
                };
                return (
                  // Ganze Zeile als Tap-Flaeche (min. 44px hoch): mit dem
                  // Wagen in der einen Hand trifft niemand eine 16-px-Box.
                  <li key={item.id}>
                    <label className="flex min-h-[44px] cursor-pointer items-center gap-3 rounded-lg px-1 py-1">
                      <input
                        type="checkbox"
                        checked={erledigt}
                        onChange={toggle}
                        // SPR-028: ohne eigenen Namen lesen Screenreader nur „on" vor.
                        aria-label={`${item.ingredient_name || "Zutat"} abhaken`}
                        className="h-5 w-5 shrink-0 rounded border-sprossa-muted/30 text-sprossa-green"
                      />
                      {/* SPR-023: durchgestrichen UND reduzierte Deckkraft.
                          opacity-90 statt 50: bei 50 % fiel der Kontrast auf
                          2,94:1 (WCAG AA verlangt 4,5:1). */}
                      <span
                        className={`text-sm ${
                          erledigt
                            ? "text-sprossa-muted line-through opacity-90"
                            : "text-sprossa-ink"
                        }`}
                      >
                        {item.ingredient_name || "Zutat"} (
                        {formatQuantity(item.quantity_total, item.unit)})
                        {item.purchase_hint && (
                          <span className="ml-1 text-[13px] text-sprossa-muted-strong">
                            — kaufen: {item.purchase_hint}
                          </span>
                        )}
                        {vorrat.has(String(item.ingredient_name || "").toLowerCase()) && (
                          <span className="ml-2 rounded-md bg-sprossa-sage px-2 py-0.5 text-[13px] font-semibold text-sprossa-dark">
                            im Vorrat
                          </span>
                        )}
                      </span>
                    </label>
                    {warnungen[item.id] && (
                      <details className="hint-details ml-8 mb-1 rounded-lg bg-amber-50 px-2 py-1">
                        <summary className="flex min-h-[32px] cursor-pointer items-center text-xs font-semibold text-amber-800">
                          ⚠️ Rückruf-Hinweis (amtlich)
                        </summary>
                        <p className="mt-1 text-xs leading-relaxed text-amber-900">
                          <strong>{warnungen[item.id].title}</strong>
                          {warnungen[item.id].reason ? ` · ${warnungen[item.id].reason}` : ""}
                          {warnungen[item.id].company ? ` · ${warnungen[item.id].company}` : ""}
                          {warnungen[item.id].published_at
                            ? ` · ${new Date(warnungen[item.id].published_at).toLocaleDateString("de-DE")}`
                            : ""}
                          {warnungen[item.id].url && (
                            <>
                              {" "}
                              <a
                                href={warnungen[item.id].url}
                                target="_blank"
                                rel="noreferrer noopener"
                                className="underline"
                              >
                                Amtliche Meldung ansehen
                              </a>
                            </>
                          )}
                          <br />
                          <span className="text-[11px]">
                            Ein Hinweis heißt nicht, dass dein Produkt betroffen ist — bitte Charge und
                            Mindesthaltbarkeitsdatum vergleichen.
                          </span>
                        </p>
                      </details>
                    )}
                    {hinweis && (
                      <details className="hint-details ml-8 mb-1">
                        <summary className="min-h-[32px] cursor-pointer text-xs font-semibold text-sprossa-green">
                          ℹ️ {hinweis.title}
                        </summary>
                        <p className="mt-1 text-xs leading-relaxed text-sprossa-muted-strong">
                          {hinweis.body}{" "}
                          <a
                            href={hinweis.source_url}
                            target="_blank"
                            rel="noreferrer noopener"
                            className="underline"
                          >
                            Quelle: {hinweis.source_name}
                          </a>
                        </p>
                      </details>
                    )}
                    {(() => {
                      // AP-20: Produktvorschläge aus Open Food Facts (ODbL),
                      // bewertet mit eigenen Kriterien — keine Testnoten.
                      const key = String(item.ingredient_name || "").toLowerCase();
                      const eintrag = gutewahl[key];
                      const ampelFarbe: Record<string, string> = {
                        gruen: "bg-sprossa-green",
                        gelb: "bg-amber-500",
                        rot: "bg-red-500",
                        grau: "bg-sprossa-muted",
                      };
                      if (!eintrag) {
                        return (
                          <button
                            onClick={() => ladeGuteWahl(item.ingredient_name)}
                            className="ml-8 mb-2 text-xs font-semibold text-sprossa-green underline"
                          >
                            Gute Wahl? Produkte vergleichen
                          </button>
                        );
                      }
                      if (eintrag.laedt) {
                        return <p className="ml-8 mb-2 text-xs text-sprossa-muted">Suche Produkte …</p>;
                      }
                      if (eintrag.fehler) {
                        return <p className="ml-8 mb-2 text-xs text-red-600">{eintrag.fehler}</p>;
                      }
                      const produkte = eintrag.daten?.produkte || [];
                      const quelle = eintrag.daten?.quelle;
                      return (
                        <div className="mb-3 ml-8 rounded-lg border border-sprossa-ink/10 bg-sprossa-sage/30 p-2">
                          {marktLabel && produkte.length > 0 && (
                            <p className="mb-1 text-[11px] font-semibold text-sprossa-muted-strong">
                              {eintrag.daten?.markt_fallback
                                ? `Für ${marktLabel} haben wir kaum passende Produkte gefunden – gezeigt wird auch Ware anderer Ketten (gekennzeichnet).`
                                : `Sortiert nach Qualitätspunkten; bei gleicher Punktzahl zuerst Eigenmarken von ${marktLabel}.`}
                            </p>
                          )}
                          {produkte.length === 0 ? (
                            <p className="text-xs text-sprossa-muted">
                              Für „{item.ingredient_name}“ haben wir keine ausreichend gepflegten
                              Produktdaten gefunden.
                            </p>
                          ) : (
                            <ul className="space-y-2">
                              {produkte.map((p: any) => (
                                <li key={p.code || p.name} className="text-xs">
                                  <div className="flex items-start gap-2">
                                    <span
                                      className={`mt-1 h-2.5 w-2.5 shrink-0 rounded-full ${ampelFarbe[p.ampel] || ampelFarbe.grau}`}
                                      aria-hidden="true"
                                    />
                                    <div>
                                      <p className="font-semibold text-sprossa-ink">
                                        {p.name}
                                        {p.marke ? ` · ${p.marke}` : ""}
                                        {p.menge ? ` · ${p.menge}` : ""}
                                        {p.markt_hinweis ? (
                                          <span
                                            className={`ml-1 rounded-md px-1.5 py-0.5 text-[10px] font-bold ${
                                              p.markt_stufe === 0
                                                ? "bg-amber-100 text-amber-900"
                                                : "bg-sprossa-sage text-sprossa-dark"
                                            }`}
                                          >
                                            {p.markt_hinweis}
                                          </span>
                                        ) : null}
                                      </p>
                                      <p className="text-sprossa-muted-strong">
                                        {(p.kriterien || []).join(" · ") || "keine Kriterien erfüllt"}
                                        {p.punkte != null ? ` · ${p.punkte}/100` : ""}
                                      </p>
                                      {p.warnungen?.length > 0 && (
                                        <p className="text-amber-700">{p.warnungen.join(" · ")}</p>
                                      )}
                                      {p.off_url && (
                                        <a
                                          href={p.off_url}
                                          target="_blank"
                                          rel="noreferrer noopener"
                                          className="underline"
                                        >
                                          Produktdaten ansehen
                                        </a>
                                      )}
                                    </div>
                                  </div>
                                </li>
                              ))}
                            </ul>
                          )}
                          <p className="mt-2 text-[11px] leading-snug text-sprossa-muted">
                            Unsere Kriterien (Nutri-Score, Verarbeitungsgrad, Siegel, Zutatenliste) — keine
                            Testnote.{" "}
                            {quelle && (
                              <a href={quelle.url} target="_blank" rel="noreferrer noopener" className="underline">
                                Daten: {quelle.name} ({quelle.lizenz})
                              </a>
                            )}
                            . Angaben können unvollständig sein.
                          </p>
                          <button
                            onClick={() =>
                              setGutewahl((s) => {
                                const kopie = { ...s };
                                delete kopie[key];
                                return kopie;
                              })
                            }
                            className="mt-2 text-[11px] font-semibold text-sprossa-dark underline"
                          >
                            Vorschläge einklappen
                          </button>
                        </div>
                      );
                    })()}
                  </li>
                );
              };

              return (
                <div key={cat} className="mb-4 rounded-xl border border-sprossa-ink/10 bg-white p-4">
                  <h2 className="mb-2 font-semibold text-sprossa-ink">{categoryLabels[cat] || cat}</h2>
                  {hints.gang[cat] && (
                    <details className="hint-details mb-3 rounded-lg bg-sprossa-sage/50 px-3 py-1">
                      <summary className="flex min-h-[36px] cursor-pointer items-center text-xs font-semibold text-sprossa-dark">
                        ℹ️ {hints.gang[cat].title}
                      </summary>
                      <p className="pb-2 text-xs leading-relaxed text-sprossa-muted-strong">
                        {hints.gang[cat].body}{" "}
                        <a
                          href={hints.gang[cat].source_url}
                          target="_blank"
                          rel="noreferrer noopener"
                          className="underline"
                        >
                          Quelle: {hints.gang[cat].source_name}
                        </a>
                      </p>
                    </details>
                  )}
                  {offen.length > 0 ? (
                    <ul className="space-y-1">{offen.map(zeile)}</ul>
                  ) : (
                    <p className="text-sm text-sprossa-muted">Alles erledigt.</p>
                  )}
                  {fertig.length > 0 && !storeMode && (
                    <details className={offen.length > 0 ? "mt-1 no-print" : "no-print"}>
                      <summary className="flex min-h-[44px] cursor-pointer items-center text-xs font-semibold text-sprossa-muted">
                        ✓ Erledigt ({fertig.length})
                      </summary>
                      <ul className="space-y-1">{fertig.map(zeile)}</ul>
                    </details>
                  )}
                </div>
              );
            })}
        </div>
      ) : (
        <div className="rounded-xl border border-sprossa-ink/10 bg-white p-8 text-center">
          <p className="mb-4 text-sprossa-muted">Keine Einkaufsliste vorhanden.</p>
          <button onClick={generateGrocery} className="rounded-xl bg-sprossa-green px-6 py-2 font-bold text-white"><ShoppingCart className="inline size-4 align-[-2px]" aria-hidden="true" /> Erste Liste generieren</button>
        </div>
      )}

      {/* U5: Grundvorrat – eingeklappt, ohne Mengen */}
      {pantryItems.length > 0 && !storeMode && (
        <details className="mt-6 rounded-xl border border-sprossa-ink/10 bg-sprossa-sage/40 p-4 no-print">
          <summary className="cursor-pointer font-semibold text-sprossa-dark">
            🧂 Hast du wahrscheinlich da ({pantryItems.length})
          </summary>
          <p className="mt-2 text-xs text-sprossa-muted">
            Grundgewürze und Vorrat – nur nachkaufen, wenn leer.
          </p>
          <ul className="mt-2 flex flex-wrap gap-2">
            {pantryItems.map((item: any) => (
              <li key={item.id} className="rounded-full bg-white px-3 py-1 text-xs text-sprossa-ink border border-sprossa-ink/10">
                {item.ingredient_name || "Zutat"}
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}
