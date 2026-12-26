#!/usr/bin/env node
/**
 * REZ-019: End-to-End-Test für „Eigene Rezepte" (F2) im echten Browser.
 *
 * Läuft gegen die Testinstanz und prüft den kompletten Weg, den ein Nutzer geht:
 * anlegen (mit Zutat aus dem Katalog und neuer Zutat) → Detailseite (Badge,
 * Schritte, Bild) → bearbeiten → löschen.
 *
 * Aufruf:  node scripts/e2e_f2.mjs [http://192.168.178.188:3100]
 * Login:   MM_E2E_EMAIL / MM_E2E_PASSWORD (Default: Demo-Konto der Testinstanz)
 */
import { chromium } from "playwright-core";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

function findChromium() {
  const cache = path.join(os.homedir(), ".cache", "ms-playwright");
  for (const d of fs.readdirSync(cache).filter((x) => x.startsWith("chromium-")).sort().reverse()) {
    const p = path.join(cache, d, "chrome-linux", "chrome");
    if (fs.existsSync(p)) return p;
  }
  throw new Error("kein Chromium gefunden");
}

const BASE = process.argv[2] || "http://192.168.178.188:3100";
const EMAIL = process.env.MM_E2E_EMAIL || "demo@sprossa.de";
const PASS = process.env.MM_E2E_PASSWORD || "demo1234";
const TITEL = `E2E Rezept ${Date.now().toString().slice(-6)}`;
// Einmalig pro Lauf, sonst liegt die Zutat vom letzten Test schon im Katalog.
const NEUE_ZUTAT = `E2E Zauberpulver ${Date.now().toString().slice(-6)}`;

const ok = [];
const fail = [];
function pruefe(name, bedingung, detail = "") {
  (bedingung ? ok : fail).push(name);
  console.log(`  ${bedingung ? "OK  " : "FAIL"} ${name}${bedingung || !detail ? "" : `  [${detail}]`}`);
}

const browser = await chromium.launch({ headless: true, executablePath: findChromium(), args: ["--no-sandbox"] });
const page = await browser.newPage({ viewport: { width: 420, height: 900 }, deviceScaleFactor: 2 });
const konsole = [];
page.on("console", (m) => { if (m.type() === "error") konsole.push(m.text()); });
page.on("pageerror", (e) => konsole.push(String(e)));
page.on("dialog", (d) => d.accept());

