#!/usr/bin/env python3
"""Make the README banner, the social card, the icon, and site/world.js (land dots and starter stations for the web radio)."""
import base64
import json
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
IMG = ROOT / "assets" / "images"
F = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono"


def banner(w, h, name, big, x):
    im = Image.open(ROOT / "assets/shea/shea-02-couch-portrait.jpg").convert("RGB")
    k = w / im.width
    im = im.resize((w, round(im.height * k)), Image.LANCZOS)
    top = round((im.height - h) * 0.72)
    a = np.asarray(im.crop((0, top, w, top + h)), np.float32)
    shade = np.clip(1.15 - np.arange(w) / (w * 0.56), 0, 1)[None, :, None]
    a = a * (1 - 0.86 * shade) + np.array((9, 12, 19)) * 0.86 * shade
    a = a * np.array((0.93, 0.98, 1.06))
    rng = np.random.default_rng(11)                               # a quiet spectrum along the bottom
    v = np.convolve(rng.random(w // 9 + 8), np.ones(7) / 7, "valid")
    for i in range(min(len(v), w // 9)):
        t = int(h - (v[i] ** 2) * h * 0.34)
        c = np.array((126, 200, 255)) * max(0.62 - 1.25 * i / (w // 9), 0)
        a[t:, i * 9:i * 9 + 6] += c * 0.55
    im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    b, r = ImageFont.truetype(F + "-Bold.ttf", big), ImageFont.truetype(F + ".ttf", big * 3 // 13)
    y = h * 0.30
    d.text((x, y), "SHEA", font=b, fill=(255, 255, 255))
    d.text((x + d.textlength("SHEA", b), y), "radio", font=b, fill=(255, 176, 92))
    d.text((x + 4, y + big * 1.28), "all the world, on one dial", font=r, fill=(150, 210, 255))
    im.save(IMG / name, quality=92)


def icon():
    im = Image.open(ROOT / "assets/shea/shea-05-blue-eyes.jpg").convert("RGB").crop((330, 0, 1170, 840)).resize((512, 512), Image.LANCZOS)
    m = Image.new("L", (1024, 1024))
    ImageDraw.Draw(m).ellipse((8, 8, 1016, 1016), fill=255)
    im.putalpha(m.resize((512, 512), Image.LANCZOS))
    ring = ImageDraw.Draw(im)
    ring.ellipse((5, 5, 506, 506), outline=(255, 176, 92, 255), width=10)
    im.save(IMG / "shearadio-icon.png")


def world_js():
    from shearadio.catalog import Catalog
    from shearadio.geo import CITY, World
    w = World()
    g = w.grid.reshape(180, 10, 360, 10).swapaxes(1, 2).reshape(180, 360, 100)
    land = base64.b64encode(np.packbits((g > 0).mean(2) > 0.4).tobytes()).decode()
    with tempfile.TemporaryDirectory() as t:
        c = Catalog(w, t + "/s.db")
        seen, out = {}, []
        for s in c.stations:
            k = (s.city, s.cc)
            if s.placed <= CITY and s.city and s.url.startswith("https://") and not s.url.split("?")[0].endswith((".m3u8", ".pls", ".m3u")) and seen.get(k, 0) < 3:
                seen[k] = seen.get(k, 0) + 1
                out.append([s.name[:60], s.url, round(s.lat, 2), round(s.lon, 2), f"{s.city}, {w.countries.get(s.cc, s.cc)}", s.tags[:60]])
        c.db.close()
    (ROOT / "site" / "world.js").write_text(f"const LAND={json.dumps(land)};\nconst STARTER={json.dumps(out, ensure_ascii=False, separators=(',', ':'))};\n", encoding="utf-8")
    print(len(out), "stations for the web radio")


banner(1600, 620, "shearadio-banner.jpg", 118, 84)
banner(1280, 640, "social-card.jpg", 100, 64)
icon()
world_js()
