#!/usr/bin/env python3
"""Rebuild shearadio/data from public sources. Only needed when you want fresher map data.

Inputs (download them yourself, they are not needed at run time):
  npm pack world-atlas                 -> countries-10m.json    (Natural Earth, public domain)
  pip download geonamescache           -> cities15000.json, countries.json   (GeoNames, CC BY 4.0)
  pip download reverse_geocoder        -> rg_cities1000.csv     (GeoNames, CC BY 4.0, region names)

  python scripts/build_data.py countries-10m.json cities15000.json countries.json rg_cities1000.csv
"""
import csv
import gzip
import json
import sys
import unicodedata
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

W, H = 3600, 1800
OUT = Path(__file__).resolve().parent.parent / "shearadio" / "data"
NO_ID = {"Kosovo": "XK", "Somaliland": "SO", "N. Cyprus": "CY", "Dhekelia": "CY", "Akrotiri": "CY",
         "Cyprus U.N. Buffer Zone": "CY", "Baikonur": "KZ", "USNB Guantanamo Bay": "CU", "Siachen Glacier": "IN",
         "Indian Ocean Ter.": "AU", "Coral Sea Is.": "AU", "Clipperton I.": "FR"}


def norm(s):
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    return " ".join("".join(c if c.isalnum() else " " for c in s).split())


def gz(path, data):
    with open(path, "wb") as f, gzip.GzipFile("", "wb", 9, f, mtime=0) as g:
        g.write(data)
    print(path.name, len(data), "->", path.stat().st_size)


def raster(topo, by_num):
    sx, sy = topo["transform"]["scale"]
    tx, ty = topo["transform"]["translate"]
    arcs = [np.cumsum(np.array(a), axis=0) * (sx, sy) + (tx, ty) for a in topo["arcs"]]

    def ring(idx):
        pts = []
        for i in idx:
            a = arcs[i] if i >= 0 else arcs[~i][::-1]
            pts.append(a if not pts else a[1:])
        p = np.concatenate(pts)
        x = np.unwrap(p[:, 0], period=360)                  # rings that cross the date line stay in one piece
        y = p[:, 1]
        if abs(x[-1] - x[0]) > 180:                         # Antarctica goes all the way around: close it over the pole
            x, y = np.append(x, (x[-1], x[0])), np.append(y, (-90.0, -90.0))
        return [((a + 180) / 360 * W, (90 - b) / 180 * H) for a, b in zip(x, y)]

    def paint(d, pts, **kw):
        for off in (-W, 0, W):
            d.polygon([(x + off, y) for x, y in pts], **kw)

    codes, grid = [""], np.zeros((H, W), np.uint8)
    for g in topo["objects"]["countries"]["geometries"]:
        name = g["properties"]["name"]
        cc = by_num.get(g.get("id", "")) or NO_ID.get(name, "")
        if cc in codes and cc:
            k = codes.index(cc)
        else:
            codes.append(cc)
            k = len(codes) - 1
        polys = [g["arcs"]] if g["type"] == "Polygon" else g.get("arcs", [])
        m = Image.new("1", (W, H))
        d = ImageDraw.Draw(m)
        for poly in polys:
            paint(d, ring(poly[0]), fill=1, outline=1)
        holes = Image.new("1", (W, H))
        h = ImageDraw.Draw(holes)
        for poly in polys:
            for r in poly[1:]:
                paint(h, ring(r), fill=1)
        a = np.array(m) & ~np.array(holes)
        grid[a & (grid == 0)] = k
    print("countries on the map:", len(codes) - 1)
    return grid, codes


def main(topo_p, cities_p, countries_p, rg_p):
    countries = json.load(open(countries_p))
    by_num = {str(c["isonumeric"]).zfill(3): cc for cc, c in countries.items()}
    grid, codes = raster(json.load(open(topo_p)), by_num)
    gz(OUT / "world.bin.gz", grid.tobytes())
    adm = {}
    for r in csv.DictReader(open(rg_p, encoding="utf-8")):
        adm.setdefault(r["cc"], []).append((float(r["lat"]), float(r["lon"]), r["admin1"]))
    adm = {k: (np.array([(a, b) for a, b, _ in v]), [c for _, _, c in v]) for k, v in adm.items()}
    tzs, rows = [], []
    for c in json.load(open(cities_p)).values():
        cc = c["countrycode"]
        if c["timezone"] not in tzs:
            tzs.append(c["timezone"])
        a1 = ""
        if cc in adm:
            p, n = adm[cc]
            a1 = n[int(((p - (c["latitude"], c["longitude"])) ** 2).sum(1).argmin())]
        alts = set()
        if c["population"] >= 150000:
            for s in c["alternatenames"]:
                if norm(s).isascii() and 4 <= len(s) <= 22:
                    alts.add(norm(s))
        alts.discard(norm(c["name"]))
        rows.append((c["population"], [c["name"], cc, a1, f"{c['latitude']:.3f}", f"{c['longitude']:.3f}",
                                       str(c["population"]), str(tzs.index(c["timezone"])), "|".join(sorted(alts)[:14])]))
    rows.sort(key=lambda r: -r[0])
    gz(OUT / "cities.tsv.gz", "\n".join("\t".join(r) for _, r in rows).encode())
    meta = {"grid": [W, H], "codes": codes, "tz": tzs,
            "countries": {cc: [c["name"], c["continentcode"], c["capital"]] for cc, c in countries.items()}}
    gz(OUT / "world.json.gz", json.dumps(meta, separators=(",", ":"), ensure_ascii=False).encode())


if __name__ == "__main__":
    main(*sys.argv[1:5])
