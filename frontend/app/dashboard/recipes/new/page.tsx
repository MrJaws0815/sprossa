"use client";
/**
 * F2 – Eigenes Rezept anlegen und bearbeiten.
 *
 * Vier Schritte: Foto → Eckdaten → Zutaten → Zubereitung. Bearbeitet wird über
 * denselben Wizard (`?id=<rezept-id>`), damit Zutaten und Schritte nur an einer
 * Stelle geprüft werden.
 *
 * Nachgezogen aus dem Testbericht 25.12.:
 * - REZ-007: Entwurf in localStorage, Verlassen warnt.
 * - REZ-008: Buttons bleiben klickbar, Fehler nennen das Feld, Schritte zeigen
 *   ihren Zustand.
 * - REZ-011: Autocomplete sortiert (exakt > Wortanfang > enthält, kürzere
 *   Namen zuerst) und ist per ↑ ↓ Enter Esc bedienbar.
 * - REZ-012: Fehler hängen an der Zeile und verschwinden mit ihr.
 * - REZ-014: Cook-once und Zutat-Notiz unter „Mehr Optionen".
 * - REZ-010: doppelte Zutat wird vor dem Speichern zusammengefasst.
 */
import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Camera, Check, ChevronLeft, ChevronRight, Plus, X } from "lucide-react";
import { authHeaders, getApiBase } from "../../../lib/auth";

const EINHEITEN = [
  "g", "kg", "ml", "l", "Stück", "EL", "TL", "Prise", "Bund", "Zehe", "Dose",
  "Scheibe", "Kopf", "Paar", "Stange", "Stangen", "Blatt", "Blätter", "Zweig",
  "Handvoll", "Glas", "Becher", "Tasse", "Tassen", "Packung", "Pck.", "Würfel",
];
const KATEGORIEN = [
  "Sonstiges", "Gemüse", "Obst", "Fleisch", "Fisch", "Milchprodukte & Eier",
  "Backwaren", "Vorrat & Konserven", "Gewürze", "Tiefkühl", "Getränke",
];
const SCHRITTE = ["Foto", "Eckdaten", "Zutaten", "Zubereitung"];
// REZ-014: Gruppen aus dem Tag-Vokabular. „diaet" und „zeit" fehlen bewusst —
// die leitet Sprossa aus Zutaten und Zeit ab.
const TAG_GRUPPEN: [string, string][] = [
  ["saison", "Saison"],
  ["kueche", "Küche"],
  ["gericht", "Gericht"],
  ["eigenschaft", "Eigenschaft"],
];
// REZ-010: Einheiten, die sich umrechnen lassen (Summe in der Einheit der
// ersten Zeile).
const EINHEIT_DIMENSION: Record<string, [string, number]> = {
  g: ["masse", 1], kg: ["masse", 1000], mg: ["masse", 0.001],
  ml: ["volumen", 1], l: ["volumen", 1000], cl: ["volumen", 10],
};
const ENTWURF_KEY = "sprossa.rezept-entwurf.v1";

type Zutat = { id: string; name: string; category?: string | null };
type Zeile = {
  key: string;
  suche: string;
  ingredient_id: string;
  name: string;
  menge: string;
  einheit: string;
  notiz: string;
  fehler?: string;
};

type Formular = {
  titel: string;
  beschreibung: string;
  portionen: string;
  vorbereitung: string;
  kochzeit: string;
  schwierigkeit: string;
  rolle: string;
  tags: string;
  zubereitung: string;
  kindertipp: string;
  cookOnce: boolean;
};

const LEER: Formular = {
  titel: "", beschreibung: "", portionen: "4", vorbereitung: "", kochzeit: "",
  schwierigkeit: "easy", rolle: "main", tags: "", zubereitung: "", kindertipp: "",
  cookOnce: false,
};

// REZ-015: Zeile wie „800 g Kartoffeln", „2 EL Olivenöl", „Salz" zerlegen.
// Erlaubt Dezimal-Komma, Brueche („1/2"), Bereiche („2-3") und optionale
// Klammerzusaetze, die in die Notiz wandern.
const ZUTAT_ZEILE =
  /^\s*(?:(\d+(?:[.,]\d+)?|\d+\/\d+|½|¼|¾)(?:\s*[-–]\s*\d+(?:[.,]\d+)?)?)\s*(kg|g|mg|l|ml|cl|el|tl|prise|prisen|stück|stk|bund|zehe|zehen|dose|dosen|scheibe|scheiben|kopf|köpfe|packung|pck\.?|tasse|tassen|paar|stange|stangen|blatt|blätter|zweig|handvoll|glas|becher|würfel)?\s*(?:(?:\s*[-–:]\s*)|\s+)(.+)$/i;

function parseZutatZeile(zeile: string): { menge: string; einheit: string; name: string; notiz: string } | null {
  // Nur Aufzaehlungsmarker entfernen („- ", „• ", „1. ", „2) ") — nicht die
  // Mengenangabe am Zeilenanfang.
  const roh = zeile.replace(/^\s*(?:[-*•]|\d+[.)])\s+/, "").trim();
  if (!roh) return null;
  const treffer = ZUTAT_ZEILE.exec(roh);
  if (!treffer) return { menge: "", einheit: "g", name: roh, notiz: "" };
  const [, mengeRoh, einheitRoh, rest] = treffer;
  let menge = mengeRoh.replace(",", ".");
  if (menge.includes("/")) {
    const [a, b] = menge.split("/").map(Number);
    menge = b ? String(Math.round((a / b) * 100) / 100) : menge;
  } else if (menge === "½") menge = "0.5";
  else if (menge === "¼") menge = "0.25";
  else if (menge === "¾") menge = "0.75";
  // Bereich „2-3" -> Untergrenze
  menge = menge.split(/[-–]/)[0].trim();

  const einheit = EINHEITEN.find((e) => e.toLowerCase() === (einheitRoh || "").toLowerCase()) || "g";
  // Klammerzusatz -> Notiz
  const m = /^(.*?)\s*\(([^()]*)\)\s*$/.exec(rest.trim());
  const name = (m ? m[1] : rest).trim();
  const notiz = m ? m[2].trim() : "";
  return { menge, einheit, name, notiz };
}

function neueZeile(): Zeile {
  return { key: Math.random().toString(36).slice(2), suche: "", ingredient_id: "", name: "", menge: "", einheit: "g", notiz: "" };
}

