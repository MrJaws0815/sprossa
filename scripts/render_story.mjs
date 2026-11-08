// Rendert ein Story-HTML (post.html) seitenweise zu PNG (1080x1920 @2x) und
// prüft Layout: Überlauf, 40-px-Rand, reservierte Link-Sticker-Zone (unten
// 260 px), Mindestschriftgröße 40 px, Schriften geladen, Netzwerkfehler.
//
// Aufruf: node scripts/render_story.mjs <ordner>
// Erwartet <ordner>/post.html, schreibt <ordner>/png/<data-name>.png.
import { chromium } from "playwright-core";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const W = 1080;
const H = 1920;
const STICKER_ZONE = 260;
const MIN_FONT = 40;

function findChromium() {
  const cache = path.join(os.homedir(), ".cache", "ms-playwright");
  for (const d of fs.readdirSync(cache).filter((x) => x.startsWith("chromium-")).sort().reverse()) {
    const p = path.join(cache, d, "chrome-linux", "chrome");
    if (fs.existsSync(p)) return p;
  }
  throw new Error("kein Chromium gefunden");
}

const dir = process.argv[2];
if (!dir) throw new Error("Aufruf: node scripts/render_story.mjs <ordner>");
const DIR = path.resolve(dir);
const HTML = path.join(DIR, "post.html");
const OUT = path.join(DIR, "png");
fs.mkdirSync(OUT, { recursive: true });

const browser = await chromium.launch({
  headless: true,
  executablePath: findChromium(),
  args: ["--no-sandbox"],
});
const page = await browser.newPage({
  viewport: { width: W, height: H },
  deviceScaleFactor: 2,
});

const failed = [];
page.on("requestfailed", (r) => failed.push(`${r.url()} -> ${r.failure()?.errorText}`));
page.on("response", (r) => {
  if (r.status() >= 400) failed.push(`${r.status()} ${r.url()}`);
});

await page.goto("file://" + HTML, { waitUntil: "load" });
await page.evaluate(() => document.fonts.ready);
await page.waitForTimeout(400);

const fonts = await page.evaluate(() => {
  const probe = (font) => {
    const el = document.createElement("span");
    el.style.cssText = `position:absolute;visibility:hidden;font:${font};white-space:nowrap`;
    el.textContent = "Alle hungrig. Keine Antwort. 18 Uhr";
    document.body.appendChild(el);
    const w = el.getBoundingClientRect().width;
    el.remove();
    return Math.round(w * 100) / 100;
  };
  return {
    fraunces400: probe("400 100px Fraunces"),
    fraunces700: probe("700 100px Fraunces"),
    nunito600: probe("600 40px Nunito"),
    nunito800: probe("800 40px Nunito"),
    loaded: [...document.fonts].filter((f) => f.status === "loaded").length,
  };
});

const check = await page.evaluate(
  ({ stickerZone, minFont }) => {
    const out = [];
    document.querySelectorAll("section.slide").forEach((slide, i) => {
      const overV = slide.scrollHeight > slide.clientHeight + 1;
      const bad = [];
      const small = [];
      const stickerHits = [];
      const zoneTop = slide.clientHeight - stickerZone;
      const sr = slide.getBoundingClientRect();

      slide
        .querySelectorAll("h1,h2,h3,p,li,div,span,td,th")
        .forEach((el) => {
          if (el.children.length) return; // nur Blattknoten
          const txt = (el.textContent || "").trim();
          if (!txt) return;
          const cs = getComputedStyle(el);
          if (cs.visibility === "hidden" || cs.display === "none") return;
          const r = el.getBoundingClientRect();
          if (r.width === 0 || r.height === 0) return;

          if (r.right > sr.right - 40 || r.left < sr.left + 40) {
            bad.push(`${el.className || el.tagName} rand-x=${Math.round(r.left - sr.left)}..${Math.round(r.right - sr.left)}`);
          }
          if (r.bottom > sr.bottom - 8) {
            bad.push(`${el.className || el.tagName} ueber-rand-unten`);
          }
          const fs = parseFloat(cs.fontSize);
          if (fs < minFont) small.push(`${el.className || el.tagName} ${Math.round(fs)}px "${txt.slice(0, 22)}"`);
          if (r.bottom > sr.top + zoneTop) {
            stickerHits.push(`${el.className || el.tagName} bottom=${Math.round(r.bottom - sr.top)} "${txt.slice(0, 18)}"`);
          }
        });

      out.push({
        slide: i + 1,
        w: slide.clientWidth,
        h: slide.clientHeight,
        overV,
        bad,
        small,
        stickerHits,
      });
    });
    return out;
  },
  { stickerZone: STICKER_ZONE, minFont: MIN_FONT }
);

const slides = await page.$$("section.slide");
let problems = 0;
for (let i = 0; i < slides.length; i++) {
  const name = (await slides[i].getAttribute("data-name")) || String(i + 1).padStart(2, "0");
  const file = path.join(OUT, `${name}.png`);
  await slides[i].screenshot({ path: file });
  const b = await slides[i].boundingBox();
  const m = check[i];
  const issues = [];
  if (m.w !== W || m.h !== H) issues.push(`FALSCHE-GROESSE ${m.w}x${m.h}`);
  if (m.overV) issues.push("UEBERLAUF-V");
  if (m.bad.length) issues.push(`RAND: ${m.bad.join("; ")}`);
  if (m.small.length) issues.push(`ZU-KLEIN: ${m.small.join("; ")}`);
  if (m.stickerHits.length) issues.push(`STICKER-ZONE: ${m.stickerHits.join("; ")}`);
  if (issues.length) problems++;
  console.log(
    `  ${path.basename(file)} ${Math.round(b.width)}x${Math.round(b.height)} ` +
      `${(fs.statSync(file).size / 1024).toFixed(0)}KB ` +
      (issues.length ? `PROBLEME ${issues.join(" | ")}` : "ok")
  );
}

if (fonts.fraunces400 === fonts.fraunces700) {
  console.log("  ! Fraunces 400 und 700 messen gleich breit - Schrift evtl. nicht geladen");
  problems++;
}
if (failed.length) {
  console.log("  ! Netzwerkfehler:", failed);
  problems++;
}

console.log(`\nFERTIG ${slides.length} Screens, ${problems} mit Problemen`);
await browser.close();
process.exit(problems ? 1 : 0);
