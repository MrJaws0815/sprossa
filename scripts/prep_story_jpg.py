"""Story-PNG-Master (2160x3840) -> Instagram-Story-JPEG (1080x1920, sRGB, progressiv).

Aufruf: python3 scripts/prep_story_jpg.py            (alle Stories)
        python3 scripts/prep_story_jpg.py S01 S02    (nur diese)
Schreibt <story>/jpg/<name>.jpg neben <story>/png/.
"""
import glob
import os
import sys

from PIL import Image

SIZE = (1080, 1920)
BASE = "/home/mrjaws/monatsmenue/dist/social/stories"


def convert(png_path: str) -> str:
    story_dir = os.path.dirname(os.path.dirname(png_path))  # .../S01
    out_dir = os.path.join(story_dir, "jpg")
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, os.path.splitext(os.path.basename(png_path))[0] + ".jpg")
    with Image.open(png_path) as im:
        im = im.convert("RGB")
        if im.size != SIZE:
            im = im.resize(SIZE, Image.Resampling.LANCZOS)
        im.save(out, "JPEG", quality=92, optimize=True, progressive=True, subsampling=1)
    return out


def main() -> int:
    only = [a.upper() for a in sys.argv[1:]]
    files = sorted(glob.glob(os.path.join(BASE, "S*", "png", "*.png")))
    if only:
        files = [f for f in files if os.path.basename(os.path.dirname(os.path.dirname(f))).upper() in only]
    total = 0
    for png in files:
        jpg = convert(png)
        total += 1
        with Image.open(jpg) as im:
            size = "x".join(str(x) for x in im.size)
        print(f"  {os.path.relpath(jpg, BASE):34s} {size:9s} {os.path.getsize(jpg) // 1024}KB")
    print(f"\n{total} Story-JPEG geschrieben")
    return 0


if __name__ == "__main__":
    sys.exit(main())