/** REZ-011: exakter Treffer, dann Wortanfang, dann „enthält"; kürzere Namen zuerst. */
function ranke(zutaten: Zutat[], query: string, limit = 8): Zutat[] {
  const q = query.trim().toLowerCase();
  if (!q) return [];
  const treffer: { z: Zutat; rang: number }[] = [];
  for (const z of zutaten) {
    const n = z.name.toLowerCase();
    let rang: number | null = null;
    if (n === q) rang = 0;
    else if (n.startsWith(q)) rang = 1;
    else if (n.split(/[\s(,-]+/).some((w) => w.startsWith(q))) rang = 2;
    else if (n.includes(q)) rang = 3;
    if (rang !== null) treffer.push({ z, rang });
  }
  return treffer
    .sort((a, b) => a.rang - b.rang || a.z.name.length - b.z.name.length || a.z.name.localeCompare(b.z.name))
    .slice(0, limit)
    .map((t) => t.z);
}

// REZ-015b: Importierte Zutaten heissen oft anders als der Katalog
// („Karotte" vs „Karotten", „Wiener Würstchen" vs „Wiener Würstchen (oder
// ähnliches)"). Deshalb: exakt > Einzahl/Mehrzahl > Worttreffer, danach der
// kuerzeste Kandidat.
function besteZutat(zutaten: Zutat[], name: string): Zutat | null {
  const gesucht = name.trim().toLowerCase();
  if (!gesucht) return null;
  const stamm = (w: string) => w.replace(/[(),]/g, "").replace(/\s+/g, " ").trim();
  const form = (w: string) => w.toLowerCase().replace(/(en|n|e|s)$/, "");

  const kandidaten = zutaten.filter((z) => z.name.toLowerCase() === gesucht);
  if (kandidaten.length) return kandidaten[0];

  // Schreibvarianten: „Gemüsebrühepulver" vs. „Gemüsebrühe (Pulver)" —
  // verglichen wird nur, was Buchstabe oder Zahl ist.
  const kompakt = (w: string) => w.toLowerCase().replace(/[^a-zäöüß0-9]/g, "");
  const gleich = zutaten.filter((z) => kompakt(z.name) === kompakt(gesucht));
  if (gleich.length) return gleich.sort((a, b) => a.name.length - b.name.length)[0];

  const naehe = zutaten.filter((z) => form(z.name) === form(gesucht));
  if (naehe.length) return naehe.sort((a, b) => a.name.length - b.name.length)[0];

  // „Paar", „Stange", „Bund" landen bei fremden Rezepten manchmal im Namen.
  const ohneMengenwort = gesucht.replace(
    /^(paar|stange|stangen|bund|zehe|zehen|dose|dosen|scheibe|scheiben|kopf|köpfe|packung|pck\.?|glas|becher|tasse|tassen|handvoll|blatt|blätter|zweig|würfel)\s+/,
    "",
  );
  if (ohneMengenwort && ohneMengenwort !== gesucht) {
    const treffer = zutaten.filter((z) => z.name.toLowerCase() === ohneMengenwort);
    if (treffer.length) return treffer[0];
    const nah = zutaten.filter((z) => form(z.name) === form(ohneMengenwort));
    if (nah.length) return nah.sort((a, b) => a.name.length - b.name.length)[0];
  }

  const woerter = gesucht.split(/\s+/).filter((w) => w.length > 2);
  if (!woerter.length) return null;
  const teil = zutaten.filter((z) => {
    const katalog = z.name.toLowerCase();
    return woerter.every((w) => katalog.includes(form(w))) && katalog.includes(woerter[0]);
  });
  return teil.length ? teil.sort((a, b) => a.name.length - b.name.length)[0] : null;
}

export default function EigenesRezeptPage() {
  const router = useRouter();
  const params = useSearchParams();
  const bearbeiteId = params.get("id");

  const [schritt, setSchritt] = useState(0);
  const [form, setForm] = useState<Formular>(LEER);
  const [foto, setFoto] = useState<File | null>(null);
  const [vorschau, setVorschau] = useState<string | null>(null);
  const [vorhandenesBild, setVorhandenesBild] = useState<string | null>(null);
  const [zutaten, setZutaten] = useState<Zutat[]>([]);
  const [zeilen, setZeilen] = useState<Zeile[]>([neueZeile()]);
  const [fehler, setFehler] = useState<string | null>(null);
  const [feldFehler, setFeldFehler] = useState<Record<string, string>>({});
  const [laeuft, setLaeuft] = useState(false);
  const [entwurfDa, setEntwurfDa] = useState(false);
  const [aktiv, setAktiv] = useState<{ key: string; index: number } | null>(null);
  const [mehrOptionen, setMehrOptionen] = useState(false);
  const [neuZutatFuer, setNeuZutatFuer] = useState<string | null>(null);
  const [neuKategorie, setNeuKategorie] = useState("Sonstiges");
  // REZ-021: eigene Zutaten sind allergologisch ungeprueft, solange der
  // Haushalt nichts angibt. Angaben sind optional, aber dann geprueft.
  const [allergenVokabular, setAllergenVokabular] = useState<{ slug: string; label: string }[]>([]);
  // REZ-014: Tags kommen aus dem kontrollierten Vokabular, gruppiert.
  const [tagVokabular, setTagVokabular] = useState<{ slug: string; label: string; gruppe: string }[]>([]);
  const [tagGruppe, setTagGruppe] = useState("saison");
  const [eigenerTag, setEigenerTag] = useState("");
  // REZ-015: Zutatenliste als Text einfügen („Zeitsparend").
  const [schnellText, setSchnellText] = useState("");
  const [schnellOffen, setSchnellOffen] = useState(false);
  // REZ-015b: Rezept per Link einlesen (schema.org/Recipe).
  const [importUrl, setImportUrl] = useState("");
  const [importLaeuft, setImportLaeuft] = useState(false);
  const [importQuelle, setImportQuelle] = useState<string | null>(null);
  const [importOffen, setImportOffen] = useState<string[]>([]);
  const [neuAllergene, setNeuAllergene] = useState<string[]>([]);
  const dateiRef = useRef<HTMLInputElement>(null);
  const titelRef = useRef<HTMLInputElement>(null);
  const portionenRef = useRef<HTMLInputElement>(null);
  const schmutzig = useRef(false);

  useEffect(() => {
    fetch(`${getApiBase()}/meta/vocabulary`, { headers: authHeaders() })
      .then((r) => (r.ok ? r.json() : null))
      .then((v) => {
        setAllergenVokabular(Array.isArray(v?.allergens) ? v.allergens : []);
        setTagVokabular(Array.isArray(v?.tags) ? v.tags : []);
      })
      .catch(() => setAllergenVokabular([]));
  }, []);

  useEffect(() => {
    fetch(`${getApiBase()}/ingredients`, { headers: authHeaders() })
      .then((r) => (r.ok ? r.json() : []))
      .then((daten) => setZutaten(Array.isArray(daten) ? daten : daten.items || []))
      .catch(() => setZutaten([]));
  }, []);

  // REZ-003: Bearbeiten-Modus lädt das eigene Rezept vor
  useEffect(() => {
    if (!bearbeiteId) return;
    fetch(`${getApiBase()}/recipes/${bearbeiteId}`, { headers: authHeaders() })
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error("Rezept nicht gefunden."))))
      .then((r) => {
        setForm({
          titel: r.title || "",
          beschreibung: r.description || "",
          portionen: String(r.servings ?? 4),
          vorbereitung: r.prep_time_minutes != null ? String(r.prep_time_minutes) : "",
          kochzeit: r.cook_time_minutes != null ? String(r.cook_time_minutes) : "",
          schwierigkeit: r.difficulty || "easy",
          rolle: r.role || "main",
          tags: (r.tags || []).join(", "),
          zubereitung: r.instructions || "",
          kindertipp: r.kid_friendly_tip || "",
          cookOnce: Boolean(r.cook_once_eat_twice),
        });
        setVorhandenesBild(r.image_url || null);
        const vorhanden = (r.ingredients || []).map((i: any) => ({
          key: Math.random().toString(36).slice(2),
          suche: i.name || "",
          ingredient_id: i.ingredient_id,
          name: i.name || "",
          menge: String(i.quantity ?? ""),
          einheit: i.unit || "g",
          notiz: i.substitution_note || "",
        }));
        setZeilen(vorhanden.length ? vorhanden : [neueZeile()]);
        // REZ-003: Beim Bearbeiten ist das Foto schon geklärt — direkt zu den
        // Eckdaten statt den Nutzer durch den Foto-Schritt zu schicken.
        setSchritt(1);
      })
      .catch((e) => setFehler(e.message));
  }, [bearbeiteId]);

  // REZ-007: vorhandenen Entwurf anbieten
  useEffect(() => {
    if (bearbeiteId) return;
    try {
      if (localStorage.getItem(ENTWURF_KEY)) setEntwurfDa(true);
    } catch { /* localStorage gesperrt */ }
  }, [bearbeiteId]);

  // REZ-007: Entwurf laufend sichern
  useEffect(() => {
    if (bearbeiteId) return;
    const id = setTimeout(() => {
      try {
        if (form.titel || zeilen.some((z) => z.ingredient_id || z.suche)) {
          localStorage.setItem(ENTWURF_KEY, JSON.stringify({ form, zeilen, stand: Date.now() }));
        }
      } catch { /* egal */ }
    }, 500);
    return () => clearTimeout(id);
  }, [form, zeilen, bearbeiteId]);

  // REZ-007: beim Verlassen warnen
  useEffect(() => {
    const warnen = (e: BeforeUnloadEvent) => {
      if (!schmutzig.current) return;
      e.preventDefault();
      e.returnValue = "";
    };
    window.addEventListener("beforeunload", warnen);
    return () => window.removeEventListener("beforeunload", warnen);
  }, []);

  useEffect(() => {
    if (!foto) { setVorschau(null); return; }
    const url = URL.createObjectURL(foto);
    setVorschau(url);
    return () => URL.revokeObjectURL(url);
  }, [foto]);

  // REZ-014: Tags als Liste (das Feld bleibt ein kommagetrennter String, damit
  // Entwurf und API gleich bleiben).
  const gewaehlteTags = form.tags.split(",").map((t) => t.trim()).filter(Boolean);

  const tagLabel = (slug: string) =>
    tagVokabular.find((t) => t.slug === slug)?.label ?? slug;

  const setze = (feld: keyof Formular, wert: string | boolean) => {
    schmutzig.current = true;
    setForm((f) => ({ ...f, [feld]: wert } as Formular));
    setFeldFehler((f) => ({ ...f, [feld]: "" }));
  };

  const setzeZeile = (key: string, teil: Partial<Zeile>) => {
    schmutzig.current = true;
    setZeilen((zs) => zs.map((z) => (z.key === key ? { ...z, ...teil, fehler: "" } : z)));
    setAktiv((a) => (a && a.key === key ? { ...a, index: 0 } : a));
  };

  const entferneZeile = (key: string) => {
    // REZ-012: Fehler verschwinden mit der Zeile
    setZeilen((zs) => (zs.length > 1 ? zs.filter((z) => z.key !== key) : zs));
    setFehler(null);
    setAktiv(null);
  };

  // REZ-015: Textzeilen in Zutatenzeilen umwandeln. Ein exakter Katalogtreffer
  // wird direkt ausgewaehlt, sonst bleibt der Name stehen (Vorschlaege oder
  // „neu anlegen" erscheinen wie beim Tippen).
  function ausTextUebernehmen() {
    const zeilenRoh = schnellText.split("\n").map((z) => z.trim()).filter(Boolean);
    if (zeilenRoh.length === 0) return;
    const neu: Zeile[] = [];
    for (const roh of zeilenRoh) {
      const teile = parseZutatZeile(roh);
      if (!teile) continue;
      const exakt = besteZutat(zutaten, teile.name);
      neu.push({
        ...neueZeile(),
        suche: exakt ? exakt.name : teile.name,
        ingredient_id: exakt ? exakt.id : "",
        name: exakt ? exakt.name : "",
        menge: teile.menge,
        einheit: teile.einheit,
        notiz: teile.notiz,
      });
    }
    setZeilen((alt) => {
      const gefuellt = alt.filter((z) => z.ingredient_id || z.suche.trim());
      return [...gefuellt, ...neu];
    });
    schmutzig.current = true;
    setSchnellText("");
    setSchnellOffen(false);
  }

  const treffer = useMemo(() => {
    const map = new Map<string, Zutat[]>();
    for (const z of zeilen) {
      map.set(z.key, z.ingredient_id ? [] : ranke(zutaten, z.suche));
    }
    return map;
  }, [zeilen, zutaten]);

  // REZ-008: Zustand je Schritt
  const eckdatenOk = form.titel.trim().length >= 3 && Number(form.portionen) >= 1 && Number(form.portionen) <= 50;
  const gefuellteZeilen = zeilen.filter((z) => z.ingredient_id || z.suche.trim());
  // REZ-020: Ohne Zutat ist es kein Rezept — vorher liess sich ein leerer
  // Entwurf speichern und war danach fuer den Monatsplan waehlbar.
  const zutatenOk =
    gefuellteZeilen.length > 0 && gefuellteZeilen.every((z) => z.ingredient_id && Number(z.menge) > 0);
  const schritteAnzahl = form.zubereitung.split("\n").map((s) => s.trim()).filter(Boolean).length;
  const schritteOk = schritteAnzahl > 0;
  const schrittOk = [true, eckdatenOk, zutatenOk, schritteOk];
  const schrittHinweis = [
    "Foto ist optional",
    form.titel.trim().length < 3 ? "Name fehlt (mindestens 3 Zeichen)" : Number(form.portionen) < 1 ? "Portionen fehlen" : "",
    zutatenOk ? "" : "Mindestens eine Zutat mit Menge wird gebraucht",
    schritteOk ? "" : "Mindestens ein Zubereitungsschritt wird gebraucht",
  ];

  async function neueZutatAnlegen(key: string, name: string) {
    setNeuZutatFuer(null);
    setNeuAllergene([]);
    const r = await fetch(`${getApiBase()}/ingredients`, {
      method: "POST",
      headers: { ...authHeaders(), "Content-Type": "application/json" },
      body: JSON.stringify({
        name,
        category: neuKategorie,
        allergens: neuAllergene,
        // Ohne Angabe bleibt die Zutat „ungeprueft" — das Rezept behauptet
        // dann keine Ernaehrungsform und warnt auf der Detailseite.
        allergens_checked: neuAllergene.length > 0,
      }),
    });
    if (!r.ok) {
      const d = await r.json().catch(() => ({}));
      const text = typeof d.detail === "string" ? d.detail : "Zutat konnte nicht angelegt werden.";
      setZeilen((zs) => zs.map((z) => (z.key === key ? { ...z, fehler: text } : z)));
      return;
    }
    const neu = await r.json();
    setZutaten((alt) => [...alt.filter((z) => z.id !== neu.id), neu]);
    setzeZeile(key, { ingredient_id: neu.id, name: neu.name, suche: neu.name });
  }

  // REZ-015b: Vorschlag von der Seite holen und das Formular vorbelegen.
  // Gespeichert wird nichts — der Nutzer prüft und klickt selbst.
  async function importiereVonUrl() {
    const url = importUrl.trim();
    if (!url) return;
    setImportLaeuft(true);
    setFehler(null);
    try {
      const r = await fetch(`${getApiBase()}/recipes/import-url`, {
        method: "POST",
        headers: { ...authHeaders(), "Content-Type": "application/json" },
        body: JSON.stringify({ url }),
      });
      if (!r.ok) {
        const d = await r.json().catch(() => ({}));
        throw new Error(typeof d.detail === "string" ? d.detail : "Import fehlgeschlagen.");
      }
      const v = await r.json();

      setForm({
        ...LEER,
        titel: v.title || "",
        beschreibung: v.description || "",
        portionen: String(v.servings ?? 4),
        vorbereitung: v.prep_time_minutes != null ? String(v.prep_time_minutes) : "",
        kochzeit: v.cook_time_minutes != null ? String(v.cook_time_minutes) : "",
        tags: (v.tags || []).join(", "),
        zubereitung: (v.steps || []).join("\n"),
        rolle: "main",
        cookOnce: false,
      });

      const neueZeilen: Zeile[] = [];
      for (const roh of v.ingredients || []) {
        const teile = parseZutatZeile(roh);
        if (!teile) continue;
        const exakt = besteZutat(zutaten, teile.name);
        neueZeilen.push({
          ...neueZeile(),
          suche: exakt ? exakt.name : teile.name,
          ingredient_id: exakt ? exakt.id : "",
          name: exakt ? exakt.name : "",
          menge: teile.menge,
          einheit: teile.einheit,
          notiz: teile.notiz,
        });
      }
      setZeilen(neueZeilen.length ? neueZeilen : [neueZeile()]);
      setImportQuelle(v.source_host || null);
      const offen = neueZeilen.filter((z) => !z.ingredient_id).map((z) => z.suche);
      setImportOffen(offen);
      schmutzig.current = true;
      // Direkt zu den Eckdaten: Titel und Zeiten stehen schon.
      setSchritt(1);
    } catch (e: any) {
      setFehler(e?.message || "Import fehlgeschlagen.");
    } finally {
      setImportLaeuft(false);
    }
  }

  function pruefeEckdaten(): boolean {
    const e: Record<string, string> = {};
    if (form.titel.trim().length < 3) e.titel = "Bitte einen Namen mit mindestens 3 Zeichen angeben.";
    const p = Number(form.portionen);
    if (!Number.isFinite(p) || p < 1 || p > 50) e.portionen = "Portionen müssen zwischen 1 und 50 liegen.";
    for (const [feld, wert] of [["vorbereitung", form.vorbereitung], ["kochzeit", form.kochzeit]] as const) {
      if (wert === "") continue;
      const n = Number(wert);
      if (!Number.isFinite(n) || n < 0 || n > 1440) e[feld] = "Bitte 0 bis 1440 Minuten angeben.";
    }
    setFeldFehler(e);
    if (e.titel) { titelRef.current?.focus(); return false; }
    if (e.portionen) { portionenRef.current?.focus(); return false; }
    return Object.keys(e).length === 0;
  }

  function pruefeZutaten(): boolean {
    const neu = zeilen.map((z) => {
      if (!z.suche.trim() && !z.ingredient_id) return { ...z, fehler: "" };
      if (!z.ingredient_id) return { ...z, fehler: "Bitte aus der Liste wählen oder neu anlegen." };
      // REZ-024: „Menge fehlt" war irrefuehrend, wenn −3 eingetippt war.
      const menge = Number(z.menge);
      if (!Number.isFinite(menge) || menge <= 0) {
        return { ...z, fehler: z.menge.trim() === "" ? "Menge fehlt." : "Menge muss größer als 0 sein." };
      }
      return { ...z, fehler: "" };
    });
    setZeilen(neu);
    if (neu.some((z) => z.fehler)) { setSchritt(2); return false; }
    return true;
  }

  function weiter() {
    if (schritt === 1 && !pruefeEckdaten()) return;
    if (schritt === 2 && !pruefeZutaten()) return;
    setSchritt((s) => Math.min(3, s + 1));
  }

  async function speichern() {
    if (!pruefeEckdaten()) { setSchritt(1); return; }
    if (!pruefeZutaten()) return;
    // REZ-020: Der Server lehnt das jetzt ab — hier gleich hinspringen.
    if (form.zubereitung.split("\n").map((s) => s.trim()).filter(Boolean).length === 0) {
      setFehler("Ein Rezept braucht mindestens einen Zubereitungsschritt.");
      setSchritt(3);
      return;
    }
    setFehler(null);
    setLaeuft(true);
    try {
      // REZ-010: gleiche Zutat zusammenfassen, umrechenbare Einheiten (kg/g,
      // l/ml) in die Einheit der ersten Zeile. REZ-022: Notiz der ersten Zeile
      // wandert mit — vorher ging sie beim Senden verloren.
      const zusammen = new Map<string, {
        ingredient_id: string; quantity: number; unit: string; substitution_note: string | null;
      }>();
      for (const z of zeilen) {
        const menge = Number(z.menge);
        if (!z.ingredient_id || !(menge > 0)) continue;
        const [dimension, faktor] = EINHEIT_DIMENSION[z.einheit] || [z.einheit, 1];
        const k = `${z.ingredient_id}|${dimension}`;
        const alt = zusammen.get(k);
        if (alt) {
          const [altDim, altFaktor] = EINHEIT_DIMENSION[alt.unit] || [alt.unit, 1];
          alt.quantity = Math.round(((alt.quantity * altFaktor + menge * faktor) / altFaktor) * 1000) / 1000;
          if (!alt.substitution_note && z.notiz.trim()) alt.substitution_note = z.notiz.trim();
        } else {
          zusammen.set(k, {
            ingredient_id: z.ingredient_id,
            quantity: menge,
            unit: z.einheit,
            substitution_note: z.notiz.trim() || null,
          });
        }
      }

      const payload = {
        title: form.titel.trim(),
        description: form.beschreibung.trim() || null,
        servings: Number(form.portionen),
        prep_time_minutes: form.vorbereitung === "" ? null : Number(form.vorbereitung),
        cook_time_minutes: form.kochzeit === "" ? null : Number(form.kochzeit),
        difficulty: form.schwierigkeit,
        instructions: form.zubereitung.trim() || null,
        kid_friendly_tip: form.kindertipp.trim() || null,
        cook_once_eat_twice: form.cookOnce,
        role: form.rolle,
        tags: form.tags.split(",").map((t) => t.trim()).filter(Boolean),
        ingredients: [...zusammen.values()],
      };

      const r = await fetch(
        bearbeiteId ? `${getApiBase()}/recipes/${bearbeiteId}` : `${getApiBase()}/recipes`,
        {
          method: bearbeiteId ? "PATCH" : "POST",
          headers: { ...authHeaders(), "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        },
      );
      if (!r.ok) {
        const d = await r.json().catch(() => ({}));
        const text = Array.isArray(d.detail)
          ? d.detail.map((x: any) => x.msg).join(", ")
          : d.detail || "Speichern fehlgeschlagen.";
        throw new Error(text);
      }
      const rezept = await r.json();

      if (foto) {
        const fd = new FormData();
        fd.append("file", foto);
        const u = await fetch(`${getApiBase()}/recipes/${rezept.id}/image`, {
          method: "POST", headers: authHeaders(), body: fd,
        });
        if (!u.ok) {
          router.push(`/dashboard/recipes/${rezept.id}?hinweis=foto`);
          return;
        }
      }
      schmutzig.current = false;
      try { localStorage.removeItem(ENTWURF_KEY); } catch { /* egal */ }
      router.push(`/dashboard/recipes/${rezept.id}`);
    } catch (e: any) {
      setFehler(e?.message || "Speichern fehlgeschlagen.");
      setLaeuft(false);
    }
  }

  function entwurfFortsetzen() {
    try {
      const roh = localStorage.getItem(ENTWURF_KEY);
      if (!roh) return;
      const d = JSON.parse(roh);
      if (d.form) setForm({ ...LEER, ...d.form });
      if (Array.isArray(d.zeilen) && d.zeilen.length) setZeilen(d.zeilen);
      setEntwurfDa(false);
      setSchritt(1);
    } catch { setEntwurfDa(false); }
  }

  return (
    <main className="mx-auto w-full max-w-3xl px-4 pb-28 pt-6 sm:px-6">
      <div className="mb-6 flex items-center justify-between gap-3">
        <Link href="/dashboard/recipes" className="inline-flex items-center gap-1 text-sm font-semibold text-[#3A7D44] hover:underline">
          <ChevronLeft size={16} aria-hidden /> Rezeptbuch
        </Link>
        <span className="text-xs font-bold uppercase tracking-widest text-[#68736C]">
          {bearbeiteId ? "Rezept bearbeiten" : "Eigenes Rezept"}
        </span>
      </div>

      <h1 className="font-serif text-3xl text-[#26302B]">
        {bearbeiteId ? "Rezept bearbeiten" : "Eigenes Rezept anlegen"}
      </h1>

      {entwurfDa && !bearbeiteId && (
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl bg-[#EDF3E8] px-4 py-3">
          <p className="text-sm font-semibold text-[#2C5F34]">Es gibt einen gespeicherten Entwurf.</p>
          <div className="flex gap-2">
            <button type="button" onClick={entwurfFortsetzen}
              className="min-h-11 rounded-full bg-[#3A7D44] px-4 text-sm font-bold text-white hover:bg-[#2C5F34]">
              Fortsetzen
            </button>
            <button type="button"
              onClick={() => { try { localStorage.removeItem(ENTWURF_KEY); } catch { /* egal */ } setEntwurfDa(false); }}
              className="min-h-11 rounded-full px-4 text-sm font-semibold text-[#68736C] ring-1 ring-[#E3DCCE]">
              Verwerfen
            </button>
          </div>
        </div>
      )}

      {/* REZ-008: Fortschritt zeigt, welcher Schritt unvollständig ist */}
      <ol className="mt-5 flex flex-wrap gap-2" aria-label="Fortschritt">
        {SCHRITTE.map((titel, i) => (
          <li key={titel}>
            <button
              type="button"
              onClick={() => setSchritt(i)}
              aria-current={i === schritt ? "step" : undefined}
              title={schrittHinweis[i] || undefined}
              className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-sm font-semibold transition ${
                i === schritt ? "bg-[#3A7D44] text-white"
                  : schrittOk[i] ? "bg-[#EDF3E8] text-[#2C5F34]"
                  : "bg-white text-[#68736C] ring-1 ring-[#E3DCCE]"
              }`}
            >
              {i + 1}. {titel}
              {!schrittOk[i] && <span aria-hidden className="text-[#B4472F]">!</span>}
            </button>
          </li>
        ))}
      </ol>

      <div className="mt-6 rounded-2xl border border-[#E3DCCE] bg-white p-5 shadow-sm">
        {schritt === 0 && (
          <section aria-labelledby="foto-titel">
            {/* REZ-015b: Rezept von einer Seite einlesen */}
            <div className="mb-5 rounded-xl border border-[#E3DCCE] bg-[#FAF6EF] p-3">
              <label className="block">
                <span className="text-sm font-semibold text-[#26302B]">Aus einem Link übernehmen</span>
                <div className="mt-1 flex flex-col gap-2 sm:flex-row">
                  <input
                    type="url"
                    value={importUrl}
                    onChange={(e) => setImportUrl(e.target.value)}
                    onKeyDown={(e) => { if (e.key === "Enter") importiereVonUrl(); }}
                    placeholder="https://…"
                    aria-label="Rezept-Link"
                    className="min-h-11 w-full rounded-lg border border-[#E3DCCE] px-3 text-sm"
                  />
                  <button type="button" onClick={importiereVonUrl} disabled={importLaeuft}
                    className="min-h-11 shrink-0 rounded-full bg-[#3A7D44] px-4 text-sm font-bold text-white hover:bg-[#2C5F34] disabled:opacity-40">
                    {importLaeuft ? "Liest …" : "Importieren"}
                  </button>
                </div>
                <span className="mt-1 block text-xs text-[#68736C]">
                  Funktioniert bei Seiten mit Rezeptdaten (z. B. Chefkoch). Titel, Zutaten und
                  Schritte werden übernommen — bitte danach prüfen. Ein Bild wird nicht
                  mitkopiert, lade im nächsten Schritt ein eigenes hoch.
                </span>
              </label>
            </div>

            <h2 id="foto-titel" className="font-serif text-xl text-[#26302B]">Foto (optional)</h2>
            <p className="mt-1 text-sm text-[#68736C]">
              Handyfoto oder Bild aus der Galerie. Wird auf 1200 × 800 zugeschnitten.
              Bitte keine Personen auf dem Foto.
            </p>
            <div className="mt-4 flex flex-col gap-4 sm:flex-row sm:items-center">
              <div className="flex h-40 w-full items-center justify-center overflow-hidden rounded-xl border border-dashed border-[#C9C2B4] bg-[#FAF6EF] sm:w-64">
                {vorschau ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img src={vorschau} alt="Vorschau des neuen Fotos" className="h-full w-full object-cover" />
                ) : vorhandenesBild ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img src={vorhandenesBild} alt="Aktuelles Foto des Rezepts" className="h-full w-full object-cover"
                    onError={(e) => { (e.currentTarget as HTMLImageElement).style.display = "none"; }} />
                ) : (
                  <span className="px-4 text-center text-sm text-[#68736C]">Noch kein Foto</span>
                )}
              </div>
              <div className="flex flex-wrap gap-2">
                <button type="button" onClick={() => dateiRef.current?.click()}
                  className="inline-flex min-h-11 items-center gap-2 rounded-full bg-[#3A7D44] px-4 text-sm font-bold text-white hover:bg-[#2C5F34]">
                  <Camera size={16} aria-hidden /> Foto wählen
                </button>
                {foto && (
                  <button type="button" onClick={() => { setFoto(null); if (dateiRef.current) dateiRef.current.value = ""; }}
                    className="inline-flex min-h-11 items-center gap-2 rounded-full px-4 text-sm font-semibold text-[#68736C] ring-1 ring-[#E3DCCE] hover:text-[#26302B]">
                    <X size={16} aria-hidden /> Entfernen
                  </button>
                )}
                <input ref={dateiRef} type="file" accept="image/*" capture="environment" className="sr-only"
                  aria-label="Foto auswählen" onChange={(e) => setFoto(e.target.files?.[0] ?? null)} />
              </div>
            </div>
          </section>
        )}

        {schritt === 1 && (
          <section aria-labelledby="eckdaten-titel" className="space-y-4">
            <h2 id="eckdaten-titel" className="font-serif text-xl text-[#26302B]">Eckdaten</h2>
            {importQuelle && (
              <p className="rounded-lg bg-[#FAF6EF] px-3 py-2 text-xs text-[#68736C]">
                Übernommen von <strong>{importQuelle}</strong>. Bitte Titel, Zeiten und Zutaten
                prüfen — die Angaben stammen nicht von Sprossa.
                {importOffen.length > 0 && (
                  <>
                    {" "}
                    <strong>{importOffen.length} Zutat{importOffen.length === 1 ? "" : "en"} ohne
                    Katalogtreffer:</strong> {importOffen.join(", ")} — im nächsten Schritt
                    auswählen oder anlegen.
                  </>
                )}
              </p>
            )}
            <label className="block">
              <span className="text-sm font-semibold text-[#26302B]">Name des Gerichts *</span>
              <input ref={titelRef} value={form.titel} onChange={(e) => setze("titel", e.target.value)}
                aria-invalid={Boolean(feldFehler.titel)}
                aria-describedby={feldFehler.titel ? "fehler-titel" : undefined}
                className="mt-1 min-h-11 w-full rounded-xl border border-[#E3DCCE] px-3 text-[#26302B]"
                placeholder="z. B. Omas Kartoffelsalat" autoComplete="off" />
              {feldFehler.titel && (
                <span id="fehler-titel" role="alert" className="mt-1 block text-sm font-semibold text-[#B4472F]">{feldFehler.titel}</span>
              )}
            </label>
            <label className="block">
              <span className="text-sm font-semibold text-[#26302B]">Kurzbeschreibung</span>
              <input value={form.beschreibung} onChange={(e) => setze("beschreibung", e.target.value)}
                className="mt-1 min-h-11 w-full rounded-xl border border-[#E3DCCE] px-3 text-[#26302B]"
                placeholder="Ein Satz, was das Gericht besonders macht" />
            </label>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <label className="block">
                <span className="text-sm font-semibold text-[#26302B]">Portionen *</span>
                <input ref={portionenRef} type="number" min={1} max={50} inputMode="numeric"
                  value={form.portionen} onChange={(e) => setze("portionen", e.target.value)}
                  aria-invalid={Boolean(feldFehler.portionen)}
                  className="mt-1 min-h-11 w-full rounded-xl border border-[#E3DCCE] px-3" />
                {feldFehler.portionen && <span role="alert" className="mt-1 block text-xs font-semibold text-[#B4472F]">{feldFehler.portionen}</span>}
              </label>
              <label className="block">
                <span className="text-sm font-semibold text-[#26302B]">Vorbereitung (Min.)</span>
                <input type="number" min={0} max={1440} inputMode="numeric"
                  value={form.vorbereitung} onChange={(e) => setze("vorbereitung", e.target.value)}
                  aria-invalid={Boolean(feldFehler.vorbereitung)}
                  className="mt-1 min-h-11 w-full rounded-xl border border-[#E3DCCE] px-3" />
                {feldFehler.vorbereitung && <span role="alert" className="mt-1 block text-xs font-semibold text-[#B4472F]">{feldFehler.vorbereitung}</span>}
              </label>
              <label className="block">
                <span className="text-sm font-semibold text-[#26302B]">Kochen (Min.)</span>
                <input type="number" min={0} max={1440} inputMode="numeric"
                  value={form.kochzeit} onChange={(e) => setze("kochzeit", e.target.value)}
                  aria-invalid={Boolean(feldFehler.kochzeit)}
                  className="mt-1 min-h-11 w-full rounded-xl border border-[#E3DCCE] px-3" />
                {feldFehler.kochzeit && <span role="alert" className="mt-1 block text-xs font-semibold text-[#B4472F]">{feldFehler.kochzeit}</span>}
              </label>
              <label className="block">
                <span className="text-sm font-semibold text-[#26302B]">Schwierigkeit</span>
                <select value={form.schwierigkeit} onChange={(e) => setze("schwierigkeit", e.target.value)}
                  className="mt-1 min-h-11 w-full rounded-xl border border-[#E3DCCE] bg-white px-3">
                  <option value="easy">Einfach</option>
                  <option value="medium">Mittel</option>
                  <option value="hard">Fortgeschritten</option>
                </select>
              </label>
            </div>
            <label className="block">
              <span className="text-sm font-semibold text-[#26302B]">Rolle</span>
              <select value={form.rolle} onChange={(e) => setze("rolle", e.target.value)}
                className="mt-1 min-h-11 w-full rounded-xl border border-[#E3DCCE] bg-white px-3">
                <option value="main">Hauptgericht</option>
                <option value="side">Beilage</option>
              </select>
              <span className="mt-1 block text-xs text-[#68736C]">Nur Hauptgerichte landen im Monatsplan.</span>
            </label>
            {/* REZ-014: Chip-Auswahl aus dem Vokabular (Küche, Saison, Gericht,
                Eigenschaft) statt Komma-Freitext. Ernährungsform und „schnell"
                werden abgeleitet und deshalb nicht angeboten. */}
            <div>
              <span className="text-sm font-semibold text-[#26302B]">Tags</span>
              {gewaehlteTags.length > 0 && (
                <div className="mt-2 flex flex-wrap gap-2">
                  {gewaehlteTags.map((slug) => (
                    <button key={slug} type="button"
                      onClick={() => setze("tags", gewaehlteTags.filter((t) => t !== slug).join(", "))}
                      className="inline-flex items-center gap-1 rounded-full bg-[#3A7D44] px-3 py-1 text-xs font-bold text-white">
                      {tagLabel(slug)} <X size={12} aria-hidden />
                    </button>
                  ))}
                </div>
              )}
              <div className="mt-2 flex flex-wrap gap-1">
                {TAG_GRUPPEN.map(([schluessel, name]) => (
                  <button key={schluessel} type="button"
                    aria-pressed={tagGruppe === schluessel}
                    onClick={() => setTagGruppe(schluessel)}
                    className={`rounded-full px-3 py-1 text-xs font-semibold ring-1 ${
                      tagGruppe === schluessel
                        ? "bg-[#26302B] text-white ring-[#26302B]"
                        : "bg-white text-[#68736C] ring-[#E3DCCE]"
                    }`}>
                    {name}
                  </button>
                ))}
              </div>
              <div className="mt-2 max-h-40 overflow-auto rounded-lg border border-[#E3DCCE] bg-white p-2">
                <div className="flex flex-wrap gap-1">
                  {tagVokabular
                    .filter((t) => t.gruppe === tagGruppe)
                    .map((t) => {
                      const aktiv = gewaehlteTags.includes(t.slug);
                      return (
                        <button key={t.slug} type="button" aria-pressed={aktiv}
                          onClick={() => setze("tags", aktiv
                            ? gewaehlteTags.filter((x) => x !== t.slug).join(", ")
                            : [...gewaehlteTags, t.slug].join(", "))}
                          className={`rounded-full px-2 py-1 text-xs font-semibold ring-1 ${
                            aktiv ? "bg-[#EDF3E8] text-[#2C5F34] ring-[#3A7D44]" : "bg-white text-[#26302B] ring-[#E3DCCE]"
                          }`}>
                          {t.label}
                        </button>
                      );
                    })}
                </div>
              </div>
              <input
                value={eigenerTag}
                onChange={(e) => setEigenerTag(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key !== "Enter") return;
                  const slug = eigenerTag.trim().toLowerCase();
                  if (!slug) return;
                  if (!gewaehlteTags.includes(slug)) setze("tags", [...gewaehlteTags, slug].join(", "));
                  setEigenerTag("");
                }}
                className="mt-2 min-h-11 w-full rounded-xl border border-[#E3DCCE] px-3 text-sm"
                placeholder="Eigener Tag (Enter zum Hinzufügen)" aria-label="Eigener Tag" />
              <span className="mt-1 block text-xs text-[#68736C]">
                Vegetarisch, vegan, Fisch und „schnell" leitet Sprossa aus Zutaten und Zeit ab — die stehen nicht zur Auswahl.
              </span>
            </div>
            <button type="button" onClick={() => setMehrOptionen((v) => !v)}
              className="text-sm font-semibold text-[#3A7D44] hover:underline">
              {mehrOptionen ? "Weniger Optionen" : "Mehr Optionen"}
            </button>
            {mehrOptionen && (
              <label className="flex items-start gap-3 rounded-xl bg-[#FAF6EF] p-3">
                <input type="checkbox" checked={form.cookOnce} onChange={(e) => setze("cookOnce", e.target.checked)}
                  className="mt-1 size-5" />
                <span className="text-sm text-[#26302B]">
                  <b>Cook once – eat twice:</b> das Gericht eignet sich als Reste-Essen am Folgetag.
                </span>
              </label>
            )}
          </section>
        )}

        {schritt === 2 && (
          <section aria-labelledby="zutaten-titel">
            <h2 id="zutaten-titel" className="font-serif text-xl text-[#26302B]">Zutaten</h2>
            <p className="mt-1 text-sm text-[#68736C]">
              Tippen, mit ↑ ↓ und Enter auswählen. Unbekannte Zutat: Namen eintippen und „Neu anlegen".
            </p>
            {/* REZ-015: Schnellerfassung — Zutatenliste einfügen statt tippen. */}
            <div className="mt-4 rounded-xl border border-dashed border-[#C9C2B4] bg-[#FAF6EF] p-3">
              <button type="button" onClick={() => setSchnellOffen((v) => !v)}
                className="inline-flex items-center gap-1 text-sm font-semibold text-[#3A7D44] hover:underline">
                <Plus size={14} aria-hidden /> Zutatenliste einfügen
              </button>
              {schnellOffen && (
                <div className="mt-2">
                  <textarea
                    value={schnellText}
                    onChange={(e) => setSchnellText(e.target.value)}
                    rows={5}
                    aria-label="Zutatenliste als Text"
                    placeholder={"800 g Kartoffeln\n2 EL Olivenöl\n1 Bund Petersilie (gehackt)\nSalz"}
                    className="w-full rounded-lg border border-[#E3DCCE] p-2 text-sm"
                  />
                  <div className="mt-2 flex flex-wrap items-center gap-2">
                    <button type="button" onClick={ausTextUebernehmen}
                      className="min-h-11 rounded-full bg-[#3A7D44] px-4 text-sm font-bold text-white hover:bg-[#2C5F34]">
                      Übernehmen
                    </button>
                    <span className="text-xs text-[#68736C]">
                      Eine Zutat pro Zeile: Menge, Einheit, Name. Klammerzusätze werden zur Notiz.
                    </span>
                  </div>
                </div>
              )}
            </div>

            <div className="mt-4 space-y-3">
              {zeilen.map((z, zi) => {
                const liste = treffer.get(z.key) || [];
                const offen = !z.ingredient_id && liste.length > 0 && z.suche.trim().length > 0;
                const aktivIndex = aktiv?.key === z.key ? aktiv.index : -1;
                return (
                  <div key={z.key} className="rounded-xl border border-[#E3DCCE] p-3">
                    <div className="flex flex-col gap-2 sm:flex-row">
                      <div className="relative flex-1">
                        <input
                          value={z.ingredient_id ? z.name : z.suche}
                          onChange={(e) => setzeZeile(z.key, { suche: e.target.value, ingredient_id: "", name: "" })}
                          onKeyDown={(e) => {
                            if (!offen) return;
                            if (e.key === "ArrowDown") { e.preventDefault(); setAktiv({ key: z.key, index: Math.min(aktivIndex + 1, liste.length - 1) }); }
                            else if (e.key === "ArrowUp") { e.preventDefault(); setAktiv({ key: z.key, index: Math.max(aktivIndex - 1, 0) }); }
                            else if (e.key === "Enter" && aktivIndex >= 0) {
                              e.preventDefault();
                              const t = liste[aktivIndex];
                              setzeZeile(z.key, { ingredient_id: t.id, name: t.name, suche: t.name });
                              setAktiv(null);
                            } else if (e.key === "Escape") { setAktiv(null); }
                          }}
                          role="combobox"
                          aria-expanded={offen}
                          aria-controls={`liste-${z.key}`}
                          aria-autocomplete="list"
                          aria-activedescendant={aktivIndex >= 0 ? `opt-${z.key}-${aktivIndex}` : undefined}
                          aria-label={`Zutat ${zi + 1}`}
                          className="min-h-11 w-full rounded-lg border border-[#E3DCCE] px-3"
                          placeholder="Zutat suchen …" autoComplete="off"
                        />
                        {offen && (
                          <ul id={`liste-${z.key}`} role="listbox"
                            className="absolute z-20 mt-1 max-h-64 w-full overflow-auto rounded-lg border border-[#E3DCCE] bg-white shadow-lg">
                            {liste.map((t, i) => (
                              <li key={t.id} id={`opt-${z.key}-${i}`} role="option" aria-selected={i === aktivIndex}>
                                <button type="button"
                                  onMouseEnter={() => setAktiv({ key: z.key, index: i })}
                                  onClick={() => { setzeZeile(z.key, { ingredient_id: t.id, name: t.name, suche: t.name }); setAktiv(null); }}
                                  className={`block w-full px-3 py-2 text-left text-sm hover:bg-[#EDF3E8] ${i === aktivIndex ? "bg-[#EDF3E8]" : ""}`}>
                                  {t.name}
                                </button>
                              </li>
                            ))}
                          </ul>
                        )}
                        {!z.ingredient_id && z.suche.trim().length > 2 && liste.length === 0 && (
                          <div className="mt-1">
                            {neuZutatFuer === z.key ? (
                              <div className="rounded-lg border border-[#E3DCCE] p-2">
                                <div className="flex flex-wrap items-center gap-2">
                                  <select value={neuKategorie} onChange={(e) => setNeuKategorie(e.target.value)}
                                    aria-label="Kategorie der neuen Zutat"
                                    className="min-h-11 rounded-lg border border-[#E3DCCE] bg-white px-2 text-sm">
                                    {KATEGORIEN.map((k) => <option key={k} value={k}>{k}</option>)}
                                  </select>
                                  <button type="button" onClick={() => neueZutatAnlegen(z.key, z.suche.trim())}
                                    className="min-h-11 rounded-full bg-[#3A7D44] px-4 text-sm font-bold text-white">
                                    Anlegen
                                  </button>
                                  <button type="button" onClick={() => setNeuZutatFuer(null)}
                                    className="min-h-11 rounded-full px-3 text-sm font-semibold text-[#68736C] ring-1 ring-[#E3DCCE]">
                                    Abbrechen
                                  </button>
                                </div>
                                {/* REZ-021: Wer die Allergene kennt, bestätigt sie hier.
                                    Ohne Angabe gilt die Zutat als ungeprüft und das
                                    Rezept behauptet keine Ernährungsform. */}
                                {allergenVokabular.length > 0 && (
                                  <details className="mt-2 rounded-lg bg-[#FAF6EF] p-2">
                                    <summary className="cursor-pointer text-xs font-semibold text-[#68736C]">
                                      Allergene angeben (optional) — sonst gilt die Zutat als ungeprüft
                                    </summary>
                                    <div className="mt-2 flex flex-wrap gap-1">
                                      {allergenVokabular.map((a) => (
                                        <button key={a.slug} type="button"
                                          aria-pressed={neuAllergene.includes(a.slug)}
                                          onClick={() => setNeuAllergene((alt) =>
                                            alt.includes(a.slug) ? alt.filter((x) => x !== a.slug) : [...alt, a.slug])}
                                          className={`rounded-full px-2 py-1 text-xs font-semibold ring-1 ${
                                            neuAllergene.includes(a.slug)
                                              ? "bg-[#3A7D44] text-white ring-[#3A7D44]"
                                              : "bg-white text-[#68736C] ring-[#E3DCCE]"
                                          }`}>
                                          {a.label}
                                        </button>
                                      ))}
                                    </div>
                                  </details>
                                )}
                              </div>
                            ) : (
                              <button type="button" onClick={() => { setNeuZutatFuer(z.key); setNeuKategorie("Sonstiges"); setNeuAllergene([]); }}
                                className="inline-flex items-center gap-1 text-sm font-semibold text-[#3A7D44] hover:underline">
                                <Plus size={14} aria-hidden /> „{z.suche.trim()}" neu anlegen
                              </button>
                            )}
                          </div>
                        )}
                      </div>
                      <div className="flex gap-2">
                        <input type="number" min={0} step="0.1" inputMode="decimal" value={z.menge}
                          onChange={(e) => setzeZeile(z.key, { menge: e.target.value })}
                          className="min-h-11 w-24 rounded-lg border border-[#E3DCCE] px-3" placeholder="Menge" aria-label="Menge" />
                        <select value={z.einheit} onChange={(e) => setzeZeile(z.key, { einheit: e.target.value })}
                          className="min-h-11 rounded-lg border border-[#E3DCCE] bg-white px-2" aria-label="Einheit">
                          {EINHEITEN.map((u) => <option key={u} value={u}>{u}</option>)}
                        </select>
                        {zeilen.length > 1 && (
                          <button type="button" onClick={() => entferneZeile(z.key)}
                            className="min-h-11 min-w-11 rounded-lg text-[#68736C] ring-1 ring-[#E3DCCE] hover:text-[#B4472F]"
                            aria-label={`Zutat ${z.name || z.suche || "Zeile"} entfernen`}>
                            <X size={16} aria-hidden />
                          </button>
                        )}
                      </div>
                    </div>
                    {z.fehler && <p role="alert" className="mt-2 text-sm font-semibold text-[#B4472F]">{z.fehler}</p>}
                    <input value={z.notiz} onChange={(e) => setzeZeile(z.key, { notiz: e.target.value })}
                      className="mt-2 min-h-9 w-full rounded-lg border border-dashed border-[#E3DCCE] px-3 text-sm"
                      placeholder={'Notiz (optional), z. B. „für die Sauce“'}
                      aria-label={`Notiz zu ${z.name || "Zutat"}`} />
                  </div>
                );
              })}
            </div>
            <button type="button" onClick={() => setZeilen((zs) => [...zs, neueZeile()])}
              className="mt-3 inline-flex min-h-11 items-center gap-2 rounded-full px-4 text-sm font-bold text-[#3A7D44] ring-1 ring-[#3A7D44] hover:bg-[#EDF3E8]">
              <Plus size={16} aria-hidden /> Zutat hinzufügen
            </button>
          </section>
        )}

        {schritt === 3 && (
          <section aria-labelledby="zubereitung-titel" className="space-y-4">
            <h2 id="zubereitung-titel" className="font-serif text-xl text-[#26302B]">Zubereitung</h2>
            <label className="block">
              <span className="text-sm font-semibold text-[#26302B]">Schritte — einer pro Zeile</span>
              <textarea value={form.zubereitung} onChange={(e) => setze("zubereitung", e.target.value)} rows={7}
                className="mt-1 w-full rounded-xl border border-[#E3DCCE] p-3 text-[#26302B]"
                placeholder={"Kartoffeln schälen und würfeln.\nZwiebeln anbraten.\nAlles 20 Minuten köcheln."} />
              <span className="mt-1 block text-xs text-[#68736C]">
                {schritteAnzahl === 0
                  ? "Noch kein Schritt erfasst."
                  : `${schritteAnzahl} ${schritteAnzahl === 1 ? "Schritt" : "Schritte"} erkannt — jede Zeile zählt einzeln.`}
              </span>
            </label>
            <label className="block">
              <span className="text-sm font-semibold text-[#26302B]">Kinder-Tipp (optional)</span>
              <input value={form.kindertipp} onChange={(e) => setze("kindertipp", e.target.value)}
                className="mt-1 min-h-11 w-full rounded-xl border border-[#E3DCCE] px-3"
                placeholder="Was können die Kinder übernehmen?" />
            </label>
            <p className="rounded-xl bg-[#FAF6EF] p-3 text-sm text-[#68736C]">
              Nach dem Speichern steht das Rezept im Rezeptbuch und ist für den Monatsplan wählbar.
            </p>
          </section>
        )}

        {fehler && (
          <p role="alert" className="mt-4 rounded-xl bg-[#FBEAE5] px-3 py-2 text-sm font-semibold text-[#B4472F]">{fehler}</p>
        )}
      </div>

      <div className="mt-5 flex items-center justify-between gap-3">
        <button type="button" onClick={() => setSchritt((s) => Math.max(0, s - 1))}
          disabled={schritt === 0 || laeuft}
          className="inline-flex min-h-11 items-center gap-1 rounded-full px-4 text-sm font-semibold text-[#68736C] ring-1 ring-[#E3DCCE] disabled:opacity-40">
          <ChevronLeft size={16} aria-hidden /> Zurück
        </button>

        {schritt < 3 ? (
          <button type="button" onClick={weiter}
            className="inline-flex min-h-11 items-center gap-1 rounded-full bg-[#3A7D44] px-5 text-sm font-bold text-white hover:bg-[#2C5F34]">
            Weiter <ChevronRight size={16} aria-hidden />
          </button>
        ) : (
          <button type="button" onClick={speichern} disabled={laeuft}
            className="inline-flex min-h-11 items-center gap-2 rounded-full bg-[#3A7D44] px-5 text-sm font-bold text-white hover:bg-[#2C5F34] disabled:opacity-40">
            <Check size={16} aria-hidden /> {laeuft ? "Speichert …" : bearbeiteId ? "Änderungen speichern" : "Rezept speichern"}
          </button>
        )}
      </div>
    </main>
  );
}