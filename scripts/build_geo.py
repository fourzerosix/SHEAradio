#!/usr/bin/env python3
"""Rebuild the fine detail of the globe: shearadio/data/fine.bin.gz (land and lakes at 1/40 of a degree), lines.bin.gz (borders, states, rivers)
and names.json.gz (seas, ranges, peaks, states). Needs opencv-python-headless and numpy, only to rebuild.

Source: Natural Earth 1:10m, public domain. Put these from github.com/nvkelso/natural-earth-vector/geojson into one directory, as .json:
  ne_10m_land ne_10m_minor_islands ne_10m_lakes ne_10m_rivers_lake_centerlines ne_10m_admin_0_boundary_lines_land
  ne_10m_admin_1_states_provinces_lines ne_10m_admin_1_label_points ne_10m_geography_marine_polys ne_10m_geography_regions_polys
  ne_10m_geography_regions_elevation_points

  python scripts/build_geo.py DIRECTORY
"""
import gzip
import json
import math
import sys
from pathlib import Path

import cv2
import numpy as np

W, H, SRC = 14400, 7200, Path(sys.argv[1])
OUT = Path(__file__).resolve().parent.parent / "shearadio" / "data"
TOL = (0.5, 0.15, 0.05, 0.014)                       # how far a line may stray at each level of detail, in degrees
STEP = 0.006                                         # degrees per unit


def load(name):
    out = []
    for f in json.loads((SRC / f"ne_10m_{name}.json").read_text(encoding="utf-8"))["features"]:
        if f["geometry"]:
            out.append(({k.lower(): v for k, v in f["properties"].items()}, f["geometry"]))
    return out


def gz(name, data):
    with open(OUT / name, "wb") as f, gzip.GzipFile("", "wb", 9, f, mtime=0) as g:
        g.write(data)
    print(name, len(data), "->", (OUT / name).stat().st_size)


def polys(g):
    return g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]


def fill(img, g, v, w=W, h=H):
    for rings in polys(g):
        pts = [np.round((np.array(r, float)[:, :2] * (1, -1) + (180, 90)) * (w / 360, h / 180) * 16).astype(np.int32) for r in rings]
        cv2.fillPoly(img, pts, v, shift=4)


def land():
    a = np.zeros((H, W), np.uint8)
    for name in ("land", "minor_islands"):
        for _, g in load(name):
            fill(a, g, 1)
    for p, g in load("lakes"):
        if p["scalerank"] <= 7:
            fill(a, g, 0)
    b = np.packbits(a, axis=1)
    b[1:] ^= b[:-1].copy()
    gz("fine.bin.gz", b.tobytes())


def keep(p, tol):
    """Douglas-Peucker: which vertices matter at this tolerance."""
    on, todo = np.zeros(len(p), bool), [(0, len(p) - 1)]
    on[[0, -1]] = True
    while todo:
        a, b = todo.pop()
        if b - a < 2:
            continue
        d, q = p[b] - p[a], p[a + 1:b] - p[a]
        n = math.hypot(*d)
        e = np.abs(q[:, 0] * d[1] - q[:, 1] * d[0]) / n if n > 1e-9 else np.hypot(q[:, 0], q[:, 1])
        i = int(e.argmax())
        if e[i] > tol:
            on[a + 1 + i] = True
            todo += [(a, a + 1 + i), (a + 1 + i, b)]
    return on


