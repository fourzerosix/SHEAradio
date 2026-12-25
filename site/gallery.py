#!/usr/bin/env python3
"""Turn assets/shea into web-sized cards for the Rolodex on the site. Usage: gallery.py OUT

site/photos.json says which photos share a card, what it says and which tab it is under. A photo that is not in there gets a
card of its own at the end, so adding one is as easy as putting it in assets/shea. The originals are only read, never changed,
and the copies carry no camera data and no location. Needs Pillow; clips are made smaller when ffmpeg is there.
"""
import json
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent.parent
SRC, PHOTO, CLIP = ROOT / "assets" / "shea", {".jpg", ".jpeg", ".png", ".gif", ".webp"}, {".mp4", ".mov", ".webm"}
MONTHS = "January February March April May June July August September October November December".split()


def when(p):
    """Month and year, for files a camera named by date."""
    m = re.match(r"(?:IMG_)?(20\d\d)(\d\d)\d\d_\d{6}", p.name)
    return f"{MONTHS[int(m[2]) - 1]} {m[1]}" if m and 1 <= int(m[2]) <= 12 else ""


def photo(p, out, name):
    im = Image.open(p)
    if getattr(im, "n_frames", 1) > 1:                                      # a moving one stays moving
        frames, times = [], []
        for i in range(im.n_frames):
            im.seek(i)
            f = im.convert("RGB")
            f.thumbnail((900, 900), Image.LANCZOS)
            frames.append(f)
            times.append(max(im.info.get("duration", 100), 60))
        frames[0].save(out / f"{name}.webp", save_all=True, append_images=frames[1:], duration=times, loop=0, quality=80)
        return {"s": f"{name}.webp", "l": f"{name}.webp", "w": frames[0].width, "h": frames[0].height}
    im = ImageOps.exif_transpose(im).convert("RGB")
    big = im.copy()
    big.thumbnail((1800, 1800), Image.LANCZOS)
    big.save(out / f"{name}-l.webp", quality=80)
    big.thumbnail((900, 900), Image.LANCZOS)
    big.save(out / f"{name}.webp", quality=80)
    return {"s": f"{name}.webp", "l": f"{name}-l.webp", "w": big.width, "h": big.height}


def clip(p, out, name):
    ok = False
    if shutil.which("ffmpeg"):
        ok = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(p), "-map_metadata", "-1", "-vf", "scale=-2:min(720\\,ih)", "-c:v", "libx264", "-crf", "25",
                             "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", str(out / f"{name}.mp4")]).returncode == 0
    if not ok:
        shutil.copyfile(p, out / f"{name}.mp4")
    return {"v": f"{name}.mp4", "w": 1280, "h": 720}


def main():
    out = Path(sys.argv[1]) / "assets" / "cards"
    out.mkdir(parents=True, exist_ok=True)
    book = json.loads((ROOT / "site" / "photos.json").read_text(encoding="utf-8"))
    have = {p.name: p for p in sorted(SRC.iterdir()) if p.suffix.lower() in PHOTO | CLIP}
    cards, used = [], set(book["hide"])
    for c in book["cards"]:
        files = [f for f in c["files"] if f in have and f not in used]
        used.update(files)
        if missing := [f for f in c["files"] if f not in have]:
            print("not in assets/shea:", ", ".join(missing), file=sys.stderr)
        if files:
            cards.append([c["tab"], c["caption"], files])
    cards += [["New", "", [f]] for f in have if f not in used]

    names = {f: f"{i:03d}" for i, f in enumerate(f for c in cards for f in c[2])}

    def one(f):
        try:
            return f, (clip if have[f].suffix.lower() in CLIP else photo)(have[f], out, names[f])
        except (OSError, ValueError) as e:                                   # one bad file does not stop the site
            print(f"skipped {f}: {e}", file=sys.stderr)
            return f, None
    with ThreadPoolExecutor(4) as ex:
        made = dict(ex.map(one, names))
    deck = [{"tab": t, "text": cap, "date": next((when(have[f]) for f in files if when(have[f])), ""), "prints": [made[f] for f in files if made[f]]} for t, cap, files in cards]
    deck = [c for c in deck if c["prints"]]
    (Path(sys.argv[1]) / "cards.js").write_text("const CARDS = " + json.dumps(deck, separators=(",", ":")) + ";\n", encoding="utf-8")
    print(f"{len(deck)} cards, {sum(len(c['prints']) for c in deck)} prints, {sum(p.stat().st_size for p in out.iterdir()) / 1e6:.0f} MB")


main()
