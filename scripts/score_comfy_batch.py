#!/usr/bin/env python3
"""Waehlt aus den zwei ComfyUI-Varianten je Rezept die bessere aus.

Ein Vision-Call pro Rezept mit beiden Bildern nebeneinander - nicht ein Call
pro Bild. Ergebnis wird in scores.json ergaenzt (Format, das
apply_generated_images.py erwartet: {"best": pfad, "note": 1-5}).

    python3 scripts/score_comfy_batch.py
"""
import base64
import io
import json
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

OUT = Path("/home/mrjaws/monatsmenue/tmp/comfy_batch")
SCORES = OUT / "scores.json"
RESULTS = OUT / "results.json"

KEY = [l.split("=", 1)[1].strip().strip('"').strip("'")
       for l in Path("/home/mrjaws/.hermes/profiles/sprossa-pm/.env").read_text().splitlines()
       if l.startswith("OPENROUTER_API_KEY=")][0]

PROMPT = """Zwei KI-generierte Fotos desselben Gerichts: Bild A und Bild B.

Gericht: {titel}
Zutaten: {zutaten}

Bewerte, welches Bild das Gericht besser zeigt. Achte auf:
- Erkennbarkeit des Gerichts (nicht generisch, nicht falsche Speise)
- Appetitlichkeit und Natuerlichkeit (kein Plastik-Look, keine Artefakte)
- Eignung als Rezeptbild in einer App

Antworte NUR als JSON:
{{"wahl":"A" oder "B","note":1-5,"grund":"max 10 Woerter"}}
note 1 = sehr gut, 3 = brauchbar, 4-5 = unbrauchbar.
"""


def als_data_url(pfad: Path, max_kante: int = 640) -> str:
    img = Image.open(pfad).convert("RGB")
    img.thumbnail((max_kante, max_kante))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=82)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def bewerte(item: tuple[str, dict]) -> tuple[str, dict | None]:
    rid, rec = item
    files = rec.get("files") or []
    files = [f for f in files if Path(f).exists()]
    if len(files) < 2:
        return rid, None
    inhalt = [{"type": "text", "text": PROMPT.format(
        titel=rec.get("title", ""), zutaten=", ".join((rec.get("prompt") or "").split(",")[1:4]))}]
    for f in files[:2]:
        inhalt.append({"type": "image_url", "image_url": {"url": als_data_url(Path(f))}})

    body = {"model": "google/gemini-2.5-flash",
            "messages": [{"role": "user", "content": inhalt}],
            "max_tokens": 120, "temperature": 0.1}
    req = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions",
                                 data=json.dumps(body).encode(),
                                 headers={"Authorization": f"Bearer {KEY}",
                                          "Content-Type": "application/json"})
    try:
        txt = json.load(urllib.request.urlopen(req, timeout=180))["choices"][0]["message"]["content"]
    except Exception as e:  # noqa: BLE001
        print(f"  [warn] {rec.get('title','')[:30]}: {type(e).__name__}", flush=True)
        return rid, None
    m = re.search(r"\{.*\}", txt, re.S)
    if not m:
        return rid, None
    try:
        d = json.loads(m.group(0))
    except json.JSONDecodeError:
        return rid, None
    idx = 0 if str(d.get("wahl", "A")).upper().startswith("A") else 1
    return rid, {"best": files[idx], "note": int(d.get("note") or 3),
                 "grund": d.get("grund", "")}


def main() -> int:
    results = json.loads(RESULTS.read_text())
    scores = json.loads(SCORES.read_text()) if SCORES.exists() else {}
    offen = [(rid, r) for rid, r in results.items() if rid not in scores]
    print(f"{len(results)} Rezepte, {len(scores)} bewertet, {len(offen)} offen", flush=True)

    with ThreadPoolExecutor(max_workers=4) as pool:
        for rid, sc in pool.map(bewerte, offen):
            if sc:
                scores[rid] = sc
            if len(scores) % 25 == 0:
                SCORES.write_text(json.dumps(scores, ensure_ascii=False, indent=2), encoding="utf-8")
                print(f"  {len(scores)} bewertet", flush=True)

    SCORES.write_text(json.dumps(scores, ensure_ascii=False, indent=2), encoding="utf-8")
    from collections import Counter
    print("Noten:", dict(Counter(v.get("note") for v in scores.values())))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