def bend(a, step=1.5):
    """Extra points along long straight pieces, so the 49th parallel follows the globe instead of cutting through it."""
    out = [a[:1]]
    for p, q in zip(a[:-1], a[1:]):
        n = int(max(abs(q - p)) // step) + 1
        out.append(p + (q - p) * (np.arange(1, n + 1) / n)[:, None])
    return np.concatenate(out)


def lines():
    xs, ys, lv, size, kind = [], [], [], [], []
    for k, name in enumerate(("admin_0_boundary_lines_land", "admin_1_states_provinces_lines", "rivers_lake_centerlines")):
        for p, g in load(name):
            z = float(p.get("min_zoom") or 0)
            if (k == 1 and z > 8.7) or (k == 2 and (p["featurecla"] == "Lake Centerline" or z > 7.2)):
                continue
            rank = int(min(max(z, 0) * 2, 31))
            for ln in g["coordinates"] if g["type"] == "MultiLineString" else [g["coordinates"]]:
                a = np.array(ln, float)[:, :2]
                m = [keep(a * (max(math.cos(math.radians(a[:, 1].mean())), 0.2), 1), t) for t in TOL]
                on = m[3] | m[2]
                level = np.where(m[0], 0, np.where(m[1], 1, np.where(m[2], 2, 3)))[on]
                b = bend(a[on])
                if len(b) > on.sum():
                    level = np.array([level[j] if (j := int(np.abs(a[on] - v).sum(1).argmin())) >= 0 and np.abs(a[on][j] - v).sum() < 1e-9 else 0 for v in b])
                q = np.round((b + (180, 90)) / STEP).astype(np.int64)
                if len(q) < 2:
                    continue
                xs.append(q[:, 0])
                ys.append(q[:, 1])
                lv.append(level)
                size.append(len(q))
                kind.append(k * 32 + rank)
    x, y = np.concatenate(xs), np.concatenate(ys)

    def split(v):                                        # difference, zigzag, low bytes then high bytes: gzip likes that
        d = np.diff(v, prepend=0)
        z = np.where(d >= 0, d * 2, -d * 2 - 1).astype("<u4")
        return b"".join(((z >> s) & 255).astype(np.uint8).tobytes() for s in (0, 8, 16))
    print("vertices", len(x), "lines", len(size))
    gz("lines.bin.gz", np.array([len(x), len(size)], "<u4").tobytes() + split(x) + split(y) + np.concatenate(lv).astype(np.uint8).tobytes() + np.array(size, "<u4").tobytes() + np.array(kind, np.uint8).tobytes())


def middle(g):
    """The point farthest from any edge: a good place for a name."""
    a = np.zeros((721, 1441), np.uint8)
    fill(a, g, 1, 1440, 720)
    if not a.any():
        c = np.concatenate([np.array(r[0], float)[:, :2] for r in polys(g)]).mean(0)
        return float(c[1]), float(c[0])
    y, x = np.unravel_index(cv2.distanceTransform(a, cv2.DIST_L2, 5).argmax(), a.shape)
    return 90 - y / 4, x / 4 - 180


def names():
    out = []
    for p, g in load("geography_marine_polys"):
        if p.get("name"):
            out.append((p["name"], *middle(g), "s", float(p["min_label"] or 0)))
    want = {"Range/mtn": "m", "Desert": "d", "Plateau": "d", "Basin": "d", "Plain": "d", "Peninsula": "d", "Island": "d", "Island group": "d", "Tundra": "d", "Wetlands": "d", "Delta": "d", "Valley": "d", "Gorge": "d"}
    for p, g in load("geography_regions_polys"):
        if p["featurecla"] in want and p.get("name") and float(p["min_label"] or 9) <= 6.5:
            out.append((p["name"].title() if p["name"].isupper() else p["name"], *middle(g), want[p["featurecla"]], float(p["min_label"] or 0)))
    for p, g in load("lakes"):
        if p.get("name") and float(p.get("min_label") or 9) <= 6.5:
            out.append((p["name"], *middle(g), "s", float(p["min_label"])))
    for p, g in load("geography_regions_elevation_points"):
        if p["featurecla"] == "mountain" and p.get("name") and p.get("elevation"):
            lo, la = g["coordinates"][:2]
            out.append((f"\u25b4{p['name']} {int(p['elevation']):,} m", la, lo, "p", float(p["min_zoom"] or 7)))
    a = np.zeros((1801, 3601), np.uint8)
    for _, g in load("land"):
        fill(a, g, 1, 3600, 1800)
    inland, best = cv2.distanceTransform(a, cv2.DIST_L2, 5), {}
    for p, g in load("admin_1_label_points"):                       # one point per island: keep the one farthest from the sea
        if p.get("name") and p.get("scalerank", 9) <= 4:
            lo, la = g["coordinates"][:2]
            d, k = inland[int((90 - la) * 10), int((lo + 180) * 10)], (p["sr_adm0_a3"], p["name"])
            if k not in best or d > best[k][0]:
                best[k] = d, (p["name"], la, lo, "a", 2.6 + p["scalerank"] * 0.6)
    out += [v for _, v in best.values()]
    seen = set()
    out = [r for r in out if not (r[3] != "a" and (r[0], round(r[1] / 10), round(r[2] / 10)) in seen or seen.add((r[0], round(r[1] / 10), round(r[2] / 10))))]
    out.sort(key=lambda r: r[4])
    print("names", len(out), {k: sum(r[3] == k for r in out) for k in "smdpa"})
    gz("names.json.gz", json.dumps([[n, round(la, 2), round(lo, 2), k, z] for n, la, lo, k, z in out], ensure_ascii=False, separators=(",", ":")).encode())


if __name__ == "__main__":
    land()
    lines()
    names()
