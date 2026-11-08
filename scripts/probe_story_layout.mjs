// Diagnose: vertikale Verteilung pro Story-Screen (nur zum Prüfen der Balance).
// Aufruf: node scripts/probe_story_layout.mjs dist/social/stories/S01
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

const DIR = path.resolve(process.argv[2]);
const browser = await chromium.launch({ headless: true, executablePath: findChromium(), args: ["--no-sandbox"] });
const page = await browser.newPage({ viewport: { width: 1080, height: 1920 } });
await page.goto("file://" + path.join(DIR, "post.html"), { waitUntil: "load" });
await page.evaluate(() => document.fonts.ready);
await page.waitForTimeout(300);

const map = await page.evaluate(() => {
  const out = [];
  document.querySelectorAll("section.slide").forEach((s) => {
    const sr = s.getBoundingClientRect();
    const rows = [];
    s.querySelectorAll(".body > *, .foot, .brandbar").forEach((el) => {
      const r = el.getBoundingClientRect();
      rows.push({
        el: (el.className || el.tagName).toString().slice(0, 14),
        top: Math.round(r.top - sr.top),
        h: Math.round(r.height),
        gapAfter: 0,
      });
    });
    rows.sort((a, b) => a.top - b.top);
    for (let i = 0; i < rows.length - 1; i++) rows[i].gapAfter = rows[i + 1].top - (rows[i].top + rows[i].h);
    const last = rows[rows.length - 1];
    out.push({
      name: s.dataset.name,
      contentEnd: last ? last.top + last.h : 0,
      freeBeforeSticker: 1920 - 260 - (last ? last.top + last.h : 0),
      rows,
    });
  });
  return out;
});

for (const s of map) {
  console.log(`\n${s.name}  Inhalt endet bei ${s.contentEnd}px  (frei bis Sticker-Zone: ${s.freeBeforeSticker}px)`);
  for (const r of s.rows) console.log(`   ${String(r.top).padStart(5)} +${String(r.h).padStart(4)}  ${r.el.padEnd(14)} Abstand danach ${r.gapAfter}`);
}
await browser.close();
