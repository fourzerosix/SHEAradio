#!/usr/bin/env python3
"""Lines and city names for the globe on the website -> site/map.js. Same Natural Earth files as build_geo.py.  python scripts/build_webmap.py DIRECTORY"""
import base64
import json
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from build_geo import bend, keep, load, polys  # noqa: E402
from shearadio.geo import World  # noqa: E402

rows = []                                             # (kind, level by zoom, points)
for name in ("land", "minor_islands", "lakes"):
    for p, g in load(name):
        if name == "lakes" and p["scalerank"] > 3:
            continue
        for poly in polys(g):
            for r in poly:
                a = np.array(r, float)[:, :2]
                size = max(np.ptp(a[:, 0]), np.ptp(a[:, 1]))
                if size > 0.25:
                    rows.append((0, 0 if size > 1.2 else 1, a))
for k, name in ((1, "admin_0_boundary_lines_land"), (2, "admin_1_states_provinces_lines"), (3, "rivers_lake_centerlines")):
    for p, g in load(name):
        z = float(p.get("min_zoom") or 0)
        if k == 2 and z > 3.5 or k == 3 and (z > 4.0 or p["featurecla"] == "Lake Centerline"):
            continue
        for ln in g["coordinates"] if g["type"] == "MultiLineString" else [g["coordinates"]]:
            rows.append((k, 0 if k == 1 else 1, np.array(ln, float)[:, :2]))
xy, head = [], []
for k, lv, a in rows:
    on = keep(a * (max(math.cos(math.radians(a[:, 1].mean())), 0.2), 1), 0.07)
    big = keep(a * (max(math.cos(math.radians(a[:, 1].mean())), 0.2), 1), 0.3)[on]
    c = a[on]
    if k in (1, 2) and len(bend(c, 3)) > len(c):
        c, big = bend(c, 3), np.ones(len(bend(c, 3)), bool)
    q = np.round(c * (32767 / 180)).astype("<i2")
    q[:, 1] = (q[:, 1] & ~1) | (~big).astype("<i2")     # lowest bit of the latitude: only needed up close
    if len(q) > 1:
        xy.append(q)
        head += [k * 2 + lv, len(q)]
w = World()
cities = [[c.name, round(c.lat, 2), round(c.lon, 2)] for c in w.cities[:700]]
data = base64.b64encode(np.concatenate(xy).tobytes()).decode()
out = ROOT / "site" / "map.js"
out.write_text(f'const LINES="{data}";\nconst HEADS={json.dumps(head, separators=(",", ":"))};\nconst CITIES={json.dumps(cities, ensure_ascii=False, separators=(",", ":"))};\n', encoding="utf-8")
print(sum(len(q) for q in xy), "points", len(xy), "lines", out.stat().st_size)