try {
  // ── Login
  await page.goto(`${BASE}/login`, { waitUntil: "domcontentloaded" });
  // Erst hydratisieren lassen: ein fill() vor der Hydration wird von React
  // wieder verworfen (das Formular schickte dann leere Felder -> 422).
  await page.waitForTimeout(2000);
  const mailFeld = page.locator('input[type="email"]').first();
  const pwFeld = page.locator('input[type="password"]').first();
  for (let versuch = 0; versuch < 3; versuch++) {
    await mailFeld.fill(EMAIL);
    await pwFeld.fill(PASS);
    await page.waitForTimeout(200);
    if ((await mailFeld.inputValue()) === EMAIL && (await pwFeld.inputValue()) === PASS) break;
  }
  pruefe("Login-Felder gefüllt",
    (await mailFeld.inputValue()) === EMAIL && (await pwFeld.inputValue()) === PASS);
  await page.click('button[type="submit"]');
  await page.waitForURL(/\/dashboard/, { timeout: 20000 });
  pruefe("Login", true);

  // ── REZ-020: leeres Rezept kommt nicht durch
  await page.goto(`${BASE}/dashboard/recipes/new`, { waitUntil: "domcontentloaded" });
  await page.waitForTimeout(2000);
  await page.getByRole("button", { name: /^Weiter/ }).click();
  await page.getByLabel(/Name des Gerichts/i).fill("E2E Leer 000000");
  await page.getByRole("button", { name: /^Weiter/ }).click();
  await page.getByRole("button", { name: /^Weiter/ }).click();
  pruefe("REZ-020: Schritt 3 meldet fehlende Zutat",
    (await page.locator('button[title*="Mindestens eine Zutat"]').count()) > 0);
  pruefe("REZ-020: kein Speichern ohne Zutaten",
    !page.url().includes("/dashboard/recipes/") || page.url().endsWith("/new"));

  // ── Wizard öffnen
  await page.goto(`${BASE}/dashboard/recipes`, { waitUntil: "domcontentloaded" });
  await page.getByRole("link", { name: /Eigenes Rezept/i }).first().click();
  await page.waitForURL(/\/dashboard\/recipes\/new/, { timeout: 15000 });
  pruefe("Wizard erreichbar", await page.getByRole("heading", { name: /Eigenes Rezept anlegen/i }).isVisible());

  // Schritt 1: Foto überspringen
  await page.getByRole("button", { name: /^Weiter/ }).click();

  // Schritt 2: Eckdaten
  await page.getByLabel(/Name des Gerichts/i).fill(TITEL);
  await page.getByLabel(/^Portionen/i).fill("4");
  // REZ-004: negative Zeit muss inline abgelehnt werden
  await page.getByLabel(/Vorbereitung/i).fill("-5");
  await page.getByRole("button", { name: /^Weiter/ }).click();
  pruefe("REZ-004: negative Zeit blockiert Weiter",
    await page.getByRole("alert").filter({ hasText: /0 bis 1440/ }).isVisible().catch(() => false));
  await page.getByLabel(/Vorbereitung/i).fill("10");
  await page.getByLabel(/Kochen/i).fill("20");
  // REZ-014: Tags kommen als Chips aus dem Vokabular
  await page.locator('button[aria-pressed="false"]', { hasText: "Winter" }).first().click();
  pruefe("REZ-014: Tag-Chip gewählt",
    (await page.locator('button[aria-pressed="true"]', { hasText: "Winter" }).count()) > 0);
  await page.getByRole("button", { name: /^Weiter/ }).click();

  // Schritt 3: Zutaten (Katalogtreffer + neue Zutat)
  const zutatInput = page.locator('input[role="combobox"]').first();
  await zutatInput.fill("kartoffeln");
  await page.waitForTimeout(600);
  const ersterVorschlag = page.getByRole("option").first();
  const vorschlagText = (await ersterVorschlag.innerText()).trim();
  pruefe("REZ-011: „kartoffeln\" → Kartoffeln ist erster Vorschlag", /^kartoffeln$/i.test(vorschlagText), vorschlagText);
  await ersterVorschlag.click();
  await page.getByLabel("Menge").first().fill("-3");
  await page.getByRole("button", { name: /^Weiter/ }).click();
  pruefe("REZ-024: negative Menge wird benannt",
    await page.getByRole("alert").filter({ hasText: /größer als 0/i }).isVisible().catch(() => false));
  await page.getByLabel("Menge").first().fill("800");
  await page.getByLabel(/Notiz zu/).first().fill("für die Einlage");
  // zweite Zeile: neue Zutat
  await page.getByRole("button", { name: /Zutat hinzufügen/i }).click();
  const zweiterInput = page.locator('input[role="combobox"]').nth(1);
  await zweiterInput.fill(NEUE_ZUTAT);
  await page.waitForTimeout(600);
  await page.getByRole("button", { name: /neu anlegen/i }).click();
  await page.getByRole("button", { name: /^Anlegen$/ }).click();
  await page.waitForTimeout(1500);
  const zweiterWert = await zweiterInput.inputValue();
  const zeilenFehler = await page.locator('[role="alert"]').filter({ hasText: /Zutat/i }).count();
  pruefe("REZ-001: neue Zutat angelegt und übernommen",
    zweiterWert === NEUE_ZUTAT && zeilenFehler === 0, `Feld: ${zweiterWert}, Fehler: ${zeilenFehler}`);
  await page.getByLabel("Menge").nth(1).fill("1");

  // REZ-015: Zutatenliste als Text einfügen
  await page.getByRole("button", { name: /Zutatenliste einfügen/i }).click();
  await page.getByLabel("Zutatenliste als Text").fill("2 EL Olivenöl\n1 Prise Salz");
  await page.getByRole("button", { name: /^Übernehmen$/ }).click();
  await page.waitForTimeout(500);
  const zeilenAnzahl = await page.locator('input[role="combobox"]').count();
  pruefe("REZ-015: zwei Zeilen aus Text übernommen", zeilenAnzahl === 4, `${zeilenAnzahl} Zeilen`);
  pruefe("REZ-015: Menge und Einheit erkannt",
    (await page.getByLabel("Menge").nth(2).inputValue()) === "2" &&
    (await page.getByLabel("Menge").nth(3).inputValue()) === "1");
  await page.getByRole("button", { name: /^Weiter/ }).click();

  // Schritt 4: Zubereitung (REZ-002: eine Zeile = ein Schritt)
  await page.getByLabel(/Schritte/i).fill("Kartoffeln schälen.\nWürfel schneiden.\nAlles 20 Minuten köcheln.");
  pruefe("REZ-002: drei Schritte erkannt",
    await page.getByText(/3 Schritte erkannt/i).isVisible().catch(() => false));
  await page.getByRole("button", { name: /Rezept speichern/i }).click();

  // ── Detailseite
  await page.waitForURL(/\/dashboard\/recipes\/[0-9a-f-]{36}/, { timeout: 20000 });
  await page.waitForTimeout(1200);
  const rid = page.url().split("/").pop();
  pruefe("Rezept gespeichert", Boolean(rid));
  pruefe("REZ-013: Badge „Eigenes Rezept\"", await page.getByText("Eigenes Rezept", { exact: true }).first().isVisible());
  const schrittZahl = await page.locator("ol li, [data-step]").count();
  pruefe("REZ-002: Schritte auf der Detailseite", schrittZahl >= 3, `gefunden: ${schrittZahl}`);
  pruefe("REZ-003: Bearbeiten-Knopf vorhanden", await page.getByRole("link", { name: /Bearbeiten/i }).isVisible());

  // REZ-018: Schritte liegen strukturiert vor, Timer serverseitig erkannt
  const detail = await page.evaluate(async (id) => {
    const r = await fetch(`/api/v1/recipes/${id}`, { credentials: "include" });
    return r.ok ? r.json() : null;
  }, rid);
  pruefe("REZ-018: steps[] vorhanden", (detail?.steps || []).length === 3,
    `${(detail?.steps || []).length} Schritte`);
  pruefe("REZ-014: Tag winter gespeichert", (detail?.tags || []).includes("winter"),
    JSON.stringify(detail?.tags));
  pruefe("REZ-018: Timer aus dem Text erkannt",
    (detail?.steps || []).some((s) => s.timer_minutes === 20),
    JSON.stringify((detail?.steps || []).map((s) => s.timer_minutes)));
  // REZ-022: Notiz steht auf der Detailseite
  pruefe("REZ-022: Zutaten-Notiz sichtbar",
    await page.getByText(/für die Einlage/).first().isVisible().catch(() => false));

  // ── Bearbeiten
  await page.getByRole("link", { name: /Bearbeiten/i }).click();
  await page.waitForURL(/\/dashboard\/recipes\/new\?id=/, { timeout: 15000 });
  await page.waitForTimeout(1500);
  const titelFeld = page.getByLabel(/Name des Gerichts/i);
  pruefe("REZ-003: Bearbeiten startet bei den Eckdaten", await titelFeld.isVisible().catch(() => false));
  pruefe("REZ-003: Formular vorausgefüllt", (await titelFeld.inputValue()) === TITEL, await titelFeld.inputValue());
  await titelFeld.fill(`${TITEL} neu`);
  await page.getByRole("button", { name: /^Weiter/ }).click();
  await page.getByRole("button", { name: /^Weiter/ }).click();
  await page.getByRole("button", { name: /Änderungen speichern/i }).click();
  await page.waitForURL(/\/dashboard\/recipes\/[0-9a-f-]{36}/, { timeout: 20000 });
  await page.waitForTimeout(1200);
  pruefe("REZ-003: Änderung gespeichert",
    await page.getByRole("heading", { name: `${TITEL} neu` }).isVisible().catch(() => false));

  // ── Löschen
  await page.getByRole("button", { name: /^Löschen$/ }).click();
  // REZ-027: Rueckfrage im App-Design statt window.confirm
  pruefe("REZ-027: Löschdialog im App-Design",
    await page.getByRole("dialog").isVisible().catch(() => false));
  await page.getByRole("button", { name: /Endgültig löschen/i }).click();
  await page.waitForURL(/\/dashboard\/recipes$/, { timeout: 20000 });
  pruefe("REZ-003: Löschen führt zur Liste", true);
  await page.goto(`${BASE}/dashboard/recipes/${rid}`, { waitUntil: "domcontentloaded" });
  const status = await page.evaluate(async () => {
    const r = await fetch(`/api/v1/recipes/${location.pathname.split("/").pop()}`, { credentials: "include" });
    return r.status;
  });
  pruefe("REZ-003: gelöschtes Rezept ist weg (404)", status === 404, `Status ${status}`);

  // Erwartete Rauschmeldungen im Dev-Betrieb: 401 von /auth/me vor dem Login
  // und der HMR-WebSocket, den der nginx-Testproxy nicht weiterleitet.
  const relevante = konsole.filter(
    (t) =>
      !/status of 401/.test(t) &&
      // Der 404 am Ende ist gewollt: das gelöschte Rezept wird bewusst aufgerufen.
      !/status of 404/.test(t) &&
      !/webpack-hmr/.test(t) &&
      !/Download the React DevTools/.test(t),
  );
  // REZ-025: Der Testlauf raeumt hinter sich auf — Rezept ist geloescht, die
  // angelegte Zutat wird ebenfalls entfernt.
  const zutatWeg = await page.evaluate(async (name) => {
    const liste = await (await fetch("/api/v1/ingredients", { credentials: "include" })).json();
    const treffer = (liste || []).find((z) => z.name === name);
    if (!treffer) return "nicht gefunden";
    const r = await fetch(`/api/v1/ingredients/${treffer.id}`, { method: "DELETE", credentials: "include" });
    return r.status === 204 ? "geloescht" : `HTTP ${r.status}`;
  }, NEUE_ZUTAT);
  pruefe("REZ-025: angelegte Zutat wieder entfernt", zutatWeg === "geloescht", zutatWeg);

  pruefe("keine Console-Fehler", relevante.length === 0, relevante.slice(0, 2).join(" | "));
} catch (e) {
  fail.push(`Abbruch: ${e.message}`);
  console.log(`  FAIL Abbruch: ${e.message}`);
  await page.screenshot({ path: "/tmp/e2e_f2_fehler.png", fullPage: true }).catch(() => {});
} finally {
  await browser.close();
}

console.log(`\n=== ${ok.length} OK, ${fail.length} FAIL`);
if (fail.length) { console.log("Fehlgeschlagen:\n - " + fail.join("\n - ")); process.exit(1); }