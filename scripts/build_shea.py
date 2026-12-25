#!/usr/bin/env python3
"""Shrink the photos in assets/shea into shearadio/data (the Shea stage and the wallpaper), so the program can show them without an image library."""
import gzip
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageEnhance

ROOT = Path(__file__).resolve().parent.parent
# file, crop (left, top, right, bottom as fractions), sharpen
PICS = [("shea-05-blue-eyes", (0, 0, 1, .72)), ("shea-04-running", (.12, .40, .95, .95)), ("shea-07-snow", (.12, .08, .92, 1)),
        ("shea-06-recliner", (0, 0, 1, 1)), ("shea-01-profile", (0, 0, 1, .92)), ("shea-02-couch-portrait", (.20, .12, .95, .95)),
        ("shea-03-dandelions", (.12, .15, .88, 1))]
W = 400


def main():
    blob, meta = b"", []
    (ROOT / "shearadio" / "data" / "shea").mkdir(exist_ok=True)
    for i, (name, (a, b, c, d)) in enumerate(PICS):
        im = Image.open(ROOT / "assets" / "shea" / f"{name}.jpg").convert("RGB")
        im = im.crop((int(a * im.width), int(b * im.height), int(c * im.width), int(d * im.height)))
        big = im.resize((min(1280, im.width), round(min(1280, im.width) * im.height / im.width)), Image.LANCZOS)
        ImageEnhance.Contrast(ImageEnhance.Sharpness(big).enhance(1.25)).enhance(1.04).save(ROOT / "shearadio" / "data" / "shea" / f"{i}.jpg", quality=84)
        im = im.resize((W, round(W * im.height / im.width)), Image.LANCZOS)
        im = ImageEnhance.Contrast(ImageEnhance.Sharpness(im).enhance(1.5)).enhance(1.06)
        x = np.asarray(im, np.uint8) & 0xF8
        meta.append([name, im.width, im.height])
        blob += np.diff(x.astype(np.int16), axis=1, prepend=0).astype(np.uint8).tobytes()   # differences pack smaller
    head = json.dumps(meta).encode()
    out = ROOT / "shearadio" / "data" / "shea.bin.gz"
    with open(out, "wb") as f, gzip.GzipFile("", "wb", 9, f, mtime=0) as g:
        g.write(len(head).to_bytes(4, "big") + head + blob)
    print(out.name, out.stat().st_size)
    wall = ROOT / "shearadio" / "data" / "wall"
    wall.mkdir(exist_ok=True)
    im = Image.open(ROOT / "assets" / "shea" / "PicsArt_05-10-07.13.13.png").convert("RGB")
    im.resize((1920, round(1920 * im.height / im.width)), Image.LANCZOS).save(wall / "ocean.jpg", quality=88, optimize=True)
    im = im.resize((320, round(320 * im.height / im.width)), Image.LANCZOS)
    x = np.diff((np.asarray(im, np.uint8) & 0xFC).astype(np.int16), axis=1, prepend=0).astype(np.uint8)
    with open(wall / "ocean.bin.gz", "wb") as f, gzip.GzipFile("", "wb", 9, f, mtime=0) as g:
        g.write(im.width.to_bytes(2, "big") + im.height.to_bytes(2, "big") + x.tobytes())


main()
